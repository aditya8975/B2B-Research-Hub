import streamlit as st

from rhub import db


def render():
    st.header("Audit log")
    st.caption("Every create / update / verify / merge / import is recorded — useful evidence of research accuracy.")
    with db.connect() as conn:
        df = db.audit_df(conn, 2000)
        imp = db.imports_df(conn)
    c1, c2 = st.columns(2)
    entity = c1.multiselect("Entity", sorted(df["entity"].unique()))
    action = c2.multiselect("Action", sorted(df["action"].unique()))
    if entity:
        df = df[df["entity"].isin(entity)]
    if action:
        df = df[df["action"].isin(action)]
    st.dataframe(df, width="stretch", hide_index=True, height=420)
    st.subheader("Import history")
    st.dataframe(imp, width="stretch", hide_index=True)
