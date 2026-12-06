import frappe

from lms.lms.utils import get_lms_route


def suggest_tiers_on_first_login(user):
	"""Use the native one-shot destination; never replace an invite or course deep link."""
	if not frappe.db.get_single_value("Commerce Settings", "enabled") or not frappe.db.get_single_value(
		"Commerce Settings", "subscription_checkout_enabled"
	):
		return
	if (
		frappe.form_dict.get("redirect_to")
		or frappe.form_dict.get("redirect-to")
		or frappe.cache.hget("redirect_after_login", user)
	):
		return
	profile = frappe.db.get_value("User", user, ["last_login", "user_type"], as_dict=True)
	if (
		profile
		and not profile.last_login
		and profile.user_type == "Website User"
		and frappe.db.exists("Commerce Tier", {"enabled": 1, "sell_subscription": 1, "coming_soon": 0})
	):
		frappe.cache.hset("redirect_after_login", user, get_lms_route("access/tiers?welcome=1"))
