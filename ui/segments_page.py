import streamlit as st

from rhub import config, db, exporter, segmentation
from . import common


def render():
    st.header("Segments & audiences")
    with db.connect() as conn:
        cont = db.contacts_df(conn)
    if cont.empty:
        st.info("No contacts yet.")
        return

    t_split, t_cross, t_aud = st.tabs(["📐 Splits", "🧮 Cross-tab", "🎯 Audience builder"])
    dm_only = st.sidebar.checkbox("Segments: decision-makers only", value=False)

    with t_split:
        dim_label = st.radio("Split by", list(segmentation.DIMENSIONS), horizontal=True)
        dim = segmentation.DIMENSIONS[dim_label]
        sp = segmentation.split(cont, dim, dm_only)
        c1, c2 = st.columns([3, 2])
        with c1:
            st.dataframe(sp, hide_index=True, width="stretch", height=380,
                         column_config={"verified_pct": st.column_config.NumberColumn("Verified %", format="%.1f%%")})
        with c2:
            common.bar_chart(sp.head(15), dim, "contacts", height=380)

    with t_cross:
        labels = list(segmentation.DIMENSIONS)
        a, b = st.columns(2)
        r = a.selectbox("Rows", labels, index=0)
        c = b.selectbox("Columns", labels, index=1)
        if r == c:
            st.warning("Pick two different dimensions.")
        else:
            ct = segmentation.crosstab(cont, segmentation.DIMENSIONS[r], segmentation.DIMENSIONS[c], dm_only)
            if ct.empty:
                st.caption("No data for this combination.")
            else:
                common.heatmap(ct, r, c, height=max(260, 28 * len(ct)))
                with st.expander("Table"):
                    st.dataframe(ct, width="stretch")

    with t_aud:
        st.caption("Build a target audience and export it. Only Verified contacts are safe for outreach lists; "
                   "include leads deliberately.")
        f = st.columns(3)
        ind = f[0].multiselect("Industry", sorted(x for x in cont["industry"].dropna().unique() if x))
        reg = f[1].multiselect("Region", sorted(x for x in cont["region"].dropna().unique() if x))
        ctry = f[2].multiselect("Country", sorted(x for x in cont["country"].dropna().unique() if x))
        g = st.columns(3)
        sen = g[0].multiselect("Seniority", [s for s in config.SENIORITY_ORDER if s in set(cont["seniority"])])
        fn = g[1].multiselect("Function", sorted(x for x in cont["function"].unique() if x))
        stt = g[2].multiselect("Verification", config.VERIFICATION_STATUSES, default=[config.STATUS_VERIFIED])
        h = st.columns(2)
        dm = h[0].checkbox("Decision-makers only", value=True)
        minq = h[1].slider("Minimum quality score", 0, 100, 60)
        aud = segmentation.build_audience(cont, ind, reg, ctry, sen, fn, stt, dm, minq)
        st.metric("Audience size", len(aud))
        st.dataframe(aud[["company", "first_name", "last_name", "designation", "seniority", "function", "email",
                          "country", "verification_status", "quality_score"]], hide_index=True,
                     width="stretch", height=320)
        st.download_button("⬇️ Download audience (CSV)", exporter.audience_csv(aud), "audience.csv", "text/csv",
                           disabled=aud.empty)
