from erpnext_datev.install import make_custom_fields
from erpnext_datev.utils.automatic_account_defaults import apply_initial_defaults_to_all_companies


def execute():
	"""Add the DATEV fields to Account and fill them for Companies with SKR03 or SKR04."""
	make_custom_fields()
	apply_initial_defaults_to_all_companies()
