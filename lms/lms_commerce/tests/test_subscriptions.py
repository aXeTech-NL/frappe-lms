from datetime import UTC, datetime
from unittest.mock import patch

import frappe
from dateutil.relativedelta import relativedelta
from payments.recurring import emit_recurring_event

from lms.lms_commerce.api import get_tier_options
from lms.lms_commerce.services import subscriptions as sub
from lms.lms_commerce.services.subscription_onboarding import suggest_tiers_on_first_login
from lms.lms_commerce.services.subscription_pricing import prices
from lms.lms_commerce.tests.test_helpers import CommerceIntegrationTestCase


class TestSubscriptions(CommerceIntegrationTestCase):
	def setUp(self):
		super().setUp()
		self.member = self.create_user().name
		self.tier = self.create_tier()
		self.tier.update(dict(price=20, annual_discount=15, sell_subscription=1))
		self.tier.save()
		self.gateway = (
			frappe.get_doc(dict(doctype="Payment Gateway", gateway="Test-" + frappe.generate_hash(length=8)))
			.insert()
			.name
		)
		self.cleanup_items.append(("Payment Gateway", self.gateway))
		self.saved = frappe.get_single("Commerce Settings").as_dict()
		frappe.db.set_single_value(
			"Commerce Settings",
			dict(subscription_checkout_enabled=1, terms_url="/terms/v1", payment_gateway=self.gateway),
		)
		self.host = frappe.conf.get("host_name")
		frappe.conf.host_name = "https://tier.example.test"
		self.mode = self.enterContext(
			patch(
				"payments.checkout.configuration",
				return_value=dict(mode="test", account_fingerprint="account"),
			)
		)
		self.enterContext(
			patch(
				"payments.recurring.get_recurring_webhook_url",
				return_value=frappe.conf.host_name + "/callback",
			)
		)
		self.begin = self.enterContext(
			patch(
				"payments.recurring.begin_first_payment",
				return_value=dict(
					provider_customer_id="cst_test",
					provider_payment_id="tr_test",
					checkout_url="https://www.mollie.com/checkout/test",
				),
			)
		)
		self.activate = self.enterContext(
			patch(
				"payments.recurring.activate_subscription",
				return_value=dict(provider_subscription_id="sub_test", status="active"),
			)
		)
		self.stop = self.enterContext(
			patch("payments.recurring.cancel_subscription", return_value=dict(status="canceled"))
		)
		self.enterContext(patch.object(frappe.db, "commit"))
		frappe.set_user(self.member)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.cache.hdel("redirect_after_login", self.member)
		for name in frappe.get_all(sub.AGREEMENT, filters={"member": self.member}, pluck="name"):
			frappe.db.delete(sub.RECEIPT, {"agreement": name})
			frappe.db.delete(sub.AGREEMENT, name)
		frappe.db.delete("Commerce Entitlement", {"member": self.member})
		frappe.conf.host_name = self.host
		for key in ("subscription_checkout_enabled", "terms_url", "payment_gateway"):
			frappe.db.set_single_value("Commerce Settings", key, self.saved.get(key))
		super().tearDown()

	def order(self, period="annual"):
		q = sub.quote(self.tier.name, period)
		sub.start(self.tier.name, period, q["quote_token"], True, True)
		return frappe.get_doc(sub.AGREEMENT, sub.own_agreement(self.member).name)

	def event(self, doc, kind="first_payment.updated", status="paid", **extra):
		refs = sub._refs(doc)
		base = dict(**refs, provider_customer_id="cst_test", provider_mandate_id="mdt_correct", status=status)
		if kind == "mandate.updated":
			payload = {"mandate": {**base, **extra}}
		else:
			payload = {
				"payment": {
					**base,
					"provider_payment_id": "tr_test",
					"amount": f"{doc.amount:.2f}",
					"currency": "EUR",
					"occurred_at": datetime.now(UTC).isoformat(),
					**extra,
				}
			}
		emit_recurring_event(
			dict(
				**refs,
				event_type=kind,
				event_id="test:" + kind + ":" + status,
				payment_gateway=self.gateway,
				**payload,
			)
		)

	def test_annual_checkout_renew_cancel_and_reversal(self):
		doc = self.order()
		self.order()
		self.assertEqual(self.begin.call_count, 1)
		self.assertEqual(self.begin.call_args.args[1]["first_payment_method"], "ideal")
		self.assertEqual(self.begin.call_args.args[1]["amount"], "204.00")
		self.assertFalse(frappe.db.exists("Commerce Entitlement", {"member": self.member}))
		self.event(doc)
		self.event(doc, "mandate.updated", "valid", provider_mandate_id="mdt_wrong")
		self.activate.assert_not_called()
		self.event(doc, "mandate.updated", "valid")
		self.event(doc)
		self.assertEqual(self.activate.call_count, 1)
		self.assertEqual(self.activate.call_args.args[1]["interval"], "P12M")
		self.assertEqual(
			self.activate.call_args.args[1]["start_date"], str(sub._next(sub.getdate(), "annual"))
		)
		self.event(
			doc,
			"recurring_payment.updated",
			provider_payment_id="tr_second",
			provider_subscription_id="sub_test",
			occurred_at=(datetime.now(UTC) + relativedelta(years=1, days=3)).isoformat(),
		)
		self.assertEqual(
			frappe.db.count("Commerce Entitlement", {"member": self.member, "status": "Active"}), 2
		)
		sub.cancel(doc.name)
		sub.cancel(doc.name)
		self.stop.assert_called_once()
		self.assertEqual(get_tier_options()["current_tier"], self.tier.name)
		self.event(doc, status="refunded", refunded_amount="204.00")
		self.event(doc)
		self.assertEqual(
			frappe.db.count("Commerce Entitlement", {"member": self.member, "status": "Revoked"}), 1
		)
		self.assertFalse(frappe.db.exists("Commerce Order", {"member": self.member}))

	def test_monthly_is_independent_and_reversal_before_paid_is_terminal(self):
		doc = self.order("monthly")
		self.assertEqual(self.begin.call_args.args[1]["amount"], "20.00")
		self.event(doc, status="charged_back", charged_back_amount="20.00")
		self.event(doc)
		self.event(doc, "mandate.updated", "valid")
		self.activate.assert_not_called()
		self.assertFalse(frappe.db.exists("Commerce Entitlement", {"member": self.member}))

	def test_consent_live_flag_stale_quote_and_offer_guards(self):
		q = sub.quote(self.tier.name, "monthly")
		for period, terms, debit in [
			("annual", True, True),
			("monthly", False, True),
			("monthly", True, False),
		]:
			with self.assertRaises(frappe.ValidationError):
				sub.start(self.tier.name, period, q["quote_token"], terms, debit)
		self.mode.return_value["mode"] = "live"
		with self.assertRaises(frappe.ValidationError):
			sub.quote(self.tier.name, "annual")
		self.mode.return_value["mode"] = "test"
		frappe.db.set_value("Commerce Tier", self.tier.name, "coming_soon", 1)
		with self.assertRaises(frappe.ValidationError):
			sub.quote(self.tier.name, "annual")
		self.begin.assert_not_called()

	def test_onboarding_preserves_destination_and_does_not_purchase(self):
		frappe.db.set_value("User", self.member, "last_login", None)
		suggest_tiers_on_first_login(self.member)
		self.assertTrue(
			frappe.cache.hget("redirect_after_login", self.member).endswith("/access/tiers?welcome=1")
		)
		frappe.cache.hset("redirect_after_login", self.member, "/lms/courses/example")
		suggest_tiers_on_first_login(self.member)
		self.assertEqual(frappe.cache.hget("redirect_after_login", self.member), "/lms/courses/example")
		self.begin.assert_not_called()

	def test_cent_rounding_and_invalid_discounts(self):
		self.assertEqual(prices("9.99", "12.5"), dict(monthly="9.99", annual="104.90", saving="14.98"))
		for price, discount in [(0, 0), ("1.001", 0), (1, -1), (1, 100), ("NaN", 0)]:
			with self.assertRaises(ValueError):
				prices(price, discount)
