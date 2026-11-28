"""Generic, domain-agnostic evidence primitives.

Each primitive answers one yes/no question about the data and returns an
``ObsResult`` with a confidence and a human-readable piece of evidence.
Domains plug in only through parameters in the knowledge-base YAML.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable

import numpy as np
import pandas as pd

from .events import Dataset


@dataclass
class ObsResult:
    value: bool | None  # None = could not be tested
    confidence: float  # 0.5 = coin flip, 1.0 = certain (before source reliability)
    evidence: str
    details: dict[str, Any] = field(default_factory=dict)


# --------------------------------------------------------------------------- context
@dataclass
class Context:
    """What we know about the symptom itself: when it happens and to whom."""

    ds: Dataset
    windows: list[tuple[pd.Timestamp, pd.Timestamp]]
    symptom_rows: pd.DataFrame
    entity_col: str
    affected: list[str]
    onset: pd.Timestamp | None
    inventory: pd.DataFrame | None
    inv_key: str | None
    time_col: str = "time"

    def attr_values(self, attr: str, min_share: float = 0.2) -> list[str]:
        """Values of an inventory attribute that cover >= min_share of affected entities."""
        if attr == self.inv_key or self.inventory is None:
            return list(self.affected)
        inv = self.inventory[self.inventory[self.inv_key].isin(self.affected)]
        shares = inv[attr].value_counts(normalize=True)
        vals = shares[shares >= min_share].index.tolist()
        return [str(v) for v in vals] or [str(shares.index[0])] if len(shares) else []


def _parse_td(s: str) -> pd.Timedelta:
    return pd.Timedelta(s)


def build_context(ds: Dataset, case: dict) -> Context:
    spec = case["symptom"]
    df = ds.tables[spec["table"]].copy()
    for col, allowed in (spec.get("filter") or {}).items():
        df = df[df[col].isin(allowed if isinstance(allowed, list) else [allowed])]
    for col, cond in (spec.get("where") or {}).items():  # numeric thresholds, e.g. {drop_rate_pct: {gt: 2.5}}
        if "gt" in cond:
            df = df[df[col] > cond["gt"]]
        if "lt" in cond:
            df = df[df[col] < cond["lt"]]
    tcol = spec["time"]
    df = df.dropna(subset=[tcol]).sort_values(tcol)
    bin_td = _parse_td(spec.get("bin", "1h"))
    pad = _parse_td(spec.get("pad", "0h"))
    counts = df.groupby(df[tcol].dt.floor(bin_td)).size()
    hot = counts[counts >= spec.get("min_count", 1)].index.sort_values()
    windows: list[tuple[pd.Timestamp, pd.Timestamp]] = []
    for b in hot:
        s, e = b - pad, b + bin_td + pad
        if windows and s <= windows[-1][1]:
            windows[-1] = (windows[-1][0], max(windows[-1][1], e))
        else:
            windows.append((s, e))
    # robust onset: first hot day that is followed by >=2 hot days within the next 3
    hot_days = sorted({w[0].normalize() for w in windows})
    onset = None
    persist = spec.get("onset_persist", 2)
    for i, d in enumerate(hot_days):
        nxt = [x for x in hot_days[i + 1 : i + 4] if (x - d).days <= 3]
        if len(nxt) >= persist:
            onset = next(w[0] for w in windows if w[0].normalize() == d)
            break
    if onset is None and windows:  # one-off burst: take the first window
        onset = windows[0][0]
    ent = spec["entity"]
    in_win = in_windows(df[tcol], windows)
    df = df.assign(_in_window=in_win)
    vc = df[in_win][ent].value_counts()
    affected = [str(x) for x in vc[vc >= spec.get("min_entity_count", 2)].index]
    inv_spec = case.get("inventory") or {}
    inventory = ds.tables.get(inv_spec.get("table")) if inv_spec else None
    return Context(ds, windows, df, ent, affected, onset, inventory, inv_spec.get("key"), tcol)


def in_windows(times: pd.Series, windows: list[tuple[pd.Timestamp, pd.Timestamp]]) -> np.ndarray:
    if not windows:
        return np.zeros(len(times), dtype=bool)
    starts = np.array([w[0] for w in windows], dtype="datetime64[ns]")
    ends = np.array([w[1] for w in windows], dtype="datetime64[ns]")
    t = times.to_numpy(dtype="datetime64[ns]")
    idx = np.searchsorted(starts, t, side="right") - 1
    ok = idx >= 0
    res = np.zeros(len(t), dtype=bool)
    res[ok] = t[ok] < ends[idx[ok]]
    return res


def _scope(df: pd.DataFrame, ctx: Context, scope: dict | None) -> pd.DataFrame:
    if not scope:
        return df
    vals = ctx.attr_values(scope["attr"])
    return df[df[scope["col"]].astype(str).isin(vals)]


def _margin_conf(x: float, thr: float, n: int, scale: float = 0.3) -> float:
    rel = abs(x - thr) / (abs(thr) + 1e-9)
    c = 0.55 + 0.4 * min(1.0, rel / scale)
    if n < 20:
        c = 0.5 + (c - 0.5) * n / 20
    return round(float(c), 3)


# --------------------------------------------------------------------------- primitives
def concentration(ctx: Context, attribute: str, threshold: float = 0.5, min_lift: float = 2.0) -> ObsResult:
    if ctx.inventory is None or not ctx.affected:
        return ObsResult(None, 0.5, "No affected entities identified yet.")
    inv = ctx.inventory
    aff = inv[inv[ctx.inv_key].astype(str).isin(ctx.affected)]
    shares = aff[attribute].value_counts(normalize=True)
    top, share = str(shares.index[0]), float(shares.iloc[0])
    pop = float((inv[attribute].astype(str) == top).mean())
    lift = share / pop if pop else float("inf")
    value = share >= threshold and lift >= min_lift
    n = len(aff)
    conf = _margin_conf(share, threshold, n, scale=0.4)
    ev = f"{share:.0%} of {n} affected {ctx.entity_col}s share {attribute} = '{top}' (vs {pop:.0%} of all; lift x{lift:.1f})."
    return ObsResult(value, conf, ev, {"top": top, "share": share, "lift": lift, "n": n})


def metric_in_windows(
    ctx: Context, table: str, time: str, value: str, op: str = ">", threshold: float = 0.0,
    mode: str = "absolute", scope: dict | None = None, agg: str = "mean",
) -> ObsResult:
    df = ctx.ds.tables.get(table)
    if df is None or not ctx.windows:
        return ObsResult(None, 0.5, f"No data in '{table}' or no symptom windows.")
    full = df.dropna(subset=[value])
    df = _scope(full, ctx, scope)
    mask = in_windows(df[time], ctx.windows)
    inside = df.loc[mask, value]
    if mode == "vs_control":
        # same windows, entities NOT affected = natural control group
        ctrl = full[~full.index.isin(df.index)]
        outside = ctrl.loc[in_windows(ctrl[time], ctx.windows), value]
    else:
        outside = df.loc[~mask, value]
    if len(inside) < 5:
        return ObsResult(None, 0.5, f"Too few '{table}' samples inside symptom windows ({len(inside)}).")
    if mode == "window_share":
        # robust to padding/noise windows: in what share of complaint windows does the metric peak past the threshold?
        t = df[time].to_numpy(dtype="datetime64[ns]")
        v = df[value].to_numpy()
        hits, n_w = 0, 0
        for s, e in ctx.windows:
            sel = (t >= np.datetime64(s)) & (t < np.datetime64(e))
            if not sel.any():
                continue
            n_w += 1
            peak = v[sel].max() if op == ">" else v[sel].min()
            hits += bool(peak > threshold if op == ">" else peak < threshold)
        frac = hits / n_w if n_w else 0.0
        peak_med = float(df.loc[mask].groupby(df.loc[mask, time].dt.date)[value].max().median())
        ev = (f"{value} {'peaked above' if op == '>' else 'dropped below'} {threshold} in {hits}/{n_w} complaint windows ({frac:.0%}); "
              f"median daily peak during complaints {peak_med:.1f}.")
        return ObsResult(frac >= 0.5, _margin_conf(frac, 0.5, n_w, scale=0.6), ev, {"frac": frac, "n": n_w})
    x_in = float(getattr(inside, agg)())
    x_out = float(getattr(outside, agg)()) if len(outside) else float("nan")
    if mode == "vs_control":
        x = x_in / x_out if x_out else float("inf")
        label = (f"during complaint windows {value} on affected entities is x{x:.1f} that of unaffected ones "
                 f"in the same hours ({x_in:.1f} vs {x_out:.1f})")
    elif mode == "ratio":
        x = x_in / x_out if x_out else float("inf")
        label = f"{value} inside complaint windows is x{x:.1f} the level outside ({x_in:.1f} vs {x_out:.1f})"
    else:
        x = x_in
        label = f"{agg} {value} inside complaint windows = {x_in:.1f} (outside {x_out:.1f})"
    val = x > threshold if op == ">" else x < threshold
    conf = _margin_conf(x, threshold, len(inside))
    return ObsResult(bool(val), conf, f"{label}; threshold {op} {threshold}.", {"x": x, "inside": x_in, "outside": x_out, "n": int(len(inside))})


def onset_tracks_reference(
    ctx: Context, table: str, time: str, value: str, threshold: float, ref_table: str, ref_date: str, ref_time: str,
    after_hour: int = 12, scope: dict | None = None, min_days: int = 7,
) -> ObsResult:
    df = ctx.ds.tables.get(table)
    ref = ctx.ds.tables.get(ref_table)
    if df is None or ref is None:
        return ObsResult(None, 0.5, "Reference data missing.")
    df = _scope(df, ctx, scope).dropna(subset=[value])
    per_bin = df.groupby(time)[value].mean()
    per_bin = per_bin[per_bin.index.hour >= after_hour]
    hot = per_bin[per_bin > threshold]
    if hot.empty:
        return ObsResult(False, 0.75, f"No recurring {value} episodes above {threshold} - nothing whose onset could track {ref_time}.", {"days": 0})
    onset = hot.groupby(hot.index.normalize()).apply(lambda s: s.index.min())
    onset_min = (onset - onset.index).dt.total_seconds() / 60
    r = ref.copy()
    r["d"] = pd.to_datetime(r[ref_date])
    hm = r[ref_time].str.split(":", expand=True).astype(int)
    r["m"] = hm[0] * 60 + hm[1]
    j = pd.DataFrame({"onset": onset_min}).join(r.set_index("d")["m"], how="inner")
    if len(j) < min_days:
        return ObsResult(False, 0.65, f"Only {len(j)} days with an error episode - too few to establish a pattern.", {"days": len(j)})
    rr = float(np.corrcoef(j["onset"], j["m"])[0, 1]) if j["m"].std() > 0 and j["onset"].std() > 0 else 0.0
    slope = float(np.polyfit(j["m"], j["onset"], 1)[0]) if j["m"].std() > 0 else 0.0
    off = float((j["onset"] - j["m"]).median())
    val = rr >= 0.6 and 0.5 <= slope <= 1.5
    conf = round(min(0.97, 0.55 + 0.45 * abs(rr) * min(1, len(j) / 20)), 3)
    span = j["onset"].max() - j["onset"].min()

    def hhmm(m: float) -> str:
        return f"{int(m // 60):02d}:{int(m % 60):02d}"

    ev = (
        f"Daily onset moved from {hhmm(j['onset'].iloc[0])} to {hhmm(j['onset'].iloc[-1])} over {len(j)} days "
        f"(span {span:.0f} min); correlation with {ref_time} r={rr:.2f}, slope {slope:.2f}, median offset {off:+.0f} min."
    )
    if not val:
        ev += f" A pattern tied to {ref_time} would need r>=0.6."
    return ObsResult(val, conf, ev, {"r": rr, "slope": slope, "days": len(j), "series": j.rename_axis("date").reset_index().astype({"date": str}).to_dict("list")})


def event_near_onset(
    ctx: Context, table: str, time: str, text: str, regex: str, days_before: int = 14, days_after: int = 1,
    location: dict | None = None,
) -> ObsResult:
    df = ctx.ds.tables.get(table)
    if df is None or ctx.onset is None:
        return ObsResult(None, 0.5, "No event data or no clear onset.")
    lo, hi = ctx.onset.normalize() - pd.Timedelta(days=days_before), ctx.onset + pd.Timedelta(days=days_after)
    m = df[(df[time] >= lo) & (df[time] <= hi)]
    m = m[m[text].astype(str).str.contains(regex, flags=re.I, regex=True)]
    loc_vals = None
    if location:
        loc_vals = ctx.attr_values(location["attr"], min_share=0.3)
        m = m[m[location["col"]].astype(str).isin(loc_vals)]
    where = f" at {', '.join(loc_vals)}" if loc_vals else ""
    if m.empty:
        return ObsResult(False, 0.65, f"No matching event{where} between {lo:%d.%m.} and {hi:%d.%m.} (onset {ctx.onset:%d.%m. %H:%M}).")
    r = m.iloc[0]
    lag = (ctx.onset - r[time]).total_seconds() / 86400
    rel = f"{lag:.1f} days before onset" if lag >= 0.05 else "on the day the symptoms started"
    ev = f"'{r[text]}'{where} on {r[time]:%d.%m.%Y} - {rel} ({ctx.onset:%d.%m. %H:%M})."
    return ObsResult(True, 0.9, ev, {"events": m.astype(str).to_dict("records")})


def alarm_overlap(ctx: Context, table: str, time: str, col: str, regex: str, threshold: float = 0.3, pad_hours: float = 1) -> ObsResult:
    df = ctx.ds.tables.get(table)
    if df is None or not ctx.windows:
        return ObsResult(None, 0.5, "No alarm data or no symptom windows.")
    a = df[df[col].astype(str).str.contains(regex, flags=re.I, regex=True)]
    pad = pd.Timedelta(hours=pad_hours)
    wins = [(s - pad, e + pad) for s, e in ctx.windows]
    hit = sum(bool(((a[time] >= s) & (a[time] <= e)).any()) for s, e in wins)
    frac = hit / len(wins)
    other = df[~df.index.isin(a.index)][col].value_counts().head(3).to_dict()
    ev = f"{hit}/{len(wins)} complaint windows ({frac:.0%}) have a matching '{regex}' alarm."
    if other:
        ev += f" Other alarms present: {other}."
    return ObsResult(frac >= threshold, _margin_conf(frac, threshold, len(wins), scale=0.5), ev, {"frac": frac})


def entity_event_precedes(
    ctx: Context, table: str, time: str, entity: str, col: str, regex: str, within_hours: float = 48, threshold: float = 0.5,
) -> ObsResult:
    df = ctx.ds.tables.get(table)
    if df is None or ctx.symptom_rows.empty:
        return ObsResult(None, 0.5, "No per-entity event data.")
    ev_df = df[df[col].astype(str).str.contains(regex, flags=re.I, regex=True)][[entity, time]].rename(columns={time: "_et", entity: "_e"})
    sym_t = ctx.time_col
    sym = ctx.symptom_rows[ctx.symptom_rows["_in_window"]][[ctx.entity_col, sym_t]].rename(columns={ctx.entity_col: "_e", sym_t: "_st"})
    sym = sym.groupby("_e", as_index=False)["_st"].min()
    j = sym.merge(ev_df, on="_e", how="left")
    j["ok"] = (j["_et"] <= j["_st"]) & (j["_et"] >= j["_st"] - pd.Timedelta(hours=within_hours))
    frac = float(j.groupby("_e")["ok"].any().mean())
    base_entities = df[entity].nunique()
    pop = ctx.inventory[ctx.inv_key].nunique() if ctx.inventory is not None else base_entities
    base = float(ev_df["_e"].nunique() / pop) if pop else 0.0
    n = len(sym)
    ev = f"{frac:.0%} of {n} affected entities received '{regex}' within {within_hours:.0f} h before the symptom (base rate in population {base:.0%})."
    return ObsResult(frac >= threshold, _margin_conf(frac, threshold, n, scale=0.6), ev, {"frac": frac, "base": base})


def time_of_day_share(ctx: Context, hours: list[float], threshold: float = 0.2) -> ObsResult:
    """Share of symptom occurrences inside a time-of-day band (e.g. midday, outside rush hours)."""
    t = ctx.symptom_rows[ctx.time_col]
    t = t[in_windows(t, ctx.windows)]
    if len(t) < 10:
        return ObsResult(None, 0.5, "Too few symptom occurrences.")
    h = t.dt.hour + t.dt.minute / 60
    share = float(((h >= hours[0]) & (h < hours[1])).mean())
    busiest = h.astype(int).value_counts().nlargest(3).index
    ev = (f"{share:.0%} of {len(t)} symptom occurrences fall between {hours[0]:02.0f}:00 and {hours[1]:02.0f}:00 "
          f"(busiest hours: {', '.join(f'{k}h' for k in busiest)}).")
    return ObsResult(share >= threshold, _margin_conf(share, threshold, len(t), scale=0.6), ev, {"share": share})


def symptom_value_share(ctx: Context, col: str, regex: str, threshold: float = 0.5) -> ObsResult:
    """Share of symptom records whose (self-reported) field matches a value - e.g. an exit-survey reason."""
    s = ctx.symptom_rows[ctx.symptom_rows["_in_window"]][col].astype(str)
    if len(s) < 10:
        return ObsResult(None, 0.5, "Too few symptom records.")
    share = float(s.str.contains(regex, flags=re.I, regex=True).mean())
    top = s.value_counts(normalize=True).head(3)
    ev = f"{share:.0%} of {len(s)} records have {col} ~ '{regex}' (top: {', '.join(f'{k} {v:.0%}' for k, v in top.items())})."
    return ObsResult(share >= threshold, _margin_conf(share, threshold, len(s), scale=0.5), ev, {"share": share})


PRIMITIVES: dict[str, Callable[..., ObsResult]] = {
    "time_of_day_share": time_of_day_share,
    "symptom_value_share": symptom_value_share,
    "concentration": concentration,
    "metric_in_windows": metric_in_windows,
    "onset_tracks_reference": onset_tracks_reference,
    "event_near_onset": event_near_onset,
    "alarm_overlap": alarm_overlap,
    "entity_event_precedes": entity_event_precedes,
}
