from __future__ import annotations

import ast
import calendar
from datetime import date
from typing import Dict, List, Tuple

import frappe
from frappe import _
from frappe.utils import flt, getdate, scrub


def get_company_currency(company: str | None) -> str | None:
    if not company:
        return None
    return frappe.db.get_value("Company", company, "default_currency")


def get_group_companies(group_name: str | None) -> List[str]:
    if not group_name:
        return []
    return frappe.get_all("AGB Company Group Company", filters={"parent": group_name}, pluck="company")


def resolve_companies(filters: Dict) -> List[str]:
    companies = []
    if filters.get("company"):
        companies.append(filters.get("company"))

    raw_companies = filters.get("companies")
    if raw_companies:
        if isinstance(raw_companies, str):
            companies.extend([c.strip() for c in raw_companies.split(",") if c.strip()])
        elif isinstance(raw_companies, (list, tuple)):
            companies.extend([c for c in raw_companies if c])

    if filters.get("company_group"):
        companies.extend(get_group_companies(filters.get("company_group")))

    seen = []
    for company in companies:
        if company and company not in seen:
            seen.append(company)
    return seen


def get_periods(filters: Dict) -> List[Tuple[str, date, date]]:
    time_mode = filters.get("time_mode") or "Fiscal Year"
    periodicity = filters.get("periodicity") or "Monthly"

    if time_mode == "Fiscal Year":
        fy = filters.get("fiscal_year")
        if not fy:
            frappe.throw(_("Fiscal Year is required when Time Mode is Fiscal Year."))
        fy_start, fy_end = frappe.db.get_value("Fiscal Year", fy, ["year_start_date", "year_end_date"])
        start = getdate(fy_start)
        end = getdate(fy_end)
    else:
        start = getdate(filters.get("from_date"))
        end = getdate(filters.get("to_date"))
        if not start or not end:
            frappe.throw(_("From Date and To Date are required when Time Mode is Date Range."))

    if start > end:
        frappe.throw(_("From date cannot be later than To date."))

    if periodicity == "Total":
        return [("Total", start, end)]

    periods = []
    if periodicity == "Monthly":
        cursor = date(start.year, start.month, 1)
        while cursor <= end:
            last_day = calendar.monthrange(cursor.year, cursor.month)[1]
            pend = date(cursor.year, cursor.month, last_day)
            periods.append((cursor.strftime("%b %Y"), max(start, cursor), min(end, pend)))
            cursor = date(cursor.year + 1, 1, 1) if cursor.month == 12 else date(cursor.year, cursor.month + 1, 1)
        return [p for p in periods if p[1] <= p[2]]

    if periodicity == "Quarterly":
        cursor = date(start.year, ((start.month - 1) // 3) * 3 + 1, 1)
        while cursor <= end:
            quarter = ((cursor.month - 1) // 3) + 1
            end_month = quarter * 3
            last_day = calendar.monthrange(cursor.year, end_month)[1]
            pend = date(cursor.year, end_month, last_day)
            periods.append((f"Q{quarter} {cursor.year}", max(start, cursor), min(end, pend)))
            cursor = date(cursor.year + 1, 1, 1) if end_month == 12 else date(cursor.year, end_month + 1, 1)
        return [p for p in periods if p[1] <= p[2]]

    if periodicity == "Yearly":
        cursor = date(start.year, 1, 1)
        while cursor <= end:
            pend = date(cursor.year, 12, 31)
            periods.append((str(cursor.year), max(start, cursor), min(end, pend)))
            cursor = date(cursor.year + 1, 1, 1)
        return [p for p in periods if p[1] <= p[2]]

    frappe.throw(_("Unsupported periodicity: {0}").format(periodicity))


def get_dimension_filters(filters: Dict) -> Dict[str, tuple]:
    out = {}
    for source_key, gle_key in (
        ("cost_centers", "cost_center"),
        ("projects", "project"),
        ("finance_books", "finance_book"),
    ):
        vals = filters.get(source_key)
        if not vals:
            continue
        if isinstance(vals, str):
            parsed = tuple(v.strip() for v in vals.split(",") if v.strip())
        else:
            parsed = tuple(v for v in vals if v)
        if parsed:
            out[gle_key] = parsed
    return out


def get_dimension_field(filters: Dict) -> str | None:
    if (filters.get("show_by") or "Period") != "Dimension":
        return None
    return filters.get("dimension_fieldname") or "cost_center"


SAFE_BIN_OPS = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b if b else 0,
}
SAFE_UNARY_OPS = {
    ast.USub: lambda a: -a,
    ast.UAdd: lambda a: a,
}


def safe_eval_formula(expr: str, context: Dict[str, float]) -> float:
    def _eval(node):
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Num):
            return node.n
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            return flt(context.get(node.id, 0))
        if isinstance(node, ast.BinOp) and type(node.op) in SAFE_BIN_OPS:
            return SAFE_BIN_OPS[type(node.op)](_eval(node.left), _eval(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in SAFE_UNARY_OPS:
            return SAFE_UNARY_OPS[type(node.op)](_eval(node.operand))
        raise ValueError("Unsafe formula")
    return flt(_eval(ast.parse(expr, mode="eval")))


def get_accounts_in_group(group_name: str) -> List[str]:
    if not group_name or not frappe.db.exists("Account", group_name):
        return []
    lft, rgt = frappe.db.get_value("Account", group_name, ["lft", "rgt"])
    return frappe.get_all("Account", filters={"lft": (">=", lft), "rgt": ("<=", rgt), "is_group": 0}, pluck="name")


def dedupe(values: List[str]) -> List[str]:
    seen = set()
    out = []
    for value in values:
        if value and value not in seen:
            out.append(value)
            seen.add(value)
    return out


def resolve_row_mappings(row):
    mappings = []
    if getattr(row, "account", None):
        mappings.append({"kind": "account", "target": row.account, "sign": flt(getattr(row, "sign_factor", 1) or 1), "company": getattr(row, "company_override", None)})
    if getattr(row, "account_group", None):
        mappings.append({"kind": "group", "target": row.account_group, "sign": flt(getattr(row, "sign_factor", 1) or 1), "company": getattr(row, "company_override", None)})

    for child in getattr(row, "accounts", []) or []:
        mapping_type = getattr(child, "mapping_type", None) or "Account"
        if mapping_type == "Account Group" and getattr(child, "account_group", None):
            mappings.append({"kind": "group", "target": child.account_group, "sign": flt(getattr(child, "sign_factor", 1) or 1), "company": getattr(child, "company_override", None)})
        elif getattr(child, "account", None):
            mappings.append({"kind": "account", "target": child.account, "sign": flt(getattr(child, "sign_factor", 1) or 1), "company": getattr(child, "company_override", None)})
    return mappings


def _fallback_accounts_from_classification(classification: str) -> List[str]:
    if not classification:
        return []
    like_term = f"%{classification}%"
    return frappe.get_all(
        "Account",
        filters={"account_name": ("like", like_term), "is_group": 0},
        pluck="name",
        limit=300,
    )


def _get_gl_conditions(start_date, end_date, companies, account_names, row_company=None, extra_filters=None):
    conditions = ["posting_date between %(start)s and %(end)s", "is_cancelled = 0", "account in %(accounts)s"]
    params = {"start": start_date, "end": end_date, "accounts": tuple(account_names)}

    if companies:
        conditions.append("company in %(companies)s")
        params["companies"] = tuple(companies)

    if row_company:
        conditions.append("company = %(row_company)s")
        params["row_company"] = row_company

    for gle_key, values in (extra_filters or {}).items():
        conditions.append(f"`tabGL Entry`.`{gle_key}` in %({gle_key})s")
        params[gle_key] = values

    return conditions, params


def get_amount_for_accounts(start_date, end_date, companies, account_names, dimension_field=None, dimension_value=None, row_company=None, extra_filters=None):
    if not account_names:
        return 0.0

    conditions, params = _get_gl_conditions(start_date, end_date, companies, account_names, row_company=row_company, extra_filters=extra_filters)

    if dimension_field and frappe.get_meta("GL Entry").has_field(dimension_field):
        if dimension_value is None:
            conditions.append(f"ifnull(`tabGL Entry`.`{dimension_field}`, '') = ''")
        else:
            conditions.append(f"`tabGL Entry`.`{dimension_field}` = %(dimension_value)s")
            params["dimension_value"] = dimension_value

    sql = f"""
        select
            account,
            sum(credit - debit) as income_style,
            sum(debit - credit) as expense_style
        from `tabGL Entry`
        where {' and '.join(conditions)}
        group by account
    """
    rows = frappe.db.sql(sql, params, as_dict=True)
    total = 0.0
    for r in rows:
        root_type = frappe.db.get_value("Account", r.account, "root_type")
        total += flt(r.income_style if root_type == "Income" else r.expense_style)
    return total


def get_account_breakdown(start_date, end_date, companies, account_names, dimension_field=None, dimension_value=None, row_company=None, extra_filters=None):
    if not account_names:
        return []

    conditions, params = _get_gl_conditions(start_date, end_date, companies, account_names, row_company=row_company, extra_filters=extra_filters)

    if dimension_field and frappe.get_meta("GL Entry").has_field(dimension_field):
        if dimension_value is None:
            conditions.append(f"ifnull(`tabGL Entry`.`{dimension_field}`, '') = ''")
        else:
            conditions.append(f"`tabGL Entry`.`{dimension_field}` = %(dimension_value)s")
            params["dimension_value"] = dimension_value

    sql = f"""
        select
            account,
            company,
            sum(debit) as debit,
            sum(credit) as credit
        from `tabGL Entry`
        where {' and '.join(conditions)}
        group by account, company
        order by account, company
    """
    rows = frappe.db.sql(sql, params, as_dict=True)
    result = []
    for r in rows:
        root_type = frappe.db.get_value("Account", r.account, "root_type")
        amount = flt(r.credit - r.debit if root_type == "Income" else r.debit - r.credit)
        result.append({"account": r.account, "company": r.company, "amount": amount})
    return result


def get_row_amount(filters: Dict, row, start_date: date, end_date: date, companies: List[str], dimension_field: str | None = None, dimension_value: str | None = None) -> float:
    if row.row_type in ("Heading", "Spacer", "Formula", "Total"):
        return 0.0

    extra_filters = get_dimension_filters(filters)
    mappings = resolve_row_mappings(row)

    if not mappings and getattr(row, "classification", None):
        for account in _fallback_accounts_from_classification(row.classification):
            mappings.append({"kind": "account", "target": account, "sign": 1, "company": getattr(row, "company_override", None)})

    total = 0.0
    for mapping in mappings:
        account_names = [mapping["target"]] if mapping["kind"] == "account" else get_accounts_in_group(mapping["target"])
        amount = get_amount_for_accounts(
            start_date,
            end_date,
            companies,
            account_names,
            dimension_field=dimension_field,
            dimension_value=dimension_value,
            row_company=mapping.get("company"),
            extra_filters=extra_filters,
        )
        total += amount * flt(mapping.get("sign", 1))
    return total


def bucket_dimension_values(filters: Dict, companies: List[str]) -> List[str]:
    custom_values = filters.get("custom_dimension_values")
    if custom_values:
        if isinstance(custom_values, str):
            vals = [v.strip() for v in custom_values.split(",") if v.strip()]
        else:
            vals = [v for v in custom_values if v]
        return vals

    dimension_field = get_dimension_field(filters)
    if not dimension_field:
        return []

    if dimension_field == "company":
        return companies

    doctype_map = {
        "cost_center": "Cost Center",
        "project": "Project",
        "finance_book": "Finance Book",
        "department": "Department",
        "branch": "Branch",
    }
    if dimension_field in doctype_map and frappe.db.table_exists(f"tab{doctype_map[dimension_field]}"):
        return frappe.get_all(doctype_map[dimension_field], pluck="name", limit=100)
    if frappe.get_meta("GL Entry").has_field(dimension_field):
        rows = frappe.db.sql(f"select distinct `{dimension_field}` as value from `tabGL Entry` where ifnull(`{dimension_field}`, '') != '' order by `{dimension_field}`", as_dict=True)
        return [d.value for d in rows]
    return []


def _resolve_currency(filters: Dict, companies: List[str]) -> str | None:
    if filters.get("presentation_currency"):
        return filters.get("presentation_currency")
    if filters.get("company"):
        return get_company_currency(filters.get("company"))
    if filters.get("company_group"):
        return frappe.db.get_value("AGB Company Group", filters.get("company_group"), "reporting_currency")
    if companies:
        return get_company_currency(companies[0])
    return None


def build_report(filters: Dict) -> Dict:
    template_name = filters.get("template")
    if not template_name:
        frappe.throw(_("Template is required."))
    template = frappe.get_doc("AGB Template", template_name)

    companies = resolve_companies(filters)
    report_currency = _resolve_currency(filters, companies)

    show_by = filters.get("show_by") or "Period"
    dimension_field = get_dimension_field(filters)

    if show_by == "Period":
        buckets = get_periods(filters)
        labels = [b[0] for b in buckets]
    else:
        dimension_values = bucket_dimension_values(filters, companies) or ["(Unspecified)"]
        if dimension_values and "(Unspecified)" not in dimension_values:
            dimension_values = ["(Unspecified)"] + dimension_values
        buckets = [(v, None, None) for v in dimension_values]
        labels = [b[0] for b in buckets]

    columns = [{"label": _("Row"), "fieldname": "row_label", "fieldtype": "Data", "width": 340}]
    for label in labels:
        columns.append({"label": label, "fieldname": scrub(label), "fieldtype": "Currency", "width": 140, "options": report_currency})
    columns.append({"label": _("Total"), "fieldname": "total", "fieldtype": "Currency", "width": 140, "options": report_currency})

    data = []
    chart_labels = []
    chart_values = []
    computed_by_bucket = {label: {} for label in labels}

    for row in template.row_mappings:
        row_key = row.row_key or scrub(row.row_label)
        out = {"row_label": row.row_label}
        total = 0.0

        if row.row_type in ("Formula", "Total") and row.formula:
            for label in labels:
                amount = safe_eval_formula(row.formula, computed_by_bucket[label])
                computed_by_bucket[label][row_key] = amount
                out[scrub(label)] = amount
                total += flt(amount)
        elif row.row_type in ("Heading", "Spacer"):
            for label in labels:
                out[scrub(label)] = None
            out["total"] = None
        else:
            for label, start_date, end_date in buckets:
                if show_by == "Period":
                    amount = get_row_amount(filters, row, start_date, end_date, companies)
                else:
                    if filters.get("time_mode") == "Fiscal Year" and filters.get("fiscal_year"):
                        fy_start, fy_end = frappe.db.get_value("Fiscal Year", filters.get("fiscal_year"), ["year_start_date", "year_end_date"])
                        start_date, end_date = getdate(fy_start), getdate(fy_end)
                    else:
                        start_date, end_date = getdate(filters.get("from_date")), getdate(filters.get("to_date"))
                    amount = get_row_amount(filters, row, start_date, end_date, companies, dimension_field, None if label == "(Unspecified)" else label)

                computed_by_bucket[label][row_key] = amount
                out[scrub(label)] = amount
                total += flt(amount)

        out["total"] = total if row.row_type not in ("Heading", "Spacer") else None
        data.append(out)

        if row.row_type not in ("Heading", "Spacer"):
            chart_labels.append(row.row_label)
            chart_values.append(total)

    return {
        "columns": columns,
        "data": data,
        "message": _("Presentation Currency: {0}").format(report_currency or "-"),
        "chart": {
            "data": {"labels": chart_labels[:12], "datasets": [{"name": _("Total"), "values": chart_values[:12]}]},
            "type": "bar",
        },
    }


def build_row_breakdown(filters: Dict) -> Dict:
    template_name = filters.get("template")
    row_key = filters.get("row_key")
    row_label = filters.get("row_label")

    if not template_name:
        frappe.throw(_("Template is required."))
    if not (row_key or row_label):
        frappe.throw(_("Row Key or Row Label is required."))

    template = frappe.get_doc("AGB Template", template_name)
    row = None
    for d in template.row_mappings:
        if (row_key and d.row_key == row_key) or (row_label and d.row_label == row_label):
            row = d
            break
    if not row:
        frappe.throw(_("Requested row was not found in the template."))

    companies = resolve_companies(filters)
    if filters.get("time_mode") == "Fiscal Year":
        fy = filters.get("fiscal_year")
        fy_start, fy_end = frappe.db.get_value("Fiscal Year", fy, ["year_start_date", "year_end_date"])
        start_date, end_date = getdate(fy_start), getdate(fy_end)
    else:
        start_date, end_date = getdate(filters.get("from_date")), getdate(filters.get("to_date"))
        if not start_date or not end_date:
            frappe.throw(_("From Date and To Date are required when Time Mode is Date Range."))

    extra_filters = get_dimension_filters(filters)
    mappings = resolve_row_mappings(row)
    if not mappings and getattr(row, "classification", None):
        for account in _fallback_accounts_from_classification(row.classification):
            mappings.append({"kind": "account", "target": account, "sign": 1, "company": getattr(row, "company_override", None)})

    breakdown = []
    for mapping in mappings:
        account_names = [mapping["target"]] if mapping["kind"] == "account" else get_accounts_in_group(mapping["target"])
        parts = get_account_breakdown(
            start_date, end_date, companies, account_names,
            row_company=mapping.get("company"),
            extra_filters=extra_filters
        )
        for part in parts:
            part["amount"] = flt(part["amount"]) * flt(mapping.get("sign", 1))
            part["mapping_type"] = "Account" if mapping["kind"] == "account" else "Account Group"
            part["mapping_source"] = mapping["target"]
            breakdown.append(part)

    merged = {}
    for d in breakdown:
        key = (d["account"], d["company"])
        merged.setdefault(key, {"account": d["account"], "company": d["company"], "amount": 0})
        merged[key]["amount"] += flt(d["amount"])

    rows = sorted(merged.values(), key=lambda x: abs(x["amount"]), reverse=True)
    currency = _resolve_currency(filters, companies)
    columns = [
        {"label": _("Account"), "fieldname": "account", "fieldtype": "Link", "options": "Account", "width": 260},
        {"label": _("Company"), "fieldname": "company", "fieldtype": "Link", "options": "Company", "width": 200},
        {"label": _("Amount"), "fieldname": "amount", "fieldtype": "Currency", "options": currency, "width": 140},
    ]
    return {"columns": columns, "data": rows, "message": _("Breakdown for row: {0}").format(row.row_label)}


@frappe.whitelist()
def run_report(filters=None):
    if isinstance(filters, str):
        filters = frappe.parse_json(filters)
    return build_report(filters or {})


@frappe.whitelist()
def run_row_breakdown(filters=None):
    if isinstance(filters, str):
        filters = frappe.parse_json(filters)
    return build_row_breakdown(filters or {})
