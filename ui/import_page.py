import pandas as pd
import streamlit as st

from rhub import config, db, importer


def render():
    st.header("Import a list")
    st.caption("Upload a CSV/Excel file from your own research or a tool you are licensed to use. "
               "Rows are matched to existing companies, validated, de-duplicated by email and stored as **Unverified Leads**.")

    template = pd.DataFrame([{
        "Company": "Acme Analytics", "Website": "https://www.acme-analytics.example", "Industry": "Software & SaaS",
        "Country": "United States", "City": "Austin", "Employees": "201-500", "First Name": "Jane", "Last Name": "Doe",
        "Job Title": "VP of Marketing", "Email": "jane.doe@acme-analytics.example", "Phone": "",
        "LinkedIn": "https://www.linkedin.com/in/jane-doe-example", "Source URL": "https://www.acme-analytics.example/team"}])
    st.download_button("⬇️ Download CSV template", template.to_csv(index=False), "import_template.csv", "text/csv")

    up = st.file_uploader("CSV or Excel", type=["csv", "xlsx", "xls"])
    if not up:
        return
    try:
        df = importer.read_table(up, up.name)
    except Exception as e:  # pragma: no cover - UI guard
        st.error(f"Could not read the file: {e}")
        return
    st.write(f"**{len(df)} rows · {len(df.columns)} columns**")
    st.dataframe(df.head(10), width="stretch", hide_index=True)

    auto = importer.suggest_mapping(list(df.columns))
    inv = {v: k for k, v in auto.items()}
    st.subheader("Column mapping")
    cols = ["— skip —"] + list(df.columns)
    mapping: dict[str, str] = {}
    grid = st.columns(3)
    for i, fld in enumerate(importer.FIELD_SYNONYMS):
        default = inv.get(fld)
        idx = cols.index(default) if default in cols else 0
        pick = grid[i % 3].selectbox(fld.replace("_", " ").title(), cols, index=idx, key=f"map_{fld}")
        if pick != "— skip —":
            mapping[pick] = fld
    source_type = st.selectbox("Source type for these rows", config.SOURCE_TYPES, index=config.SOURCE_TYPES.index("Licensed database export"))

    needs = {"company", "first_name", "full_name"} & set(mapping.values())
    if not needs:
        st.warning("Map at least a company or a contact-name column.")
    if st.button("Run import", type="primary", disabled=not needs):
        with db.connect() as conn:
            rep = importer.import_dataframe(conn, df, mapping, source_type, up.name)
        st.success(f"Imported: +{rep.companies_added} companies, +{rep.contacts_added} contacts · "
                   f"{rep.rows_skipped} skipped · {rep.rows_flagged} flagged for review")
        if rep.messages:
            with st.expander(f"Skipped / notes ({len(rep.messages)})"):
                st.write("\n".join(f"- {m}" for m in rep.messages[:200]))
