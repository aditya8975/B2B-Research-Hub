import pandas as pd
import streamlit as st

from rhub import config, db, hygiene, sample_data, segmentation
from . import common


def render():
    st.header("Research dashboard")
    with db.connect() as conn:
        comp, cont = db.companies_df(conn), db.contacts_df(conn)
        issues = hygiene.scan(conn)

        if comp.empty:
            st.info("The database is empty. Load synthetic demo data to explore, or go to **Import**.")
            if st.button("Load demo data", type="primary"):
                with st.spinner("Seeding…"):
                    st.success(f"Seeded {sample_data.seed(conn)}")
                st.rerun()
            return

    n = len(cont)
    verified = int((cont["verification_status"] == config.STATUS_VERIFIED).sum())
    common.metric_row([
        ("Companies", len(comp), None),
        ("Contacts", n, None),
        ("Decision-makers", int(cont["is_decision_maker"].sum()), "VP, Director, Head or C-level"),
        ("Verified", f"{verified / n:.0%}" if n else "0%", "Share of contacts with recorded evidence"),
        ("Avg quality", f"{cont['quality_score'].mean():.0f}/100" if n else "–", "Completeness + validity + evidence"),
        ("Open issues", len(issues), "From the data-hygiene scan"),
    ])

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Verification funnel")
        counts = cont["verification_status"].value_counts().rename_axis("verification_status").reset_index(name="contacts")
        common.status_chart(counts)
        st.subheader("Contacts by seniority")
        sen = segmentation.split(cont, "seniority")
        common.bar_chart(sen, "seniority", "contacts", sort=config.SENIORITY_ORDER)
    with c2:
        st.subheader("Contacts by industry")
        common.bar_chart(segmentation.split(cont, "industry").head(12), "industry", "contacts", height=360)
        st.subheader("Contacts by region")
        common.bar_chart(segmentation.split(cont, "region"), "region", "contacts", height=200)

    st.subheader("Data-quality snapshot")
    if issues.empty:
        st.success("No open issues.")
    else:
        piv = issues.groupby(["issue", "severity"]).size().unstack(fill_value=0)
        st.dataframe(piv, width="stretch")
        st.caption("Work through these on the **Data Hygiene** page.")
