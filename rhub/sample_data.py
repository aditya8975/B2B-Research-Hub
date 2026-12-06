"""Synthetic demo data. Every company, person and domain here is invented
(domains use the RFC 2606 reserved ``.example`` TLD) and tagged "Synthetic demo data".

The generator deliberately injects realistic dirt — duplicates, invalid and role-based
addresses, missing fields — so the hygiene tooling has something to find.
"""
from __future__ import annotations

import random
import sqlite3

from . import config, db
from .validation import PATTERNS

SYLL_A = ["zen", "quil", "alta", "novi", "brio", "kera", "luma", "vexa", "orbi", "tava", "mero", "sylo",
          "pira", "dyna", "kora", "velo", "nexa", "trina", "ambi", "fenra"]
SYLL_B = ["trivo", "base", "viro", "ctis", "nova", "scend", "lytic", "forge", "wave", "mind", "grid", "loop",
          "stack", "shift", "bridge", "pulse", "yard", "works", "labs", "core"]
SUFFIXES = ["Systems", "Technologies", "Solutions", "Group", "Networks", "Analytics", "Industries", "Partners"]
LEGAL = ["", "", "", " Inc.", " Ltd", " GmbH", " LLC", " Pvt Ltd"]

LOCATIONS = [
    ("United States", "Austin"), ("United States", "Boston"), ("United States", "Seattle"), ("Canada", "Toronto"),
    ("United Kingdom", "London"), ("Germany", "Berlin"), ("France", "Paris"), ("Netherlands", "Amsterdam"),
    ("United Arab Emirates", "Dubai"), ("South Africa", "Johannesburg"), ("India", "Pune"), ("India", "Bengaluru"),
    ("Singapore", "Singapore"), ("Australia", "Sydney"), ("Japan", "Tokyo"), ("Brazil", "São Paulo"),
    ("Mexico", "Mexico City"),
]

FIRST = ["Aarav", "Sofia", "Liam", "Mei", "Noah", "Priya", "Lucas", "Amara", "Ethan", "Yuki", "Olivia", "Rohan",
         "Hannah", "Mateo", "Fatima", "Daniel", "Ananya", "Jonas", "Chloe", "Kwame", "Isabella", "Arjun", "Emma",
         "Tariq", "Sara", "Diego", "Leila", "Marcus", "Nina", "Vikram"]
LAST = ["Sharma", "Garcia", "Müller", "Chen", "Johnson", "Patel", "Dubois", "Okafor", "Smith", "Tanaka",
        "Rossi", "Kapoor", "Schmidt", "Hernandez", "Khan", "Brown", "Iyer", "Larsen", "Martin", "Mensah",
        "Costa", "Verma", "Wilson", "Haddad", "Novak", "Silva", "Nasser", "Reid", "Petrov", "Rao"]

TITLES = [
    "Chief Executive Officer", "Chief Marketing Officer", "Chief Technology Officer", "Chief Information Security Officer",
    "Chief Financial Officer", "VP of Sales", "VP Marketing", "Vice President, Engineering", "VP of Operations",
    "Director of Demand Generation", "Director of IT Infrastructure", "Director of Procurement", "Director of Data Science",
    "Head of Digital Marketing", "Head of Cloud Platform", "Head of Supply Chain", "Head of Human Resources",
    "Senior Marketing Manager", "IT Manager", "Procurement Manager", "Sales Manager", "Data Analyst",
    "Software Engineer", "Marketing Executive", "Assistant Director Finance", "Customer Success Manager",
]


def _slug(s: str) -> str:
    return "".join(ch for ch in s.lower() if ch.isalnum())


def _local(first: str, last: str, pattern: str) -> str:
    f = _slug(first.encode("ascii", "ignore").decode() or first)
    l = _slug(last.encode("ascii", "ignore").decode() or last)
    return PATTERNS[pattern](f, l)


def seed(conn: sqlite3.Connection, n_companies: int = 60, seed_value: int = 7, verify_share: float = 0.3) -> dict[str, int]:
    rng = random.Random(seed_value)
    used: set[str] = set()
    companies: list[dict] = []
    while len(companies) < n_companies:
        base = rng.choice(SYLL_A) + rng.choice(SYLL_B)
        if base in used:
            continue
        used.add(base)
        name = f"{base.capitalize()} {rng.choice(SUFFIXES)}"
        country, city = rng.choice(LOCATIONS)
        companies.append(dict(
            name=name + rng.choice(LEGAL), domain=f"{base}.example", website=f"https://www.{base}.example",
            industry=rng.choice(config.INDUSTRIES[:-1]), country=country, city=city,
            employee_band=rng.choice(config.EMPLOYEE_BANDS),
            linkedin_url=f"https://www.linkedin.com/company/{base}",
            description=f"Fictional {name} — synthetic demo company.",
            source_url=f"https://www.{base}.example/about", source_type="Synthetic demo data"))

    # --- inject company-level dirt -----------------------------------------
    for c in rng.sample(companies, 8):                       # missing firmographics
        c["industry"], c["employee_band"] = "", ""
    for c in rng.sample(companies, 4):
        c["linkedin_url"], c["source_url"] = "", ""

    ids: list[tuple[int, dict]] = []
    for c in companies:
        ids.append((db.add_company(conn, c), c))
    # duplicate companies: same firm re-entered with a different spelling / legal suffix
    for _, c in rng.sample(ids, 4):
        dup = dict(c)
        dup["name"] = c["name"].split(" ")[0].upper() + " " + c["name"].split(" ")[1] + " Inc"
        dup["website"], dup["linkedin_url"] = "", ""
        db.add_company(conn, dup)

    # --- contacts ----------------------------------------------------------
    contact_ids: list[int] = []
    for cid, c in ids:
        pattern = rng.choice(list(PATTERNS)[:4])
        for _ in range(rng.randint(2, 6)):
            first, last = rng.choice(FIRST), rng.choice(LAST)
            title = rng.choice(TITLES)
            email = f"{_local(first, last, pattern)}@{c['domain']}"
            roll = rng.random()
            if roll < 0.06:
                email = email.replace("@", "@@", 1)                   # broken syntax
            elif roll < 0.11:
                email = rng.choice(["info", "sales", "contact", "hr"]) + "@" + c["domain"]   # role-based
            elif roll < 0.16:
                email = f"{_slug(first)}{_slug(last)}@gmail.com"      # personal mailbox
            elif roll < 0.20:
                email = f"{_slug(first)}.{_slug(last)}@gmial.com"     # typo domain
            elif roll < 0.28:
                email = ""                                            # missing
            if rng.random() < 0.05:
                title = ""
            li = f"https://www.linkedin.com/in/{_slug(first)}-{_slug(last)}-{rng.randint(100, 999)}" if rng.random() < 0.7 else ""
            contact_ids.append(db.add_contact(conn, dict(
                company_id=cid, first_name=first, last_name=last, designation=title, email=email,
                phone=f"+1-555-{rng.randint(100, 999)}-{rng.randint(1000, 9999)}" if rng.random() < 0.3 else "",
                linkedin_url=li, source_url=f"https://www.{c['domain']}/leadership" if rng.random() < 0.8 else "",
                source_type="Synthetic demo data")))

    # duplicate contacts (same person re-entered, e-mail casing / nickname differences)
    for cont_id in rng.sample(contact_ids, 6):
        r = dict(conn.execute("SELECT * FROM contacts WHERE id=?", (cont_id,)).fetchone())
        r["email"] = r["email"].upper() if rng.random() < 0.5 else ""
        r["first_name"] = r["first_name"].upper()
        db.add_contact(conn, r)

    # --- verify a share of clean contacts, with evidence --------------------
    verified = 0
    rows = conn.execute("SELECT id FROM contacts WHERE email_status='valid' AND source_url!='' ORDER BY id").fetchall()
    for r in rng.sample(rows, int(len(rows) * verify_share)):
        if not db.mark_verified(conn, r["id"], rng.choice(config.VERIFICATION_METHODS), actor="demo-seed"):
            verified += 1
    return {"companies": conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0],
            "contacts": conn.execute("SELECT COUNT(*) FROM contacts").fetchone()[0], "verified": verified}
