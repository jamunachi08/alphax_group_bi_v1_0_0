frappe.query_reports["AGB Row Breakdown"] = {
    filters: [
        {fieldname: "template", label: __("Template"), fieldtype: "Link", options: "AGB Template", reqd: 1},
        {fieldname: "row_key", label: __("Row Key"), fieldtype: "Data"},
        {fieldname: "row_label", label: __("Row Label"), fieldtype: "Data"},
        {fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company"},
        {fieldname: "companies", label: __("Companies"), fieldtype: "MultiSelectList", get_data: txt => frappe.db.get_link_options("Company", txt)},
        {fieldname: "company_group", label: __("Company Group"), fieldtype: "Link", options: "AGB Company Group"},
        {fieldname: "time_mode", label: __("Time Mode"), fieldtype: "Select", options: ["Fiscal Year", "Date Range"], default: "Fiscal Year"},
        {fieldname: "fiscal_year", label: __("Fiscal Year"), fieldtype: "Link", options: "Fiscal Year"},
        {fieldname: "from_date", label: __("From Date"), fieldtype: "Date"},
        {fieldname: "to_date", label: __("To Date"), fieldtype: "Date"},
        {fieldname: "presentation_currency", label: __("Presentation Currency"), fieldtype: "Link", options: "Currency"}
    ]
}
