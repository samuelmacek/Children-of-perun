"""Shared helpers for synthetic scenario generators."""
from __future__ import annotations

import numpy as np
import pandas as pd

START = pd.Timestamp("2026-10-01")
DST_END = pd.Timestamp("2026-10-25")  # CEST -> CET (last Sunday of October 2026)


def utc_offset_hours(day: pd.Timestamp) -> int:
    return 2 if day < DST_END else 1


def sunset_local(day_idx: int) -> pd.Timestamp:
    """Approximate Bratislava sunset, in local wall-clock time (DST jump included)."""
    day = START + pd.Timedelta(days=day_idx)
    utc_min = 995 - day_idx * (83 / 44)  # ~16:35 UTC on Oct 1 -> ~15:12 UTC mid-Nov
    return day + pd.Timedelta(minutes=utc_min + 60 * utc_offset_hours(day))


def sunrise_local(day_idx: int) -> pd.Timestamp:
    day = START + pd.Timedelta(days=day_idx)
    utc_min = 300 + day_idx * (60 / 44)  # ~05:00 UTC -> ~06:00 UTC
    return day + pd.Timedelta(minutes=utc_min + 60 * utc_offset_hours(day))


def to_utc(ts: pd.Series) -> pd.Series:
    """Local naive timestamps -> UTC naive timestamps (how some systems log)."""
    return ts.dt.tz_localize("Europe/Bratislava", ambiguous="NaT", nonexistent="shift_forward").dt.tz_convert("UTC").dt.tz_localize(None)


def drop_random(df: pd.DataFrame, frac: float, rng: np.random.Generator) -> pd.DataFrame:
    if frac <= 0 or df.empty:
        return df
    keep = rng.random(len(df)) >= frac
    return df[keep].reset_index(drop=True)


def blank_random(df: pd.DataFrame, cols: list[str], frac: float, rng: np.random.Generator) -> pd.DataFrame:
    df = df.copy()
    for c in cols:
        mask = rng.random(len(df)) < frac
        df.loc[mask, c] = np.nan
    return df


def duplicate_random(df: pd.DataFrame, frac: float, rng: np.random.Generator) -> pd.DataFrame:
    if frac <= 0 or df.empty:
        return df
    dup = df[rng.random(len(df)) < frac]
    return pd.concat([df, dup]).sort_index(kind="stable").reset_index(drop=True)


def fmt(ts: pd.Series) -> pd.Series:
    return ts.dt.strftime("%Y-%m-%d %H:%M:%S")
