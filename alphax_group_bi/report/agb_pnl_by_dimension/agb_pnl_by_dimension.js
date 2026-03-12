frappe.query_reports["AGB P&L by Dimension"] = {
    filters: [
        {fieldname: "template", label: __("Template"), fieldtype: "Link", options: "AGB Template", reqd: 1},
        {fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company"},
        {fieldname: "companies", label: __("Companies"), fieldtype: "MultiSelectList", get_data: txt => frappe.db.get_link_options("Company", txt)},
        {fieldname: "company_group", label: __("Company Group"), fieldtype: "Link", options: "AGB Company Group"},
        {fieldname: "time_mode", label: __("Time Mode"), fieldtype: "Select", options: ["Fiscal Year", "Date Range"], default: "Fiscal Year"},
        {fieldname: "fiscal_year", label: __("Fiscal Year"), fieldtype: "Link", options: "Fiscal Year"},
        {fieldname: "from_date", label: __("From Date"), fieldtype: "Date"},
        {fieldname: "to_date", label: __("To Date"), fieldtype: "Date"},
        {fieldname: "dimension_fieldname", label: __("Dimension / LOB Field"), fieldtype: "Select", options: ["department", "branch", "cost_center", "project", "company"], default: "department"},
        {fieldname: "custom_dimension_values", label: __("Explicit Dimension Values"), fieldtype: "Data", description: __("Comma-separated dimension values. Example: MSSP/MDR,GRC,Assessment")},
        {fieldname: "presentation_currency", label: __("Presentation Currency"), fieldtype: "Link", options: "Currency"}
    ]
}
