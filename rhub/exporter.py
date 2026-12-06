"""Export clean research databases to a formatted Excel workbook or CSV bundle."""
from __future__ import annotations

import io
import sqlite3
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from . import config, db, dedupe, hygiene, segmentation

FONT = "Arial"
HEADER_FILL = PatternFill("solid", start_color="1F3864")
HEADER_FONT = Font(name=FONT, bold=True, color="FFFFFF", size=10)
BODY_FONT = Font(name=FONT, size=10)
THIN = Side(style="thin", color="D9D9D9")

CONTACT_EXPORT_COLS = {
    "id": "ID", "company": "Company", "company_domain": "Company Domain", "industry": "Industry",
    "region": "Region", "country": "Country", "city": "City", "first_name": "First Name", "last_name": "Last Name",
    "designation": "Designation", "seniority": "Seniority", "function": "Function", "is_decision_maker": "Decision Maker",
    "email": "Email", "email_status": "Email Check", "email_flags": "Email Flags", "phone": "Phone",
    "linkedin_url": "Public Profile URL", "verification_status": "Verification Status",
    "verification_method": "Verification Method", "verified_at": "Verified At (UTC)", "source_type": "Source Type",
    "source_url": "Source URL", "quality_score": "Quality Score",
}
COMPANY_EXPORT_COLS = {
    "id": "ID", "name": "Company", "domain": "Domain", "website": "Website", "industry": "Industry",
    "region": "Region", "country": "Country", "city": "City", "employee_band": "Employees",
    "linkedin_url": "Company Profile URL", "contacts": "Contacts", "decision_makers": "Decision Makers",
    "source_type": "Source Type", "source_url": "Source URL", "quality_score": "Quality Score",
}
STATUS_FILL = {
    config.STATUS_VERIFIED: "C6EFCE", config.STATUS_UNVERIFIED: "FFF2CC",
    config.STATUS_REVIEW: "FCE4D6", config.STATUS_INVALID: "F8CBAD",
}


def _write_df(ws, df: pd.DataFrame, start_row: int = 1, table_name: str | None = None, widths: dict | None = None):
    for j, col in enumerate(df.columns, 1):
        c = ws.cell(row=start_row, column=j, value=str(col))
        c.font, c.fill = HEADER_FONT, HEADER_FILL
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for i, row in enumerate(df.itertuples(index=False), start_row + 1):
        for j, v in enumerate(row, 1):
            if pd.isna(v):
                v = None
            elif hasattr(v, "item"):
                v = v.item()
            c = ws.cell(row=i, column=j, value=v)
            c.font = BODY_FONT
            c.border = Border(bottom=THIN)
    n = len(df)
    for j, col in enumerate(df.columns, 1):
        sample = [len(str(col))] + [len(str(x)) for x in df.iloc[:200, j - 1].tolist()] if n else [len(str(col))]
        ws.column_dimensions[get_column_letter(j)].width = min(max(sample) + 3, 48)
    ws.row_dimensions[start_row].height = 30
    ws.freeze_panes = ws.cell(row=start_row + 1, column=1)
    if n and table_name:
        ref = f"A{start_row}:{get_column_letter(len(df.columns))}{start_row + n}"
        t = Table(displayName=table_name, ref=ref)
        t.tableStyleInfo = TableStyleInfo(name="TableStyleLight1", showRowStripes=True)
        ws.add_table(t)
    elif n:
        ws.auto_filter.ref = f"A{start_row}:{get_column_letter(len(df.columns))}{start_row + n}"


def _status_formatting(ws, col_letter: str, last_row: int):
    rng = f"{col_letter}2:{col_letter}{max(last_row, 2)}"
    for status, colour in STATUS_FILL.items():
        ws.conditional_formatting.add(
            rng, CellIsRule(operator="equal", formula=[f'"{status}"'], fill=PatternFill("solid", start_color=colour, end_color=colour)))


def _contacts_view(df: pd.DataFrame) -> pd.DataFrame:
    out = df.reindex(columns=list(CONTACT_EXPORT_COLS)).rename(columns=CONTACT_EXPORT_COLS)
    out["Decision Maker"] = out["Decision Maker"].map({1: "Yes", 0: "No"}).fillna("No")
    return out


def _summary_sheet(wb: Workbook, n_contacts: int, n_companies: int, source_note: str):
    ws = wb.active
    ws.title = "Summary"
    ws.sheet_view.showGridLines = False
    ws["B2"] = "B2B Research Database — Export"
    ws["B2"].font = Font(name=FONT, size=16, bold=True, color="1F3864")
    ws["B3"] = f"Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC · {source_note}"
    ws["B3"].font = Font(name=FONT, size=9, italic=True, color="595959")

    kpis = [
        ("Companies", "=COUNTA(Companies!B:B)-1"),
        ("Contacts", "=COUNTA(Contacts!A:A)-1"),
        ("Decision makers", '=COUNTIF(Contacts!M:M,"Yes")'),
        ("Verified contacts", '=COUNTIF(Contacts!S:S,"Verified")'),
        ("Unverified leads", '=COUNTIF(Contacts!S:S,"Unverified Lead")'),
        ("Needs review", '=COUNTIF(Contacts!S:S,"Needs Review")'),
        ("Invalid", '=COUNTIF(Contacts!S:S,"Invalid")'),
        ("Verified share", "=IF(C7=0,0,C9/C7)"),
        ("Average contact quality score", "=IFERROR(AVERAGE(Contacts!X:X),0)"),
    ]
    ws["B5"], ws["C5"] = "Metric", "Value"
    for c in (ws["B5"], ws["C5"]):
        c.font, c.fill = HEADER_FONT, HEADER_FILL
    for i, (label, formula) in enumerate(kpis, 6):
        ws.cell(row=i, column=2, value=label).font = BODY_FONT
        v = ws.cell(row=i, column=3, value=formula)
        v.font = Font(name=FONT, size=10, bold=True)
        v.alignment = Alignment(horizontal="right")
        v.number_format = "0.0%" if label == "Verified share" else ("0.0" if "Average" in label else "#,##0")
    ws["B17"] = "Legend & method"
    ws["B17"].font = Font(name=FONT, bold=True, size=11, color="1F3864")
    notes = [
        "Verified = a researcher recorded HOW and WHERE the contact was confirmed (see Verification Method / Source URL).",
        "Unverified Lead = syntactically plausible, not yet confirmed. Needs Review = risky/changed/incomplete. Invalid = failed checks.",
        "Only publicly available professional information is stored. No mailbox is contacted during validation.",
        "Quality Score (0-100) rewards completeness, email validity, evidence and verification.",
        "KPI cells are live formulas over the Contacts and Companies sheets.",
    ]
    for i, t in enumerate(notes, 18):
        ws.cell(row=i, column=2, value="• " + t).font = Font(name=FONT, size=9)
    ws.column_dimensions["A"].width = 3
    ws.column_dimensions["B"].width = 34
    ws.column_dimensions["C"].width = 16


def export_excel(conn: sqlite3.Connection, target: str | Path | io.BytesIO, include_unverified: bool = True,
                 contacts: pd.DataFrame | None = None, source_note: str = "full database") -> None:
    companies = db.companies_df(conn)
    all_contacts = db.contacts_df(conn) if contacts is None else contacts
    cdf = all_contacts if include_unverified else all_contacts[all_contacts["verification_status"] == config.STATUS_VERIFIED]

    wb = Workbook()
    _summary_sheet(wb, len(cdf), len(companies), source_note)

    ws = wb.create_sheet("Companies")
    comp_view = companies.reindex(columns=list(COMPANY_EXPORT_COLS)).rename(columns=COMPANY_EXPORT_COLS)
    _write_df(ws, comp_view, table_name="tblCompanies")

    ws = wb.create_sheet("Contacts")
    cv = _contacts_view(cdf)
    _write_df(ws, cv, table_name="tblContacts")
    _status_formatting(ws, "S", len(cv) + 1)

    sheets = [
        ("Verified", cdf[cdf["verification_status"] == config.STATUS_VERIFIED]),
        ("Unverified Leads", cdf[cdf["verification_status"] == config.STATUS_UNVERIFIED]),
        ("Needs Review", cdf[cdf["verification_status"].isin([config.STATUS_REVIEW, config.STATUS_INVALID])]),
    ]
    for name, frame in sheets:
        ws = wb.create_sheet(name)
        view = _contacts_view(frame)
        _write_df(ws, view, table_name="tbl" + name.replace(" ", ""))

    # audience splits
    for title, dim in (("Industry Split", "industry"), ("Region Split", "region"),
                       ("Designation Split", "seniority"), ("Function Split", "function")):
        ws = wb.create_sheet(title)
        sp = segmentation.split(cdf, dim).rename(columns={
            dim: dim.capitalize(), "contacts": "Contacts", "verified": "Verified", "verified_pct": "Verified %",
            "companies": "Companies"})
        _write_df(ws, sp)
    ws = wb.create_sheet("Industry x Region")
    ct = segmentation.crosstab(cdf, "industry", "region")
    if not ct.empty:
        ct = ct.reset_index().rename(columns={"industry": "Industry"})
        _write_df(ws, ct)

    ws = wb.create_sheet("Duplicates")
    dd = dedupe.find_contact_duplicates(conn)
    cd = dedupe.find_company_duplicates(conn)
    cd.insert(0, "type", "company")
    dd.insert(0, "type", "contact")
    _write_df(ws, pd.concat([cd, dd], ignore_index=True))

    ws = wb.create_sheet("Data Issues")
    _write_df(ws, hygiene.scan(conn))

    wb.calculation.fullCalcOnLoad = True
    wb.save(target)


def export_csv_zip(conn: sqlite3.Connection) -> bytes:
    """All main tables as CSV inside one zip (UTF-8 with BOM so Excel opens accents correctly)."""
    buf = io.BytesIO()
    contacts = db.contacts_df(conn)
    tables = {
        "companies.csv": db.companies_df(conn).reindex(columns=list(COMPANY_EXPORT_COLS)).rename(columns=COMPANY_EXPORT_COLS),
        "contacts_all.csv": _contacts_view(contacts),
        "contacts_verified.csv": _contacts_view(contacts[contacts["verification_status"] == config.STATUS_VERIFIED]),
        "contacts_unverified_leads.csv": _contacts_view(contacts[contacts["verification_status"] != config.STATUS_VERIFIED]),
        "data_issues.csv": hygiene.scan(conn),
    }
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, df in tables.items():
            z.writestr(name, df.to_csv(index=False, encoding="utf-8-sig"))
    return buf.getvalue()


def audience_csv(df: pd.DataFrame) -> bytes:
    return _contacts_view(df).to_csv(index=False).encode("utf-8-sig")
