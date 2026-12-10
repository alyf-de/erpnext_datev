# Copyright (c) 2023, ALYF GmbH and contributors
# For license information, please see license.txt

import frappe
from frappe import _, throw
from frappe.model.document import Document


class DATEVSettings(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		account_number_length: DF.Int
		client: DF.Link
		client_number: DF.Data
		consultant: DF.Link | None
		consultant_number: DF.Data
		debtor_creditor_number_as_account: DF.Check
		exclude_due_date: DF.Check
		export_against_accounts: DF.Check
		opening_against_account_number: DF.Data | None
		temporary_against_account_number: DF.Data
	# end: auto-generated types

	def validate(self):
		if (
			self.temporary_against_account_number
			and len(self.temporary_against_account_number) != self.account_number_length
		):
			throw(
				_("Temporary Against Account Number must be {0} digits long").format(
					self.account_number_length
				)
			)

		if (
			self.opening_against_account_number
			and len(self.opening_against_account_number) != self.account_number_length
		):
			throw(
				_("Opening Against Account Number must be {0} digits long").format(self.account_number_length)
			)

		if self.export_against_accounts:
			chart_of_accounts = frappe.db.get_value("Company", self.client, "chart_of_accounts") or ""
			if "SKR03" not in chart_of_accounts and "SKR04" not in chart_of_accounts:
				throw(
					_("Export Against Accounts requires a Company with the chart of accounts SKR03 or SKR04")
				)
