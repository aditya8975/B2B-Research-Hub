"""Data-hygiene scan: one tidy issue table across companies and contacts."""
from __future__ import annotations

import sqlite3

import pandas as pd

from . import db
from .scoring import missing_company_fields, missing_contact_fields

ISSUE_COLS = ["entity", "id", "label", "severity", "issue", "detail"]


def scan(conn: sqlite3.Connection) -> pd.DataFrame:
    issues: list[dict] = []
    comp = db.companies_df(conn)
    cont = db.contacts_df(conn)

    for r in comp.to_dict("records"):
        for f in missing_company_fields(r):
            issues.append(dict(entity="company", id=r["id"], label=r["name"], severity="Medium",
                               issue="Incomplete record", detail=f"missing {f}"))
        if r["contacts"] == 0:
            issues.append(dict(entity="company", id=r["id"], label=r["name"], severity="Low",
                               issue="No contacts", detail="company has no contacts yet"))
        elif r["decision_makers"] == 0:
            issues.append(dict(entity="company", id=r["id"], label=r["name"], severity="Medium",
                               issue="No decision-maker", detail="contacts exist but none is VP/Director/Head/C-level"))

    for r in cont.to_dict("records"):
        label = f"{r['first_name']} {r['last_name']}".strip()
        for f in missing_contact_fields(r):
            sev = "High" if f in {"email", "company"} else "Medium"
            issues.append(dict(entity="contact", id=r["id"], label=label, severity=sev,
                               issue="Incomplete record", detail=f"missing {f}"))
        if r["email_status"] == "invalid":
            issues.append(dict(entity="contact", id=r["id"], label=label, severity="High",
                               issue="Invalid email", detail=r["email_flags"] or "invalid"))
        elif r["email_status"] == "risky":
            issues.append(dict(entity="contact", id=r["id"], label=label, severity="Medium",
                               issue="Risky email", detail=r["email_flags"]))
        if r["verification_status"] == "Verified" and not (r["source_url"] or "").strip():
            issues.append(dict(entity="contact", id=r["id"], label=label, severity="High",
                               issue="Verified without evidence", detail="no source URL"))

    if not issues:
        return pd.DataFrame(columns=ISSUE_COLS)
    df = pd.DataFrame(issues, columns=ISSUE_COLS)
    order = {"High": 0, "Medium": 1, "Low": 2}
    return df.sort_values(by="severity", key=lambda s: s.map(order), kind="stable", ignore_index=True)
