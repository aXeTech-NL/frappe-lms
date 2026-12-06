from unittest.mock import patch

import frappe
from frappe.utils.password import check_password

from lms.lms.permissions import can_access_lesson
from lms.lms_commerce import seed_acceptance as seed
from lms.lms_commerce.integrations.lms import decide_many
from lms.lms_commerce.tests.test_helpers import CommerceIntegrationTestCase


class TestAcceptanceSeed(CommerceIntegrationTestCase):
	def test_access_matrix_and_shared_login(self):
		self.create_tier("Brightmind", rank=943)
		frappe.db.savepoint("before_seed")
		try:
			with patch.dict(frappe.conf, host_name="https://qa.test", allow_commerce_qa_seed=1):
				password = frappe.generate_hash(length=32)
				seed._create(password)
				with self.assertRaises(frappe.ValidationError):
					seed._create("never-reset-existing-password")
				names = [frappe.db.get_value("LMS Course", {"title": title}, "name") for title in seed.TITLES]
				for email, flags in seed.ACCOUNTS.items():
					self.assertEqual(check_password(email, password), email)
					decisions = decide_many(
						user=email,
						requests=[
							dict(key=str(i), resource_type="course", resource_name=name, action="consume")
							for i, name in enumerate(names)
						],
					)
					self.assertEqual(tuple(decisions[str(i)]["allowed"] for i in range(2)), flags)
					lessons = [
						frappe.db.get_value("Course Lesson", {"course": name}, "name") for name in names
					]
					self.assertEqual(
						tuple(can_access_lesson(lesson, user=email) for lesson in lessons), flags
					)
		finally:
			frappe.db.rollback(save_point="before_seed")

	def test_refuses_production_even_with_opt_in(self):
		with (
			patch.dict(frappe.conf, host_name="https://leren.helder.academy", allow_commerce_qa_seed=1),
			self.assertRaises(frappe.ValidationError),
		):
			seed._guard()
