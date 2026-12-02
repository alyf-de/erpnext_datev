import zipfile
from datetime import date
from io import BytesIO
from unittest import TestCase
from unittest.mock import patch

import frappe
from erpnext.accounts.doctype.sales_invoice.test_sales_invoice import (
	create_sales_invoice,
)
from frappe.tests.utils import change_settings
from frappe.utils import cstr, getdate, now_datetime, today

from erpnext_datev.erpnext_datev.report.datev.datev import (
	download_datev_csv,
	get_account_names,
	get_customers,
	get_suppliers,
	get_transactions,
	translate_beleginfo_art,
)
from erpnext_datev.utils.datev_constants import (
	AccountNames,
	DebtorsCreditors,
	Transactions,
)
from erpnext_datev.utils.datev_csv import get_datev_csv, get_header


def make_company(company_name, abbr):
	if not frappe.db.exists("Company", company_name):
		company = frappe.get_doc(
			{
				"doctype": "Company",
				"company_name": company_name,
				"abbr": abbr,
				"default_currency": "EUR",
				"country": "Germany",
				"create_chart_of_accounts_based_on": "Standard Template",
				"chart_of_accounts": "SKR04 mit Kontonummern",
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
			warehouse="Stores - _TG",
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
