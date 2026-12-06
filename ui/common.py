"""Shared UI helpers."""
from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from rhub import config

STATUS_COLORS = {config.STATUS_VERIFIED: "#2e9e5b", config.STATUS_UNVERIFIED: "#e0a800",
                 config.STATUS_REVIEW: "#e8743b", config.STATUS_INVALID: "#c0392b"}

CSS = """
<style>
.block-container {padding-top: 1.6rem;}
div[data-testid="stMetric"] {background: rgba(120,120,160,.08); border: 1px solid rgba(120,120,160,.2);
    padding: .7rem .9rem; border-radius: 12px;}
.rh-note {font-size:.85rem; opacity:.8;}
.rh-pill {display:inline-block; padding:2px 10px; border-radius:999px; font-size:.78rem; color:#fff; font-weight:600;}
</style>
"""


def pill(status: str) -> str:
    return f'<span class="rh-pill" style="background:{STATUS_COLORS.get(status, "#777")}">{status}</span>'


def metric_row(items: list[tuple[str, object, str | None]]) -> None:
    cols = st.columns(len(items))
    for col, (label, value, help_) in zip(cols, items):
        col.metric(label, value, help=help_)


def bar_chart(df: pd.DataFrame, cat: str, val: str, title: str = "", horizontal: bool = True, sort=None, height: int = 300):
    if df.empty:
        st.caption("No data yet.")
        return
    enc_cat = alt.Y(cat, sort=sort or "-x", title=None) if horizontal else alt.X(cat, sort=sort or "-y", title=None)
    enc_val = alt.X(val, title=None) if horizontal else alt.Y(val, title=None)
    chart = alt.Chart(df, title=title).mark_bar(cornerRadiusEnd=4, color="#4f6bed").encode(
        enc_cat, enc_val, tooltip=[cat, val]).properties(height=height)
    st.altair_chart(chart, width="stretch")


def status_chart(counts: pd.DataFrame, cat: str = "verification_status", val: str = "contacts"):
    if counts.empty:
        st.caption("No data yet.")
        return
    chart = alt.Chart(counts).mark_bar(cornerRadiusEnd=4).encode(
        y=alt.Y(cat, sort=config.VERIFICATION_STATUSES, title=None), x=alt.X(val, title=None),
        color=alt.Color(cat, scale=alt.Scale(domain=list(STATUS_COLORS), range=list(STATUS_COLORS.values())), legend=None),
        tooltip=[cat, val]).properties(height=200)
    st.altair_chart(chart, width="stretch")


def heatmap(ct: pd.DataFrame, row_label: str, col_label: str, height: int = 420):
    long = ct.reset_index().melt(id_vars=ct.index.name or "index", var_name=col_label, value_name="contacts")
    long = long.rename(columns={ct.index.name or "index": row_label})
    base = alt.Chart(long).encode(x=alt.X(f"{col_label}:N", title=None, sort=list(ct.columns)),
                                  y=alt.Y(f"{row_label}:N", title=None))
    rect = base.mark_rect().encode(color=alt.Color("contacts:Q", scale=alt.Scale(scheme="blues"), legend=None),
                                   tooltip=[row_label, col_label, "contacts"])
    text = base.mark_text(fontSize=11).encode(text="contacts:Q",
                                              color=alt.condition(alt.datum.contacts > long["contacts"].max() * 0.55,
                                                                  alt.value("white"), alt.value("black")))
    st.altair_chart((rect + text).properties(height=height), width="stretch")


def company_label(row) -> str:
    return f"#{row['id']} · {row['name']}" + (f" ({row['country']})" if row.get("country") else "")
