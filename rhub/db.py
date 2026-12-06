"""SQLite persistence layer: schema, CRUD, verification workflow, audit log."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

import pandas as pd

from . import config
from .normalize import (
    clean_text, extract_domain, normalize_company_name, normalize_industry,
    normalize_person_name, normalize_url, region_for_country, title_case_name,
)
from .scoring import company_quality, contact_quality
from .seniority import classify
from .validation import validate_email, validate_linkedin

SCHEMA = """
CREATE TABLE IF NOT EXISTS companies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    name_norm TEXT NOT NULL,
    domain TEXT DEFAULT '',
    website TEXT DEFAULT '',
    industry TEXT DEFAULT '',
    country TEXT DEFAULT '',
    region TEXT DEFAULT '',
    city TEXT DEFAULT '',
    employee_band TEXT DEFAULT '',
    linkedin_url TEXT DEFAULT '',
    description TEXT DEFAULT '',
    source_url TEXT DEFAULT '',
    source_type TEXT DEFAULT '',
    quality_score INTEGER DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_companies_domain ON companies(domain);
CREATE INDEX IF NOT EXISTS idx_companies_norm ON companies(name_norm);

CREATE TABLE IF NOT EXISTS contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER REFERENCES companies(id) ON DELETE SET NULL,
    first_name TEXT DEFAULT '',
    last_name TEXT DEFAULT '',
    name_norm TEXT DEFAULT '',
    designation TEXT DEFAULT '',
    seniority TEXT DEFAULT 'Unknown',
    function TEXT DEFAULT 'Unknown',
    is_decision_maker INTEGER DEFAULT 0,
    email TEXT DEFAULT '',
    email_status TEXT DEFAULT 'empty',
    email_flags TEXT DEFAULT '',
    phone TEXT DEFAULT '',
    linkedin_url TEXT DEFAULT '',
    source_url TEXT DEFAULT '',
    source_type TEXT DEFAULT '',
    verification_status TEXT DEFAULT 'Unverified Lead',
    verification_method TEXT DEFAULT '',
    verified_at TEXT DEFAULT '',
    verified_by TEXT DEFAULT '',
    quality_score INTEGER DEFAULT 0,
    notes TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_contacts_email ON contacts(email);
CREATE INDEX IF NOT EXISTS idx_contacts_company ON contacts(company_id);

CREATE TABLE IF NOT EXISTS dismissed_duplicates (
    entity TEXT NOT NULL, id_a INTEGER NOT NULL, id_b INTEGER NOT NULL,
    PRIMARY KEY (entity, id_a, id_b)
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    actor TEXT DEFAULT 'researcher',
    entity TEXT NOT NULL,
    entity_id INTEGER,
    action TEXT NOT NULL,
    details TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS imports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL, filename TEXT, rows_total INTEGER, companies_added INTEGER,
    contacts_added INTEGER, rows_skipped INTEGER, rows_flagged INTEGER
);
"""

COMPANY_FIELDS = ["name", "domain", "website", "industry", "country", "region", "city", "employee_band",
                  "linkedin_url", "description", "source_url", "source_type"]
CONTACT_FIELDS = ["company_id", "first_name", "last_name", "designation", "email", "phone", "linkedin_url",
                  "source_url", "source_type", "notes"]


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


@contextmanager
def connect(path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    p = Path(path or config.DB_PATH)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(p)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(path: Path | str | None = None) -> None:
    with connect(path) as c:
        c.executescript(SCHEMA)


def log(conn: sqlite3.Connection, entity: str, entity_id: int | None, action: str, details: str = "",
        actor: str = "researcher") -> None:
    conn.execute("INSERT INTO audit_log (ts, actor, entity, entity_id, action, details) VALUES (?,?,?,?,?,?)",
                 (now(), actor, entity, entity_id, action, details))


# ---------------------------------------------------------------------------
# Companies
# ---------------------------------------------------------------------------
def _prepare_company(data: dict[str, Any]) -> dict[str, Any]:
    d = {k: clean_text(data.get(k, "")) for k in COMPANY_FIELDS}
    d["name"] = d["name"]
    d["website"] = normalize_url(d["website"] or d["domain"])
    d["domain"] = extract_domain(d["domain"] or d["website"])
    d["industry"] = normalize_industry(d["industry"])
    d["region"] = d["region"] or region_for_country(d["country"])
    d["name_norm"] = normalize_company_name(d["name"])
    d["quality_score"] = company_quality(d)
    return d


def add_company(conn: sqlite3.Connection, data: dict[str, Any], actor: str = "researcher") -> int:
    d = _prepare_company(data)
    if not d["name"]:
        raise ValueError("Company name is required")
    ts = now()
    cols = COMPANY_FIELDS + ["name_norm", "quality_score", "created_at", "updated_at"]
    vals = [d[k] for k in COMPANY_FIELDS] + [d["name_norm"], d["quality_score"], ts, ts]
    cur = conn.execute(f"INSERT INTO companies ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", vals)
    log(conn, "company", cur.lastrowid, "create", d["name"], actor)
    return int(cur.lastrowid)


def update_company(conn: sqlite3.Connection, company_id: int, data: dict[str, Any], actor: str = "researcher") -> None:
    cur = conn.execute("SELECT * FROM companies WHERE id=?", (company_id,)).fetchone()
    if cur is None:
        raise KeyError(company_id)
    merged = {**dict(cur), **data}
    d = _prepare_company(merged)
    sets = COMPANY_FIELDS + ["name_norm", "quality_score"]
    conn.execute(f"UPDATE companies SET {','.join(k + '=?' for k in sets)}, updated_at=? WHERE id=?",
                 [d[k] for k in sets] + [now(), company_id])
    changed = [k for k in COMPANY_FIELDS if clean_text(cur[k]) != d[k]]
    log(conn, "company", company_id, "update", ", ".join(changed) or "no field changes", actor)


def delete_company(conn: sqlite3.Connection, company_id: int) -> None:
    conn.execute("DELETE FROM companies WHERE id=?", (company_id,))
    log(conn, "company", company_id, "delete")


def find_company(conn: sqlite3.Connection, name: str = "", domain: str = "") -> int | None:
    """Match an existing company by domain first, then by normalised name."""
    dom = extract_domain(domain)
    if dom:
        r = conn.execute("SELECT id FROM companies WHERE domain=? LIMIT 1", (dom,)).fetchone()
        if r:
            return int(r["id"])
    norm = normalize_company_name(name)
    if norm:
        r = conn.execute("SELECT id FROM companies WHERE name_norm=? LIMIT 1", (norm,)).fetchone()
        if r:
            return int(r["id"])
    return None


# ---------------------------------------------------------------------------
# Contacts
# ---------------------------------------------------------------------------
def _prepare_contact(conn: sqlite3.Connection, data: dict[str, Any]) -> dict[str, Any]:
    d = {k: clean_text(data.get(k, "")) for k in CONTACT_FIELDS}
    d["company_id"] = data.get("company_id") or None
    d["first_name"], d["last_name"] = title_case_name(d["first_name"]), title_case_name(d["last_name"])
    d["name_norm"] = normalize_person_name(d["first_name"], d["last_name"])
    des = classify(d["designation"])
    d["seniority"], d["function"], d["is_decision_maker"] = des.seniority, des.function, int(des.is_decision_maker)

    company_domain = ""
    if d["company_id"]:
        row = conn.execute("SELECT domain FROM companies WHERE id=?", (d["company_id"],)).fetchone()
        company_domain = row["domain"] if row else ""
    res = validate_email(d["email"], company_domain)
    d["email"], d["email_status"], d["email_flags"] = res.email, res.status, res.flags_text
    d["_company_domain"] = company_domain
    return d


def _finalise(d: dict[str, Any], existing: dict[str, Any] | None = None) -> dict[str, Any]:
    """Derive verification status + quality score. Never auto-promotes to Verified."""
    prev = (existing or {}).get("verification_status", config.STATUS_UNVERIFIED)
    email_changed = bool(existing) and clean_text(existing.get("email")) != d["email"]

    if d["email"] and d["email_status"] == "invalid":
        status = config.STATUS_INVALID
    elif prev == config.STATUS_VERIFIED and not email_changed:
        status = config.STATUS_VERIFIED
    elif prev == config.STATUS_VERIFIED and email_changed:
        status = config.STATUS_REVIEW            # evidence no longer matches the data
    elif d["email_status"] == "risky":
        status = config.STATUS_REVIEW
    else:
        status = config.STATUS_UNVERIFIED         # syntactically fine != verified
    d["verification_status"] = status
    d["quality_score"] = contact_quality({**d, "linkedin_valid": validate_linkedin(d.get("linkedin_url", ""))})
    return d


def add_contact(conn: sqlite3.Connection, data: dict[str, Any], actor: str = "researcher") -> int:
    d = _finalise(_prepare_contact(conn, data))
    if not (d["first_name"] or d["last_name"]):
        raise ValueError("Contact needs at least a first or last name")
    ts = now()
    cols = CONTACT_FIELDS + ["name_norm", "seniority", "function", "is_decision_maker", "email_status",
                             "email_flags", "verification_status", "quality_score", "created_at", "updated_at"]
    vals = [d[k] for k in CONTACT_FIELDS] + [d["name_norm"], d["seniority"], d["function"], d["is_decision_maker"],
                                            d["email_status"], d["email_flags"], d["verification_status"],
                                            d["quality_score"], ts, ts]
    cur = conn.execute(f"INSERT INTO contacts ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", vals)
    log(conn, "contact", cur.lastrowid, "create", f"{d['first_name']} {d['last_name']} [{d['verification_status']}]", actor)
    return int(cur.lastrowid)


def update_contact(conn: sqlite3.Connection, contact_id: int, data: dict[str, Any], actor: str = "researcher") -> None:
    row = conn.execute("SELECT * FROM contacts WHERE id=?", (contact_id,)).fetchone()
    if row is None:
        raise KeyError(contact_id)
    existing = dict(row)
    d = _finalise(_prepare_contact(conn, {**existing, **data}), existing)
    sets = CONTACT_FIELDS + ["name_norm", "seniority", "function", "is_decision_maker", "email_status",
                             "email_flags", "verification_status", "quality_score"]
    conn.execute(f"UPDATE contacts SET {','.join(k + '=?' for k in sets)}, updated_at=? WHERE id=?",
                 [d[k] for k in sets] + [now(), contact_id])
    changed = [k for k in CONTACT_FIELDS if clean_text(existing.get(k)) != clean_text(d[k])]
    log(conn, "contact", contact_id, "update", ", ".join(changed) or "re-validated", actor)


def delete_contact(conn: sqlite3.Connection, contact_id: int) -> None:
    conn.execute("DELETE FROM contacts WHERE id=?", (contact_id,))
    log(conn, "contact", contact_id, "delete")


def verification_blockers(contact: dict[str, Any], method: str, evidence_url: str) -> list[str]:
    """Reasons a contact cannot be promoted to Verified (empty list == allowed)."""
    problems = []
    if not clean_text(contact.get("email")):
        problems.append("no email recorded")
    if contact.get("email_status") not in {"valid", "risky"}:
        problems.append("email failed validation")
    if "role-based" in clean_text(contact.get("email_flags")):
        problems.append("role-based mailbox (not a named decision-maker)")
    if not contact.get("company_id"):
        problems.append("contact is not linked to a company")
    if method not in config.VERIFICATION_METHODS:
        problems.append("a verification method must be selected")
    if not clean_text(evidence_url) and not clean_text(contact.get("source_url")):
        problems.append("evidence/source URL is required")
    return problems


def mark_verified(conn: sqlite3.Connection, contact_id: int, method: str, evidence_url: str = "",
                  actor: str = "researcher") -> list[str]:
    row = conn.execute("SELECT * FROM contacts WHERE id=?", (contact_id,)).fetchone()
    if row is None:
        raise KeyError(contact_id)
    blockers = verification_blockers(dict(row), method, evidence_url)
    if blockers:
        return blockers
    src = clean_text(evidence_url) or row["source_url"]
    d = dict(row)
    d.update(verification_status=config.STATUS_VERIFIED, source_url=src)
    q = contact_quality({**d, "linkedin_valid": validate_linkedin(d.get("linkedin_url", ""))})
    conn.execute("""UPDATE contacts SET verification_status=?, verification_method=?, verified_at=?, verified_by=?,
                    source_url=?, quality_score=?, updated_at=? WHERE id=?""",
                 (config.STATUS_VERIFIED, method, now(), actor, src, q, now(), contact_id))
    log(conn, "contact", contact_id, "verify", f"{method} | {src}", actor)
    return []


def set_status(conn: sqlite3.Connection, contact_id: int, status: str, note: str = "") -> None:
    if status == config.STATUS_VERIFIED:
        raise ValueError("Use mark_verified() so evidence is recorded")
    conn.execute("UPDATE contacts SET verification_status=?, verification_method='', verified_at='', updated_at=? WHERE id=?",
                 (status, now(), contact_id))
    log(conn, "contact", contact_id, "status", f"{status} {note}".strip())


def revalidate_all(conn: sqlite3.Connection, check_mx: bool = False) -> dict[str, int]:
    """Re-run validation/classification across every contact. Returns counts by e-mail status."""
    counts: dict[str, int] = {}
    rows = conn.execute("SELECT c.*, co.domain AS company_domain FROM contacts c "
                        "LEFT JOIN companies co ON co.id=c.company_id").fetchall()
    for r in rows:
        existing = dict(r)
        res = validate_email(r["email"], r["company_domain"] or "", check_mx=check_mx)
        d = {**existing, "email_status": res.status, "email_flags": res.flags_text}
        des = classify(r["designation"])
        d.update(seniority=des.seniority, function=des.function, is_decision_maker=int(des.is_decision_maker))
        d = _finalise(d, existing)
        conn.execute("""UPDATE contacts SET email_status=?, email_flags=?, seniority=?, function=?, is_decision_maker=?,
                        verification_status=?, quality_score=? WHERE id=?""",
                     (d["email_status"], d["email_flags"], d["seniority"], d["function"], d["is_decision_maker"],
                      d["verification_status"], d["quality_score"], r["id"]))
        counts[res.status] = counts.get(res.status, 0) + 1
    log(conn, "system", None, "revalidate", str(counts))
    return counts


# ---------------------------------------------------------------------------
# Reads (DataFrames for UI / export)
# ---------------------------------------------------------------------------
def companies_df(conn: sqlite3.Connection) -> pd.DataFrame:
    df = pd.read_sql_query("""SELECT co.*, (SELECT COUNT(*) FROM contacts c WHERE c.company_id=co.id) AS contacts,
                             (SELECT COUNT(*) FROM contacts c WHERE c.company_id=co.id AND c.is_decision_maker=1) AS decision_makers
                             FROM companies co ORDER BY co.name""", conn)
    return df


def contacts_df(conn: sqlite3.Connection) -> pd.DataFrame:
    return pd.read_sql_query("""SELECT c.*, co.name AS company, co.domain AS company_domain, co.industry,
                               co.country, co.region, co.city
                               FROM contacts c LEFT JOIN companies co ON co.id=c.company_id
                               ORDER BY co.name, c.last_name""", conn)


def audit_df(conn: sqlite3.Connection, limit: int = 500) -> pd.DataFrame:
    return pd.read_sql_query("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", conn, params=(limit,))


def imports_df(conn: sqlite3.Connection) -> pd.DataFrame:
    return pd.read_sql_query("SELECT * FROM imports ORDER BY id DESC", conn)
