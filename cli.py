#!/usr/bin/env python3
"""Command-line interface for B2B Research Hub.

  python cli.py init                 create the database
  python cli.py seed [--companies N] load synthetic demo data
  python cli.py import FILE          import a CSV/Excel list (auto column mapping)
  python cli.py validate [--mx]      re-validate every contact (optionally check MX records)
  python cli.py dedupe               list duplicate companies / contacts
  python cli.py hygiene              data-quality issue summary
  python cli.py stats                database overview
  python cli.py export [--out FILE]  write the Excel workbook (+ --csv for a CSV zip)
  python cli.py serve                launch the Streamlit app
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from rhub import config, db, dedupe, exporter, hygiene, importer, sample_data, segmentation


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="B2B Research Hub CLI")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    s = sub.add_parser("seed"); s.add_argument("--companies", type=int, default=60); s.add_argument("--reset", action="store_true")
    i = sub.add_parser("import"); i.add_argument("file"); i.add_argument("--source-type", default="Licensed database export")
    v = sub.add_parser("validate"); v.add_argument("--mx", action="store_true", help="also check domain MX records (network)")
    sub.add_parser("dedupe"); sub.add_parser("hygiene"); sub.add_parser("stats")
    e = sub.add_parser("export"); e.add_argument("--out"); e.add_argument("--csv", action="store_true")
    e.add_argument("--verified-only", action="store_true")
    sub.add_parser("serve")
    a = ap.parse_args(argv)

    if a.cmd == "serve":
        return subprocess.call([sys.executable, "-m", "streamlit", "run", str(config.BASE_DIR / "app.py")])

    if a.cmd == "seed" and a.reset and config.DB_PATH.exists():
        config.DB_PATH.unlink()
    db.init_db()

    with db.connect() as conn:
        if a.cmd == "init":
            print(f"Database ready at {config.DB_PATH}")
        elif a.cmd == "seed":
            print("Seeded:", sample_data.seed(conn, a.companies))
        elif a.cmd == "import":
            df = importer.read_table(a.file, Path(a.file).name)
            mapping = importer.suggest_mapping(list(df.columns))
            print("Column mapping:", mapping)
            rep = importer.import_dataframe(conn, df, mapping, a.source_type, Path(a.file).name)
            print(f"rows={rep.rows_total} +companies={rep.companies_added} +contacts={rep.contacts_added} "
                  f"skipped={rep.rows_skipped} flagged={rep.rows_flagged}")
            for m in rep.messages[:20]:
                print("  ", m)
        elif a.cmd == "validate":
            print("E-mail status counts:", db.revalidate_all(conn, check_mx=a.mx))
        elif a.cmd == "dedupe":
            print("Company duplicates:\n", dedupe.find_company_duplicates(conn).to_string(index=False))
            print("\nContact duplicates:\n", dedupe.find_contact_duplicates(conn).to_string(index=False))
        elif a.cmd == "hygiene":
            h = hygiene.scan(conn)
            print(h.groupby(["severity", "issue"]).size().to_string() if not h.empty else "No issues found")
        elif a.cmd == "stats":
            c = db.contacts_df(conn)
            print(f"companies={conn.execute('SELECT COUNT(*) FROM companies').fetchone()[0]} contacts={len(c)} "
                  f"decision_makers={int(c.is_decision_maker.sum())}")
            print(c.verification_status.value_counts().to_string())
            print(segmentation.split(c, "region").to_string(index=False))
        elif a.cmd == "export":
            config.EXPORT_DIR.mkdir(exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M")
            out = Path(a.out or config.EXPORT_DIR / f"research_database_{stamp}.xlsx")
            exporter.export_excel(conn, out, include_unverified=not a.verified_only)
            print("Wrote", out)
            if a.csv:
                zpath = out.with_suffix(".zip")
                zpath.write_bytes(exporter.export_csv_zip(conn))
                print("Wrote", zpath)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
