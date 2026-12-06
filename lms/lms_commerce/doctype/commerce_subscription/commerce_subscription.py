import frappe
from frappe import _
from frappe.model.document import Document


class CommerceSubscription(Document):
	def validate(self):
		from lms.lms_commerce.services.subscriptions import SERVICE_WRITE

		if self.flags.subscription_write is not SERVICE_WRITE:
			frappe.throw(_("Gebruik de abonnementscheckout."), frappe.PermissionError)

	def on_trash(self):
		frappe.throw(_("Je kunt abonnementshistorie niet verwijderen."), frappe.PermissionError)
