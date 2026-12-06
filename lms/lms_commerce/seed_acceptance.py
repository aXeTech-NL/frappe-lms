"""Explicit, CLI-only acceptance fixtures. Never imported by install/migrate or scheduler."""

import json
from datetime import UTC, datetime
from getpass import getpass
from urllib.parse import urlsplit

import frappe
from frappe import _
from frappe.utils import now_datetime

from lms.lms_commerce.doctype.commerce_order.commerce_order import CHECKOUT_WRITE
from lms.lms_commerce.integrations.lms import decide_many
from lms.lms_commerce.services import checkout, subscriptions

ACCOUNTS = {
	f"qa-{key}@example.invalid": flags
	for key, flags in {
		"nieuw": (False, False),
		"abonnee": (True, False),
		"koper": (False, True),
		"beide": (True, True),
	}.items()
}
TITLES = ("QA – Alleen met abonnement", "QA – Alleen na cursusaankoop")
GATEWAY = "QA fixture - geen provider"


def _guard():
	host = urlsplit(frappe.conf.get("host_name") or "").hostname or ""
	if (
		getattr(frappe.local, "request", None)
		or frappe.session.user != "Administrator"
		or frappe.conf.get("allow_commerce_qa_seed") != 1
		or not (host == "leren-acc.helder.academy" or host.endswith((".localhost", ".test")))
		or frappe.db.get_single_value("Commerce Settings", "allow_live_payments")
		or not frappe.db.get_single_value("Commerce Settings", "enabled")
	):
		frappe.throw(
			_("Alleen via de Bench op een expliciete testsite met Commerce aan en live betalingen uit.")
		)


def run():
	_guard()
	# Require an actual terminal: getpass must not fall back to echoed stdin.
	import sys

	if not sys.stdin.isatty():
		frappe.throw(_("Start dit commando in een interactieve terminal."))
	password = getpass("Gedeeld QA-wachtwoord (minimaal 16 tekens): ")
	if len(password) < 16 or password != getpass("Herhaal het QA-wachtwoord: "):
		frappe.throw(_("De wachtwoorden verschillen of zijn te kort."))
	_create(password)
	return {"accounts": list(ACCOUNTS), "courses": list(TITLES)}


def _course(title, policy, tier=None):
	from lms.demo.demo_data import create_lesson, get_chapter, prepare_chapter

	course = frappe.get_doc(
		doctype="LMS Course",
		title=title,
		short_introduction="Alleen voor acceptatietests.",
		description="Een afgeschermde QA-oefenles.",
		published=1,
		instructors=[{"instructor": "Administrator"}],
	).insert()
	prepare_chapter(course, "Test je toegang")
	chapter = get_chapter(course, "Test je toegang")
	create_lesson(
		course,
		chapter,
		"Besloten oefenles",
		json.dumps({"blocks": [{"type": "paragraph", "data": {"text": f"Je hebt toegang tot {title}."}}]}),
	)
	offer = frappe.get_doc(
		doctype="Commerce Offering",
		title=title,
		enabled=1,
		target_doctype="LMS Course",
		target_name=course.name,
		access_policy=policy,
		required_tier=tier,
		amount=10 if policy == "Purchase" else 0,
		currency="EUR",
	).insert()
	return course, offer


def _create(password):
	_guard()
	# All-or-nothing. Never take over, reset or grant anything to existing accounts.
	for dt, filters in [
		("User", {"name": ["in", list(ACCOUNTS)]}),
		("LMS Course", {"title": ["in", list(TITLES)]}),
		("Payment Gateway", {"name": GATEWAY}),
	]:
		if frappe.db.exists(dt, filters):
			frappe.throw(_("QA-data bestaat al ({0}); niets overschreven.").format(dt))
	tier = "Brightmind"
	if not frappe.db.get_value("Commerce Tier", tier, "enabled"):
		frappe.throw(_("Maak eerst een ingeschakelde Commerce Tier Brightmind aan."))
	frappe.get_doc(doctype="Payment Gateway", gateway=GATEWAY).insert()
	tier_course, _tier_offer = _course(TITLES[0], "Tier", tier)
	course, offer = _course(TITLES[1], "Purchase")
	for email, (sub, bought) in ACCOUNTS.items():
		user = frappe.get_doc(
			doctype="User",
			email=email,
			first_name=email.split("@")[0],
			enabled=1,
			send_welcome_email=0,
			user_type="Website User",
			new_password=password,
			roles=[{"role": "LMS Student"}],
		).insert()
		if user.user_type != "Website User" or set(frappe.get_roles(email)) - {"All", "Guest", "LMS Student"}:
			frappe.throw(_("Onverwachte rollen voor QA-account; seed afgebroken."))
		if sub:
			# Seed-only gateway: no controller, account, mandate, API key or provider subscription ID.
			agreement = subscriptions._save_new(
				dict(
					doctype=subscriptions.AGREEMENT,
					member=email,
					active_member=email,
					tier=tier,
					period="monthly",
					amount=10,
					gateway=GATEWAY,
					status="Active",
					first_payment="fixture:" + email,
					consent_text="Synthetische QA-fixture, geen overeenkomst of incasso.",
				)
			)
			subscriptions._record(
				agreement,
				{
					"provider_payment_id": agreement.first_payment,
					"status": "paid",
					"amount": "10.00",
					"occurred_at": datetime.now(UTC).isoformat(),
				},
			)
		if bought:
			order = frappe.get_doc(
				doctype="Commerce Order",
				member=email,
				offering=offer.name,
				course=course.name,
				course_title=course.title,
				amount=10,
				currency="EUR",
				mode="test",
				status="paid",
				payment_gateway=GATEWAY,
				accepted_on=now_datetime(),
			)
			order.flags.checkout_write = CHECKOUT_WRITE
			order.insert()
			checkout._grant_purchase(order)
		# Check the actual member's grants before a staff enrollment. No session impersonation.
		courses = ((sub, tier_course), (bought, course))
		decisions = decide_many(
			user=email,
			requests=[
				dict(key=target.name, resource_type="course", resource_name=target.name, action="enroll")
				for expected, target in courses
			],
		)
		for expected, target in courses:
			decision = decisions[target.name]
			if not decision["handled"] or decision["allowed"] != expected:
				frappe.throw(_("De cursusrechten komen niet overeen met het QA-scenario."))
			if expected:
				frappe.get_doc(doctype="LMS Enrollment", member=email, course=target.name).insert()
