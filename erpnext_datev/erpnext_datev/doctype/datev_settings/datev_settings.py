# Copyright (c) 2023, ALYF GmbH and contributors
# For license information, please see license.txt

import frappe
from frappe import _, throw
from frappe.model.document import Document

from erpnext_datev.utils.automatic_account_defaults import apply_defaults, get_company_skr
from erpnext_datev.utils.automatic_accounts import AUTOMATIC_ACCOUNTS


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
		skr: DF.Data | None
		temporary_against_account_number: DF.Data
	# end: auto-generated types

	def validate(self):
		if self.skr and not (len(self.skr) == 2 and self.skr.isdigit()):
			throw(_("SKR must have two digits"))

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

	@frappe.whitelist()
	def apply_standard_automatic_accounts(self):
		"""Overwrite the DATEV fields of the Accounts that the bundled table of SKR03 and SKR04 knows."""
		self.check_permission("write")
		frappe.has_permission("Account", "write", throw=True)

		if get_company_skr(self.client) not in AUTOMATIC_ACCOUNTS:
			throw(
				_("Standard automatic accounts are available only for the charts of accounts SKR03 and SKR04")
			)

		return apply_defaults(self.client)
