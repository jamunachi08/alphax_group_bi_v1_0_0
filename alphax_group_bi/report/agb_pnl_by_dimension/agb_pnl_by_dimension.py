from alphax_group_bi.api.report_engine import build_report

def execute(filters=None):
    filters = dict(filters or {})
    filters["show_by"] = "Dimension"
    if not filters.get("dimension_fieldname"):
        filters["dimension_fieldname"] = "department"
    payload = build_report(filters)
    return payload.get("columns", []), payload.get("data", []), payload.get("message"), payload.get("chart")
