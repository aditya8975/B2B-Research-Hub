"""Text, domain and taxonomy normalisation helpers."""
from __future__ import annotations

import re
import unicodedata
from urllib.parse import urlparse

from . import config

LEGAL_SUFFIXES = {
    "inc", "incorporated", "llc", "ltd", "limited", "gmbh", "plc", "corp", "corporation", "co",
    "company", "pvt", "private", "sa", "ag", "bv", "nv", "srl", "pte", "llp", "lp", "pty", "oy", "ab",
    "as", "kg", "spa", "sas", "sarl", "holdings", "group",
}


def strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def clean_text(value) -> str:
    """Trim, collapse whitespace, return '' for None/NaN."""
    if value is None:
        return ""
    s = str(value)
    if s.lower() in {"nan", "none", "null", "n/a", "na", "-"}:
        return ""
    return re.sub(r"\s+", " ", s).strip()


def normalize_company_name(name: str) -> str:
    """Canonical key for matching companies: 'The Acme Corp., Inc.' -> 'acme'."""
    s = strip_accents(clean_text(name)).lower().replace("&", " and ")
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    tokens = [t for t in s.split() if t not in {"the"}]
    while len(tokens) > 1 and tokens[-1] in LEGAL_SUFFIXES:
        tokens.pop()
    return " ".join(tokens)


def normalize_person_name(first: str, last: str = "") -> str:
    s = strip_accents(f"{clean_text(first)} {clean_text(last)}").lower()
    s = re.sub(r"[^a-z\s]", " ", s)
    return " ".join(s.split())


def extract_domain(value: str) -> str:
    """'https://www.Acme.com/about' -> 'acme.com'. Accepts e-mails too."""
    v = clean_text(value).lower()
    if not v:
        return ""
    if "@" in v and "/" not in v:
        v = v.split("@", 1)[1]
    if "://" not in v:
        v = "//" + v
    host = urlparse(v).netloc.split(":")[0]
    host = host.removeprefix("www.")
    return host if "." in host else ""


def normalize_url(value: str) -> str:
    v = clean_text(value)
    if not v:
        return ""
    if not re.match(r"^https?://", v, re.I):
        v = "https://" + v
    return v.rstrip("/")


def normalize_industry(value: str) -> str:
    v = clean_text(value)
    if not v:
        return ""
    if v in config.INDUSTRIES:
        return v
    low = v.lower()
    if low in config.INDUSTRY_SYNONYMS:
        return config.INDUSTRY_SYNONYMS[low]
    for key, target in config.INDUSTRY_SYNONYMS.items():
        if key in low:
            return target
    return v  # keep researcher's own label rather than guessing


def region_for_country(country: str) -> str:
    c = clean_text(country).lower()
    if not c:
        return ""
    return config.COUNTRY_TO_REGION.get(c, "Other")


def title_case_name(value: str) -> str:
    v = clean_text(value)
    if not v:
        return ""
    if v.isupper() or v.islower():
        return " ".join(w.capitalize() for w in v.split(" "))
    return v
