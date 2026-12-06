"""Audience segmentation: industry / region / designation splits and cross-tabs."""
from __future__ import annotations

import pandas as pd

from . import config

DIMENSIONS = {"Industry": "industry", "Region": "region", "Country": "country", "Seniority": "seniority",
              "Function": "function", "Verification": "verification_status", "Designation": "designation"}


def _prep(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    for col in ("industry", "region", "country", "seniority", "function", "verification_status", "designation"):
        if col in d:
            d[col] = d[col].fillna("").replace("", "Unspecified")
    return d


def split(contacts: pd.DataFrame, by: str, decision_makers_only: bool = False) -> pd.DataFrame:
    """Counts per segment with verified share, sorted by size."""
    d = _prep(contacts)
    if decision_makers_only:
        d = d[d["is_decision_maker"] == 1]
    if d.empty:
        return pd.DataFrame(columns=[by, "contacts", "verified", "verified_pct", "companies"])
    g = d.groupby(by).agg(contacts=("id", "count"),
                          verified=("verification_status", lambda s: int((s == config.STATUS_VERIFIED).sum())),
                          companies=("company_id", "nunique")).reset_index()
    g["verified_pct"] = (g["verified"] / g["contacts"] * 100).round(1)
    return g.sort_values("contacts", ascending=False, ignore_index=True)


def crosstab(contacts: pd.DataFrame, rows: str, cols: str, decision_makers_only: bool = False) -> pd.DataFrame:
    d = _prep(contacts)
    if decision_makers_only:
        d = d[d["is_decision_maker"] == 1]
    if d.empty:
        return pd.DataFrame()
    ct = pd.crosstab(d[rows], d[cols])
    if cols == "seniority":
        ct = ct.reindex(columns=[c for c in config.SENIORITY_ORDER if c in ct.columns])
    return ct


def build_audience(contacts: pd.DataFrame, industries=None, regions=None, countries=None, seniorities=None,
                   functions=None, statuses=None, decision_makers_only=False, min_quality: int = 0) -> pd.DataFrame:
    d = contacts.copy()
    for col, vals in (("industry", industries), ("region", regions), ("country", countries),
                      ("seniority", seniorities), ("function", functions), ("verification_status", statuses)):
        if vals:
            d = d[d[col].isin(vals)]
    if decision_makers_only:
        d = d[d["is_decision_maker"] == 1]
    return d[d["quality_score"] >= min_quality]
