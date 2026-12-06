# 🔎 B2B Research Hub

A company & decision-maker **research database** with built-in data hygiene: search and organise companies, record
decision-makers by designation, validate emails, flag missing information, find duplicates, segment audiences and
export clean Excel/CSV deliverables — with an explicit, auditable line between **verified contacts** and **unverified leads**.

**Stack:** Python 3.10+ · SQLite · pandas · Streamlit · openpyxl · Altair · pytest  (Excel / Google Sheets compatible output)

```bash
pip install -r requirements.txt
python cli.py seed --reset      # load 60+ synthetic companies (deliberately messy)
streamlit run app.py            # open http://localhost:8501
```
Or click **Load demo data** on the dashboard of an empty database. A pre-built output is in `exports/sample_export.xlsx`.

---
---
![images](demo/b2b.PNG)
---
---
![images](demo/b2b2.PNG)
---
---
![images](demo/b2b3.PNG)
---
---
![images](demo/b2b4.PNG)
---
---
![images](demo/b2b5.PNG)
---
---
![images](demo/b2b6.PNG)
---
## What it does

| Capability | Where | How |
|---|---|---|
| Search & organise companies by industry/location | **Companies** | Filters on industry, region, country, text, "has decision-maker"; domain/URL/industry/region auto-normalised on save |
| Company profiles & website info | **Companies → Profile** | Domain, website, firmographics, source, quality score, linked contacts |
| Decision-makers by designation | **Contacts** | Titles parsed into **seniority** (C-Level / VP / Director / Head / Manager / IC), **function** (13 areas) and a decision-maker flag. "Assistant Director" ≠ Director |
| Public professional contact info | **Contacts** | Business email, phone, public profile URL, source URL + source type captured for every record |
| Validate emails, flag missing info | **Contacts · Hygiene** | Syntax (RFC-style), role-based (`info@`), disposable, free-mailbox, domain-typo suggestions (`gmial.com`), company-domain mismatch, optional MX lookup |
| Duplicate companies & contacts | **Hygiene → Duplicates** | Exact (domain, normalised name, email, profile URL) + fuzzy (blocked `SequenceMatcher`) · side-by-side **merge** that fills blanks, re-links contacts, keeps verification evidence |
| Segmentation | **Segments** | Industry / region / country / seniority / function splits, cross-tab heatmaps, audience builder with quality threshold |
| Export | **Export / CLI** | Formatted Excel (13 sheets, live KPI formulas, conditional formatting) + CSV bundle |
| Verified vs unverified | everywhere | See below |
| Import from other tools | **Import** | CSV/Excel with automatic column mapping (works with typical Lusha / ZoomInfo / Sales Navigator / Cognism export headers you are licensed to hold) |
| Accountability | **Audit Log** | Every create/update/verify/merge/import is logged |

## The verification model (the important design decision)

```
 new / imported / edited ──►  Unverified Lead   (syntactically fine, not confirmed)
                         ├─►  Needs Review      (risky mailbox, or e-mail changed after verification)
                         └─►  Invalid           (failed checks)

 Unverified Lead ──[researcher picks a method + provides evidence URL]──►  Verified
```

* The system **never auto-promotes** a record to *Verified*.
* Promotion is blocked unless: email is valid, not role-based, contact is linked to a company, a **method** is chosen and
  **evidence/source URL** exists. Method, timestamp and actor are stored.
* Editing the email of a verified contact drops it to *Needs Review* (the evidence no longer matches the data).
* Email-pattern inference (`first.last@domain`) produces **candidate leads only** and is labelled as such.

## Data-quality score (0-100)
Contacts: name 10 · designation 10 · company link 10 · email 25 (half for "risky") · public profile 10 · phone 5 · source URL 15 · verified 15.
Companies: domain 20 · industry 15 · website/size/profile/source 10 each · country 10 · city/notes/source type 5 each.

## Architecture

```
app.py                Streamlit shell (sidebar navigation)
ui/                   one module per page
rhub/
  config.py           taxonomies: industries, regions, statuses, source types
  db.py               SQLite schema, CRUD, verification workflow, audit log
  validation.py       email / URL / phone checks, pattern inference
  seniority.py        designation → seniority, function, decision-maker
  normalize.py        company-name, domain, industry, region normalisation
  dedupe.py           exact + fuzzy duplicate detection, merge
  hygiene.py          issue scan across all records
  scoring.py          quality scoring
  segmentation.py     splits, cross-tabs, audience builder
  importer.py         column auto-mapping + import pipeline
  exporter.py         Excel/CSV export
  sample_data.py      synthetic data generator (invented firms, .example domains)
cli.py                init · seed · import · validate · dedupe · hygiene · stats · export · serve
tests/                33 pytest tests (validation, classification, DB rules, dedupe/merge, import, export)
```

## CLI
```bash
python cli.py import data/sample_import.csv     # messy sample: duplicates, bad emails, mixed headers
python cli.py validate --mx                     # re-validate all contacts, include DNS MX check
python cli.py dedupe  | hygiene | stats
python cli.py export --csv                      # exports/research_database_<timestamp>.xlsx (+ .zip of CSVs)
```

## Tests
```bash
pip install -r requirements-dev.txt && python -m pytest -q
```

## Ethics & compliance
* Stores **publicly available professional information** only; each record carries a source URL and source type.
* **No scraping**, no bypassing of platform terms. The Import page is for your own research or lists from tools you are licensed to use.
* Validation never contacts a mailbox; mailbox-level verification is done with an approved tool and *recorded*, not simulated.
* Honour opt-outs and applicable law (GDPR/UK-GDPR, CAN-SPAM, India's DPDP Act) before any outreach.
* All demo data is **synthetic** (invented companies, `.example` domains per RFC 2606).

## Known limitations / roadmap
* Single-user SQLite (swap to Postgres + auth for teams) · fuzzy matching uses `difflib` (optional `rapidfuzz` upgrade)
* MX check proves a domain accepts mail, not that a mailbox exists
* Ideas: Google Sheets sync (gspread), bulk verification-tool API adapter, enrichment-source connectors, role-based access
