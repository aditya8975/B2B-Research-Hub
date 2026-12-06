import pandas as pd
import streamlit as st

from rhub import config, db, validation
from rhub.seniority import classify
from . import common


def _filters(df: pd.DataFrame) -> pd.DataFrame:
    a, b, c, d = st.columns([2, 2, 2, 2])
    q = a.text_input("Search", placeholder="name, title, email, company")
    sen = b.multiselect("Seniority", [s for s in config.SENIORITY_ORDER if s in set(df["seniority"])])
    fn = c.multiselect("Function", sorted(set(df["function"])))
    stt = d.multiselect("Status", config.VERIFICATION_STATUSES)
    dm = st.checkbox("Decision-makers only")
    v = df
    if q:
        hay = (v["first_name"].fillna("") + " " + v["last_name"].fillna("") + " " + v["designation"].fillna("") + " "
               + v["email"].fillna("") + " " + v["company"].fillna(""))
        v = v[hay.str.contains(q, case=False, na=False)]
    if sen:
        v = v[v["seniority"].isin(sen)]
    if fn:
        v = v[v["function"].isin(fn)]
    if stt:
        v = v[v["verification_status"].isin(stt)]
    if dm:
        v = v[v["is_decision_maker"] == 1]
    return v


def render():
    st.header("Contacts & verification")
    with db.connect() as conn:
        cont = db.contacts_df(conn)
        comp = db.companies_df(conn)

    if not cont.empty:
        view = _filters(cont)
        st.caption(f"{len(view)} of {len(cont)} contacts")
        st.dataframe(
            view[["id", "company", "first_name", "last_name", "designation", "seniority", "function", "email",
                  "email_status", "verification_status", "quality_score"]],
            hide_index=True, width="stretch", height=330,
            column_config={"quality_score": st.column_config.ProgressColumn("Quality", min_value=0, max_value=100, format="%d")})

    t_add, t_ver, t_sug = st.tabs(["➕ Add contact", "✅ Verification workbench", "💡 Email pattern leads"])

    with t_add:
        if comp.empty:
            st.info("Add a company first.")
        else:
            labels = {int(r["id"]): common.company_label(r) for r in comp.to_dict("records")}
            a, b = st.columns(2)
            cid = a.selectbox("Company *", list(labels), format_func=labels.get, key="nc_company")
            src_type = b.selectbox("Source type", [""] + config.SOURCE_TYPES, key="nc_stype")
            first = a.text_input("First name *", key="nc_first")
            last = b.text_input("Last name", key="nc_last")
            title = a.text_input("Designation", key="nc_title", placeholder="e.g. Head of Demand Generation")
            d = classify(title)
            if title:
                a.caption(f"→ **{d.seniority}** · {d.function} · decision-maker: {'yes' if d.is_decision_maker else 'no'}")
            email = b.text_input("Business email", key="nc_email")
            cdom = comp.loc[comp["id"] == cid, "domain"].iloc[0]
            if email:
                res = validation.validate_email(email, cdom)
                icon = {"valid": "✅", "risky": "⚠️", "invalid": "❌"}.get(res.status, "")
                b.caption(f"{icon} {res.status}" + (f" — {res.flags_text}" if res.flags else "")
                          + (f" · did you mean **{res.suggestion}**?" if res.suggestion else ""))
            phone = a.text_input("Phone (business)", key="nc_phone")
            li = b.text_input("Public profile URL", key="nc_li")
            if li and not validation.validate_linkedin(li):
                b.caption("⚠️ Not a recognised public profile URL")
            src = a.text_input("Source URL (where you found this person)", key="nc_src")
            notes = b.text_input("Notes", key="nc_notes")
            if st.button("Save contact", type="primary"):
                try:
                    with db.connect() as conn:
                        new_id = db.add_contact(conn, dict(company_id=cid, first_name=first, last_name=last,
                                                           designation=title, email=email, phone=phone, linkedin_url=li,
                                                           source_url=src, source_type=src_type, notes=notes))
                    with db.connect() as conn:
                        status = conn.execute("SELECT verification_status FROM contacts WHERE id=?", (new_id,)).fetchone()[0]
                    st.success(f"Saved contact #{new_id} as **{status}** (new records are never auto-verified).")
                except ValueError as e:
                    st.error(str(e))

    with t_ver:
        if cont.empty:
            st.info("No contacts yet.")
        else:
            show_all = st.checkbox("Include already verified", value=False)
            pool = cont if show_all else cont[cont["verification_status"] != config.STATUS_VERIFIED]
            if pool.empty:
                st.success("Everything is verified. 🎉")
            else:
                labels = {int(r["id"]): f"#{r['id']} · {r['first_name']} {r['last_name']} — {r['company'] or 'no company'}"
                          for r in pool.to_dict("records")}
                sel = st.selectbox("Contact", list(labels), format_func=labels.get)
                r = cont[cont["id"] == sel].iloc[0].to_dict()
                st.markdown(common.pill(r["verification_status"]), unsafe_allow_html=True)
                c1, c2 = st.columns(2)
                c1.write(f"**{r['first_name']} {r['last_name']}** — {r['designation'] or '*no designation*'}")
                c1.write(f"{r['company']} · {r['country'] or '–'}")
                c1.write(f"Seniority: **{r['seniority']}** · Function: {r['function']}")
                c2.write(f"Email: `{r['email'] or '—'}` → **{r['email_status']}**")
                if r["email_flags"]:
                    c2.write(f"Flags: {r['email_flags']}")
                c2.write(f"Source: {r['source_url'] or '—'}")
                if r["verification_status"] == config.STATUS_VERIFIED:
                    c2.success(f"Verified {r['verified_at']} via {r['verification_method']}")

                st.markdown("##### Promote to **Verified**")
                method = st.selectbox("How did you verify this contact?", [""] + config.VERIFICATION_METHODS, key="vm")
                evidence = st.text_input("Evidence URL / reference", r["source_url"] or "", key=f"ev{sel}")
                blockers = db.verification_blockers(r, method, evidence)
                if blockers:
                    st.caption("Blocked: " + " · ".join(blockers))
                b1, b2, b3, b4 = st.columns(4)
                if b1.button("✅ Mark verified", disabled=bool(blockers), type="primary"):
                    with db.connect() as conn:
                        db.mark_verified(conn, sel, method, evidence)
                    st.rerun()
                for btn, status in ((b2, config.STATUS_REVIEW), (b3, config.STATUS_UNVERIFIED), (b4, config.STATUS_INVALID)):
                    if btn.button(f"→ {status}", key=f"st_{status}_{sel}"):
                        with db.connect() as conn:
                            db.set_status(conn, sel, status)
                        st.rerun()

                with st.expander("Edit contact"):
                    e1, e2 = st.columns(2)
                    new = dict(
                        first_name=e1.text_input("First name", r["first_name"], key=f"ef{sel}"),
                        last_name=e2.text_input("Last name", r["last_name"], key=f"el{sel}"),
                        designation=e1.text_input("Designation", r["designation"], key=f"ed{sel}"),
                        email=e2.text_input("Email", r["email"], key=f"ee{sel}"),
                        phone=e1.text_input("Phone", r["phone"], key=f"ep{sel}"),
                        linkedin_url=e2.text_input("Public profile URL", r["linkedin_url"], key=f"eli{sel}"),
                        source_url=e1.text_input("Source URL", r["source_url"], key=f"es{sel}"))
                    if st.button("Save changes", key=f"sv{sel}"):
                        with db.connect() as conn:
                            db.update_contact(conn, sel, new)
                        st.rerun()
                    if st.checkbox("Confirm delete", key=f"cdc{sel}") and st.button("Delete contact", key=f"dc{sel}"):
                        with db.connect() as conn:
                            db.delete_contact(conn, sel)
                        st.rerun()

    with t_sug:
        st.caption("Candidate addresses built from each company's *verified* email pattern. They are research leads only — "
                   "verify them with an approved tool before use.")
        rows = []
        for cid, grp in cont.groupby("company_id"):
            known = [(r.first_name, r.last_name, r.email) for r in grp.itertuples()
                     if r.verification_status == config.STATUS_VERIFIED and r.email]
            pat, conf = validation.infer_company_pattern(known) if known else (None, 0.0)
            if not pat:
                continue
            for r in grp[grp["email"] == ""].itertuples():
                dom = r.company_domain
                cand = validation.suggest_email(r.first_name, r.last_name, dom, pat)
                if cand:
                    rows.append(dict(id=r.id, contact=f"{r.first_name} {r.last_name}", company=r.company, pattern=pat,
                                     confidence=f"{conf:.0%}", candidate=cand))
        if not rows:
            st.info("No candidates: need contacts without an email at companies that have verified contacts.")
        else:
            sug = pd.DataFrame(rows)
            st.dataframe(sug, hide_index=True, width="stretch")
            if st.button("Apply all as Unverified Leads"):
                with db.connect() as conn:
                    for r in rows:
                        db.update_contact(conn, r["id"], {"email": r["candidate"]})
                st.success(f"Applied {len(rows)} candidate addresses (status stays unverified).")
                st.rerun()
