import frappe
from frappe.model.document import Document


class CommerceSubscription(Document):
	def validate(self):
		from lms.lms_commerce.services.subscriptions import SERVICE_WRITE

		if self.flags.subscription_write is not SERVICE_WRITE:
			frappe.throw("Gebruik de abonnementscheckout.", frappe.PermissionError)

	def on_trash(self):
		frappe.throw("Je kunt abonnementshistorie niet verwijderen.", frappe.PermissionError)
