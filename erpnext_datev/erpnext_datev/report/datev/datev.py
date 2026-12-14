"""
Provide a report and downloadable CSV according to the German DATEV format.

- Query report showing only the columns that contain data, formatted nicely for
	dispay to the user.
- CSV download functionality `download_datev_csv` that provides a CSV file with
	all required columns. Used to import the data into the DATEV Software.
"""

import json

import frappe
from erpnext.accounts.utils import get_fiscal_year
from frappe import _

from erpnext_datev.utils.datev_constants import (
	AccountNames,
	DebtorsCreditors,
	Transactions,
)
from erpnext_datev.utils.datev_csv import get_datev_csv, zip_and_download

# Columns of `run_query` that are not exported.
HELPER_COLUMNS = ("_debit", "_credit", "_is_opening")

# DATEV defines the column names. They are not translated and also serve as labels.
COLUMNS = [
	{
		"fieldname": "Umsatz (ohne Soll/Haben-Kz)",
		"fieldtype": "Currency",
		"options": "currency",
		"width": 100,
	},
	{
		"fieldname": "currency",
		"fieldtype": "Data",
		"hidden": 1,
	},
	{
		"fieldname": "Soll/Haben-Kennzeichen",
		"fieldtype": "Data",
		"width": 100,
	},
	{
		"fieldname": "WKZ Umsatz",
		"fieldtype": "Data",
		"width": 100,
	},
	{
		"fieldname": "Kurs",
		"fieldtype": "Data",
		"width": 100,
	},
	{
		"fieldname": "Basis-Umsatz",
		"fieldtype": "Data",
		"width": 100,
	},
	{
		"fieldname": "WKZ Basis-Umsatz",
		"fieldtype": "Data",
		"width": 100,
	},
	{"fieldname": "Konto", "fieldtype": "Data", "width": 100},
	{
		"fieldname": "Gegenkonto (ohne BU-Schlüssel)",
		"fieldtype": "Data",
		"width": 100,
	},
	{
		"fieldname": "BU-Schlüssel",
		"fieldtype": "Data",
		"width": 100,
	},
	{
		"fieldname": "Belegdatum",
		"fieldtype": "Date",
		"width": 100,
	},
	{
		"fieldname": "Belegfeld 1",
		"fieldtype": "Data",
		"width": 150,
	},
	{
		"fieldname": "Buchungstext",
		"fieldtype": "Text",
		"width": 300,
	},
	{
		"fieldname": "Beleginfo - Art 1",
		"fieldtype": "Link",
		"options": "DocType",
		"width": 100,
	},
	{
		"fieldname": "Beleginfo - Inhalt 1",
		"fieldtype": "Dynamic Link",
		"options": "Beleginfo - Art 1",
		"width": 150,
	},
	{
		"fieldname": "Beleginfo - Art 2",
		"fieldtype": "Link",
		"options": "DocType",
		"width": 100,
	},
	{
		"fieldname": "Beleginfo - Inhalt 2",
		"fieldtype": "Dynamic Link",
		"options": "Beleginfo - Art 2",
		"width": 150,
	},
	{
		"fieldname": "Beleginfo - Art 3",
		"fieldtype": "Link",
		"options": "DocType",
		"width": 100,
	},
	{
		"fieldname": "Beleginfo - Inhalt 3",
		"fieldtype": "Dynamic Link",
		"options": "Beleginfo - Art 3",
		"width": 150,
	},
	{
		"fieldname": "Beleginfo - Art 4",
		"fieldtype": "Data",
		"width": 100,
	},
	{
		"fieldname": "Beleginfo - Inhalt 4",
		"fieldtype": "Data",
		"width": 150,
	},
	{
		"fieldname": "Beleginfo - Art 5",
		"fieldtype": "Data",
		"width": 150,
	},
	{
		"fieldname": "Beleginfo - Inhalt 5",
		"fieldtype": "Data",
		"width": 100,
	},
	{
		"fieldname": "Beleginfo - Art 6",
		"fieldtype": "Data",
		"width": 150,
	},
	{
		"fieldname": "Beleginfo - Inhalt 6",
		"fieldtype": "Date",
		"width": 100,
	},
	{
		"fieldname": "Fälligkeit",
		"fieldtype": "Date",
		"width": 100,
	},
]


def execute(filters=None):
	"""Entry point for frappe."""
	data = []
	if filters and validate(filters):
		temp, opening = frappe.get_value(
			"DATEV Settings",
			filters.get("company"),
			["temporary_against_account_number", "opening_against_account_number"],
		)
		filters.update({"against_account": temp, "opening_account": opening or temp})
		data = get_transactions(filters)

	columns = [{**column, "label": column["fieldname"]} for column in COLUMNS]

	return columns, data


def validate(filters):
	"""Make sure all mandatory filters and settings are present."""
	company = filters.get("company")
	if not company:
		frappe.throw(_("<b>Company</b> is a mandatory filter."))

	from_date = filters.get("from_date")
	if not from_date:
		frappe.throw(_("<b>From Date</b> is a mandatory filter."))

	to_date = filters.get("to_date")
	if not to_date:
		frappe.throw(_("<b>To Date</b> is a mandatory filter."))

	validate_fiscal_year(from_date, to_date, company)

	if not frappe.db.exists("DATEV Settings", filters.get("company")):
		msg = _("Please create DATEV Settings for Company {}").format(filters.get("company"))
		frappe.log_error(message=msg, title=_("DATEV Settings missing"))
		return False

	return True


def validate_fiscal_year(from_date, to_date, company):
	from_fiscal_year = get_fiscal_year(date=from_date, company=company)
	to_fiscal_year = get_fiscal_year(date=to_date, company=company)
	if from_fiscal_year != to_fiscal_year:
		frappe.throw(_("Dates {} and {} are not in the same fiscal year.").format(from_date, to_date))


def get_transactions(filters):
	def run(params_method, filters):
		extra_fields, extra_joins, extra_filters = params_method(filters)
		return run_query(filters, extra_fields, extra_joins, extra_filters)

	type_map = {
		# specific query methods for some voucher types
		"Payment Entry": get_payment_entry_params,
		"Sales Invoice": get_sales_invoice_params,
		"Purchase Invoice": get_purchase_invoice_params,
	}

	company = filters.get("company")
	settings = frappe._dict()
	if company:
		setting_fields = ["debtor_creditor_number_as_account", "export_against_accounts"]
		settings = frappe.db.get_value("DATEV Settings", company, setting_fields, as_dict=True) or settings

	filters["debtor_creditor_number_as_account"] = settings.debtor_creditor_number_as_account or 0

	only_voucher_type = filters.get("voucher_type")
	transactions = []

	for voucher_type, get_voucher_params in type_map.items():
		if only_voucher_type and only_voucher_type != voucher_type:
			continue

		transactions.extend(run(params_method=get_voucher_params, filters=filters))

	if not only_voucher_type or only_voucher_type not in type_map:
		# generic query method for all other voucher types
		filters["exclude_voucher_types"] = tuple(type_map)
		transactions.extend(run(params_method=get_generic_params, filters=filters))

	if settings.export_against_accounts:
		transactions = export_against_accounts(transactions, get_automatic_accounts(company))

	for row in transactions:
		for column in HELPER_COLUMNS:
			row.pop(column, None)

		if settings.debtor_creditor_number_as_account:
			remove_exported_debtor_creditor_number(row)

	return sorted(transactions, key=lambda row: row["Belegdatum"])


def remove_exported_debtor_creditor_number(row):
	"""Clear Beleginfo 4 if the debtor or creditor number is already the Konto or Gegenkonto."""
	number = row["Beleginfo - Inhalt 4"]
	if number and number in (row["Konto"], row["Gegenkonto (ohne BU-Schlüssel)"]):
		row["Beleginfo - Art 4"] = None
		row["Beleginfo - Inhalt 4"] = None


def get_automatic_accounts(company):
	"""
	Return the DATEV automatic accounts of the Company as {account_number: (rate, tax_account_number)}.

	`rate` and `tax_account_number` are None if the Account does not have both a rate and a tax account.
	"""
	accounts = frappe.db.sql(
		"""
		SELECT acc.account_number, acc.datev_tax_rate, tax_acc.account_number
		FROM `tabAccount` acc
		LEFT JOIN `tabAccount` tax_acc ON tax_acc.name = acc.datev_tax_account
		WHERE acc.company = %s
		AND acc.is_group = 0
		AND acc.datev_automatic_account = 1
		AND acc.account_number != ''
		""",
		company,
	)

	automatic_accounts = {}
	for account_number, rate, tax_account_number in accounts:
		has_safe_rate = rate and tax_account_number
		automatic_accounts[account_number] = (rate, tax_account_number) if has_safe_rate else (None, None)

	return automatic_accounts


def export_against_accounts(transactions, automatic_accounts):
	"""
	Replace the temporary against account by the real against account, per voucher.

	A voucher that does not fit is returned unchanged.
	"""
	vouchers = {}
	for row in transactions:
		voucher = (
			row["Beleginfo - Art 1"],
			row["Beleginfo - Inhalt 1"],
			row["Belegdatum"],
			row["_is_opening"],
		)
		vouchers.setdefault(voucher, []).append(row)

	result = []
	for rows in vouchers.values():
		bookings = get_bookings(rows)
		if bookings is None:
			result.extend(rows)
		else:
			result.extend(apply_automatic_accounts(bookings, automatic_accounts))

	return result


def get_bookings(rows):
	"""
	Turn the rows of one voucher into bookings "Konto against Gegenkonto".

	This works if one side of the voucher (debit or credit) has only one account. This account
	becomes Konto, and every row of the other side becomes one booking. Returns None if the voucher
	does not fit.
	"""
	first_row = rows[0]
	if first_row["_is_opening"] or first_row["Beleginfo - Art 1"] == "Period Closing Voucher":
		return None

	debit_rows = []
	credit_rows = []
	for row in rows:
		if not row["Konto"]:
			return None

		# exactly one of debit and credit must have an amount
		smaller_amount = min(row["_debit"], row["_credit"])
		larger_amount = max(row["_debit"], row["_credit"])
		if smaller_amount != 0 or larger_amount <= 0:
			return None

		if row["_debit"]:
			debit_rows.append(row)
		else:
			credit_rows.append(row)

	total_debit = sum(to_cents(row["_debit"]) for row in debit_rows)
	total_credit = sum(to_cents(row["_credit"]) for row in credit_rows)
	if total_debit != total_credit:
		return None

	debit_accounts = {row["Konto"] for row in debit_rows}
	credit_accounts = {row["Konto"] for row in credit_rows}
	if debit_accounts & credit_accounts:
		return None

	debit_has_one_account = len(debit_accounts) == 1
	credit_has_one_account = len(credit_accounts) == 1
	if debit_has_one_account and credit_has_one_account:
		account_is_debit = len(debit_rows) <= len(credit_rows)
	elif debit_has_one_account or credit_has_one_account:
		account_is_debit = debit_has_one_account
	else:
		return None

	account_rows, bookings = (debit_rows, credit_rows) if account_is_debit else (credit_rows, debit_rows)
	account_row = account_rows[0]
	parties = {(row["Beleginfo - Art 3"], row["Beleginfo - Inhalt 3"]) for row in account_rows}
	if len(parties) > 1:
		# The bookings cannot show which amount belongs to which party.
		return None

	account_has_foreign_currency = any(row["WKZ Umsatz"] for row in account_rows)
	for booking in bookings:
		if booking["WKZ Umsatz"] and not account_has_foreign_currency:
			# For example an exchange gain or loss: the Konto has no amount in foreign currency,
			# so the booking is exported in company currency.
			booking["Umsatz (ohne Soll/Haben-Kz)"] = booking["Basis-Umsatz"]
			booking["currency"] = booking["WKZ Basis-Umsatz"]
			booking["WKZ Umsatz"] = ""
			booking["Kurs"] = None
			booking["Basis-Umsatz"] = None
			booking["WKZ Basis-Umsatz"] = ""

		booking["Gegenkonto (ohne BU-Schlüssel)"] = booking["Konto"]
		booking["Konto"] = account_row["Konto"]
		booking["Soll/Haben-Kennzeichen"] = "S" if account_is_debit else "H"
		inherit_party_columns(booking, account_rows)
		refers_to_itself = (booking["Beleginfo - Art 2"], booking["Beleginfo - Inhalt 2"]) == (
			booking["Beleginfo - Art 1"],
			booking["Beleginfo - Inhalt 1"],
		)
		if refers_to_itself:
			# for example an invoice: the row of the party refers to the invoice itself
			booking["Beleginfo - Art 2"] = None
			booking["Beleginfo - Inhalt 2"] = None

	return bookings


def inherit_party_columns(booking, account_rows):
	"""Fill the empty party columns of the booking with the values that all rows of its Konto share."""
	account_row = account_rows[0]

	def is_shared(column):
		return all(row.get(column) == account_row.get(column) for row in account_rows)

	for i in (2, 3, 4):
		art = f"Beleginfo - Art {i}"
		inhalt = f"Beleginfo - Inhalt {i}"
		if not booking[art] and not booking[inhalt] and is_shared(art) and is_shared(inhalt):
			booking[art] = account_row[art]
			booking[inhalt] = account_row[inhalt]

	# "EU-Mitgliedstaat u. USt-IdNr." exists for Sales Invoices only
	for column in ("Fälligkeit", "EU-Mitgliedstaat u. USt-IdNr."):
		if account_row.get(column) and not booking.get(column) and is_shared(column):
			booking[column] = account_row[column]


def apply_automatic_accounts(bookings, automatic_accounts):
	"""
	Handle the bookings of one voucher that touch a DATEV automatic account.

	DATEV calculates the tax of such a booking itself. Either export the gross amount and drop the
	tax booking, or set the BU-Schlüssel "40", which disables the automatic function for the row.

	`automatic_accounts` is the result of `get_automatic_accounts`.
	"""
	account_is_automatic = bookings[0]["Konto"] in automatic_accounts
	has_foreign_currency = any(booking["WKZ Umsatz"] for booking in bookings)

	gross_ids = set()
	if not account_is_automatic and not has_foreign_currency:
		net_bookings_by_tax_account = {}
		for booking in bookings:
			against_account = booking["Gegenkonto (ohne BU-Schlüssel)"]
			rate, tax_account = automatic_accounts.get(against_account, (None, None))
			if rate:
				net_bookings_by_tax_account.setdefault((tax_account, rate), []).append(booking)

		for (tax_account, rate), net_bookings in net_bookings_by_tax_account.items():
			tax_bookings = [
				booking for booking in bookings if booking["Gegenkonto (ohne BU-Schlüssel)"] == tax_account
			]
			if not tax_bookings or not merge_tax(net_bookings, tax_bookings, rate):
				continue

			gross_ids.update(id(booking) for booking in net_bookings)
			merged_tax_ids = {id(booking) for booking in tax_bookings}
			bookings = [booking for booking in bookings if id(booking) not in merged_tax_ids]

	for booking in bookings:
		if id(booking) in gross_ids:
			continue

		if account_is_automatic or booking["Gegenkonto (ohne BU-Schlüssel)"] in automatic_accounts:
			booking["BU-Schlüssel"] = "40"

	return bookings


def merge_tax(net_bookings, tax_bookings, rate):
	"""
	Add the posted tax to the net bookings, if DATEV will take exactly this tax out of the gross.

	Returns False and changes nothing if not. `rate` is a percentage with up to two decimals.
	"""
	rate = round(rate * 100)
	amount_column = "Umsatz (ohne Soll/Haben-Kz)"
	nets = [to_cents(booking[amount_column]) for booking in net_bookings]
	posted_tax = sum(to_cents(booking[amount_column]) for booking in tax_bookings)

	taxes = [round_half_up(net * rate, 10000) for net in nets]
	rounding_difference = posted_tax - sum(taxes)
	largest = nets.index(max(nets))
	taxes[largest] += rounding_difference

	for net, tax in zip(nets, taxes, strict=True):
		tax_by_datev = round_half_up((net + tax) * rate, 10000 + rate)
		if tax < 0 or tax_by_datev != tax:
			return False

	for booking, net, tax in zip(net_bookings, nets, taxes, strict=True):
		booking[amount_column] = (net + tax) / 100

	return True


def to_cents(amount):
	"""The query rounds amounts to two decimals, so this is exact."""
	return round(amount * 100)


def round_half_up(numerator, denominator):
	"""Commercial rounding of a division of non-negative integers."""
	return (2 * numerator + denominator) // (2 * denominator)


def get_payment_entry_params(filters):
	extra_fields = """
		, 'Zahlungsreferenz' as 'Beleginfo - Art 5'
		, pe.reference_no as 'Beleginfo - Inhalt 5'
		, 'Buchungstag' as 'Beleginfo - Art 6'
		, pe.reference_date as 'Beleginfo - Inhalt 6'
		, '' as 'Fälligkeit'
	"""

	extra_joins = """
		LEFT JOIN `tabPayment Entry` pe
		ON gl.voucher_no = pe.name
	"""

	extra_filters = """
		AND gl.voucher_type = 'Payment Entry'
	"""

	return extra_fields, extra_joins, extra_filters


def get_due_date_field(invoice_alias, filters):
	"""
	DATEV reads the due date as OPOS information. It accepts this information
	only for the receivable or payable account, and the user can exclude it.
	"""
	exclude_due_date = frappe.db.get_value("DATEV Settings", filters.get("company"), "exclude_due_date")
	if exclude_due_date:
		return "'' as 'Fälligkeit'"

	return f"""
		CASE
			WHEN acc.account_type IN ('Receivable', 'Payable') THEN {invoice_alias}.due_date
			ELSE NULL
		END as 'Fälligkeit'
	"""


def get_sales_invoice_params(filters):
	extra_fields = f"""
		, '' as 'Beleginfo - Art 5'
		, '' as 'Beleginfo - Inhalt 5'
		, '' as 'Beleginfo - Art 6'
		, '' as 'Beleginfo - Inhalt 6'
		, {get_due_date_field("si", filters)}
		, LEFT(si.tax_id, 15) as 'EU-Mitgliedstaat u. USt-IdNr.'
	"""

	extra_joins = """
		LEFT JOIN `tabSales Invoice` si
		ON gl.voucher_no = si.name
	"""

	extra_filters = """
		AND gl.voucher_type = 'Sales Invoice'
	"""

	return extra_fields, extra_joins, extra_filters


def get_purchase_invoice_params(filters):
	extra_fields = f"""
		, 'Lieferant-ReNummer' as 'Beleginfo - Art 5'
		, pi.bill_no as 'Beleginfo - Inhalt 5'
		, 'Lieferant-ReDatum' as 'Beleginfo - Art 6'
		, pi.bill_date as 'Beleginfo - Inhalt 6'
		, {get_due_date_field("pi", filters)}
	"""

	extra_joins = """
		LEFT JOIN `tabPurchase Invoice` pi
		ON gl.voucher_no = pi.name
	"""

	extra_filters = """
		AND gl.voucher_type = 'Purchase Invoice'
	"""

	return extra_fields, extra_joins, extra_filters


def get_generic_params(filters):
	# produce empty fields so all rows will have the same length
	extra_fields = """
		, '' as 'Beleginfo - Art 5'
		, '' as 'Beleginfo - Inhalt 5'
		, '' as 'Beleginfo - Art 6'
		, '' as 'Beleginfo - Inhalt 6'
		, '' as 'Fälligkeit'
	"""
	extra_joins = ""

	if filters.get("exclude_voucher_types"):
		# exclude voucher types that are queried by a dedicated method
		extra_filters = "AND gl.voucher_type NOT IN %(exclude_voucher_types)s"

	# if voucher type filter is set, allow only this type
	if filters.get("voucher_type"):
		extra_filters += " AND gl.voucher_type = %(voucher_type)s"

	return extra_fields, extra_joins, extra_filters


def run_query(filters, extra_fields, extra_joins, extra_filters):
	"""
	Get a list of accounting entries.

	Select GL Entries joined with Account and Party Account in order to get the
	account numbers. Returns a list of accounting entries.

	Arguments:
	filters -- dict of filters to be passed to the sql query
	"""
	# A row without an amount in transaction currency (for example, an exchange
	# gain or loss) is exported in company currency.
	is_foreign_currency = """(
		gl.transaction_currency != company.default_currency
		AND ROUND(gl.debit_in_transaction_currency + gl.credit_in_transaction_currency, 2) != 0
	)"""

	# The formatted parts are static SQL fragments from this module. Values are passed as parameters.
	# nosemgrep: frappe-sql-format-injection
	query = """
		SELECT

			/* either debit or credit amount; always positive */
			CASE
				WHEN {is_foreign_currency} THEN
					case ROUND(gl.debit, 2) when 0 then ROUND(gl.credit_in_transaction_currency, 2) else ROUND(gl.debit_in_transaction_currency, 2) end
				ELSE
					case ROUND(gl.debit, 2) when 0 then ROUND(gl.credit, 2) else ROUND(gl.debit, 2) end
			END as 'Umsatz (ohne Soll/Haben-Kz)',

			/* currency of the amount above, used by the report only */
			CASE WHEN {is_foreign_currency} THEN gl.transaction_currency ELSE company.default_currency END as 'currency',

			/* 'H' when credit, 'S' when debit */
			case ROUND(gl.debit, 2) when 0 then 'H' else 'S' end as 'Soll/Haben-Kennzeichen',

			/* WKZ Umsatz, Kurs, Basis-Umsatz and WKZ Basis-Umsatz are filled for foreign currency only */
			CASE WHEN {is_foreign_currency} THEN gl.transaction_currency ELSE '' END as 'WKZ Umsatz',

			/* Kurs: DATEV expects transaction currency per company currency, ERPNext stores the inverse */
			CASE WHEN {is_foreign_currency} THEN ROUND(1 / gl.transaction_exchange_rate, 6) ELSE NULL END as 'Kurs',

			CASE WHEN {is_foreign_currency} THEN case ROUND(gl.debit, 2) when 0 then ROUND(gl.credit, 2) else ROUND(gl.debit, 2) end ELSE NULL END as 'Basis-Umsatz',

			CASE WHEN {is_foreign_currency} THEN company.default_currency ELSE '' END as 'WKZ Basis-Umsatz',

			/* account number, or debtor/creditor number of the party if the setting is on.
			The number replaces only the receivable or payable account of the party. Other
			accounts of these types, for example advance accounts, stay on their own account. */
			CASE
				WHEN %(debtor_creditor_number_as_account)s = 1
					AND acc.account_type IN ('Receivable', 'Payable')
					AND IFNULL(par.debtor_creditor_number, '') != ''
					AND gl.account = COALESCE(
						NULLIF(par.account, ''),
						CASE gl.party_type
							WHEN 'Customer' THEN company.default_receivable_account
							WHEN 'Supplier' THEN company.default_payable_account
						END
					)
				THEN par.debtor_creditor_number
				ELSE acc.account_number
			END as 'Konto',

			/* against number or, if empty, party against number */
			CASE gl.is_opening when 'Yes' then %(opening_account)s else %(against_account)s end as 'Gegenkonto (ohne BU-Schlüssel)',

			/* disable automatic VAT deduction */
			'' as 'BU-Schlüssel',

			gl.posting_date as 'Belegdatum',
			LEFT(gl.voucher_no, 36) as 'Belegfeld 1',
			REPLACE(LEFT(gl.remarks, 60), '\n', ' ') as 'Buchungstext',
			gl.voucher_type as 'Beleginfo - Art 1',
			LEFT(gl.voucher_no, 210) as 'Beleginfo - Inhalt 1',
			gl.against_voucher_type as 'Beleginfo - Art 2',
			LEFT(gl.against_voucher, 210) as 'Beleginfo - Inhalt 2',
			gl.party_type as 'Beleginfo - Art 3',
			LEFT(gl.party, 210) as 'Beleginfo - Inhalt 3',
			case gl.party_type when 'Customer' then 'Debitorennummer' when 'Supplier' then 'Kreditorennummer' else NULL end as 'Beleginfo - Art 4',
			LEFT(par.debtor_creditor_number, 210) as 'Beleginfo - Inhalt 4',

			/* helper columns to find the against accounts, removed before the export */
			ROUND(gl.debit, 2) as '_debit',
			ROUND(gl.credit, 2) as '_credit',
			gl.is_opening = 'Yes' as '_is_opening'

			{extra_fields}

		FROM `tabGL Entry` gl

			/* Kontonummer */
			LEFT JOIN `tabAccount` acc
			ON gl.account = acc.name

			LEFT JOIN `tabParty Account` par
			ON par.parent = gl.party
			AND par.parenttype = gl.party_type
			AND par.company = %(company)s

			LEFT JOIN `tabCompany` company
			ON company.name = gl.company

			{extra_joins}

		WHERE gl.company = %(company)s
		AND gl.is_cancelled = 0
		AND DATE(gl.posting_date) >= %(from_date)s
		AND DATE(gl.posting_date) <= %(to_date)s

		{extra_filters}

		ORDER BY gl.posting_date, gl.voucher_no""".format(
		is_foreign_currency=is_foreign_currency,
		extra_fields=extra_fields,
		extra_joins=extra_joins,
		extra_filters=extra_filters,
	)

	gl_entries = frappe.db.sql(query, filters, as_dict=1)

	return gl_entries


def get_customers(filters):
	"""
	Get a list of Customers.

	Arguments:
	filters -- dict of filters to be passed to the sql query
	"""
	return frappe.db.sql(
		"""
		SELECT

			par.debtor_creditor_number as 'Konto',
			CASE cus.customer_type
				WHEN 'Company' THEN LEFT(cus.customer_name, 50)
				ELSE null
				END as 'Name (Adressatentyp Unternehmen)',
			CASE cus.customer_type
				WHEN 'Individual' THEN LEFT(TRIM(SUBSTR(cus.customer_name, LOCATE(' ', cus.customer_name))), 30)
				ELSE null
				END as 'Name (Adressatentyp natürl. Person)',
			CASE cus.customer_type
				WHEN 'Individual' THEN LEFT(SUBSTRING_INDEX(SUBSTRING_INDEX(cus.customer_name, ' ', 1), ' ', -1), 30)
				ELSE null
				END as 'Vorname (Adressatentyp natürl. Person)',
			CASE cus.customer_type
				WHEN 'Individual' THEN '1'
				WHEN 'Company' THEN '2'
				ELSE '0'
				END as 'Adressatentyp',
			LEFT(adr.address_line1, 36) as 'Straße',
			LEFT(adr.pincode, 10) as 'Postleitzahl',
			LEFT(adr.city, 30) as 'Ort',
			UPPER(country.code) as 'Land',
			LEFT(adr.address_line2, 36) as 'Adresszusatz',
			LEFT(adr.email_id, 60) as 'E-Mail',
			LEFT(adr.phone, 60) as 'Telefon',
			LEFT(adr.fax, 60) as 'Fax',
			LEFT(cus.website, 60) as 'Internet',
			LEFT(cus.tax_id, 20) as 'Steuernummer'

		FROM `tabCustomer` cus

			left join `tabParty Account` par
			on par.parent = cus.name
			and par.parenttype = 'Customer'
			and par.company = %(company)s

			left join `tabDynamic Link` dyn_adr
			on dyn_adr.link_name = cus.name
			and dyn_adr.link_doctype = 'Customer'
			and dyn_adr.parenttype = 'Address'

			left join `tabAddress` adr
			on adr.name = dyn_adr.parent
			and adr.is_primary_address = '1'

			left join `tabCountry` country
			on country.name = adr.country

		WHERE adr.is_primary_address = '1'
		""",
		filters,
		as_dict=1,
	)


def get_suppliers(filters):
	"""
	Get a list of Suppliers.

	Arguments:
	filters -- dict of filters to be passed to the sql query
	"""
	return frappe.db.sql(
		"""
		SELECT

			par.debtor_creditor_number as 'Konto',
			CASE sup.supplier_type
				WHEN 'Company' THEN LEFT(sup.supplier_name, 50)
				ELSE null
				END as 'Name (Adressatentyp Unternehmen)',
			CASE sup.supplier_type
				WHEN 'Individual' THEN LEFT(TRIM(SUBSTR(sup.supplier_name, LOCATE(' ', sup.supplier_name))), 30)
				ELSE null
				END as 'Name (Adressatentyp natürl. Person)',
			CASE sup.supplier_type
				WHEN 'Individual' THEN LEFT(SUBSTRING_INDEX(SUBSTRING_INDEX(sup.supplier_name, ' ', 1), ' ', -1), 30)
				ELSE null
				END as 'Vorname (Adressatentyp natürl. Person)',
			CASE sup.supplier_type
				WHEN 'Individual' THEN '1'
				WHEN 'Company' THEN '2'
				ELSE '0'
				END as 'Adressatentyp',
			LEFT(adr.address_line1, 36) as 'Straße',
			LEFT(adr.pincode, 10) as 'Postleitzahl',
			LEFT(adr.city, 30) as 'Ort',
			UPPER(country.code) as 'Land',
			LEFT(adr.address_line2, 36) as 'Adresszusatz',
			LEFT(adr.email_id, 60) as 'E-Mail',
			LEFT(adr.phone, 60) as 'Telefon',
			LEFT(adr.fax, 60) as 'Fax',
			LEFT(sup.website, 60) as 'Internet',
			LEFT(sup.tax_id, 20) as 'Steuernummer',
			case sup.on_hold when 1 then sup.release_date else null end as 'Zahlungssperre bis'

		FROM `tabSupplier` sup

			left join `tabParty Account` par
			on par.parent = sup.name
			and par.parenttype = 'Supplier'
			and par.company = %(company)s

			left join `tabDynamic Link` dyn_adr
			on dyn_adr.link_name = sup.name
			and dyn_adr.link_doctype = 'Supplier'
			and dyn_adr.parenttype = 'Address'

			left join `tabAddress` adr
			on adr.name = dyn_adr.parent
			and adr.is_primary_address = '1'

			left join `tabCountry` country
			on country.name = adr.country

		WHERE adr.is_primary_address = '1'
		""",
		filters,
		as_dict=1,
	)


def get_account_names(filters):
	return frappe.db.sql(
		"""
		SELECT

			account_number as 'Konto',
			LEFT(account_name, 40) as 'Kontenbeschriftung',
			'de-DE' as 'Sprach-ID'

		FROM `tabAccount`
		WHERE company = %(company)s
		AND is_group = 0
		AND account_number != ''
	""",
		filters,
		as_dict=1,
	)


def translate_beleginfo_art(transactions):
	"""Translate the values of Beleginfo - Art 1-6 and cut them to the 20 characters DATEV allows."""
	for row in transactions:
		for i in range(1, 7):
			column = f"Beleginfo - Art {i}"
			if row[column]:
				row[column] = _(row[column])[:20]

	return transactions


@frappe.whitelist(methods=["GET"])
def download_datev_csv(filters: str | dict):
	"""
	Provide accounting entries for download in DATEV format.

	Validate the filters, get the data, produce the CSV file and provide it for
	download. Can be called like this:

	GET /api/method/erpnext_datev.erpnext_datev.report.datev.datev.download_datev_csv

	Arguments / Params:
	filters -- str or dict of filters to be passed to the sql query
	"""
	frappe.only_for(["Accounts User", "Accounts Manager"])

	if isinstance(filters, str):
		filters = json.loads(filters)

	validate(filters)

	company = filters.get("company")
	company_doc = frappe.get_doc("Company", company)
	company_doc.check_permission()  # user should not be restricted from accessing the company

	fiscal_year = get_fiscal_year(date=filters.get("from_date"), company=company)
	datev_settings = frappe.get_doc("DATEV Settings", company)

	filters.update(
		{
			"fiscal_year_start": fiscal_year[1],
			"account_number_length": datev_settings.account_number_length,
			"against_account": datev_settings.temporary_against_account_number,
			"opening_account": datev_settings.opening_against_account_number
			or datev_settings.temporary_against_account_number,
		}
	)

	transactions = get_transactions(filters)
	transactions = translate_beleginfo_art(transactions)
	account_names = get_account_names(filters)
	customers = get_customers(filters)
	suppliers = get_suppliers(filters)

	zip_name = "{} DATEV.zip".format(frappe.utils.datetime.date.today())
	zip_and_download(
		zip_name,
		[
			{
				"file_name": "EXTF_Buchungsstapel.csv",
				"csv_data": get_datev_csv(transactions, filters, csv_class=Transactions),
			},
			{
				"file_name": "EXTF_Kontenbeschriftungen.csv",
				"csv_data": get_datev_csv(account_names, filters, csv_class=AccountNames),
			},
			{
				"file_name": "EXTF_Kunden.csv",
				"csv_data": get_datev_csv(customers, filters, csv_class=DebtorsCreditors),
			},
			{
				"file_name": "EXTF_Lieferanten.csv",
				"csv_data": get_datev_csv(suppliers, filters, csv_class=DebtorsCreditors),
			},
		],
	)
