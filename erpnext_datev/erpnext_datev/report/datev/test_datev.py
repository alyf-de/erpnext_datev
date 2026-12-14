import zipfile
from datetime import date
from io import BytesIO
from unittest import TestCase
from unittest.mock import patch

import frappe
from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry
from erpnext.accounts.doctype.sales_invoice.test_sales_invoice import (
	create_sales_invoice,
)
from frappe.tests import change_settings
from frappe.utils import cstr, getdate, now_datetime, today

from erpnext_datev.erpnext_datev.report.datev.datev import (
	apply_automatic_accounts,
	download_datev_csv,
	get_account_names,
	get_bookings,
	get_customers,
	get_suppliers,
	get_transactions,
	translate_beleginfo_art,
)
from erpnext_datev.utils.automatic_account_defaults import apply_defaults
from erpnext_datev.utils.datev_constants import (
	AccountNames,
	DebtorsCreditors,
	Transactions,
)
from erpnext_datev.utils.datev_csv import get_datev_csv, get_header


def make_company(company_name, abbr, chart_of_accounts="SKR04 mit Kontonummern"):
	if not frappe.db.exists("Company", company_name):
		company = frappe.get_doc(
			{
				"doctype": "Company",
				"company_name": company_name,
				"abbr": abbr,
				"default_currency": "EUR",
				"country": "Germany",
				"create_chart_of_accounts_based_on": "Standard Template",
				"chart_of_accounts": chart_of_accounts,
			}
		)
		company.insert()
	else:
		company = frappe.get_doc("Company", company_name)

	# indempotent
	company.create_default_warehouses()

	if not frappe.db.get_value("Cost Center", {"is_group": 0, "company": company.name}):
		company.create_default_cost_center()

	company.save()
	return company


def setup_fiscal_year():
	year = cstr(now_datetime().year)
	if frappe.db.exists("Fiscal Year", {"year": year}):
		return

	fiscal_year = frappe.get_doc(
		{
			"doctype": "Fiscal Year",
			"year": year,
			"year_start_date": f"{year}-01-01",
			"year_end_date": f"{year}-12-31",
		}
	)
	try:
		fiscal_year.insert()
	except frappe.NameError:
		# the test records of ERPNext can already cover this year under a different name
		pass


def make_customer_with_account(customer_name, company):
	acc_name = frappe.db.get_value(
		"Account", {"account_name": customer_name, "company": company.name}, "name"
	)

	if not acc_name:
		acc = frappe.get_doc(
			{
				"doctype": "Account",
				"parent_account": "1 - Forderungen aus Lieferungen und Leistungen - _TG",
				"account_name": customer_name,
				"company": company.name,
				"account_type": "Receivable",
				"account_number": "10001",
			}
		)
		acc.insert()
		acc_name = acc.name

	if not frappe.db.exists("Customer", customer_name):
		customer = frappe.get_doc(
			{
				"doctype": "Customer",
				"customer_name": customer_name,
				"customer_type": "Company",
				"customer_group": frappe.db.get_value("Customer Group", {"is_group": 0}),
				"accounts": [{"company": company.name, "account": acc_name}],
			}
		)
		customer.insert()
	else:
		customer = frappe.get_doc("Customer", customer_name)

	return customer


def make_item(item_code, company):
	warehouse_name = frappe.db.get_value(
		"Warehouse", {"warehouse_name": "Stores", "company": company.name}, "name"
	)

	if not frappe.db.exists("Item", item_code):
		item = frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": item_code,
				"item_name": item_code,
				"description": item_code,
				"item_group": "All Item Groups",
				"is_stock_item": 0,
				"is_purchase_item": 0,
				"is_customer_provided_item": 0,
				"item_defaults": [{"default_warehouse": warehouse_name, "company": company.name}],
			}
		)
		item.insert()
	else:
		item = frappe.get_doc("Item", item_code)
	return item


def make_datev_settings(company):
	if not frappe.db.exists("DATEV Settings", company.name):
		frappe.get_doc(
			{
				"doctype": "DATEV Settings",
				"client": company.name,
				"client_number": "12345",
				"consultant_number": "67890",
				"temporary_against_account_number": "9999",
			}
		).insert()


def make_supplier_with_number(supplier_name, company, creditor_number):
	if frappe.db.exists("Supplier", supplier_name):
		return frappe.get_doc("Supplier", supplier_name)

	payable_account = frappe.db.get_value(
		"Account", {"account_number": "3300", "company": company.name}, "name"
	)
	supplier = frappe.get_doc(
		{
			"doctype": "Supplier",
			"supplier_name": supplier_name,
			"supplier_group": frappe.db.get_value("Supplier Group", {"is_group": 0}),
			"accounts": [
				{
					"company": company.name,
					"account": payable_account,
					"debtor_creditor_number": creditor_number,
				}
			],
		}
	)
	return supplier.insert()


def make_service_item(item_code):
	"""A non-stock item, so that a Purchase Invoice posts to the expense account of the row."""
	if frappe.db.exists("Item", item_code):
		return

	frappe.get_doc(
		{
			"doctype": "Item",
			"item_code": item_code,
			"item_name": item_code,
			"description": item_code,
			"item_group": "All Item Groups",
			"stock_uom": "Nos",
			"is_stock_item": 0,
		}
	).insert()


def make_booking(amount, against_account, account="10001"):
	return {
		"Umsatz (ohne Soll/Haben-Kz)": amount,
		"WKZ Umsatz": "",
		"Konto": account,
		"Gegenkonto (ohne BU-Schlüssel)": against_account,
		"BU-Schlüssel": "",
		"Belegdatum": date(2026, 1, 15),
	}


# As returned by `get_automatic_accounts`: {account number: (rate, number of the tax account)}
AUTOMATIC_ACCOUNTS = {
	"4400": (19.0, "3806"),
	"4300": (7.0, "3801"),
	"4310": (5.5, "3803"),
	"4125": (None, None),
}


class TestAutomaticAccounts(TestCase):
	"""Bookings of one voucher, as (Umsatz, Gegenkonto, BU-Schlüssel)."""

	def apply(self, bookings):
		bookings = apply_automatic_accounts(bookings, AUTOMATIC_ACCOUNTS)
		return [
			(row["Umsatz (ohne Soll/Haben-Kz)"], row["Gegenkonto (ohne BU-Schlüssel)"], row["BU-Schlüssel"])
			for row in bookings
		]

	def test_gross(self):
		bookings = [make_booking(100, "4400"), make_booking(19, "3806")]
		self.assertEqual(self.apply(bookings), [(119, "4400", "")])

	def test_rounding_difference_goes_to_largest_row(self):
		# 3 x 0.19 = 0.57, but the tax of 30.03 is 5.71: no split gives rows that DATEV reproduces
		bookings = [make_booking(10.01, "4400") for i in range(3)] + [make_booking(5.71, "3806")]
		self.assertEqual(
			self.apply(bookings),
			[(10.01, "4400", "40"), (10.01, "4400", "40"), (10.01, "4400", "40"), (5.71, "3806", "")],
		)

		# 0.03 x 0.19 rounds to 0.01 and 0.02 x 0.19 rounds to 0.00, the posted tax is 0.01
		bookings = [make_booking(0.03, "4400"), make_booking(0.02, "4400"), make_booking(0.01, "3806")]
		self.assertEqual(self.apply(bookings), [(0.04, "4400", ""), (0.02, "4400", "")])

	def test_one_tax_rate_matches_and_one_does_not(self):
		bookings = [
			make_booking(100, "4400"),
			make_booking(100, "4300"),
			make_booking(19, "3806"),
			make_booking(7.5, "3801"),
		]
		self.assertEqual(self.apply(bookings), [(119, "4400", ""), (100, "4300", "40"), (7.5, "3801", "")])

	def test_tax_of_another_account_is_not_merged(self):
		bookings = [make_booking(100, "4400"), make_booking(50, "4200"), make_booking(28.5, "3806")]
		self.assertEqual(self.apply(bookings), [(100, "4400", "40"), (50, "4200", ""), (28.5, "3806", "")])

	def test_no_gross_if_the_posted_rate_is_different(self):
		# for example the reduced rate of 2020 on an account that is configured with 19 %
		bookings = [make_booking(100, "4400"), make_booking(16, "3806")]
		self.assertEqual(self.apply(bookings), [(100, "4400", "40"), (16, "3806", "")])

	def test_rate_with_decimals(self):
		bookings = [make_booking(100, "4310"), make_booking(5.5, "3803")]
		self.assertEqual(self.apply(bookings), [(105.5, "4310", "")])

		bookings = [make_booking(100, "4310"), make_booking(5, "3803")]
		self.assertEqual(self.apply(bookings), [(100, "4310", "40"), (5, "3803", "")])

	def test_automatic_account_without_rate(self):
		bookings = [make_booking(100, "4125")]
		self.assertEqual(self.apply(bookings), [(100, "4125", "40")])

	def test_no_automatic_accounts(self):
		bookings = [make_booking(100, "4400"), make_booking(19, "3806")]
		bookings = apply_automatic_accounts(bookings, {})
		self.assertEqual([row["BU-Schlüssel"] for row in bookings], ["", ""])
		self.assertEqual([row["Umsatz (ohne Soll/Haben-Kz)"] for row in bookings], [100, 19])

	def test_automatic_account_as_account(self):
		bookings = [make_booking(60, "1800", account="4400"), make_booking(40, "1600", account="4400")]
		self.assertEqual(self.apply(bookings), [(60, "1800", "40"), (40, "1600", "40")])

	def test_debtor_number_is_not_automatic(self):
		# 4400 is automatic, the debtor number 44000 is not
		bookings = [make_booking(100, "44000", account="1800")]
		self.assertEqual(self.apply(bookings), [(100, "44000", "")])


class TestBookings(TestCase):
	def make_row(self, account, debit=0, credit=0, party=""):
		return {
			**make_booking(debit or credit, "9999", account=account),
			"Beleginfo - Art 1": "Journal Entry",
			"Beleginfo - Inhalt 1": "JV-0001",
			"Beleginfo - Art 2": "",
			"Beleginfo - Inhalt 2": "",
			"Beleginfo - Art 3": "Customer" if party else "",
			"Beleginfo - Inhalt 3": party,
			"Beleginfo - Art 4": "",
			"Beleginfo - Inhalt 4": "",
			"_debit": debit,
			"_credit": credit,
			"_is_opening": 0,
		}

	def test_rows_of_different_parties_stay_unchanged(self):
		"""The rows of the only account of one side hold the parties. They must not get lost."""
		rows = [
			self.make_row("1200", credit=50, party="Customer A"),
			self.make_row("1200", credit=50, party="Customer B"),
			self.make_row("1800", debit=98),
			self.make_row("6855", debit=2),
		]

		self.assertIsNone(get_bookings(rows))

	def test_rows_of_one_party_give_their_party_to_the_bookings(self):
		rows = [
			self.make_row("1200", credit=50, party="Customer A"),
			self.make_row("1200", credit=50, party="Customer A"),
			self.make_row("1800", debit=98),
			self.make_row("6855", debit=2),
		]

		bookings = get_bookings(rows)

		self.assertEqual(
			[booking["Gegenkonto (ohne BU-Schlüssel)"] for booking in bookings], ["1800", "6855"]
		)
		for booking in bookings:
			self.assertEqual(booking["Konto"], "1200")
			self.assertEqual(booking["Beleginfo - Art 3"], "Customer")
			self.assertEqual(booking["Beleginfo - Inhalt 3"], "Customer A")

	def test_exchange_gain_is_exported_in_company_currency(self):
		"""
		GL shape of the Journal Entry "Exchange Gain Or Loss": the row of the party account has
		no amount in transaction currency, so the booking must not put USD on this account.
		"""
		party_row = {
			**make_booking(5.95, "9999", account="1209"),
			"Soll/Haben-Kennzeichen": "S",
			"currency": "EUR",
			"Kurs": None,
			"Basis-Umsatz": None,
			"WKZ Basis-Umsatz": "",
			"Beleginfo - Art 1": "Journal Entry",
			"Beleginfo - Inhalt 1": "JV-0001",
			"_debit": 5.95,
			"_credit": 0,
			"_is_opening": 0,
		}
		gain_row = {
			**party_row,
			"Umsatz (ohne Soll/Haben-Kz)": 6.61,
			"Soll/Haben-Kennzeichen": "H",
			"currency": "USD",
			"WKZ Umsatz": "USD",
			"Kurs": 1.111111,
			"Basis-Umsatz": 5.95,
			"WKZ Basis-Umsatz": "EUR",
			"Konto": "4840",
			"_debit": 0,
			"_credit": 5.95,
		}
		for i in (2, 3, 4):
			for row in (party_row, gain_row):
				row[f"Beleginfo - Art {i}"] = ""
				row[f"Beleginfo - Inhalt {i}"] = ""

		bookings = get_bookings([party_row, gain_row])

		self.assertEqual(len(bookings), 1)
		booking = bookings[0]
		self.assertEqual(booking["Konto"], "1209")
		self.assertEqual(booking["Gegenkonto (ohne BU-Schlüssel)"], "4840")
		self.assertEqual(booking["Soll/Haben-Kennzeichen"], "S")
		self.assertEqual(booking["Umsatz (ohne Soll/Haben-Kz)"], 5.95)
		self.assertEqual(booking["currency"], "EUR")
		self.assertEqual(booking["WKZ Umsatz"], "")
		self.assertIsNone(booking["Kurs"])
		self.assertIsNone(booking["Basis-Umsatz"])
		self.assertEqual(booking["WKZ Basis-Umsatz"], "")


class TestDatevTransactionSort(TestCase):
	def test_rows_sorted_by_belegdatum(self):
		later = {"Belegdatum": date(2026, 2, 2)}
		earlier = {"Belegdatum": date(2026, 2, 1)}
		filters = {"voucher_type": "Payment Entry"}

		with patch(
			"erpnext_datev.erpnext_datev.report.datev.datev.run_query",
			return_value=[later, earlier],
		):
			rows = get_transactions(filters)

		self.assertEqual(rows, [earlier, later])


class TestDatev(TestCase):
	def setUp(self):
		self.company = make_company("_Test GmbH", "_TG")
		self.customer = make_customer_with_account("_Test Kunde GmbH", self.company)
		self.filters = {
			"company": self.company.name,
			"from_date": today(),
			"to_date": today(),
			"against_account": "9999",
			"opening_account": "9999",
		}

		make_datev_settings(self.company)
		item = make_item("_Test Item", self.company)
		setup_fiscal_year()

		warehouse = frappe.db.get_value(
			"Item Default",
			{"parent": item.name, "company": self.company.name},
			"default_warehouse",
		)

		income_account = frappe.db.get_value(
			"Account", {"account_number": "4200", "company": self.company.name}, "name"
		)

		tax_account = frappe.db.get_value(
			"Account", {"account_number": "3806", "company": self.company.name}, "name"
		)

		si = create_sales_invoice(
			company=self.company.name,
			customer=self.customer.name,
			currency=self.company.default_currency,
			debit_to=self.customer.accounts[0].account,
			income_account=income_account,
			expense_account="6990 - Herstellungskosten - _TG",
			cost_center=self.company.cost_center,
			warehouse=warehouse,
			item=item.name,
			do_not_save=1,
		)

		si.append(
			"taxes",
			{
				"charge_type": "On Net Total",
				"account_head": tax_account,
				"description": "Umsatzsteuer 19 %",
				"rate": 19,
				"cost_center": self.company.cost_center,
			},
		)

		si.cost_center = self.company.cost_center

		si.save()
		si.submit()
		self.si = si

	def test_cancelled_voucher_is_not_exported(self):
		def get_exported_vouchers():
			transactions = get_transactions(self.filters)
			return {row["Belegfeld 1"] for row in transactions}

		self.assertIn(self.si.name, get_exported_vouchers())

		# on an immutable ledger, the reversal stays live and is exported
		with change_settings("Accounts Settings", enable_immutable_ledger=0):
			self.si.cancel()

		self.assertNotIn(self.si.name, get_exported_vouchers())

	def test_columns(self):
		def is_subset(get_data, allowed_keys):
			"""
			Validate that the dict contains only allowed keys.

			Params:
			get_data -- Function that returns a list of dicts.
			allowed_keys -- List of allowed keys
			"""
			data = get_data(self.filters)
			if data == []:
				# No data and, therefore, no columns is okay
				return True
			actual_set = set(data[0].keys())
			# allowed set must be interpreted as unicode to match the actual set
			allowed_set = set({frappe.as_unicode(key) for key in allowed_keys})
			return actual_set.issubset(allowed_set)

		# "currency" is a hidden report column, used to format the amount
		self.assertTrue(is_subset(get_transactions, [*Transactions.COLUMNS, "currency"]))
		self.assertTrue(is_subset(get_customers, DebtorsCreditors.COLUMNS))
		self.assertTrue(is_subset(get_suppliers, DebtorsCreditors.COLUMNS))
		self.assertTrue(is_subset(get_account_names, AccountNames.COLUMNS))

	def make_usd_invoice(self):
		income_account = frappe.db.get_value(
			"Account", {"account_number": "4200", "company": self.company.name}, "name"
		)
		return create_sales_invoice(
			company=self.company.name,
			customer=self.customer.name,
			currency="USD",
			conversion_rate=0.5,
			debit_to=self.customer.accounts[0].account,
			income_account=income_account,
			expense_account="6990 - Herstellungskosten - _TG",
			cost_center=self.company.cost_center,
			item="_Test Item",
			qty=1,
			rate=100,
		)

	def test_foreign_currency(self):
		si = self.make_usd_invoice()

		rows = [row for row in get_transactions(self.filters) if row["Belegfeld 1"] == si.name]
		self.assertEqual(len(rows), 2)
		for row in rows:
			self.assertEqual(row["Umsatz (ohne Soll/Haben-Kz)"], 100)
			self.assertEqual(row["WKZ Umsatz"], "USD")
			# 1 USD = 0.5 EUR in ERPNext, DATEV expects 1 EUR = 2 USD
			self.assertEqual(row["Kurs"], 2)
			self.assertEqual(row["Basis-Umsatz"], 50)
			self.assertEqual(row["WKZ Basis-Umsatz"], "EUR")

	def test_row_without_amount_in_transaction_currency(self):
		"""For example, an exchange gain or loss. It must not be labelled as foreign currency."""
		si = self.make_usd_invoice()
		frappe.db.set_value(
			"GL Entry",
			{"voucher_no": si.name},
			{"debit_in_transaction_currency": 0, "credit_in_transaction_currency": 0},
		)

		rows = [row for row in get_transactions(self.filters) if row["Belegfeld 1"] == si.name]
		self.assertEqual(len(rows), 2)
		for row in rows:
			self.assertEqual(row["Umsatz (ohne Soll/Haben-Kz)"], 50)
			self.assertEqual(row["currency"], "EUR")
			self.assertEqual(row["WKZ Umsatz"], "")
			self.assertIsNone(row["Kurs"])
			self.assertIsNone(row["Basis-Umsatz"])
			self.assertEqual(row["WKZ Basis-Umsatz"], "")

	def test_translate_beleginfo_art(self):
		row = {f"Beleginfo - Art {i}": None for i in range(1, 7)}
		row["Beleginfo - Art 1"] = "Subcontracting Receipt"
		row["Beleginfo - Art 2"] = "Sales Invoice"

		with patch(
			"erpnext_datev.erpnext_datev.report.datev.datev._",
			{"Subcontracting Receipt": "Eingang aus Fremdvergabe", "Sales Invoice": "Ausgangsrechnung"}.get,
		):
			translate_beleginfo_art([row])

		self.assertEqual(row["Beleginfo - Art 1"], "Eingang aus Fremdver")
		self.assertEqual(row["Beleginfo - Art 2"], "Ausgangsrechnung")
		self.assertIsNone(row["Beleginfo - Art 3"])

	def test_due_date_only_for_party_account(self):
		rows = get_transactions(self.filters | {"voucher_type": "Sales Invoice"})
		receivable_account_number = "10001"
		for row in rows:
			if row["Konto"] == receivable_account_number:
				self.assertEqual(row["Fälligkeit"], getdate())
			else:
				self.assertIsNone(row["Fälligkeit"])

	def test_exclude_due_date(self):
		def get_due_dates():
			return {
				row["Fälligkeit"]
				for row in get_transactions(self.filters | {"voucher_type": "Sales Invoice"})
			}

		self.assertIn(getdate(), get_due_dates())

		frappe.db.set_value("DATEV Settings", self.company.name, "exclude_due_date", 1)
		self.assertEqual(get_due_dates(), {""})
		frappe.db.set_value("DATEV Settings", self.company.name, "exclude_due_date", 0)

	def test_header(self):
		self.assertTrue(Transactions.DATA_CATEGORY in get_header(self.filters, Transactions))
		self.assertTrue(AccountNames.DATA_CATEGORY in get_header(self.filters, AccountNames))
		self.assertTrue(DebtorsCreditors.DATA_CATEGORY in get_header(self.filters, DebtorsCreditors))

	def test_csv(self):
		test_data = [
			{
				"Umsatz (ohne Soll/Haben-Kz)": 100,
				"Soll/Haben-Kennzeichen": "H",
				"Kontonummer": "4200",
				"Gegenkonto (ohne BU-Schlüssel)": "10000",
				"Belegdatum": today(),
				"Buchungstext": "No remark",
				"Beleginfo - Art 1": "Sales Invoice",
				"Beleginfo - Inhalt 1": "SINV-0001",
				"Kurs": 1.1,
			}
		]
		csv = get_datev_csv(data=test_data, filters=self.filters, csv_class=Transactions)
		self.assertIn(b'"1,100000"', csv)

	def test_download(self):
		"""Assert that the returned file is a ZIP file."""
		download_datev_csv(self.filters)

		# zipfile.is_zipfile() expects a file-like object
		zip_buffer = BytesIO()
		zip_buffer.write(frappe.response["filecontent"])

		self.assertTrue(zipfile.is_zipfile(zip_buffer))


SERVICE_ITEM = "_Test DATEV Dienstleistung"
UMSATZ = "Umsatz (ohne Soll/Haben-Kz)"
GEGENKONTO = "Gegenkonto (ohne BU-Schlüssel)"


class TestDatevExportMode(TestCase):
	"""The settings "Debtor/Creditor Number as Account" and "Export Against Accounts"."""

	def setUp(self):
		self.company = make_company("_Test GmbH", "_TG")
		self.customer = make_customer_with_account("_Test Kunde GmbH", self.company)
		self.supplier = make_supplier_with_number("_Test Lieferant GmbH", self.company, "70500")
		make_datev_settings(self.company)
		make_service_item(SERVICE_ITEM)
		setup_fiscal_year()
		# The tests commit their data. Start with the standard automatic accounts.
		apply_defaults(self.company.name)
		self.filters = {
			"company": self.company.name,
			"from_date": today(),
			"to_date": today(),
			"against_account": "9999",
			"opening_account": "9999",
		}

	def set_settings(self, **settings):
		frappe.db.set_value("DATEV Settings", self.company.name, settings)
		self.addCleanup(frappe.db.set_value, "DATEV Settings", self.company.name, dict.fromkeys(settings, 0))

	def set_debtor_number(self, debtor_number):
		party_account = self.customer.accounts[0].name
		frappe.db.set_value("Party Account", party_account, "debtor_creditor_number", debtor_number)
		self.addCleanup(frappe.db.set_value, "Party Account", party_account, "debtor_creditor_number", None)

	def set_account_fields(self, account_number, **fields):
		"""Set the DATEV fields of an Account and restore them after the test."""
		account = self.get_account(account_number)
		old_fields = frappe.db.get_value("Account", account, list(fields), as_dict=True)
		frappe.db.set_value("Account", account, fields)
		self.addCleanup(frappe.db.set_value, "Account", account, old_fields)

	def get_account(self, account_number):
		return frappe.db.get_value(
			"Account", {"account_number": account_number, "company": self.company.name}, "name"
		)

	def get_tax_row(self, account_number, **fields):
		return {
			"charge_type": "On Net Total",
			"account_head": self.get_account(account_number),
			"description": account_number,
			"cost_center": self.company.cost_center,
			**fields,
		}

	def make_sales_invoice(self, items, taxes=(), qty=1, **fields):
		"""`items` is a list of (income account number, rate)."""
		si = frappe.get_doc(
			{
				"doctype": "Sales Invoice",
				"company": self.company.name,
				"customer": self.customer.name,
				"currency": "EUR",
				"conversion_rate": 1,
				"debit_to": self.customer.accounts[0].account,
				"cost_center": self.company.cost_center,
				**fields,
			}
		)
		for account_number, rate in items:
			si.append(
				"items",
				{
					"item_code": SERVICE_ITEM,
					"qty": qty,
					"rate": rate,
					"income_account": self.get_account(account_number),
					"cost_center": self.company.cost_center,
				},
			)

		for tax in taxes:
			si.append("taxes", tax)

		si.insert()
		si.submit()
		return si

	def make_journal_entry(self, accounts, **fields):
		"""`accounts` is a list of (account number, debit, credit)."""
		je = frappe.get_doc(
			{
				"doctype": "Journal Entry",
				"company": self.company.name,
				"posting_date": today(),
				**fields,
			}
		)
		for account_number, debit, credit in accounts:
			je.append(
				"accounts",
				{
					"account": self.get_account(account_number),
					"debit_in_account_currency": debit,
					"credit_in_account_currency": credit,
					"cost_center": self.company.cost_center,
				},
			)

		je.insert()
		je.submit()
		return je

	def get_rows(self, voucher_no):
		return [row for row in get_transactions(dict(self.filters)) if row["Belegfeld 1"] == voucher_no]

	def get_bookings(self, voucher_no):
		"""Return (Umsatz, Soll/Haben, Konto, Gegenkonto, BU-Schlüssel) of each exported row."""
		return sorted(
			(row[UMSATZ], row["Soll/Haben-Kennzeichen"], row["Konto"], row[GEGENKONTO], row["BU-Schlüssel"])
			for row in self.get_rows(voucher_no)
		)

	def assert_ledger_reproduced(self, voucher_no):
		"""
		The exported rows must give the same debit and credit totals per account as the GL Entries.

		The tax share of a gross row cannot be reconstructed, so do not use this for gross rows.
		"""
		exported = {}
		for row in self.get_rows(voucher_no):
			cents = round((row["Basis-Umsatz"] or row[UMSATZ]) * 100)
			account_side = 0 if row["Soll/Haben-Kennzeichen"] == "S" else 1
			exported.setdefault(row["Konto"], [0, 0])[account_side] += cents
			exported.setdefault(row[GEGENKONTO], [0, 0])[1 - account_side] += cents

		exported.pop("9999", None)

		ledger = frappe.db.sql(
			"""
			SELECT acc.account_number, ROUND(SUM(gl.debit) * 100), ROUND(SUM(gl.credit) * 100)
			FROM `tabGL Entry` gl
			JOIN `tabAccount` acc ON acc.name = gl.account
			WHERE gl.voucher_no = %s AND gl.is_cancelled = 0
			GROUP BY acc.account_number
			""",
			voucher_no,
		)
		self.assertTrue(ledger)
		self.assertEqual(exported, {number: [debit, credit] for number, debit, credit in ledger})

	def test_default_mode(self):
		si = self.make_sales_invoice([("4400", 100)], [self.get_tax_row("3806", rate=19)])

		self.assertEqual(
			self.get_bookings(si.name),
			[(19, "H", "3806", "9999", ""), (100, "H", "4400", "9999", ""), (119, "S", "10001", "9999", "")],
		)
		self.assert_ledger_reproduced(si.name)

	def test_gross_row_on_automatic_account(self):
		si = self.make_sales_invoice([("4400", 100)], [self.get_tax_row("3806", rate=19)])
		self.set_settings(export_against_accounts=1)

		self.assertEqual(self.get_bookings(si.name), [(119, "S", "10001", "4400", "")])

		row = self.get_rows(si.name)[0]
		self.assertEqual(row["Beleginfo - Inhalt 1"], si.name)
		# the receivable row refers to the invoice itself, which is already in Beleginfo 1
		self.assertFalse(row["Beleginfo - Art 2"])
		self.assertFalse(row["Beleginfo - Inhalt 2"])
		self.assertEqual(row["Beleginfo - Inhalt 3"], self.customer.name)
		self.assertEqual(row["Fälligkeit"], getdate(si.due_date))
		self.assertTrue(set(row).issubset({*Transactions.COLUMNS, "currency"}))

	def test_tax_difference_of_one_cent(self):
		si = self.make_sales_invoice(
			[("4400", 100)], [self.get_tax_row("3806", charge_type="Actual", tax_amount=19.01)]
		)
		self.set_settings(export_against_accounts=1)

		self.assertEqual(
			self.get_bookings(si.name),
			[(19.01, "S", "10001", "3806", ""), (100, "S", "10001", "4400", "40")],
		)
		self.assert_ledger_reproduced(si.name)

	def test_account_without_automatic_function(self):
		si = self.make_sales_invoice([("4200", 100)], [self.get_tax_row("3806", rate=19)])
		self.set_settings(export_against_accounts=1)

		self.assertEqual(
			self.get_bookings(si.name),
			[(19, "S", "10001", "3806", ""), (100, "S", "10001", "4200", "")],
		)
		self.assert_ledger_reproduced(si.name)

	def test_tax_included_in_rate(self):
		si = self.make_sales_invoice(
			[("4400", 99.99)], [self.get_tax_row("3806", rate=19, included_in_print_rate=1)]
		)
		self.set_settings(export_against_accounts=1)

		self.assertEqual(self.get_bookings(si.name), [(99.99, "S", "10001", "4400", "")])

	@change_settings("Selling Settings", allow_multiple_items=1)
	def test_two_tax_rates(self):
		si = self.make_sales_invoice(
			[("4400", 100), ("4300", 100)],
			[
				self.get_tax_row("3806", charge_type="Actual", tax_amount=19),
				self.get_tax_row("3801", charge_type="Actual", tax_amount=7),
			],
		)
		self.set_settings(export_against_accounts=1)

		self.assertEqual(
			self.get_bookings(si.name),
			[(107, "S", "10001", "4300", ""), (119, "S", "10001", "4400", "")],
		)

	def test_credit_note(self):
		si = self.make_sales_invoice([("4400", 100)], [self.get_tax_row("3806", rate=19)])
		credit_note = self.make_sales_invoice(
			[("4400", 100)],
			[self.get_tax_row("3806", rate=19)],
			qty=-1,
			is_return=1,
			return_against=si.name,
		)
		self.set_settings(export_against_accounts=1)

		self.assertEqual(self.get_bookings(credit_note.name), [(119, "H", "10001", "4400", "")])

	def test_purchase_invoice(self):
		pi = frappe.get_doc(
			{
				"doctype": "Purchase Invoice",
				"company": self.company.name,
				"supplier": self.supplier.name,
				"currency": "EUR",
				"conversion_rate": 1,
				"credit_to": self.get_account("3300"),
				"cost_center": self.company.cost_center,
				"items": [
					{
						"item_code": SERVICE_ITEM,
						"qty": 1,
						"rate": 100,
						"expense_account": self.get_account("5400"),
						"cost_center": self.company.cost_center,
					}
				],
				"taxes": [self.get_tax_row("1406", rate=19, category="Total", add_deduct_tax="Add")],
			}
		)
		pi.insert()
		pi.submit()
		self.set_settings(export_against_accounts=1)

		self.assertEqual(self.get_bookings(pi.name), [(119, "H", "3300", "5400", "")])

		row = self.get_rows(pi.name)[0]
		self.assertEqual(row["Beleginfo - Inhalt 3"], self.supplier.name)
		self.assertEqual(row["Beleginfo - Inhalt 4"], "70500")

	def test_payment_entry(self):
		si = self.make_sales_invoice([("4400", 100)], [self.get_tax_row("3806", rate=19)])
		pe = get_payment_entry("Sales Invoice", si.name, bank_account=self.get_account("1800"))
		pe.reference_no = "Test"
		pe.reference_date = today()
		pe.insert()
		pe.submit()
		self.set_settings(export_against_accounts=1)

		self.assertEqual(self.get_bookings(pe.name), [(119, "S", "1800", "10001", "")])
		self.assertEqual(self.get_rows(pe.name)[0]["Beleginfo - Inhalt 2"], si.name)
		self.assert_ledger_reproduced(pe.name)

	def test_journal_entry_with_many_accounts_on_both_sides(self):
		je = self.make_journal_entry(
			[("6300", 30, 0), ("1600", 70, 0), ("1800", 0, 60), ("4200", 0, 40)],
			voucher_type="Journal Entry",
		)
		rows_in_default_mode = self.get_rows(je.name)
		self.set_settings(export_against_accounts=1)

		self.assertEqual(self.get_rows(je.name), rows_in_default_mode)
		self.assertEqual({row[GEGENKONTO] for row in rows_in_default_mode}, {"9999"})
		self.assertEqual(len(rows_in_default_mode), 4)
		self.assert_ledger_reproduced(je.name)

	def test_opening_entry(self):
		je = self.make_journal_entry(
			[("1800", 100, 0), ("1600", 0, 100)], voucher_type="Opening Entry", is_opening="Yes"
		)
		rows_in_default_mode = self.get_rows(je.name)
		self.set_settings(export_against_accounts=1)

		self.assertEqual(self.get_rows(je.name), rows_in_default_mode)
		self.assertEqual(
			self.get_bookings(je.name),
			[(100, "H", "1600", "9999", ""), (100, "S", "1800", "9999", "")],
		)

	def test_foreign_currency(self):
		si = self.make_sales_invoice(
			[("4400", 100)], [self.get_tax_row("3806", rate=19)], currency="USD", conversion_rate=0.5
		)
		self.set_settings(export_against_accounts=1)

		self.assertEqual(
			self.get_bookings(si.name),
			[(19, "S", "10001", "3806", ""), (100, "S", "10001", "4400", "40")],
		)
		for row in self.get_rows(si.name):
			self.assertEqual(row["currency"], "USD")
			self.assertEqual(row["WKZ Umsatz"], "USD")
			self.assertEqual(row["Kurs"], 2)
			self.assertEqual(row["Basis-Umsatz"], row[UMSATZ] / 2)
			self.assertEqual(row["WKZ Basis-Umsatz"], "EUR")

		self.assert_ledger_reproduced(si.name)

	def test_tax_free_automatic_account(self):
		si = self.make_sales_invoice([("4125", 100)])
		self.set_settings(export_against_accounts=1)

		self.assertEqual(self.get_bookings(si.name), [(100, "S", "10001", "4125", "40")])
		self.assert_ledger_reproduced(si.name)

	def test_debtor_number_as_account(self):
		si = self.make_sales_invoice([("4400", 100)], [self.get_tax_row("3806", rate=19)])
		self.set_settings(debtor_creditor_number_as_account=1)

		# without a debtor number, the account number is exported
		self.assertEqual(
			self.get_bookings(si.name),
			[(19, "H", "3806", "9999", ""), (100, "H", "4400", "9999", ""), (119, "S", "10001", "9999", "")],
		)

		self.set_debtor_number("10500")
		self.assertEqual(
			self.get_bookings(si.name),
			[(19, "H", "3806", "9999", ""), (100, "H", "4400", "9999", ""), (119, "S", "10500", "9999", "")],
		)

		# the number is the account, so Beleginfo 4 does not repeat it
		for row in self.get_rows(si.name):
			self.assertFalse(row["Beleginfo - Art 4"])
			self.assertFalse(row["Beleginfo - Inhalt 4"])

	def test_debtor_number_only_on_account_of_party(self):
		"""A payment on another receivable account, here an advance account, keeps its account."""
		self.set_debtor_number("10500")
		pe = frappe.get_doc(
			{
				"doctype": "Payment Entry",
				"payment_type": "Receive",
				"company": self.company.name,
				"posting_date": today(),
				"party_type": "Customer",
				"party": self.customer.name,
				"paid_from": self.get_account("3272"),
				"paid_to": self.get_account("1800"),
				"paid_amount": 500,
				"received_amount": 500,
				"source_exchange_rate": 1,
				"target_exchange_rate": 1,
				"reference_no": "Test",
				"reference_date": today(),
			}
		)
		pe.insert()
		pe.submit()

		self.set_settings(debtor_creditor_number_as_account=1)
		self.assertEqual(
			self.get_bookings(pe.name),
			[(500, "H", "3272", "9999", ""), (500, "S", "1800", "9999", "")],
		)

		self.set_settings(export_against_accounts=1)
		self.assertEqual(self.get_bookings(pe.name), [(500, "S", "1800", "3272", "40")])
		self.assert_ledger_reproduced(pe.name)

	def test_debtor_number_without_account_of_party(self):
		"""Without an account in the row of the party, the number belongs to the default account."""
		si = self.make_sales_invoice([("4400", 100)], [self.get_tax_row("3806", rate=19)])
		self.set_debtor_number("10500")
		self.set_settings(debtor_creditor_number_as_account=1)

		party_account = self.customer.accounts[0]
		frappe.db.set_value("Party Account", party_account.name, "account", None)
		self.addCleanup(
			frappe.db.set_value, "Party Account", party_account.name, "account", party_account.account
		)
		self.assertIn((119, "S", "10001", "9999", ""), self.get_bookings(si.name))

		default_receivable_account = frappe.db.get_value(
			"Company", self.company.name, "default_receivable_account"
		)
		frappe.db.set_value("Company", self.company.name, "default_receivable_account", party_account.account)
		self.addCleanup(
			frappe.db.set_value,
			"Company",
			self.company.name,
			"default_receivable_account",
			default_receivable_account,
		)
		self.assertIn((119, "S", "10500", "9999", ""), self.get_bookings(si.name))

	def test_debtor_number_and_against_accounts(self):
		si = self.make_sales_invoice([("4400", 100)], [self.get_tax_row("3806", rate=19)])
		self.set_debtor_number("10500")
		self.set_settings(debtor_creditor_number_as_account=1, export_against_accounts=1)

		self.assertEqual(self.get_bookings(si.name), [(119, "S", "10500", "4400", "")])

		row = self.get_rows(si.name)[0]
		self.assertFalse(row["Beleginfo - Art 4"])
		self.assertFalse(row["Beleginfo - Inhalt 4"])

	def test_custom_automatic_account(self):
		"""An account that the bundled table does not know can be an automatic account."""
		si = self.make_sales_invoice([("4200", 100)], [self.get_tax_row("3806", rate=19)])
		self.set_settings(export_against_accounts=1)

		self.set_account_fields("4200", datev_automatic_account=1, datev_tax_rate=0, datev_tax_account=None)
		self.assertEqual(
			self.get_bookings(si.name),
			[(19, "S", "10001", "3806", ""), (100, "S", "10001", "4200", "40")],
		)
		self.assert_ledger_reproduced(si.name)

		self.set_account_fields("4200", datev_tax_rate=19, datev_tax_account=self.get_account("3806"))
		self.assertEqual(self.get_bookings(si.name), [(119, "S", "10001", "4200", "")])

	def test_rate_without_tax_account(self):
		si = self.make_sales_invoice([("4400", 100)], [self.get_tax_row("3806", rate=19)])
		self.set_settings(export_against_accounts=1)
		self.set_account_fields("4400", datev_tax_account=None)

		self.assertEqual(
			self.get_bookings(si.name),
			[(19, "S", "10001", "3806", ""), (100, "S", "10001", "4400", "40")],
		)

	def test_unticked_account(self):
		"""Without the tick, the export does not merge the tax and does not set "40"."""
		si = self.make_sales_invoice([("4400", 100)], [self.get_tax_row("3806", rate=19)])
		self.set_settings(export_against_accounts=1)
		self.set_account_fields("4400", datev_automatic_account=0)

		self.assertEqual(
			self.get_bookings(si.name),
			[(19, "S", "10001", "3806", ""), (100, "S", "10001", "4400", "")],
		)
		self.assert_ledger_reproduced(si.name)

	def test_against_accounts_do_not_need_skr(self):
		"""The mode works with every chart of accounts."""
		si = self.make_sales_invoice([("4400", 100)], [self.get_tax_row("3806", rate=19)])
		self.set_settings(export_against_accounts=1)
		chart_of_accounts = self.company.chart_of_accounts
		frappe.db.set_value("Company", self.company.name, "chart_of_accounts", "Standard")
		self.addCleanup(
			frappe.db.set_value, "Company", self.company.name, "chart_of_accounts", chart_of_accounts
		)

		frappe.get_doc("DATEV Settings", self.company.name).validate()
		self.assertEqual(self.get_bookings(si.name), [(119, "S", "10001", "4400", "")])
