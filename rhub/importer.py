"""Import contact/company lists from CSV or Excel with automatic column mapping.

Use only data you are licensed or permitted to use (public sources, your own research,
or exports from tools you hold a licence for). Imported rows enter as *Unverified Lead*.
"""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from typing import BinaryIO

import pandas as pd

from . import db
from .normalize import clean_text, extract_domain

FIELD_SYNONYMS: dict[str, list[str]] = {
    "company": ["company", "company name", "organisation", "organization", "account", "account name", "employer"],
    "website": ["website", "company website", "company url", "url", "web"],
    "domain": ["domain", "company domain", "email domain"],
    "industry": ["industry", "sector", "vertical", "company industry"],
    "country": ["country", "company country", "hq country", "location country"],
    "city": ["city", "company city", "hq city", "location"],
    "employee_band": ["employees", "employee count", "company size", "headcount", "size", "employee band"],
    "company_linkedin": ["company linkedin", "company linkedin url", "organization linkedin"],
    "first_name": ["first name", "firstname", "given name", "first"],
    "last_name": ["last name", "lastname", "surname", "family name", "last"],
    "full_name": ["name", "full name", "contact name", "person"],
    "designation": ["designation", "job title", "title", "position", "role"],
    "email": ["email", "email address", "work email", "business email", "e-mail"],
    "phone": ["phone", "direct phone", "mobile", "phone number", "work phone"],
    "linkedin_url": ["linkedin", "linkedin url", "person linkedin url", "profile url", "linkedin profile"],
    "source_url": ["source", "source url", "evidence", "reference url"],
}


def _key(s: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", str(s).lower().replace("_", " ")).strip()


def suggest_mapping(columns: list[str]) -> dict[str, str]:
    """Map file column -> internal field using exact then substring synonym matches."""
    mapping: dict[str, str] = {}
    used: set[str] = set()
    norm = {c: _key(c) for c in columns}
    for fld, syns in FIELD_SYNONYMS.items():
        for col, n in norm.items():
            if col not in mapping and n in syns and fld not in used:
                mapping[col] = fld
                used.add(fld)
                break
    return mapping


def read_table(file: BinaryIO | str, filename: str = "") -> pd.DataFrame:
    name = (filename or getattr(file, "name", str(file))).lower()
    if name.endswith((".xlsx", ".xlsm", ".xls")):
        df = pd.read_excel(file, dtype=str)
    else:
        try:
            df = pd.read_csv(file, dtype=str, keep_default_na=False)
        except UnicodeDecodeError:
            if hasattr(file, "seek"):
                file.seek(0)
            df = pd.read_csv(file, dtype=str, keep_default_na=False, encoding="latin-1")
    df.columns = [str(c).strip() for c in df.columns]
    return df.dropna(how="all")


@dataclass
class ImportReport:
    rows_total: int = 0
    companies_added: int = 0
    contacts_added: int = 0
    rows_skipped: int = 0
    rows_flagged: int = 0
    messages: list[str] = field(default_factory=list)


def import_dataframe(conn: sqlite3.Connection, df: pd.DataFrame, mapping: dict[str, str],
                     source_type: str = "Licensed database export", filename: str = "upload") -> ImportReport:
    rep = ImportReport(rows_total=len(df))
    inv = {v: k for k, v in mapping.items()}          # internal field -> file column

    def get(row, fld):
        col = inv.get(fld)
        return clean_text(row[col]) if col and col in row else ""

    for i, row in df.iterrows():
        first, last = get(row, "first_name"), get(row, "last_name")
        if not (first or last) and get(row, "full_name"):
            parts = get(row, "full_name").split()
            first, last = parts[0], " ".join(parts[1:])
        company_name = get(row, "company")
        if not company_name and not (first or last):
            rep.rows_skipped += 1
            rep.messages.append(f"row {i + 2}: empty row skipped")
            continue

        domain = get(row, "domain") or extract_domain(get(row, "website")) or extract_domain(get(row, "email"))
        cid = None
        if company_name:
            cid = db.find_company(conn, company_name, domain)
            if cid is None:
                cid = db.add_company(conn, dict(
                    name=company_name, domain=domain, website=get(row, "website"), industry=get(row, "industry"),
                    country=get(row, "country"), city=get(row, "city"), employee_band=get(row, "employee_band"),
                    linkedin_url=get(row, "company_linkedin"), source_type=source_type,
                    source_url=get(row, "source_url")))
                rep.companies_added += 1

        if first or last:
            email = get(row, "email").lower()
            if email and conn.execute("SELECT 1 FROM contacts WHERE email=?", (email,)).fetchone():
                rep.rows_skipped += 1
                rep.messages.append(f"row {i + 2}: {email} already exists — skipped")
                continue
            cont_id = db.add_contact(conn, dict(
                company_id=cid, first_name=first, last_name=last, designation=get(row, "designation"),
                email=email, phone=get(row, "phone"), linkedin_url=get(row, "linkedin_url"),
                source_url=get(row, "source_url"), source_type=source_type))
            rep.contacts_added += 1
            st = conn.execute("SELECT verification_status FROM contacts WHERE id=?", (cont_id,)).fetchone()[0]
            if st in ("Invalid", "Needs Review"):
                rep.rows_flagged += 1

    conn.execute("INSERT INTO imports (ts, filename, rows_total, companies_added, contacts_added, rows_skipped, rows_flagged) "
                 "VALUES (?,?,?,?,?,?,?)", (db.now(), filename, rep.rows_total, rep.companies_added,
                                            rep.contacts_added, rep.rows_skipped, rep.rows_flagged))
    db.log(conn, "import", None, "import", f"{filename}: +{rep.companies_added} companies, +{rep.contacts_added} contacts")
    return rep
