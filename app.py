"""B2B Research Hub — Streamlit front-end.   Run:  streamlit run app.py"""
import streamlit as st

from rhub import config, db
from ui import (audit_page, companies_page, contacts_page, common, dashboard, export_page,
                hygiene_page, import_page, segments_page)

st.set_page_config(page_title="B2B Research Hub", page_icon="🔎", layout="wide")
st.markdown(common.CSS, unsafe_allow_html=True)
db.init_db()

PAGES = {
    "📊 Dashboard": dashboard.render,
    "🏢 Companies": companies_page.render,
    "👤 Contacts & Verification": contacts_page.render,
    "📥 Import": import_page.render,
    "🧹 Data Hygiene": hygiene_page.render,
    "🎯 Segments & Audiences": segments_page.render,
    "📤 Export": export_page.render,
    "🧾 Audit Log": audit_page.render,
}

with st.sidebar:
    st.title("🔎 B2B Research Hub")
    st.caption("Company & decision-maker research database")
    choice = st.radio("Navigate", list(PAGES), label_visibility="collapsed")
    st.divider()
    st.markdown(
        "**Research ethics**  \n"
        "• Publicly available professional data only  \n"
        "• *Verified* needs a method **and** evidence  \n"
        "• Everything else stays an *Unverified Lead*  \n"
        "• Respect opt-outs & local privacy law (GDPR / CAN-SPAM / DPDP)")
    st.caption(f"DB: `{config.DB_PATH.name}`")

PAGES[choice]()
