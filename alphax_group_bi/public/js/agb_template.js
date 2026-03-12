frappe.ui.form.on("AGB Template", {
    refresh(frm) {
        if (!frm.is_new()) {
            frm.add_custom_button(__("Load Example Map"), () => {
                frm.call("load_example_map").then(() => frm.reload_doc());
            });
            frm.add_custom_button(__("Import MAP From Attachment"), () => {
                frm.call("import_map_from_first_attachment").then(() => frm.reload_doc());
            });
            frm.add_custom_button(__("Build Default Columns"), () => {
                frm.call("build_default_columns").then(() => frm.reload_doc());
            });
            frm.add_custom_button(__("Clear Rows"), () => {
                frappe.confirm(__("Remove all row mappings?"), () => {
                    frm.call("clear_rows").then(() => frm.reload_doc());
                });
            });
        }
    }
});
