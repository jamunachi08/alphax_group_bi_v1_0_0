import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import scrub

from alphax_group_bi.utils.mapping import template_rows_from_sample, parse_map_file, build_rows_from_map_records


class AGBTemplate(Document):
    def validate(self):
        seen = set()
        for row in self.row_mappings or []:
            if not row.row_key:
                row.row_key = scrub(row.row_label or f"row_{row.idx}")
            if row.row_key in seen:
                frappe.throw(_("Duplicate row key: {0}").format(row.row_key))
            seen.add(row.row_key)

            if row.row_type == "Formula" and not (row.formula or "").strip():
                frappe.throw(_("Formula row '{0}' must contain a formula.").format(row.row_label))

            if row.row_type == "Account":
                has_primary = bool(row.account or row.account_group)
                has_child = bool(row.accounts)
                has_classification = bool((row.classification or "").strip())
                if not (has_primary or has_child or has_classification):
                    frappe.msgprint(_("Row {0}: add at least one account, account group, or MAP classification.").format(row.row_label), alert=True)

    @frappe.whitelist()
    def clear_rows(self):
        self.set("row_mappings", [])
        self.save()
        return True

    @frappe.whitelist()
    def load_example_map(self):
        self.set("row_mappings", [])
        for row in template_rows_from_sample():
            self.append("row_mappings", row)
        if not self.description:
            self.description = "Starter template loaded from bundled sample MAP workbook. Review formulas and mapping before production use."
        self.save()
        frappe.msgprint(_("Example MAP loaded successfully."))
        return True

    @frappe.whitelist()
    def build_default_columns(self):
        self.set("column_schema", [])
        defaults = [
            {"column_label": "Current Period", "time_bucket": "Current Period", "periodicity": "Monthly"},
            {"column_label": "Prior Period", "time_bucket": "Prior Period", "periodicity": "Monthly", "period_offset": -1},
            {"column_label": "YTD", "time_bucket": "YTD", "periodicity": "Yearly"}
        ]
        for row in defaults:
            self.append("column_schema", row)
        self.save()
        frappe.msgprint(_("Default columns created."))
        return True

    @frappe.whitelist()
    def import_map_from_first_attachment(self):
        files = frappe.get_all(
            "File",
            filters={"attached_to_doctype": self.doctype, "attached_to_name": self.name},
            fields=["name"],
            order_by="creation asc",
        )
        if not files:
            frappe.throw(_("Attach a CSV or XLSX file to this template first."))

        file_doc = frappe.get_doc("File", files[0].name)
        parsed = parse_map_file(file_doc)
        generated_rows = build_rows_from_map_records(parsed)

        self.set("row_mappings", [])
        for row in generated_rows:
            self.append("row_mappings", row)

        if not self.description:
            self.description = "Rows were generated from attached MAP. Review formulas and account links before go-live."
        self.save()
        frappe.msgprint(_("MAP imported successfully from the first attachment."))
        return True
