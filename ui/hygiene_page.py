import pandas as pd
import streamlit as st

from rhub import db, dedupe, hygiene


def _pair_card(entity: str, row: dict, merge_fn, label_a: str, label_b: str, extra: str = ""):
    a, b = int(row["id_a"]), int(row["id_b"])
    with st.container(border=True):
        c1, c2, c3 = st.columns([4, 4, 3])
        c1.markdown(f"**#{a}** {label_a}{extra and '  \n' + extra.split('|')[0]}")
        c2.markdown(f"**#{b}** {label_b}{extra and '  \n' + extra.split('|')[-1]}")
        c3.caption(f"{row['reason']} · score {row['score']}")
        k1, k2, k3 = c3.columns(3)
        if k1.button("Keep A", key=f"{entity}_ka_{a}_{b}", help="Merge B into A"):
            with db.connect() as conn:
                merge_fn(conn, a, b)
            st.rerun()
        if k2.button("Keep B", key=f"{entity}_kb_{a}_{b}", help="Merge A into B"):
            with db.connect() as conn:
                merge_fn(conn, b, a)
            st.rerun()
        if k3.button("Not dup", key=f"{entity}_nd_{a}_{b}"):
            with db.connect() as conn:
                dedupe.dismiss(conn, entity, a, b)
            st.rerun()


def render():
    st.header("Data hygiene")
    t_issues, t_dups = st.tabs(["⚠️ Issues", "👯 Duplicates"])

    with t_issues:
        with db.connect() as conn:
            issues = hygiene.scan(conn)
        c1, c2 = st.columns([3, 2])
        with c2:
            mx = st.checkbox("Also check domain MX records (needs internet + dnspython)")
            if st.button("Re-validate every contact"):
                with st.spinner("Validating…"), db.connect() as conn:
                    counts = db.revalidate_all(conn, check_mx=mx)
                st.success(f"Done: {counts}")
                st.rerun()
        with c1:
            if issues.empty:
                st.success("No issues found.")
            else:
                sev = st.multiselect("Severity", ["High", "Medium", "Low"], default=["High", "Medium"])
                typ = st.multiselect("Issue type", sorted(issues["issue"].unique()))
                v = issues[issues["severity"].isin(sev)] if sev else issues
                if typ:
                    v = v[v["issue"].isin(typ)]
                st.caption(f"{len(v)} issues")
                st.dataframe(v, hide_index=True, width="stretch", height=380)

    with t_dups:
        with db.connect() as conn:
            cdup = dedupe.find_company_duplicates(conn)
            pdup = dedupe.find_contact_duplicates(conn)
        st.subheader(f"Companies ({len(cdup)})")
        if cdup.empty:
            st.success("No duplicate companies.")
        for row in cdup.head(25).to_dict("records"):
            _pair_card("company", row, dedupe.merge_companies, row["name_a"], row["name_b"])
        st.subheader(f"Contacts ({len(pdup)})")
        if pdup.empty:
            st.success("No duplicate contacts.")
        for row in pdup.head(25).to_dict("records"):
            _pair_card("contact", row, dedupe.merge_contacts, row["name_a"], row["name_b"],
                       extra=f"`{row['email_a'] or '—'}`|`{row['email_b'] or '—'}`")
        st.caption("Merging fills blanks on the surviving record from the other one, re-links contacts and writes an audit entry.")
