from rhub import config, db, dedupe, hygiene, importer, segmentation
import pandas as pd


def _company(conn, name="Acme Corp", domain="acme.com", **kw):
    return db.add_company(conn, dict(name=name, website=f"https://{domain}", industry="SaaS", country="India",
                                     employee_band="51-200", source_url="https://acme.com/about", **kw))


def test_company_normalised_on_save(conn):
    cid = _company(conn)
    r = dict(conn.execute("SELECT * FROM companies WHERE id=?", (cid,)).fetchone())
    assert r["domain"] == "acme.com" and r["industry"] == "Software & SaaS" and r["region"] == "APAC"
    assert r["quality_score"] > 50


def test_contact_never_auto_verified(conn):
    cid = _company(conn)
    k = db.add_contact(conn, dict(company_id=cid, first_name="jane", last_name="DOE", designation="VP of Marketing",
                                  email="Jane.Doe@acme.com", source_url="https://acme.com/team"))
    r = conn.execute("SELECT * FROM contacts WHERE id=?", (k,)).fetchone()
    assert r["verification_status"] == config.STATUS_UNVERIFIED
    assert (r["first_name"], r["last_name"], r["email"]) == ("Jane", "Doe", "jane.doe@acme.com")
    assert r["seniority"] == "VP" and r["is_decision_maker"] == 1


def test_verification_requires_method_and_evidence(conn):
    cid = _company(conn)
    k = db.add_contact(conn, dict(company_id=cid, first_name="Jane", last_name="Doe", email="jane@acme.com"))
    assert db.mark_verified(conn, k, "", "")                       # blocked: no method, no evidence
    assert not db.mark_verified(conn, k, config.VERIFICATION_METHODS[0], "https://acme.com/team")
    r = conn.execute("SELECT * FROM contacts WHERE id=?", (k,)).fetchone()
    assert r["verification_status"] == "Verified" and r["verified_at"] and r["source_url"]


def test_role_based_and_invalid_cannot_be_verified(conn):
    cid = _company(conn)
    role = db.add_contact(conn, dict(company_id=cid, first_name="Info", last_name="Desk", email="info@acme.com",
                                     source_url="https://acme.com"))
    bad = db.add_contact(conn, dict(company_id=cid, first_name="Bad", last_name="Mail", email="bad@@acme.com",
                                    source_url="https://acme.com"))
    assert db.mark_verified(conn, role, config.VERIFICATION_METHODS[0])
    assert db.mark_verified(conn, bad, config.VERIFICATION_METHODS[0])
    assert conn.execute("SELECT verification_status FROM contacts WHERE id=?", (bad,)).fetchone()[0] == "Invalid"


def test_changing_email_drops_verified_status(conn):
    cid = _company(conn)
    k = db.add_contact(conn, dict(company_id=cid, first_name="Jane", last_name="Doe", email="jane@acme.com",
                                  source_url="https://acme.com"))
    db.mark_verified(conn, k, config.VERIFICATION_METHODS[0])
    db.update_contact(conn, k, {"phone": "+1 555 123 4567"})
    assert conn.execute("SELECT verification_status FROM contacts WHERE id=?", (k,)).fetchone()[0] == "Verified"
    db.update_contact(conn, k, {"email": "j.doe@acme.com"})
    assert conn.execute("SELECT verification_status FROM contacts WHERE id=?", (k,)).fetchone()[0] == "Needs Review"


def test_company_duplicates_and_merge(conn):
    a = _company(conn, "Acme Corp", "acme.com")
    b = db.add_company(conn, dict(name="ACME Corporation Inc", website="https://acme.com"))
    c = db.add_company(conn, dict(name="Zephyr Labs", website="https://zephyr.io"))
    d = dedupe.find_company_duplicates(conn)
    assert len(d) == 1 and {d.iloc[0].id_a, d.iloc[0].id_b} == {a, b}
    k = db.add_contact(conn, dict(company_id=b, first_name="A", last_name="B"))
    dedupe.merge_companies(conn, a, b)
    assert conn.execute("SELECT company_id FROM contacts WHERE id=?", (k,)).fetchone()[0] == a
    assert conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0] == 2 and c


def test_contact_duplicates_and_dismiss(conn):
    cid = _company(conn)
    a = db.add_contact(conn, dict(company_id=cid, first_name="Jane", last_name="Doe", email="jane@acme.com"))
    b = db.add_contact(conn, dict(company_id=cid, first_name="JANE", last_name="Doe", email="JANE@acme.com"))
    d = dedupe.find_contact_duplicates(conn)
    assert len(d) == 1 and d.iloc[0].reason == "same email"
    dedupe.dismiss(conn, "contact", a, b)
    assert dedupe.find_contact_duplicates(conn).empty


def test_merge_keeps_verification_evidence(conn):
    cid = _company(conn)
    a = db.add_contact(conn, dict(company_id=cid, first_name="Jane", last_name="Doe"))
    b = db.add_contact(conn, dict(company_id=cid, first_name="Jane", last_name="Doe", email="jane@acme.com",
                                  source_url="https://acme.com/team"))
    db.mark_verified(conn, b, config.VERIFICATION_METHODS[0])
    dedupe.merge_contacts(conn, a, b)
    r = conn.execute("SELECT * FROM contacts WHERE id=?", (a,)).fetchone()
    assert r["email"] == "jane@acme.com" and r["verification_status"] == "Verified" and r["verification_method"]


def test_import_maps_columns_and_skips_dupes(conn):
    df = pd.DataFrame({"Organization": ["Acme Corp", "Acme Corp", "Zephyr"], "Job Title": ["CTO", "CTO", "Head of IT"],
                       "First Name": ["Jane", "Jane", "Sam"], "Last Name": ["Doe", "Doe", "Lee"],
                       "Work Email": ["jane@acme.com", "jane@acme.com", "sam@zephyr.io"],
                       "Website": ["acme.com", "acme.com", "zephyr.io"]})
    m = importer.suggest_mapping(list(df.columns))
    assert m["Organization"] == "company" and m["Work Email"] == "email" and m["Job Title"] == "designation"
    rep = importer.import_dataframe(conn, df, m)
    assert (rep.companies_added, rep.contacts_added, rep.rows_skipped) == (2, 2, 1)
    assert conn.execute("SELECT COUNT(*) FROM imports").fetchone()[0] == 1


def test_hygiene_and_segments(conn):
    cid = _company(conn)
    db.add_company(conn, dict(name="Empty Co"))
    db.add_contact(conn, dict(company_id=cid, first_name="Jane", last_name="Doe", designation="CEO", email="jane@acme.com"))
    db.add_contact(conn, dict(company_id=cid, first_name="Bob", last_name="X", designation="Analyst", email="bob@@acme.com"))
    issues = hygiene.scan(conn)
    assert "Invalid email" in set(issues.issue) and "No contacts" in set(issues.issue)
    cont = db.contacts_df(conn)
    sp = segmentation.split(cont, "seniority")
    assert sp.set_index("seniority").loc["C-Level", "contacts"] == 1
    aud = segmentation.build_audience(cont, decision_makers_only=True)
    assert len(aud) == 1
