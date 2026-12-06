"""Opt-in test checkout for tier subscriptions. No enrollment or one-off order writes."""

from datetime import datetime, time, timedelta
from decimal import Decimal
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import frappe
from dateutil.relativedelta import relativedelta
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import get_datetime, get_system_timezone, getdate, now_datetime

from lms.lms_commerce.services.checkout import _digest, _origin, _payments, _portal, _user
from lms.lms_commerce.services.subscription_pricing import prices
from lms.lms_commerce.utils import validate_safe_url

AGREEMENT = "Commerce Subscription"
RECEIPT = "Commerce Subscription Payment"
SERVICE_WRITE = object()
PREFIX = "lms-tier:"
INTERVAL = {"monthly": "P1M", "annual": "P12M"}


def _save_new(data):
	if data.get("doctype") not in (AGREEMENT, RECEIPT, "Commerce Entitlement"):
		raise ValueError("Not a subscription record")
	doc = frappe.get_doc(data)
	doc.flags.subscription_write = SERVICE_WRITE
	# nosemgrep: lms-unjustified-ignore-permissions - only internal checkout, correlated payment events and the guarded QA seed construct these service-owned records; learners cannot create them directly.
	return doc.insert(ignore_permissions=True)


def _recurring():
	from payments import recurring

	return recurring


def _config(gateway):
	config = _payments().configuration(gateway)
	if config["mode"] != "test":
		frappe.throw(_("Abonnementen zijn alleen beschikbaar met een testgateway."))
	return config


def _callback(gateway):
	url = _recurring().get_recurring_webhook_url(gateway)
	if not url.startswith(_origin() + "/"):
		frappe.throw(_("De webhook hoort niet bij deze site."))
	return url


def _next(day, period):
	return day + relativedelta(months=12 if period == "annual" else 1)


def _quote(tier, period, member):
	s = frappe.get_single("Commerce Settings")
	if not (
		s.enabled
		and s.subscription_checkout_enabled
		and s.terms_url
		and s.payment_gateway
		and period in INTERVAL
	):
		frappe.throw(_("Abonnementscheckout is niet beschikbaar."))
	t = frappe.get_doc("Commerce Tier", tier)
	if not t.enabled or not t.sell_subscription or t.coming_soon:
		frappe.throw(_("Dit abonnement is niet te koop."))
	amount = prices(t.price, t.annual_discount)[period]
	config = _config(s.payment_gateway)
	terms = validate_safe_url(s.terms_url, required=True)
	unit = "jaar" if period == "annual" else "maand"
	consent = f"Ik geef toestemming om na de eerste betaling elke {unit} € {amount} via SEPA te incasseren voor {tier}, totdat ik opzeg."
	quote = dict(
		tier=tier,
		period=period,
		amount=amount,
		terms_url=terms,
		consent_text=consent,
		next_date=str(_next(getdate(), period)),
	)
	quote["quote_token"] = _digest(
		[member, quote, _origin(), s.payment_gateway, config["account_fingerprint"]]
	)
	return quote, s.payment_gateway, config["account_fingerprint"]


@frappe.whitelist(methods=["POST"])
def quote(tier: str, period: str):
	return _quote(tier, period, _user())[0]


def _refs(doc):
	return dict(
		merchant_reference=PREFIX + doc.name, customer_reference="member:" + _digest([doc.name, doc.member])
	)


def _account(doc):
	if _config(doc.gateway)["account_fingerprint"] != doc.fingerprint:
		frappe.throw(_("Het betaalaccount is gewijzigd. Neem contact op met de beheerder."))


def _locked(name):
	return frappe.get_doc(AGREEMENT, name, for_update=True)


def _fresh(stamp):
	# Never repeat an uncertain external creation beyond the provider idempotency window.
	if now_datetime() - get_datetime(stamp) > timedelta(hours=12):
		frappe.throw(_("Deze betaling moet eerst door de beheerder worden gecontroleerd."))


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=20, seconds=3600)
def start(tier: str, period: str, quote_token: str, accept_terms: bool, accept_debit: bool):
	member = _user()
	q, gateway, fingerprint = _quote(tier, period, member)
	if not (accept_terms is True and accept_debit is True and quote_token == q["quote_token"]):
		frappe.throw(_("Controleer het actuele aanbod en bevestig de voorwaarden en incassotoestemming."))
	frappe.db.get_value("User", member, "name", for_update=True)
	name = frappe.db.get_value(AGREEMENT, {"active_member": member}, "name", for_update=True)
	if not name:
		if frappe.db.exists(
			"Commerce Entitlement",
			{
				"member": member,
				"source_type": "Subscription",
				"status": "Active",
				"ends_on": (">", now_datetime()),
			},
		):
			frappe.throw(_("Je betaalde periode loopt nog. Kies na afloop een nieuw abonnement."))
		doc = _save_new(
			dict(
				doctype=AGREEMENT,
				member=member,
				active_member=member,
				tier=tier,
				period=period,
				amount=q["amount"],
				terms_url=q["terms_url"],
				consent_text=q["consent_text"],
				quote_token=quote_token,
				agreed_on=now_datetime(),
				gateway=gateway,
				fingerprint=fingerprint,
				status="Pending",
			)
		)
		name = doc.name
		# Reserve identity before contacting the provider, including on timeout.
		frappe.db.commit()  # nosemgrep: frappe-semgrep-rules.rules.frappe-manual-commit
	doc = _locked(name)
	if doc.quote_token != quote_token or doc.status != "Pending":
		frappe.throw(_("Je hebt al een lopende aanvraag of een abonnement."))
	if doc.checkout_url:
		return {"checkout_url": doc.checkout_url}
	_fresh(doc.agreed_on)
	_account(doc)
	payment = _recurring().begin_first_payment(
		gateway,
		dict(
			**_refs(doc),
			amount=q["amount"],
			currency="EUR",
			description=f"{tier} — eerste termijn",
			first_payment_method="ideal",
			redirect_url=_origin() + _portal() + "/access/tiers",
			webhook_url=_callback(gateway),
			idempotency_key="first:" + name,
			customer_name=frappe.db.get_value("User", member, "full_name"),
			customer_email=frappe.db.get_value("User", member, "email"),
		),
	)
	url = payment.get("checkout_url") or ""
	parsed = urlsplit(url)
	if (
		parsed.scheme != "https"
		or parsed.username
		or not (parsed.hostname or "").endswith(".mollie.com")
		and parsed.hostname != "mollie.com"
	):
		frappe.throw(_("Geen geldige Mollie-betaallink ontvangen."))
	frappe.db.set_value(
		AGREEMENT,
		name,
		dict(
			first_payment=payment["provider_payment_id"],
			customer_id=payment["provider_customer_id"],
			checkout_url=url,
		),
	)
	return {"checkout_url": url}


def own_agreement(member):
	agreement = frappe.db.get_value(
		AGREEMENT,
		{"member": member},
		["name", "tier", "period", "amount", "status", "checkout_url", "renew_from", "first_payment"],
		order_by="creation desc",
		as_dict=True,
	)

	if agreement:
		agreement["is_fixture"] = (agreement.pop("first_payment") or "").startswith("fixture:")
	return agreement


def _cancel(doc):
	if doc.activation_started and not doc.subscription_id:
		frappe.throw(_("De verlenging moet eerst bij de provider worden gecontroleerd."))
	if doc.subscription_id:
		_account(doc)
		result = _recurring().cancel_subscription(
			doc.gateway,
			dict(
				**_refs(doc),
				provider_customer_id=doc.customer_id,
				provider_subscription_id=doc.subscription_id,
				idempotency_key="cancel:" + doc.name,
			),
		)
		if result["status"] != "canceled":
			frappe.throw(_("De opzegging is nog niet bevestigd."))


@frappe.whitelist(methods=["POST"])
def cancel(agreement: str):
	member = _user()
	if frappe.db.get_value(AGREEMENT, agreement, "member") != member:
		frappe.throw(_("Geen toegang."), frappe.PermissionError)
	doc = _locked(agreement)
	if doc.status == "Stopped":
		return
	if doc.status not in ("Active", "Paid") or (doc.activation_started and not doc.subscription_id):
		frappe.throw(_("De betaalstatus moet eerst worden bevestigd."))
	_cancel(doc)
	frappe.db.set_value(AGREEMENT, doc.name, dict(status="Stopped", active_member=None, checkout_url=None))


def _activate(doc):
	if (
		doc.status != "Paid"
		or doc.subscription_id
		or not doc.mandate_id
		or doc.mandate_id != doc.valid_mandate
	):
		return
	if not doc.activation_started:
		frappe.db.set_value(AGREEMENT, doc.name, "activation_started", now_datetime())
		# Pin first attempt; replay is bounded even after a provider timeout.
		frappe.db.commit()  # nosemgrep: frappe-semgrep-rules.rules.frappe-manual-commit
		doc = _locked(doc.name)
		if doc.status != "Paid" or doc.subscription_id or doc.mandate_id != doc.valid_mandate:
			return
	_fresh(doc.activation_started)
	if getdate(doc.renew_from) <= getdate():
		frappe.throw(_("De eerste verlengdatum is verstreken; controleer dit abonnement."))
	_account(doc)
	sub = _recurring().activate_subscription(
		doc.gateway,
		dict(
			**_refs(doc),
			provider_customer_id=doc.customer_id,
			provider_mandate_id=doc.mandate_id,
			mandate_status="valid",
			amount=format(Decimal(str(doc.amount)), ".2f"),
			currency="EUR",
			interval=INTERVAL[doc.period],
			start_date=str(doc.renew_from),
			description=f"{doc.tier} — verlenging",
			webhook_url=_callback(doc.gateway),
			idempotency_key="activate:" + doc.name,
		),
	)
	if sub["status"] not in ("active", "pending"):
		frappe.throw(_("De verlenging is niet bevestigd."))
	frappe.db.set_value(
		AGREEMENT, doc.name, dict(status="Active", subscription_id=sub["provider_subscription_id"])
	)


def _paid_date(payment):
	stamp = datetime.fromisoformat(payment["occurred_at"].replace("Z", "+00:00"))
	if stamp.tzinfo is None:
		raise ValueError("Missing payment time zone")
	return stamp.astimezone(ZoneInfo(get_system_timezone())).date()


def _record(doc, payment):
	"""A durable receipt per charge: one grant; a full reversal wins even when delivered first."""
	pid = payment["provider_payment_id"]
	key = _digest([doc.gateway, pid])
	row = frappe.db.get_value(RECEIPT, key, ["agreement", "reversed", "entitlement", "ends_on"], as_dict=True)
	if row and row.agreement != doc.name:
		raise ValueError("Payment belongs to another agreement")
	if row and row.reversed:
		return None
	reversed_amount = sum(
		Decimal(payment.get(field, "0")) for field in ("refunded_amount", "charged_back_amount")
	)
	if reversed_amount >= Decimal(payment["amount"]):
		if row:
			frappe.db.set_value(RECEIPT, key, "reversed", 1)
			if row.entitlement:
				frappe.db.set_value(
					"Commerce Entitlement",
					row.entitlement,
					dict(
						status="Revoked",
						active_grant_key=None,
						revoked_on=now_datetime(),
						revoked_by=frappe.session.user,
					),
				)
		else:
			_save_new(dict(doctype=RECEIPT, receipt_key=key, agreement=doc.name, payment_id=pid, reversed=1))
		return None
	if row:
		return getdate(row.ends_on)
	if payment["status"] != "paid":
		return None
	start = _paid_date(payment)
	end = _next(start, doc.period)
	if pid != doc.first_payment:
		# SEPA settlement can be late. Anchor periods to the schedule, not the webhook date.
		anchor = getdate(doc.renew_from)
		months = (start.year - anchor.year) * 12 + start.month - anchor.month
		step = 12 if doc.period == "annual" else 1
		index = months // step
		if anchor + relativedelta(months=step * index) > start:
			index -= 1
		if index < 0:
			raise ValueError("Installment predates the agreed schedule")
		start, end = (anchor + relativedelta(months=step * i) for i in (index, index + 1))
	_save_new(
		dict(
			doctype=RECEIPT, receipt_key=key, agreement=doc.name, payment_id=pid, starts_on=start, ends_on=end
		)
	)
	grant = _save_new(
		dict(
			doctype="Commerce Entitlement",
			scope="Tier",
			tier=doc.tier,
			member=doc.member,
			starts_on=datetime.combine(start, time.min),
			ends_on=datetime.combine(end, time.min),
			source_type="Subscription",
			source_doctype=RECEIPT,
			source_name=key,
			idempotency_key="sub:" + key,
		)
	)
	frappe.db.set_value(RECEIPT, key, "entitlement", grant.name)
	return end


def consume_event(event):
	ref = event["merchant_reference"]
	if not ref.startswith(PREFIX):
		return
	doc = _locked(ref[len(PREFIX) :])
	if (
		event["payment_gateway"] != doc.gateway
		or event["customer_reference"] != _refs(doc)["customer_reference"]
	):
		raise ValueError("Subscription event correlation mismatch")
	_account(doc)
	kind = event["event_type"]
	snap = event.get("payment") or event.get("mandate") or event.get("subscription")
	if not doc.customer_id or snap.get("provider_customer_id") != doc.customer_id:
		raise ValueError("Subscription customer not yet correlated")
	if kind == "mandate.updated":
		if snap["status"] == "valid":
			doc.db_set("valid_mandate", snap["provider_mandate_id"])
		elif snap["provider_mandate_id"] == doc.valid_mandate and snap["status"] in (
			"invalid",
			"revoked",
			"expired",
		):
			_cancel(doc)
			frappe.db.set_value(
				AGREEMENT, doc.name, dict(valid_mandate=None, status="Stopped", active_member=None)
			)
	elif kind == "subscription.updated":
		if snap["provider_subscription_id"] != doc.subscription_id:
			raise ValueError("Unknown subscription")
		if snap["status"] in ("canceled", "completed") and doc.active_member:
			frappe.db.set_value(AGREEMENT, doc.name, dict(status="Stopped", active_member=None))
		return
	else:
		first = kind == "first_payment.updated"
		if (first and snap["provider_payment_id"] != doc.first_payment) or (
			not first
			and (not doc.subscription_id or snap.get("provider_subscription_id") != doc.subscription_id)
		):
			raise ValueError("Unknown subscription payment")
		if snap["currency"] != "EUR" or Decimal(snap["amount"]) != Decimal(str(doc.amount)):
			raise ValueError("Subscription price mismatch")
		end = _record(doc, snap)
		if first:
			if snap["status"] in ("failed", "canceled", "expired") and doc.status == "Pending":
				frappe.db.set_value(
					AGREEMENT, doc.name, dict(status="Failed", active_member=None, checkout_url=None)
				)
			elif (
				frappe.db.get_value(RECEIPT, _digest([doc.gateway, doc.first_payment]), "reversed")
				and doc.status != "Reversed"
			):
				_cancel(doc)
				frappe.db.set_value(
					AGREEMENT, doc.name, dict(status="Reversed", active_member=None, checkout_url=None)
				)
			elif end and doc.status == "Pending":
				frappe.db.set_value(
					AGREEMENT,
					doc.name,
					dict(
						status="Paid",
						mandate_id=snap.get("provider_mandate_id"),
						renew_from=end,
						checkout_url=None,
					),
				)
	_activate(_locked(doc.name))
