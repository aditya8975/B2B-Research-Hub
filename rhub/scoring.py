"""Data-quality scoring (0-100) and missing-field detection."""
from __future__ import annotations

from typing import Any

from .normalize import clean_text

COMPANY_WEIGHTS = {"domain": 20, "website": 10, "industry": 15, "country": 10, "city": 5,
                   "employee_band": 10, "linkedin_url": 10, "description": 5, "source_url": 10, "source_type": 5}

CONTACT_WEIGHTS = {"name": 10, "designation": 10, "company_id": 10, "email_ok": 25, "linkedin_valid": 10,
                   "phone": 5, "source_url": 15, "verified": 15}


def company_quality(c: dict[str, Any]) -> int:
    return sum(w for k, w in COMPANY_WEIGHTS.items() if clean_text(c.get(k)))


def contact_quality(c: dict[str, Any]) -> int:
    score = 0
    if clean_text(c.get("first_name")) and clean_text(c.get("last_name")):
        score += CONTACT_WEIGHTS["name"]
    if clean_text(c.get("designation")):
        score += CONTACT_WEIGHTS["designation"]
    if c.get("company_id"):
        score += CONTACT_WEIGHTS["company_id"]
    status = c.get("email_status")
    if status == "valid":
        score += CONTACT_WEIGHTS["email_ok"]
    elif status == "risky":
        score += CONTACT_WEIGHTS["email_ok"] // 2
    if c.get("linkedin_valid"):
        score += CONTACT_WEIGHTS["linkedin_valid"]
    if clean_text(c.get("phone")):
        score += CONTACT_WEIGHTS["phone"]
    if clean_text(c.get("source_url")):
        score += CONTACT_WEIGHTS["source_url"]
    if c.get("verification_status") == "Verified":
        score += CONTACT_WEIGHTS["verified"]
    return min(score, 100)


def missing_company_fields(c: dict[str, Any]) -> list[str]:
    required = ["domain", "industry", "country", "employee_band", "source_url"]
    return [k for k in required if not clean_text(c.get(k))]


def missing_contact_fields(c: dict[str, Any]) -> list[str]:
    out = []
    for k in ("first_name", "last_name", "designation", "email", "source_url"):
        if not clean_text(c.get(k)):
            out.append(k)
    if not c.get("company_id") or str(c.get("company_id")) in {"nan", "None"}:
        out.append("company")
    return out
