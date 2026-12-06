import pandas as pd
import streamlit as st

from rhub import config, db, validation
from rhub.normalize import extract_domain
from . import common


def _opts(options: list[str], current: str = "") -> list[str]:
    return ([""] + options + ([current] if current and current not in options else []))


def _company_form(key: str, c: dict | None = None):
    c = c or {}
    a, b = st.columns(2)
    name = a.text_input("Company name *", c.get("name", ""), key=f"{key}_name")
    website = b.text_input("Website", c.get("website", ""), key=f"{key}_web", placeholder="https://www.example.com")
    industries = _opts(config.INDUSTRIES, c.get("industry", ""))
    industry = a.selectbox("Industry", industries, index=industries.index(c.get("industry", "")), key=f"{key}_ind")
    country = b.text_input("Country", c.get("country", ""), key=f"{key}_ctry")
    city = a.text_input("City", c.get("city", ""), key=f"{key}_city")
    bands = _opts(config.EMPLOYEE_BANDS, c.get("employee_band", ""))
    band = b.selectbox("Employees", bands, index=bands.index(c.get("employee_band", "")), key=f"{key}_band")
    li = a.text_input("Company profile URL (public)", c.get("linkedin_url", ""), key=f"{key}_li")
    src = b.text_input("Source URL", c.get("source_url", ""), key=f"{key}_src")
    types = _opts(config.SOURCE_TYPES, c.get("source_type", ""))
    stype = a.selectbox("Source type", types, index=types.index(c.get("source_type", "")), key=f"{key}_st")
    desc = b.text_area("Notes / description", c.get("description", ""), key=f"{key}_desc", height=80)
    return dict(name=name, website=website, industry=industry, country=country, city=city, employee_band=band,
                linkedin_url=li, source_url=src, source_type=stype, description=desc)


def render():
    st.header("Companies")
    with db.connect() as conn:
        df = db.companies_df(conn)

    f1, f2, f3, f4 = st.columns([2, 2, 2, 1])
    q = f1.text_input("Search", placeholder="name or domain")
    inds = f2.multiselect("Industry", sorted(x for x in df["industry"].unique() if x))
    regs = f3.multiselect("Region", sorted(x for x in df["region"].unique() if x))
    dm = f4.checkbox("Has decision-maker")
    view = df
    if q:
        m = view["name"].str.contains(q, case=False, na=False) | view["domain"].str.contains(q, case=False, na=False)
        view = view[m]
    if inds:
        view = view[view["industry"].isin(inds)]
    if regs:
        view = view[view["region"].isin(regs)]
    if dm:
        view = view[view["decision_makers"] > 0]

    st.caption(f"{len(view)} of {len(df)} companies")
    st.dataframe(
        view[["id", "name", "domain", "industry", "region", "country", "employee_band", "contacts",
              "decision_makers", "quality_score"]],
        hide_index=True, width="stretch", height=330,
        column_config={"quality_score": st.column_config.ProgressColumn("Quality", min_value=0, max_value=100, format="%d")})

    t_add, t_profile = st.tabs(["➕ Add company", "🔍 Company profile"])
    with t_add:
        data = _company_form("new")
        dom = extract_domain(data["website"])
        if data["name"] or dom:
            with db.connect() as conn:
                hit = db.find_company(conn, data["name"], dom)
            if hit:
                st.warning(f"A matching company already exists (#{hit}). Adding it will create a duplicate.")
        if data["website"] and not validation.validate_url(data["website"]):
            st.warning("Website does not look like a valid URL.")
        if st.button("Save company", type="primary"):
            try:
                with db.connect() as conn:
                    cid = db.add_company(conn, data)
                st.success(f"Saved company #{cid}")
                st.rerun()
            except ValueError as e:
                st.error(str(e))

    with t_profile:
        if df.empty:
            st.info("No companies yet.")
            return
        labels = {int(r["id"]): common.company_label(r) for r in df.to_dict("records")}
        sel = st.selectbox("Select company", list(labels), format_func=labels.get)
        row = df[df["id"] == sel].iloc[0].to_dict()
        st.progress(int(row["quality_score"]) / 100, text=f"Data quality {row['quality_score']}/100")
        data = _company_form(f"edit{sel}", row)
        c1, c2, _ = st.columns([1, 1, 3])
        if c1.button("Update", key=f"upd{sel}", type="primary"):
            with db.connect() as conn:
                db.update_company(conn, sel, data)
            st.success("Updated")
            st.rerun()
        confirm = c2.checkbox("Confirm delete", key=f"cd{sel}")
        if c2.button("Delete", key=f"del{sel}", disabled=not confirm):
            with db.connect() as conn:
                db.delete_company(conn, sel)
            st.rerun()

        with db.connect() as conn:
            cont = db.contacts_df(conn)
        mine = cont[cont["company_id"] == sel]
        st.subheader(f"Contacts ({len(mine)})")
        if mine.empty:
            st.caption("No contacts recorded for this company.")
        else:
            st.dataframe(mine[["first_name", "last_name", "designation", "seniority", "function", "email",
                               "verification_status", "quality_score"]], hide_index=True, width="stretch")
            known = [(r.first_name, r.last_name, r.email) for r in mine.itertuples()
                     if r.verification_status == config.STATUS_VERIFIED and r.email]
            pat, conf = validation.infer_company_pattern(known) if known else (None, 0.0)
            if pat:
                st.info(f"Email pattern seen on verified contacts: **{pat}@{row['domain']}** "
                        f"({conf:.0%} of {len(known)} verified). Use as a *lead*, never as verification.")
