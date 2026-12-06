"""Central configuration and reference taxonomies."""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
EXPORT_DIR = BASE_DIR / "exports"
DB_PATH = Path(os.environ.get("RHUB_DB", DATA_DIR / "research.db"))

# ----- Verification model --------------------------------------------------
# A contact is NEVER auto-promoted to "Verified". Verification is an explicit
# researcher action that must record *how* and *from where*.
STATUS_VERIFIED = "Verified"
STATUS_UNVERIFIED = "Unverified Lead"
STATUS_REVIEW = "Needs Review"
STATUS_INVALID = "Invalid"
VERIFICATION_STATUSES = [STATUS_VERIFIED, STATUS_UNVERIFIED, STATUS_REVIEW, STATUS_INVALID]

VERIFICATION_METHODS = [
    "Manual check (company website)",
    "Manual check (public professional profile)",
    "Approved email-verification tool",
    "Press release / conference listing",
    "Direct confirmation (reply / call)",
]

SOURCE_TYPES = [
    "Company website",
    "Public professional profile",
    "Press release",
    "Conference / webinar speaker list",
    "Annual report / filing",
    "Industry directory",
    "Licensed database export",
    "Client-supplied list",
    "Synthetic demo data",
]

# ----- Taxonomies ----------------------------------------------------------
INDUSTRIES = [
    "Software & SaaS", "IT Services & Consulting", "Cybersecurity", "Artificial Intelligence & Data",
    "Banking & Financial Services", "Insurance", "Healthcare & Life Sciences", "Pharmaceuticals",
    "Manufacturing", "Automotive", "Logistics & Supply Chain", "Retail & E-commerce",
    "Telecommunications", "Energy & Utilities", "Media & Advertising", "Education & EdTech",
    "Real Estate & Construction", "Hospitality & Travel", "Professional Services", "Other",
]

INDUSTRY_SYNONYMS = {
    "saas": "Software & SaaS", "software": "Software & SaaS",
    "information technology": "IT Services & Consulting", "it services": "IT Services & Consulting",
    "consulting": "Professional Services", "infosec": "Cybersecurity", "security": "Cybersecurity",
    "ai": "Artificial Intelligence & Data", "analytics": "Artificial Intelligence & Data",
    "bfsi": "Banking & Financial Services", "banking": "Banking & Financial Services",
    "fintech": "Banking & Financial Services", "financial services": "Banking & Financial Services",
    "healthcare": "Healthcare & Life Sciences", "life sciences": "Healthcare & Life Sciences",
    "pharma": "Pharmaceuticals", "automobile": "Automotive", "logistics": "Logistics & Supply Chain",
    "supply chain": "Logistics & Supply Chain", "retail": "Retail & E-commerce",
    "e-commerce": "Retail & E-commerce", "ecommerce": "Retail & E-commerce",
    "telecom": "Telecommunications", "energy": "Energy & Utilities", "utilities": "Energy & Utilities",
    "media": "Media & Advertising", "advertising": "Media & Advertising", "marketing": "Media & Advertising",
    "education": "Education & EdTech", "edtech": "Education & EdTech",
    "real estate": "Real Estate & Construction", "construction": "Real Estate & Construction",
    "hospitality": "Hospitality & Travel", "travel": "Hospitality & Travel",
}

REGIONS = ["North America", "EMEA", "APAC", "LATAM", "Other"]

COUNTRY_TO_REGION = {
    "united states": "North America", "usa": "North America", "us": "North America", "canada": "North America",
    "united kingdom": "EMEA", "uk": "EMEA", "germany": "EMEA", "france": "EMEA", "netherlands": "EMEA",
    "spain": "EMEA", "italy": "EMEA", "sweden": "EMEA", "norway": "EMEA", "denmark": "EMEA",
    "finland": "EMEA", "ireland": "EMEA", "switzerland": "EMEA", "belgium": "EMEA", "poland": "EMEA",
    "austria": "EMEA", "united arab emirates": "EMEA", "uae": "EMEA", "saudi arabia": "EMEA",
    "south africa": "EMEA", "israel": "EMEA", "nigeria": "EMEA", "kenya": "EMEA", "egypt": "EMEA",
    "turkey": "EMEA",
    "india": "APAC", "singapore": "APAC", "australia": "APAC", "new zealand": "APAC", "japan": "APAC",
    "china": "APAC", "hong kong": "APAC", "south korea": "APAC", "malaysia": "APAC",
    "indonesia": "APAC", "philippines": "APAC", "thailand": "APAC", "vietnam": "APAC",
    "brazil": "LATAM", "mexico": "LATAM", "argentina": "LATAM", "chile": "LATAM",
    "colombia": "LATAM", "peru": "LATAM",
}

EMPLOYEE_BANDS = ["1-10", "11-50", "51-200", "201-500", "501-1000", "1001-5000", "5001-10000", "10000+"]

SENIORITY_ORDER = ["C-Level", "VP", "Director", "Head", "Manager", "Individual Contributor", "Unknown"]
DECISION_MAKER_LEVELS = {"C-Level", "VP", "Director", "Head"}

# Reserved/demo TLDs: ".example" is RFC 2606 reserved and used by the synthetic seed data.
DEMO_TLDS = {"example"}
INVALID_TLDS = {"test", "invalid", "localhost", "local"}
