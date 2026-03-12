from alphax_group_bi.api.report_engine import build_row_breakdown

def execute(filters=None):
    payload = build_row_breakdown(filters or {})
    return payload.get("columns", []), payload.get("data", []), payload.get("message")
