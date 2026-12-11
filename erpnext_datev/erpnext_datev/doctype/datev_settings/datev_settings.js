// Copyright (c) 2019, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.ui.form.on("DATEV Settings", {
	refresh: function (frm) {
		frm.add_custom_button(
			__("Show Report"),
			() => frappe.set_route("query-report", "DATEV"),
			"fa fa-table"
		);

		if (!frm.is_new()) {
			frm.add_custom_button(__("Apply Standard Automatic Accounts"), () =>
				frappe.confirm(
					__(
						"This overwrites the DATEV fields of all accounts of this company that are automatic accounts in the standard SKR03 or SKR04. Continue?"
					),
					() =>
						frm.call("apply_standard_automatic_accounts").then((r) =>
							frappe.show_alert({
								message: __("Updated {0} accounts", [r.message]),
								indicator: "green",
							})
						)
				)
			);
		}
	},
});
