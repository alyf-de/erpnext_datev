import unittest

import frappe

from erpnext_datev.erpnext_datev.report.datev.test_datev import make_company, make_datev_settings
from erpnext_datev.utils.automatic_account_defaults import (
	apply_defaults,
	apply_initial_defaults,
	get_company_skr,
	get_default_values,
	get_skr,
)
from erpnext_datev.utils.datev_constants import Transactions
from erpnext_datev.utils.datev_csv import get_header

DATEV_FIELDS = ["datev_automatic_account", "datev_tax_rate", "datev_tax_account"]


class TestDefaultValues(unittest.TestCase):
	def test_skr(self):
		self.assertEqual(get_skr("SKR04 mit Kontonummern"), "04")
		self.assertEqual(get_skr("SKR03 mit Kontonummern"), "03")
		self.assertEqual(get_skr("Standard"), "")
		self.assertEqual(get_skr(None), "")

	def test_account_with_rate(self):
		self.assertEqual(
			get_default_values("4400", "04", 4, {"3806": "3806 - USt - C"}),
			{"datev_automatic_account": 1, "datev_tax_rate": 19, "datev_tax_account": "3806 - USt - C"},
		)

	def test_missing_tax_account(self):
		self.assertEqual(
			get_default_values("4400", "04", 4, {}),
			{"datev_automatic_account": 1, "datev_tax_rate": 0, "datev_tax_account": None},
		)

	def test_account_without_rate(self):
		self.assertEqual(
			get_default_values("4125", "04", 4, {"3806": "3806 - USt - C"}),
			{"datev_automatic_account": 1, "datev_tax_rate": 0, "datev_tax_account": None},
		)

	def test_unknown_account(self):
		self.assertIsNone(get_default_values("4200", "04", 4, {}))
		self.assertIsNone(get_default_values("4400", "", 4, {}))
		self.assertIsNone(get_default_values(None, "04", 4, {}))

	def test_account_number_length_6(self):
		accounts_by_number = {"380600": "380600 - USt - C", "3806": "3806 - wrong length - C"}
		self.assertEqual(
			get_default_values("440000", "04", 6, accounts_by_number),
			{"datev_automatic_account": 1, "datev_tax_rate": 19, "datev_tax_account": "380600 - USt - C"},
		)
		# an individual sub-account is automatic, but its rate is not safe
		self.assertEqual(
			get_default_values("440010", "04", 6, accounts_by_number),
			{"datev_automatic_account": 1, "datev_tax_rate": 0, "datev_tax_account": None},
		)
		self.assertIsNone(get_default_values("4400", "04", 6, accounts_by_number))


class TestAutomaticAccountDefaults(unittest.TestCase):
	"""The tests commit their data, so each test restores the defaults of the Company."""

	def setUp(self):
		self.company = make_company("_Test GmbH", "_TG")
		make_datev_settings(self.company)
		apply_defaults(self.company.name)
		self.addCleanup(apply_defaults, self.company.name)

	def get_account(self, account_number):
		return frappe.db.get_value(
			"Account", {"account_number": account_number, "company": self.company.name}, "name"
		)

	def get_fields(self, account_number):
		return frappe.db.get_value("Account", self.get_account(account_number), DATEV_FIELDS)

	def set_fields(self, account_number, automatic_account, tax_rate, tax_account):
		values = dict(zip(DATEV_FIELDS, (automatic_account, tax_rate, tax_account), strict=True))
		frappe.db.set_value("Account", self.get_account(account_number), values)

	def clear_fields(self):
		frappe.db.set_value(
			"Account",
			{"company": self.company.name},
			{"datev_automatic_account": 0, "datev_tax_rate": 0, "datev_tax_account": None},
		)

	def make_account(self, account_number, **fields):
		account = frappe.get_doc(
			{
				"doctype": "Account",
				"company": self.company.name,
				"account_name": f"_Test DATEV {account_number}",
				"account_number": account_number,
				"parent_account": frappe.db.get_value("Account", self.get_account("4400"), "parent_account"),
				**fields,
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "Account", account.name)
		return account

	def test_existing_accounts(self):
		self.clear_fields()

		apply_initial_defaults(self.company.name)

		self.assertEqual(self.get_fields("4400"), (1, 19, self.get_account("3806")))
		self.assertEqual(self.get_fields("4300"), (1, 7, self.get_account("3801")))
		self.assertEqual(self.get_fields("5400"), (1, 19, self.get_account("1406")))
		self.assertEqual(self.get_fields("4125"), (1, 0, None))
		self.assertEqual(self.get_fields("4200"), (0, 0, None))
		self.assertEqual(self.get_fields("3806"), (0, 0, None))

	def test_manual_changes_stay(self):
		self.set_fields("4400", 1, 0, None)
		self.set_fields("4125", 0, 0, None)

		apply_initial_defaults(self.company.name)
		self.company.save()

		self.assertEqual(self.get_fields("4400"), (1, 0, None))
		self.assertEqual(self.get_fields("4125"), (0, 0, None))

	def test_company_save_keeps_accounts_without_automatic_account(self):
		"""The user can untick all automatic accounts. A later save of the Company changes nothing."""
		self.clear_fields()

		self.company.save()

		self.assertEqual(self.get_fields("4400"), (0, 0, None))

	def test_new_company(self):
		company = make_company("_Test DATEV SKR03 GmbH", "_TD3", "SKR03 mit Kontonummern")

		revenue_account, tax_account = (
			frappe.db.get_value("Account", {"account_number": number, "company": company.name}, "name")
			for number in ("8400", "1776")
		)
		self.assertTrue(tax_account)
		self.assertEqual(frappe.db.get_value("Account", revenue_account, DATEV_FIELDS), (1, 19, tax_account))

	def test_company_based_on_existing_company(self):
		"""ERPNext copies the Accounts, but not the name of the chart and not the DATEV fields."""
		company = make_company_based_on("_Test DATEV Copy GmbH", "_TDC", self.company.name)
		self.assertFalse(company.chart_of_accounts)

		revenue_account, tax_account = (
			frappe.db.get_value("Account", {"account_number": number, "company": company.name}, "name")
			for number in ("4400", "3806")
		)
		self.assertEqual(frappe.db.get_value("Account", revenue_account, DATEV_FIELDS), (1, 19, tax_account))

		make_datev_settings(company)
		settings = frappe.get_doc("DATEV Settings", company.name)
		self.assertGreater(settings.apply_standard_automatic_accounts(), 0)

	def test_account_copied_from_other_company(self):
		"""ERPNext copies a new Account of a parent Company, with all its fields, to the child Companies."""
		other_company = make_company_based_on("_Test DATEV Copy GmbH", "_TDC", self.company.name)
		tax_account_of_other_company = frappe.db.get_value(
			"Account", {"account_number": "3806", "company": other_company.name}, "name"
		)
		copied_fields = {
			"datev_automatic_account": 1,
			"datev_tax_rate": 19,
			"datev_tax_account": tax_account_of_other_company,
		}

		self.make_account("4203", **copied_fields)
		self.assertEqual(self.get_fields("4203"), (1, 19, self.get_account("3806")))

		# this Company does not have an Account with the number of the tax account
		tax_account = self.get_account("3806")
		frappe.db.set_value("Account", tax_account, "account_number", "3899")
		self.addCleanup(frappe.db.set_value, "Account", tax_account, "account_number", "3806")
		self.make_account("4204", **copied_fields)
		self.assertEqual(self.get_fields("4204"), (1, 0, None))

	def test_other_chart_of_accounts(self):
		frappe.db.set_value("Company", self.company.name, "chart_of_accounts", "Standard")
		self.addCleanup(
			frappe.db.set_value,
			"Company",
			self.company.name,
			"chart_of_accounts",
			self.company.chart_of_accounts,
		)
		self.clear_fields()

		apply_initial_defaults(self.company.name)
		account = self.make_account("4401")

		self.assertEqual(self.get_fields("4400"), (0, 0, None))
		self.assertFalse(account.datev_automatic_account)

	def test_new_account(self):
		account = self.make_account("4401")
		self.assertEqual(self.get_fields("4401"), (1, 19, self.get_account("3806")))
		self.assertEqual(account.datev_tax_rate, 19)

		self.make_account("4201")
		self.assertEqual(self.get_fields("4201"), (0, 0, None))

	def test_new_account_keeps_manual_values(self):
		self.make_account("4402", datev_automatic_account=1, datev_tax_rate=0)
		self.assertEqual(self.get_fields("4402"), (1, 0, None))

	def test_new_account_with_account_number_length_6(self):
		frappe.db.set_value("DATEV Settings", self.company.name, "account_number_length", 6)
		self.addCleanup(frappe.db.set_value, "DATEV Settings", self.company.name, "account_number_length", 4)

		tax_account = self.make_account("380600")
		self.make_account("440000")
		self.make_account("440010")
		self.make_account("4403")

		self.assertEqual(self.get_fields("440000"), (1, 19, tax_account.name))
		self.assertEqual(self.get_fields("440010"), (1, 0, None))
		self.assertEqual(self.get_fields("4403"), (0, 0, None))

	def test_button(self):
		self.set_fields("4400", 1, 0, None)
		self.set_fields("4125", 0, 0, None)
		# the bundled table does not know these accounts
		self.set_fields("4200", 1, 19, self.get_account("3806"))
		self.addCleanup(self.set_fields, "4200", 0, 0, None)

		settings = frappe.get_doc("DATEV Settings", self.company.name)
		number_of_accounts = settings.apply_standard_automatic_accounts()

		self.assertGreater(number_of_accounts, 0)
		self.assertEqual(self.get_fields("4400"), (1, 19, self.get_account("3806")))
		self.assertEqual(self.get_fields("4125"), (1, 0, None))
		self.assertEqual(self.get_fields("4200"), (1, 19, self.get_account("3806")))

	def test_button_needs_skr(self):
		frappe.db.set_value("Company", self.company.name, "chart_of_accounts", "Standard")
		self.addCleanup(
			frappe.db.set_value,
			"Company",
			self.company.name,
			"chart_of_accounts",
			self.company.chart_of_accounts,
		)

		settings = frappe.get_doc("DATEV Settings", self.company.name)
		self.assertRaises(frappe.ValidationError, settings.apply_standard_automatic_accounts)

	def test_skr_of_settings_has_priority(self):
		"""The chart of accounts has an unknown name, but the DATEV Settings name the SKR."""
		frappe.db.set_value("Company", self.company.name, "chart_of_accounts", "Standard")
		self.addCleanup(
			frappe.db.set_value,
			"Company",
			self.company.name,
			"chart_of_accounts",
			self.company.chart_of_accounts,
		)
		self.addCleanup(frappe.db.set_value, "DATEV Settings", self.company.name, "skr", None)
		settings = frappe.get_doc("DATEV Settings", self.company.name)

		frappe.db.set_value("DATEV Settings", self.company.name, "skr", "04")
		self.assertEqual(get_company_skr(self.company.name), "04")
		self.assertGreater(settings.apply_standard_automatic_accounts(), 0)
		header = get_header({"company": self.company.name}, Transactions)
		self.assertEqual(header[26], '"04"')

		# The app has no table for this chart.
		frappe.db.set_value("DATEV Settings", self.company.name, "skr", "49")
		self.assertRaises(frappe.ValidationError, settings.apply_standard_automatic_accounts)
		header = get_header({"company": self.company.name}, Transactions)
		self.assertEqual(header[26], '"49"')

	def test_skr_must_have_two_digits(self):
		settings = frappe.get_doc("DATEV Settings", self.company.name)
		settings.skr = "4"
		self.assertRaises(frappe.ValidationError, settings.validate)

	def test_button_with_other_account_number_length(self):
		"""The chart is SKR04, but no account number has 6 digits: this is not an error."""
		frappe.db.set_value("DATEV Settings", self.company.name, "account_number_length", 6)
		self.addCleanup(frappe.db.set_value, "DATEV Settings", self.company.name, "account_number_length", 4)

		settings = frappe.get_doc("DATEV Settings", self.company.name)
		self.assertEqual(settings.apply_standard_automatic_accounts(), 0)


def make_company_based_on(company_name, abbr, existing_company):
	if frappe.db.exists("Company", company_name):
		return frappe.get_doc("Company", company_name)

	return frappe.get_doc(
		{
			"doctype": "Company",
			"company_name": company_name,
			"abbr": abbr,
			"default_currency": "EUR",
			"country": "Germany",
			"create_chart_of_accounts_based_on": "Existing Company",
			"existing_company": existing_company,
		}
	).insert()
