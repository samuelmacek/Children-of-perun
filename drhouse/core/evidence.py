"""Evidence quality and dependency-aware aggregation.

Two jobs, both deterministic and explainable:

1. **Quality** – flag suspicious telemetry (frozen series, stale feed, duplicates,
   implausible values, incomplete columns) and lower the influence of a
   measurement whose sensor is not trustworthy.  A missing value is *never*
   turned into evidence of absence: it stays ``None`` and the hypothesis is
   reported as unmeasured.

2. **Dependencies** – observations that come from the same underlying source
   event (the same alarm, the same symptom table) are correlated.  Counting
   ten downstream alarms as ten independent confirmations inflates confidence.
   We group them and temper the group: the strongest observation keeps full
   weight, the rest are scaled by ``1/sqrt(k)``.  This is a conservative
   heuristic, **not** a calibrated joint probability.

Nothing here imports the engine; the functions take explicit objects so the
module can be unit-tested with a tiny stub.
"""
from __future__ import annotations

import math
from typing import Any, Iterable

import numpy as np
import pandas as pd

# A measurement is downgraded, never deleted.  The floor keeps a systematically
# bad source from being ignored completely (it may still be the only signal).
MIN_QUALITY_FACTOR = 0.2
FROZEN_MIN_ROWS = 30
DUPLICATE_SHARE = 0.3
INCOMPLETE_SHARE = 0.2
STALE_GRACE = pd.Timedelta(hours=1)


# --------------------------------------------------------------------------- groups
def dependency_group(eng: Any, m: Any) -> str:
    """Deterministic key of the source event behind one measurement.

    Priority:
    1. explicit ``group`` in the knowledge base,
    2. per-entity observations such as ``A12|loud`` (alarm storms),
    3. the observation itself (independent).

    Two observations that merely read the same table are *not* collapsed: they
    answer different questions.  Only an explicit group or a shared entity key
    marks one underlying event.
    """
    d = (getattr(eng, "obs_defs", {}) or {}).get(m.obs_id, {})
    if d.get("group"):
        return str(d["group"])
    if "|" in m.obs_id:
        return m.obs_id.split("|", 1)[0]
    return m.obs_id


def group_measured(eng: Any, measured: Iterable[Any]) -> dict[str, list[Any]]:
    out: dict[str, list[Any]] = {}
    for m in measured:
        out.setdefault(dependency_group(eng, m), []).append(m)
    return out


def temper_weights(n: int) -> list[float]:
    """Weights for ``n`` correlated observations, strongest first."""
    return [1.0 / math.sqrt(i + 1) for i in range(max(0, n))]


def _observation_strength(eng: Any, m: Any) -> float:
    """Hypothesis-independent strength used only to order a dependency group.

    The weights must be identical for every hypothesis; ordering by that
    hypothesis' own |log likelihood| would give a different observation the
    full weight in each column.  The largest |log likelihood| over the model's
    hypotheses is the same for every h in the model and keeps the intended
    "strongest observation first" behaviour.
    """
    hyps = getattr(eng, "hyps", {}) or {}
    values = [abs(math.log(max(eng.likelihood(h, m), 1e-12))) for h in hyps]
    if values:
        return max(values)
    confidence = float(getattr(m, "c", 0.5))
    return abs(math.log(max(confidence, 1e-12)))


def aggregate_log_likelihood(eng: Any, h: str, measured: Iterable[Any]) -> float:
    """Log P(evidence | h) with correlated observations down-weighted.

    Within a group the observation with the largest hypothesis-independent
    strength keeps full weight; the k-th further observation is scaled by
    1/sqrt(k+1).  The order and weights are the same for every hypothesis.
    """
    total = 0.0
    for ms in group_measured(eng, measured).values():
        ordered = sorted(ms, key=lambda m: (-_observation_strength(eng, m), str(m.obs_id)))
        contrib = [math.log(max(eng.likelihood(h, m), 1e-12)) for m in ordered]
        for w, c in zip(temper_weights(len(contrib)), contrib):
            total += w * c
    return total


# --------------------------------------------------------------------------- quality
def _table_of(eng: Any, m: Any) -> str | None:
    p = ((getattr(eng, "obs_defs", {}) or {}).get(m.obs_id, {}) or {}).get("params", {}) or {}
    return p.get("table") or p.get("ref_table")


def _time_col(eng: Any, table: str) -> str | None:
    ds = getattr(eng, "ds", None)
    source_of = getattr(ds, "source_of", None)
    src = source_of(table) if source_of is not None else None
    if src and table in src.time_cols:
        return src.time_cols[table]
    df = (getattr(ds, "tables", {}) or {}).get(table)
    if df is None:
        return None
    for c in df.columns:
        if "time" in str(c).lower() or str(c).lower() in ("date", "ts"):
            return c
    return None


def _used_columns(eng: Any, m: Any, df: pd.DataFrame) -> list[str]:
    p = ((getattr(eng, "obs_defs", {}) or {}).get(m.obs_id, {}) or {}).get("params", {}) or {}
    cols = []
    for key in ("value", "col", "key"):
        c = p.get(key)
        if isinstance(c, str) and c in df.columns:
            cols.append(c)
    if not cols:
        cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    return cols


def assess_measurement(eng: Any, m: Any) -> dict[str, Any]:
    """Return the quality record of one measurement.

    ``factor`` multiplies the confidence the measurement carries in the
    likelihood: ``c_eff = 0.5 + (c - 0.5) * factor``.
    """
    table = _table_of(eng, m)
    rec: dict[str, Any] = {
        "obs": m.obs_id,
        "group": dependency_group(eng, m),
        "sources": list(m.sources),
        "table": table,
        "flags": [],
        "factor": 1.0,
        "reliability": round(float(m.reliability), 3),
        "completeness": None,
        "freshness_h": None,
        "provenance": [],
    }
    sources = getattr(getattr(eng, "ds", None), "sources", {}) or {}
    for s in m.sources:
        src = sources.get(s) if hasattr(sources, "get") else None
        if src is not None:
            title = getattr(src, "title", None) or s
            rec["provenance"].append(f"{title} ({s})")
    if m.result.value is None:
        rec["flags"].append("not_measurable")
        return rec
    df = (getattr(getattr(eng, "ds", None), "tables", {}) or {}).get(table) if table else None
    if df is None or df.empty:
        return rec

    factor = 1.0
    try:
        cols = _used_columns(eng, m, df)
        used = [c for c in cols if c in df.columns]
        for c in used:
            share = float(df[c].isna().mean())
            if share > INCOMPLETE_SHARE:
                factor *= 0.8
                rec["flags"].append(f"incomplete:{c}")
                rec["completeness"] = round(1 - share, 3)

        t = _time_col(eng, table)
        if t and t in df.columns:
            tt = pd.to_datetime(df[t], errors="coerce", utc=True)
            if tt.notna().any():
                first, last = tt.min(), tt.max()
                # stale feed: only a live measurement source can be stale.  Event
                # calendars (works, changes, permits) legitimately end before the
                # incident and must not be downgraded.
                onset = getattr(getattr(eng, "ctx", None), "onset", None)
                if onset is not None and len(df) >= FROZEN_MIN_ROWS:
                    onset_utc = pd.Timestamp(onset)
                    onset_utc = onset_utc.tz_localize("UTC") if onset_utc.tzinfo is None else onset_utc.tz_convert("UTC")
                    gaps = tt.sort_values().diff().dropna()
                    dense = (not gaps.empty) and gaps.median() <= pd.Timedelta(days=1)
                    measured_here = any(pd.api.types.is_numeric_dtype(df[c]) for c in used)
                    if dense and measured_here and last < onset_utc - STALE_GRACE:
                        factor *= 0.5
                        rec["flags"].append("stale_feed")
                        rec["freshness_h"] = round(float((onset_utc - last).total_seconds() / 3600), 1)
        # The checks below describe the values themselves, so they must run for
        # every table, including event/calendar tables without a time column.
        # frozen series: a live sensor stuck at a non-zero operating value
        # is suspect.  A constant zero is a legitimate "nothing happened"
        # signal (e.g. no rain) and must stay usable as negative evidence.
        for c in used:
            if not pd.api.types.is_numeric_dtype(df[c]) or df[c].dropna().shape[0] < FROZEN_MIN_ROWS:
                continue
            series = pd.to_numeric(df[c], errors="coerce").dropna()
            if series.nunique() <= 1 and abs(float(series.iloc[0])) > 0:
                factor *= 0.35
                rec["flags"].append(f"frozen:{c}")
        # duplicate rows: the same event replayed is not new evidence
        if float(df.duplicated().mean()) > DUPLICATE_SHARE:
            factor *= 0.85
            rec["flags"].append("duplicate_rows")
        # physically impossible values where the domain gives a bound
        for c in used:
            if not pd.api.types.is_numeric_dtype(df[c]):
                continue
            series = pd.to_numeric(df[c], errors="coerce")
            if str(c).endswith("_pct") and ((series > 100) | (series < 0)).any():
                factor *= 0.7
                rec["flags"].append(f"implausible:{c}")
            elif (series < 0).any() and ("count" in str(c) or "error" in str(c)):
                factor *= 0.7
                rec["flags"].append(f"implausible:{c}")
    except Exception as exc:  # quality checks must never break a diagnosis
        rec["flags"].append(f"quality_check_failed:{type(exc).__name__}")

    rec["factor"] = round(max(MIN_QUALITY_FACTOR, factor), 3)
    return rec


def assessment(eng: Any, measured: Iterable[Any]) -> list[dict[str, Any]]:
    return [assess_measurement(eng, m) for m in measured]


def summary(records: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate the quality records for a report header."""
    records = list(records)
    flagged = [r for r in records if r["flags"] and "not_measurable" not in r["flags"]]
    by_flag: dict[str, int] = {}
    for r in flagged:
        for f in r["flags"]:
            key = f.split(":", 1)[0]
            by_flag[key] = by_flag.get(key, 0) + 1
    correlated = {r["group"] for r in records}
    return {
        "measurements": len(records),
        "flagged": len(flagged),
        "by_flag": dict(sorted(by_flag.items())),
        "groups": sorted(correlated),
        "group_count": len(correlated),
    }
