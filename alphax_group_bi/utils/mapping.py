from __future__ import annotations

import csv
import io
import json
import re
from typing import Dict, List, Tuple

import frappe


def _clean(v):
    if v is None:
        return ""
    return str(v).strip()


def read_sample_map() -> List[Dict]:
    path = frappe.get_app_path("alphax_group_bi", "alphax_group_bi", "sample_maps", "example_map.csv")
    with open(path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def template_rows_from_sample() -> List[Dict]:
    data_path = frappe.get_app_path("alphax_group_bi", "alphax_group_bi", "sample_maps", "example_map.json")
    with open(data_path, "r", encoding="utf-8") as f:
        payload = json.load(f)
    return payload.get("rows", [])


def _detect_header_from_worksheet(ws) -> Tuple[List[str], int]:
    best_score = -1
    best_header = None
    best_row_idx = 1
    expected_tokens = {
        "chart of account", "account", "classification", "p&l classification",
        "pl classification", "row label", "label"
    }

    for idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
        values = [_clean(v) for v in row]
        joined = " | ".join(values).lower()
        score = sum(1 for token in expected_tokens if token in joined)
        non_empty = sum(1 for v in values if v)
        score += min(non_empty, 10) * 0.05
        if score > best_score:
            best_score = score
            best_header = values
            best_row_idx = idx
    return best_header or [], best_row_idx


def _normalize_headers(headers: List[str]) -> List[str]:
    used = {}
    out = []
    for i, raw in enumerate(headers, start=1):
        key = _clean(raw) or f"col_{i}"
        if key in used:
            used[key] += 1
            key = f"{key}_{used[key]}"
        else:
            used[key] = 1
        out.append(key)
    return out


def parse_map_file(file_doc) -> List[Dict]:
    ext = (file_doc.file_name or "").lower().rsplit(".", 1)[-1]
    if ext == "csv":
        content = file_doc.get_content()
        if isinstance(content, bytes):
            content = content.decode("utf-8")
        return list(csv.DictReader(io.StringIO(content)))

    if ext in {"xlsx", "xlsm", "xltx", "xltm"}:
        try:
            import openpyxl
        except Exception:
            frappe.throw("openpyxl is required on the server to parse Excel uploads.")
        wb = openpyxl.load_workbook(file_doc.get_full_path(), data_only=True)
        preferred = "MAP" if "MAP" in wb.sheetnames else wb.sheetnames[0]
        ws = wb[preferred]
        header_row, header_idx = _detect_header_from_worksheet(ws)
        headers = _normalize_headers(header_row)
        rows = []
        for row in ws.iter_rows(min_row=header_idx + 1, values_only=True):
            values = [_clean(v) for v in row]
            if not any(values):
                continue
            rows.append({headers[i] if i < len(headers) else f"col_{i+1}": values[i] for i in range(len(values))})
        return rows

    frappe.throw("Only CSV and XLSX files are supported for MAP import.")


def guess_account_code(text: str) -> str:
    text = _clean(text)
    m = re.match(r"^(\d[\d-]*)\s", text)
    if m:
        return m.group(1).replace("-", "")
    m = re.match(r"^(\d{5,})$", text)
    if m:
        return m.group(1)
    return ""


def build_rows_from_map_records(records: List[Dict]) -> List[Dict]:
    classifications = {}
    for row in records:
        account_text = (
            row.get("Chart of account") or row.get("Chart of Account") or
            row.get("account") or row.get("Account") or row.get("col_2")
        )
        classification = (
            row.get("P&L Classification") or row.get("P&L classification") or
            row.get("Classification") or row.get("classification") or row.get("col_3")
        )
        classification = _clean(classification)
        if not classification:
            continue
        bucket = classifications.setdefault(classification, {"accounts": []})
        code = guess_account_code(account_text or "")
        if code:
            bucket["accounts"].append(code)

    rows = []

    def keyify(label):
        return frappe.scrub(label).replace("__", "_").strip("_")

    def add_heading(label):
        rows.append({"row_key": keyify(label), "row_label": label, "row_type": "Heading", "sign_factor": 1})

    def add_account(label):
        codes = classifications.get(label, {}).get("accounts", [])
        child = [{"mapping_type": "Account", "account": c, "sign_factor": 1} for c in codes]
        rows.append({
            "row_key": keyify(label),
            "row_label": label,
            "row_type": "Account",
            "classification": label,
            "sign_factor": 1,
            "accounts": child,
        })

    def add_formula(label, formula):
        rows.append({"row_key": keyify(label), "row_label": label, "row_type": "Formula", "formula": formula, "sign_factor": 1})

    add_account("Revenue")
    rows.append({"row_key": "spacer_1", "row_label": "", "row_type": "Spacer"})
    add_account("Cost of revenue for service and solutions")
    add_account("Total Employee Cost")
    add_formula("Gross Income GP", "revenue - cost_of_revenue_for_service_and_solutions - total_employee_cost")
    rows.append({"row_key": "spacer_2", "row_label": "", "row_type": "Spacer"})
    add_heading("Administration Cost")
    for label in [
        "Rent",
        "Utilities",
        "Hotels / Accommodation and Travel Expenses",
        "Repairs / Maintenance and other services",
        "Bank Charges",
        "Government related",
        "Marketing Expenses",
        "Subscriptions & Server Hosting",
        "Kitchen / Stationary / Computer and other supplies",
    ]:
        add_account(label)
    add_formula(
        "Total Administration Cost",
        "rent + utilities + hotels_accommodation_and_travel_expenses + repairs_maintenance_and_other_services + bank_charges + government_related + marketing_expenses + subscriptions_server_hosting + kitchen_stationary_computer_and_other_supplies",
    )
    rows.append({"row_key": "spacer_3", "row_label": "", "row_type": "Spacer"})
    add_heading("G&A Professional and Consultancy Services")
    for label in ["Consultation and Audit Fee", "Management Fee"]:
        add_account(label)
    add_formula("Total G&A Professional and Consultancy Services", "consultation_and_audit_fee + management_fee")
    rows.append({"row_key": "spacer_4", "row_label": "", "row_type": "Spacer"})
    add_formula("EBITDA", "gross_income_gp - total_administration_cost - total_g_a_professional_and_consultancy_services")
    for label in [
        "Depreciation And Amortization",
        "Zakat and Other Charges",
        "Commission For LG",
        "Finance Interest",
        "Commission for Financing",
        "Bad debt Expenses",
    ]:
        add_account(label)
    add_formula(
        "Total Depreciation / ZAKAT and Finance Cost",
        "depreciation_and_amortization + zakat_and_other_charges + commission_for_lg + finance_interest + commission_for_financing + bad_debt_expenses",
    )
    add_formula("Total Cost", "cost_of_revenue_for_service_and_solutions + total_employee_cost + total_administration_cost + total_g_a_professional_and_consultancy_services + total_depreciation_zakat_and_finance_cost")
    add_formula("Net Operating Income ( before Allocation )", "revenue - total_cost")
    add_account("GMO allocations")
    add_account("Sales & Marketing allocations")
    add_formula("Allocation Cost", "gmo_allocations + sales_marketing_allocations")
    add_formula("Net Income", "net_operating_income_before_allocation - allocation_cost")
    return rows
