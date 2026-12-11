"""Write the bundled defaults for DATEV automatic accounts to the Accounts of SKR03 and SKR04."""

import frappe

from erpnext_datev.utils.automatic_accounts import get_automatic_account


def get_skr(chart_of_accounts):
	"""Return "03" or "04" for the standard charts of accounts, else an empty string."""
	chart_of_accounts = chart_of_accounts or ""
	if "SKR04" in chart_of_accounts:
		return "04"

	if "SKR03" in chart_of_accounts:
		return "03"

	return ""


def get_company_skr(company):
	"""
	Return the SKR of the Company, for example "03" or "04", or an empty string if it is not known.

	The SKR in the DATEV Settings of the Company has priority over the chart of accounts.
	"""
	return frappe.db.get_value("DATEV Settings", company, "skr") or get_skr_of_chart(company)


def get_skr_of_chart(company):
	"""A Company whose chart is a copy of the chart of an existing Company has the chart of that Company."""
	chart_of_accounts, existing_company = frappe.get_cached_value(
		"Company", company, ["chart_of_accounts", "existing_company"]
	)
	if not chart_of_accounts and existing_company:
		return get_skr_of_chart(existing_company)

	return get_skr(chart_of_accounts)


def get_default_values(account_number, skr, account_number_length, accounts_by_number):
	"""
	Return the default values of the DATEV fields of one Account, or None if the table does not know it.

	`accounts_by_number` maps the account numbers of the ledger accounts of the Company to their names.
	"""
	automatic_account = get_automatic_account(account_number, skr, account_number_length)
	if automatic_account is None:
		return None

	rate, tax_account_number = automatic_account
	tax_account = accounts_by_number.get(tax_account_number)
	if not tax_account:
		# Without the tax account, the rate is of no use.
		rate = None

	return {
		"datev_automatic_account": 1,
		"datev_tax_rate": rate or 0,
		"datev_tax_account": tax_account,
	}


def get_accounts_by_number(company):
	accounts = frappe.get_all(
		"Account",
		filters={"company": company, "is_group": 0, "account_number": ["is", "set"]},
		fields=["name", "account_number"],
	)
	return {account.account_number: account.name for account in accounts}


def get_account_number_length(company):
	return frappe.db.get_value("DATEV Settings", company, "account_number_length") or 4


def apply_defaults(company):
	"""
	Overwrite the DATEV fields of every Account of the Company that the bundled table knows.

	Return the number of these Accounts.
	"""
	skr = get_company_skr(company)
	if not skr:
		return 0

	account_number_length = get_account_number_length(company)
	accounts_by_number = get_accounts_by_number(company)
	number_of_accounts = 0
	for account_number, account in accounts_by_number.items():
		values = get_default_values(account_number, skr, account_number_length, accounts_by_number)
		if values:
			frappe.db.set_value("Account", account, values)
			number_of_accounts += 1

	return number_of_accounts


def apply_initial_defaults(company):
	"""Write the defaults only if no Account of the Company is an automatic account."""
	if not frappe.db.exists("Account", {"company": company, "datev_automatic_account": 1}):
		apply_defaults(company)


def apply_initial_defaults_to_all_companies():
	for company in frappe.get_all("Company", pluck="name"):
		apply_initial_defaults(company)


def set_defaults_of_new_account(doc, method=None):
	"""Hook: before_insert of Account."""
	if frappe.local.flags.ignore_update_nsm:
		# ERPNext sets this flag while it creates a chart of accounts. The tax account can be
		# missing at this time. `set_defaults_of_new_chart` writes the defaults after that.
		frappe.local.flags.datev_new_chart_of_company = doc.company
		return

	if doc.is_group:
		return

	if doc.get("datev_automatic_account"):
		set_tax_account_of_own_company(doc)
		return

	skr = get_company_skr(doc.company)
	if not skr:
		return

	values = get_default_values(
		doc.account_number,
		skr,
		get_account_number_length(doc.company),
		get_accounts_by_number(doc.company),
	)
	if values:
		doc.update(values)


def set_tax_account_of_own_company(doc):
	"""
	Replace a tax account of a different Company with the Account that has the same number.

	ERPNext copies a new Account of a parent Company, with the DATEV fields, to the child Companies.
	"""
	if not doc.datev_tax_account:
		return

	tax_account_company, tax_account_number = frappe.db.get_value(
		"Account", doc.datev_tax_account, ["company", "account_number"]
	)
	if tax_account_company == doc.company:
		return

	doc.datev_tax_account = get_accounts_by_number(doc.company).get(tax_account_number)
	if not doc.datev_tax_account:
		# Without the tax account, the rate is of no use.
		doc.datev_tax_rate = 0


def set_defaults_of_new_chart(doc, method=None):
	"""Hook: on_update of Company. ERPNext creates the chart of accounts in its own on_update."""
	if frappe.local.flags.datev_new_chart_of_company != doc.name:
		return

	frappe.local.flags.datev_new_chart_of_company = None
	# During a migration, a Company can be created before the patch of this app adds the field.
	if frappe.get_meta("Account").has_field("datev_automatic_account"):
		apply_defaults(doc.name)
