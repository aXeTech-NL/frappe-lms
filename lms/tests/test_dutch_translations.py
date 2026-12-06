"""Dutch catalog checks; runnable without a database using Python + Babel.

python -m unittest lms.tests.test_dutch_translations
"""

import ast
import gettext
import io
import re
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import Mock

from babel.messages.mofile import write_mo
from babel.messages.pofile import read_po

ROOT = Path(__file__).resolve().parents[2]
LOCALE = ROOT / "lms" / "locale"
PLACEHOLDERS = re.compile(r"\{\d+\}|\{\{.*?\}\}|%\([^)]+\)[sdf]")


class TestDutchTranslations(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		with (LOCALE / "nl.po").open("rb") as source:
			cls.catalog = read_po(source, locale="nl", abort_invalid=True)
		with (LOCALE / "main.pot").open("rb") as source:
			cls.template = read_po(source, abort_invalid=True)
		# Babel reads literal percentages in these Vue labels (e.g. "% of")
		# as printf directives. Their interpolation uses only numbered braces.
		for key in (
			"You got {0}% correct answers with a score of {1} out of {2}",
			"{0}% completed",
			"{0}% done",
			"{0}% of enrolled",
			"{0}% of finishers",
			"{0}% of students",
		):
			cls.catalog[key].flags.discard("python-format")
			assert cls.catalog[key].string.count("%") == key.count("%")

	def test_every_catalog_message_is_translated_and_not_fuzzy(self):
		for message in self.catalog:
			if not message.id:
				continue
			with self.subTest(message=message.id):
				self.assertTrue(message.string.strip())
				self.assertNotIn("fuzzy", message.flags)
				self.assertEqual(message.check(self.catalog), [])

	def test_uses_informal_dutch_address_consistently(self):
		for message in self.catalog:
			if not message.id:
				continue
			with self.subTest(message=message.id):
				# Test visible copy, not HTML tags such as <u>.
				text = re.sub(r"<[^>]*>", " ", message.string)
				self.assertNotRegex(text, re.compile(r"\b(u|uw|uwe|uzelf|alstublieft|gelieve)\b", re.I))

	def test_no_duplicate_message_ids_are_silently_dropped(self):
		# Babel merges duplicate ids on read. Count active PO records too,
		# subtracting the header, so an accidental duplicate cannot pass.
		raw = (LOCALE / "nl.po").read_text(encoding="utf-8")
		self.assertEqual(len(self.catalog), len(re.findall(r"^msgid ", raw, re.MULTILINE)) - 1)

	def test_covers_the_upstream_template(self):
		for message in self.template:
			if message.id:
				with self.subTest(message=message.id):
					self.assertIn(message.id, self.catalog)

	def test_covers_navigation_and_settings_registry_messages(self):
		# These sources keep untranslated keys for routing and persisted values.
		# Their render-time __(item.label) calls are invisible to literal-only
		# gettext extraction, so explicitly guard the shared registries too.
		paths = (
			*(
				str(path.relative_to(ROOT / "frontend" / "src"))
				for path in (ROOT / "frontend" / "src" / "components" / "Settings").rglob("*.ts")
			),
			"components/Sidebar/UserDropdown.vue",
			"components/CommandPalette/categories.ts",
			"commerce/navigation.ts",
			"utils/mobileNav.ts",
			"utils/index.js",
		)
		pattern = re.compile(
			r"""\b(?:label|description|placeholder):\s*("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')"""
		)
		for path in paths:
			for match in pattern.finditer((ROOT / "frontend" / "src" / path).read_text()):
				text = ast.literal_eval(match.group(1))
				if not text or text.startswith(("https://", "http://")):
					continue
				with self.subTest(path=path, message=text):
					self.assertIn(text, self.catalog)

	def test_preserves_interpolation_and_email_template_variables(self):
		for message in self.catalog:
			if not message.id:
				continue
			with self.subTest(message=message.id):
				self.assertEqual(
					Counter(PLACEHOLDERS.findall(message.id)),
					Counter(PLACEHOLDERS.findall(message.string)),
				)

	def test_compiles_and_loads_as_a_dutch_gettext_catalog(self):
		binary = io.BytesIO()
		write_mo(binary, self.catalog)
		binary.seek(0)
		translations = gettext.GNUTranslations(binary)
		for source, expected in {
			"Courses": "Cursussen",
			"Batches": "Lesgroepen",
			"Programs": "Leertrajecten",
			"Settings": "Instellingen",
			"Save": "Opslaan",
			"My access": "Mijn toegang",
			"My Profile": "Mijn profiel",
			"You": "Jij",
			"Your order": "Je bestelling",
			"Are you sure you want to enroll?": "Weet je zeker dat je je wilt inschrijven?",
			"Where did you hear about us?": "Waar heb je over ons gehoord?",
			"Looking for new work or hiring talent?": "Op zoek naar een nieuwe baan of wil je talent aannemen?",
			"Please prepare well and be on time for the evaluations.": (
				"Bereid je goed voor en kom op tijd voor de evaluaties."
			),
			"Compare the available tiers and select the access level that suits you.": (
				"Vergelijk de beschikbare toegangsniveaus en kies het niveau dat bij je past."
			),
			"Log out": "Uitloggen",
			"Log in": "Inloggen",
			"Clear Demo Data": "Demogegevens verwijderen",
			"Login to Frappe Cloud": "Inloggen bij Frappe Cloud",
			"System Configurations": "Systeeminstellingen",
			"Commerce management": "Commerce-beheer",
			"Continue your course": "Ga verder met je cursus",
			"Start Quiz": "Toets starten",
			"Check": "Controleer je antwoord",
			"Back to Course": "Terug naar de cursus",
			"Checkout is currently unavailable.": "Afrekenen is momenteel niet beschikbaar.",
			"{0} of {1} lessons completed": "{0} van {1} lessen afgerond",
		}.items():
			with self.subTest(message=source):
				self.assertEqual(translations.gettext(source), expected)
		self.assertEqual(translations.gettext("An unknown message"), "An unknown message")

	def test_actions_match_their_screen_context(self):
		frontend = ROOT / "frontend" / "src"
		for component, key, dutch in (
			("pages/Billing.vue", "Apply", "Toepassen"),
			("pages/JobDetail.vue", "Apply for this job", "Solliciteren"),
			("components/Quiz.vue", "Resume Video", "Video hervatten"),
			(
				"pages/Forms/ChapterForm.vue",
				"Only zip files are allowed",
				"Alleen ZIP-bestanden zijn toegestaan.",
			),
			("components/Assignment.vue", "Pass", "Geslaagd"),
			("components/Assignment.vue", "Fail", "Niet geslaagd"),
			("components/PdfBlock.vue", "Next page", "Volgende pagina"),
			("components/Controls/Link.vue", "Clear", "Wissen"),
		):
			with self.subTest(component=component, key=key):
				self.assertIn(f"__('{key}')", (frontend / component).read_text())
				self.assertEqual(self.catalog[key].string, dutch)

	def test_quiz_penalty_uses_points_for_both_quantities(self):
		message = self.catalog["Wrong answers deduct {0} {1}."].string
		for n, unit, expected in ((1, "mark", "1 punt"), (2, "marks", "2 punten")):
			with self.subTest(n=n):
				self.assertEqual(
					message.format(n, self.catalog[unit].string),
					f"Puntenaftrek per fout antwoord: {expected}.",
				)

	def test_api_uses_the_same_language_resolver_as_the_shell(self):
		# Execute the actual endpoint body without importing the Frappe app or
		# opening a database. User/system fallback belongs to get_user_lang;
		# the endpoint must not reimplement it with a nullable User.language.
		tree = ast.parse((ROOT / "lms" / "lms" / "api.py").read_text())
		endpoint = next(
			node
			for node in tree.body
			if isinstance(node, ast.FunctionDef) and node.name == "get_translations"
		)
		endpoint.decorator_list = []
		module = ast.Module(body=[endpoint], type_ignores=[])
		for language in ("nl", "en", "nl-NL"):
			with self.subTest(language=language):
				resolver = Mock(return_value=language)
				loader = Mock(return_value={"Courses": "Cursussen"})
				namespace = {"get_user_lang": resolver, "get_all_translations": loader}
				exec(compile(module, "api.py", "exec"), namespace)
				self.assertEqual(namespace["get_translations"](), loader.return_value)
				resolver.assert_called_once_with()
				loader.assert_called_once_with(language)


if __name__ == "__main__":
	unittest.main()
