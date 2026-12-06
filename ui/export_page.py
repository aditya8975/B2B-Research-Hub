import io

import streamlit as st

from rhub import db, exporter


def render():
    st.header("Export")
    st.caption("Clean research database as a formatted Excel workbook (summary KPIs are live formulas) or as CSV files.")
    verified_only = st.checkbox("Verified contacts only", value=False)

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Excel workbook")
        st.write("Sheets: Summary · Companies · Contacts · Verified · Unverified Leads · Needs Review · Industry/Region/"
                 "Designation/Function splits · Industry × Region · Duplicates · Data Issues")
        if st.button("Prepare workbook", type="primary"):
            buf = io.BytesIO()
            with db.connect() as conn:
                exporter.export_excel(conn, buf, include_unverified=not verified_only,
                                      source_note="verified only" if verified_only else "full database")
            st.session_state["xlsx"] = buf.getvalue()
        if "xlsx" in st.session_state:
            st.download_button("⬇️ Download .xlsx", st.session_state["xlsx"], "b2b_research_database.xlsx",
                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    with c2:
        st.subheader("CSV bundle")
        st.write("companies.csv · contacts_all.csv · contacts_verified.csv · contacts_unverified_leads.csv · data_issues.csv "
                 "(UTF-8, opens correctly in Excel and imports into Google Sheets).")
        if st.button("Prepare CSV bundle"):
            with db.connect() as conn:
                st.session_state["csvzip"] = exporter.export_csv_zip(conn)
        if "csvzip" in st.session_state:
            st.download_button("⬇️ Download .zip", st.session_state["csvzip"], "b2b_research_csv.zip", "application/zip")
    st.info("Google Sheets: File → Import → Upload the .xlsx or any CSV.")
