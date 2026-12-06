import io

from openpyxl import load_workbook

from rhub import db, exporter, sample_data


def test_excel_export_structure(conn):
    sample_data.seed(conn, n_companies=15, seed_value=3)
    buf = io.BytesIO()
    exporter.export_excel(conn, buf)
    wb = load_workbook(io.BytesIO(buf.getvalue()))
    for name in ["Summary", "Companies", "Contacts", "Verified", "Unverified Leads", "Needs Review",
                 "Industry Split", "Region Split", "Designation Split", "Duplicates", "Data Issues"]:
        assert name in wb.sheetnames
    assert wb["Contacts"].max_row - 1 == len(db.contacts_df(conn))
    assert str(wb["Summary"]["C7"].value).startswith("=COUNTA")


def test_verified_only_and_csv(conn):
    sample_data.seed(conn, n_companies=15, seed_value=3)
    buf = io.BytesIO()
    exporter.export_excel(conn, buf, include_unverified=False)
    ws = load_workbook(io.BytesIO(buf.getvalue()))["Contacts"]
    statuses = {ws.cell(r, 19).value for r in range(2, ws.max_row + 1)}
    assert statuses <= {"Verified"}
    import zipfile
    z = zipfile.ZipFile(io.BytesIO(exporter.export_csv_zip(conn)))
    assert {"companies.csv", "contacts_all.csv", "contacts_verified.csv"} <= set(z.namelist())


def test_seed_is_deterministic(tmp_path):
    counts = []
    for i in range(2):
        p = tmp_path / f"s{i}.db"
        db.init_db(p)
        with db.connect(p) as c:
            counts.append(sample_data.seed(c, 12, seed_value=5))
    assert counts[0] == counts[1]
