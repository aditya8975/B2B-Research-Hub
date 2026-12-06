"""Duplicate detection (exact + fuzzy, with blocking) and record merging."""
from __future__ import annotations

import sqlite3
from collections import defaultdict
from difflib import SequenceMatcher
from itertools import combinations

import pandas as pd

from . import db
from .normalize import clean_text

FUZZY_COMPANY = 0.90
FUZZY_PERSON = 0.88


def _ratio(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b).ratio() if a and b else 0.0


def _dismissed(conn: sqlite3.Connection, entity: str) -> set[tuple[int, int]]:
    rows = conn.execute("SELECT id_a, id_b FROM dismissed_duplicates WHERE entity=?", (entity,)).fetchall()
    return {(r["id_a"], r["id_b"]) for r in rows}


def _pair(a: int, b: int) -> tuple[int, int]:
    return (a, b) if a < b else (b, a)


def find_company_duplicates(conn: sqlite3.Connection) -> pd.DataFrame:
    rows = [dict(r) for r in conn.execute("SELECT id,name,name_norm,domain,country FROM companies")]
    found: dict[tuple[int, int], dict] = {}

    def add(a, b, reason, score):
        key = _pair(a["id"], b["id"])
        if key not in found or score > found[key]["score"]:
            found[key] = {"id_a": key[0], "id_b": key[1],
                          "name_a": a["name"] if a["id"] == key[0] else b["name"],
                          "name_b": b["name"] if b["id"] == key[1] else a["name"],
                          "reason": reason, "score": round(score, 2)}

    by_domain = defaultdict(list)
    by_norm = defaultdict(list)
    for r in rows:
        if r["domain"]:
            by_domain[r["domain"]].append(r)
        if r["name_norm"]:
            by_norm[r["name_norm"]].append(r)
    for group in by_domain.values():
        for a, b in combinations(group, 2):
            add(a, b, "same domain", 1.0)
    for group in by_norm.values():
        for a, b in combinations(group, 2):
            add(a, b, "same normalised name", 0.98)

    # fuzzy pass, blocked on first two characters to keep it ~O(n * block)
    blocks = defaultdict(list)
    for r in rows:
        if len(r["name_norm"]) >= 3:
            blocks[r["name_norm"][:2]].append(r)
    for group in blocks.values():
        for a, b in combinations(group, 2):
            if _pair(a["id"], b["id"]) in found or a["name_norm"] == b["name_norm"]:
                continue
            s = _ratio(a["name_norm"], b["name_norm"])
            if s >= FUZZY_COMPANY and (not a["country"] or not b["country"] or a["country"] == b["country"]):
                add(a, b, "similar name", s)

    skip = _dismissed(conn, "company")
    out = [v for k, v in found.items() if k not in skip]
    return pd.DataFrame(out, columns=["id_a", "id_b", "name_a", "name_b", "reason", "score"]).sort_values(
        "score", ascending=False, ignore_index=True) if out else pd.DataFrame(
        columns=["id_a", "id_b", "name_a", "name_b", "reason", "score"])


def find_contact_duplicates(conn: sqlite3.Connection) -> pd.DataFrame:
    rows = [dict(r) for r in conn.execute(
        "SELECT id, first_name, last_name, name_norm, email, company_id, linkedin_url FROM contacts")]
    found: dict[tuple[int, int], dict] = {}

    def label(r):
        return f"{r['first_name']} {r['last_name']}".strip()

    def add(a, b, reason, score):
        key = _pair(a["id"], b["id"])
        if key not in found or score > found[key]["score"]:
            first, second = (a, b) if a["id"] == key[0] else (b, a)
            found[key] = {"id_a": key[0], "id_b": key[1], "name_a": label(first), "name_b": label(second),
                          "email_a": first["email"], "email_b": second["email"], "reason": reason, "score": round(score, 2)}

    by_email, by_li, by_company = defaultdict(list), defaultdict(list), defaultdict(list)
    for r in rows:
        if r["email"]:
            by_email[r["email"].lower()].append(r)
        if clean_text(r["linkedin_url"]):
            by_li[clean_text(r["linkedin_url"]).lower().rstrip("/")].append(r)
        by_company[r["company_id"]].append(r)
    for group in by_email.values():
        for a, b in combinations(group, 2):
            add(a, b, "same email", 1.0)
    for group in by_li.values():
        for a, b in combinations(group, 2):
            add(a, b, "same public profile URL", 0.99)
    for cid, group in by_company.items():
        if cid is None:
            continue
        for a, b in combinations(group, 2):
            if a["name_norm"] and a["name_norm"] == b["name_norm"]:
                add(a, b, "same person at same company", 0.97)
            else:
                s = _ratio(a["name_norm"], b["name_norm"])
                if s >= FUZZY_PERSON:
                    add(a, b, "similar name at same company", s)

    skip = _dismissed(conn, "contact")
    cols = ["id_a", "id_b", "name_a", "name_b", "email_a", "email_b", "reason", "score"]
    out = [v for k, v in found.items() if k not in skip]
    if not out:
        return pd.DataFrame(columns=cols)
    return pd.DataFrame(out, columns=cols).sort_values("score", ascending=False, ignore_index=True)


def dismiss(conn: sqlite3.Connection, entity: str, a: int, b: int) -> None:
    x, y = _pair(a, b)
    conn.execute("INSERT OR IGNORE INTO dismissed_duplicates VALUES (?,?,?)", (entity, x, y))
    db.log(conn, entity, x, "dismiss-duplicate", f"not a duplicate of #{y}")


def _fill_blank(keep: dict, drop: dict, fields: list[str]) -> dict:
    return {f: (keep[f] if clean_text(keep.get(f)) else drop.get(f, "")) for f in fields}


def merge_companies(conn: sqlite3.Connection, keep_id: int, drop_id: int) -> None:
    keep = dict(conn.execute("SELECT * FROM companies WHERE id=?", (keep_id,)).fetchone())
    drop = dict(conn.execute("SELECT * FROM companies WHERE id=?", (drop_id,)).fetchone())
    db.update_company(conn, keep_id, _fill_blank(keep, drop, db.COMPANY_FIELDS))
    conn.execute("UPDATE contacts SET company_id=? WHERE company_id=?", (keep_id, drop_id))
    conn.execute("DELETE FROM companies WHERE id=?", (drop_id,))
    db.log(conn, "company", keep_id, "merge", f"absorbed #{drop_id} ({drop['name']})")


def merge_contacts(conn: sqlite3.Connection, keep_id: int, drop_id: int) -> None:
    keep = dict(conn.execute("SELECT * FROM contacts WHERE id=?", (keep_id,)).fetchone())
    drop = dict(conn.execute("SELECT * FROM contacts WHERE id=?", (drop_id,)).fetchone())
    merged = _fill_blank(keep, drop, db.CONTACT_FIELDS)
    carry_evidence = (keep["verification_status"] != "Verified" and drop["verification_status"] == "Verified"
                      and merged["email"] == drop["email"])
    db.update_contact(conn, keep_id, merged)
    if carry_evidence:  # evidence travels with the e-mail it was collected for
        conn.execute("""UPDATE contacts SET verification_status='Verified', verification_method=?, verified_at=?,
                        verified_by=? WHERE id=?""",
                     (drop["verification_method"], drop["verified_at"], drop["verified_by"], keep_id))
    conn.execute("DELETE FROM contacts WHERE id=?", (drop_id,))
    db.log(conn, "contact", keep_id, "merge", f"absorbed #{drop_id} ({drop['first_name']} {drop['last_name']})")
