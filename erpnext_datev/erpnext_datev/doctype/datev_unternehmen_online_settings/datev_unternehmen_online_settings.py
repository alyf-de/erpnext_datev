# Copyright (c) 2021, ALYF GmbH and contributors
# For license information, please see license.txt

import json

import frappe
from frappe import _
from frappe.core.doctype.communication.email import make as make_communication
from frappe.model.document import Document
from frappe.translate import print_language
from frappe.utils.data import evaluate_filters


class DATEVUnternehmenOnlineSettings(Document):
<<<<<<< HEAD
=======
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from erpnext_datev.erpnext_datev.doctype.datev_voucher_config.datev_voucher_config import (
			DATEVVoucherConfig,
		)

		datev_voucher_config: DF.Table[DATEVVoucherConfig]
		default_print_language: DF.Link | None
		enabled: DF.Check
		sender: DF.Link | None
	# end: auto-generated types

>>>>>>> 6235034 (feat(DATEV): filter voucher emails by document fields (#36))
	def validate(self):
		for voucher_config in self.datev_voucher_config:
			if not voucher_config.attach_print and not voucher_config.attach_files:
				frappe.throw(
					_("Please configure attachments for voucher type {}.").format(
						_(voucher_config.voucher_type)
					)
				)

			try:
				voucher_config.validate_filters()
			except Exception as e:
				frappe.clear_messages()
				frappe.throw(
					_("Row #{0}: invalid filters for <b>{1}</b>: {2}").format(
<<<<<<< HEAD
						voucher_config.idx, _(voucher_config.voucher_type), str(e)
=======
						voucher_config.idx, _(voucher_config.voucher_type), e
>>>>>>> 6235034 (feat(DATEV): filter voucher emails by document fields (#36))
					)
				)


def send(doc, method):
	settings = frappe.get_single("DATEV Unternehmen Online Settings")
	if not settings.enabled:
		return

	voucher_config = get_voucher_config(settings, doc)
	if not voucher_config:
		return

	attachments = []

	if voucher_config.attach_print:
		document_language = doc.language if hasattr(doc, "language") else None
		language = document_language or settings.default_print_language or frappe.db.get_default("lang")
		filename = attach_print(
			doc.doctype,
			doc.name,
			language,
			voucher_config.print_format,
		)
		attachments.append(filename)

	if voucher_config.attach_files:
		attachments.extend(get_attached_files(doc.doctype, doc.name))

	if not attachments:
		frappe.msgprint(
			# fmt: off
			_("{} was not sent to DATEV because no attachments have been found.").format(_(doc.doctype))
			# fmt: on
		)
		return

	make_communication(
		doctype=doc.doctype,
		name=doc.name,
		content=_("New {0} {1} sent by the ERPNext-DATEV integration.").format(_(doc.doctype), doc.name),
		subject=f"{_(doc.doctype)}: {doc.name}",
		sender=frappe.get_value("Email Account", settings.sender, "email_id"),
		recipients=[voucher_config.recipient],
		communication_medium="Email",
		send_email=True,
		attachments=attachments,
		communication_type="Automated Message",
	)


def attach_print(doctype, name, language, print_format):
	with print_language(language):
		data = frappe.get_print(doctype, name, print_format, as_pdf=True)

	if doctype == "Sales Invoice" and "eu_einvoice" in frappe.get_installed_apps():
		try:
			from eu_einvoice.european_e_invoice.custom.sales_invoice import attach_xml_to_pdf

			data = attach_xml_to_pdf(name, data)
		except Exception:
			msg = _("Failed to attach XML to Sales Invoice PDF for DATEV")
			frappe.log_error(title=msg, reference_doctype=doctype, reference_name=name)
			frappe.msgprint(msg, indicator="red", alert=True)

	file = frappe.new_doc("File")
	file.file_name = f"{name}.pdf"
	file.content = data
	file.attached_to_doctype = doctype
	file.attached_to_name = name
	file.is_private = 1
	file.save()

	return file.name


def get_voucher_config(settings: DATEVUnternehmenOnlineSettings, doc):
	"""Return the first voucher config for this DocType whose filters match the document."""
	for voucher_config in settings.get("datev_voucher_config", filters={"voucher_type": doc.doctype}):
		if voucher_config.filters:
			filters = json.loads(voucher_config.filters)
			if filters and not evaluate_filters(doc, filters):
				continue
		return voucher_config


def get_attached_files(doctype: str, docname: str):
	return frappe.get_all(
		"File",
		filters={
			"attached_to_doctype": doctype,
			"attached_to_name": docname,
		},
		pluck="name",
	)
