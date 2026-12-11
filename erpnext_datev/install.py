from frappe import N_
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from erpnext_datev.utils.automatic_account_defaults import apply_initial_defaults_to_all_companies


def after_install():
	make_custom_fields()
	apply_initial_defaults_to_all_companies()


def make_custom_fields():
	custom_fields = {
		"Party Account": [
			dict(
				fieldname="debtor_creditor_number",
				label=N_("Debtor/Creditor Number"),
				fieldtype="Data",
				insert_after="account",
				translatable=0,
			)
		],
		"Account": [
			dict(
				fieldname="datev_section",
				label=N_("DATEV"),
				fieldtype="Section Break",
				insert_after="include_in_gross",
				depends_on="eval:!doc.is_group",
			),
			dict(
				fieldname="datev_automatic_account",
				label=N_("Automatic Account"),
				fieldtype="Check",
				insert_after="datev_section",
				description=N_(
					"DATEV calculates the tax of each booking on this account. The DATEV export with against accounts uses this information."
				),
			),
			dict(
				fieldname="datev_tax_rate",
				label=N_("Tax Rate"),
				fieldtype="Percent",
				insert_after="datev_automatic_account",
				depends_on="eval:doc.datev_automatic_account",
				description=N_(
					"The tax rate that DATEV uses for this account. If the rate is set, the DATEV export can merge the net amount and the tax into one gross amount. Keep this empty if the rate is not fixed."
				),
			),
			dict(
				fieldname="datev_tax_account",
				label=N_("Tax Account"),
				fieldtype="Link",
				options="Account",
				insert_after="datev_tax_rate",
				depends_on="eval:doc.datev_automatic_account",
				link_filters='[["Account","company","=","eval:doc.company"],["Account","is_group","=",0]]',
				description=N_("The account that DATEV posts the calculated tax to."),
			),
		],
	}

	create_custom_fields(custom_fields)
