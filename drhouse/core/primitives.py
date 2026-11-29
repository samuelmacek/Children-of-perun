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
    if spec.get("alert_from_meta"):
        # monitoring-style case: an alert fired at a known time (e.g. RCAEval inject time)
        onset = pd.Timestamp(ds.meta["alert_time"])
        end = pd.Timestamp(ds.meta["end_time"])
        return Context(ds, [(onset, end)], pd.DataFrame({"time": [onset], "_in_window": [True]}), "service", [], onset,
                       None, None, "time")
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
        # ---- NEW LOGIC: empty or all‑NaN control group ----
        if len(outside) == 0 or outside.isna().all():
            return ObsResult(
                None,
                0.5,
                "Control group empty or contains only NaN values; cannot compute comparison.",
            )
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


def _robust_shift(pre: np.ndarray, post: np.ndarray) -> tuple[float, float, float]:
    """Robust z-score of the post-alert level vs. the normal period (median / IQR, BARO-style)."""
    pre, post = pre[~np.isnan(pre)], post[~np.isnan(post)]
    if len(pre) < 10 or len(post) < 10:
        return float("nan"), float("nan"), float("nan")
    med_pre = float(np.median(pre))
    q75, q25 = np.percentile(pre, [75, 25])
    scale = max(float(q75 - q25) / 1.349, float(np.std(pre)) * 0.5, abs(med_pre) * 0.02, 1e-6)
    level_post = float(np.percentile(post, 75))
    return (level_post - med_pre) / scale, med_pre, level_post


def metric_shift(ctx: Context, table: str, col: str, time: str = "time", z: float = 4.0, direction: str = "up") -> ObsResult:
    """Did this metric shift significantly after the alert, compared with the normal period?"""
    df = ctx.ds.tables.get(table)
    if df is None or col not in df.columns or ctx.onset is None:
        return ObsResult(None, 0.5, f"Metric {col} not available.")
    t = df[time]
    pre = df.loc[t < ctx.onset, col].to_numpy(dtype=float)
    post = df.loc[t >= ctx.onset, col].to_numpy(dtype=float)
    zz, a, b = _robust_shift(pre, post)
    if np.isnan(zz):
        return ObsResult(None, 0.5, f"Too few samples for {col}.")
    val = zz > z if direction == "up" else abs(zz) > z
    conf = round(min(0.97, 0.55 + 0.42 * min(1.0, abs(abs(zz) - z) / (2 * z))), 3)
    ev = f"{col}: {a:.3g} → {b:.3g} after alert (robust z = {zz:+.1f}, threshold {z})."
    return ObsResult(bool(val), conf, ev, {"z": zz})


def dominant_metric(ctx: Context, table: str, service: str, kind: str, kinds: list[str], time: str = "time") -> ObsResult:
    """Is `kind` the strongest anomaly among this service's resource metrics? (separates fault types)"""
    df = ctx.ds.tables.get(table)
    if df is None or ctx.onset is None or f"{service}_{kind}" not in df.columns:
        return ObsResult(None, 0.5, f"{service} {kind} not available.")
    pre_m, post_m = df[time] < ctx.onset, df[time] >= ctx.onset
    zs = {}
    for k in kinds:
        c = f"{service}_{k}"
        if c in df.columns:
            z, _, _ = _robust_shift(df.loc[pre_m, c].to_numpy(float), df.loc[post_m, c].to_numpy(float))
            if not np.isnan(z):
                zs[k] = z
    if kind not in zs or max(zs.values()) < 4:
        return ObsResult(None, 0.5, f"No clear resource anomaly on {service}.")
    lz = {k: np.log10(max(v, 1.0)) for k, v in zs.items()}
    best = max(lz, key=lz.get)
    gap = lz[best] - sorted(lz.values())[-2] if len(lz) > 1 else 1.0
    val = best == kind
    conf = round(min(0.9, 0.55 + 0.35 * min(1.0, gap / 0.7)), 3)
    ev = f"{service}: strongest resource anomaly is {best} (" + ", ".join(f"{k} z={v:.0f}" for k, v in sorted(zs.items(), key=lambda x: -x[1])) + ")."
    return ObsResult(val, conf, ev, {"zs": zs})


def log_error_shift(ctx: Context, table: str, service: str, time: str = "time", entity: str = "container_name",
                    text: str = "message", regex: str = r"error|exception|fail|refused|timeout|unavailable", ratio: float = 3.0) -> ObsResult:
    """Did a service start logging errors after the alert?"""
    df = ctx.ds.tables.get(table)
    if df is None or ctx.onset is None:
        return ObsResult(None, 0.5, "No logs.")
    s = df[df[entity] == service]
    if s.empty:
        return ObsResult(None, 0.5, f"No logs for {service}.")
    err = s[text].astype(str).str.contains(regex, case=False, regex=True)
    pre_t = (s[time] < ctx.onset)
    dur_pre = max((ctx.onset - df[time].min()).total_seconds(), 1)
    dur_post = max((df[time].max() - ctx.onset).total_seconds(), 1)
    r_pre = (err & pre_t).sum() / dur_pre
    r_post = (err & ~pre_t).sum() / dur_post
    n_post = int((err & ~pre_t).sum())
    rr = (r_post + 1e-3) / (r_pre + 1e-3)
    val = rr >= ratio and n_post >= 5
    example = s[err & ~pre_t][text].head(1).tolist()
    ev = f"{service}: error-like log lines {r_pre * 60:.1f}/min → {r_post * 60:.1f}/min (x{rr:.1f})" + (f", e.g. '{example[0][:90]}'" if example else "") + "."
    return ObsResult(bool(val), _margin_conf(rr, ratio, n_post + 5, scale=2.0), ev, {"ratio": rr})


def table_flag(ctx: Context, table: str, key: str, col: str, op: str = ">=", threshold: float = 0.5, key_col: str = "alarm",
               scale: float | None = None, n_col: str | None = None) -> ObsResult:
    """Generic check of a precomputed per-entity statistic (e.g. learned from history)."""
    df = ctx.ds.tables.get(table)
    if df is None:
        return ObsResult(None, 0.5, f"No table {table}.")
    row = df[df[key_col] == key]
    if row.empty:
        return ObsResult(None, 0.5, f"{key} not in {table}.")
    x = float(row[col].iloc[0])
    n = int(row[n_col].iloc[0]) if n_col else 50
    if n_col and n < 5:
        return ObsResult(None, 0.5, f"{key}: too little history ({n} co-occurrences).")
    val = {">=": x >= threshold, "<=": x <= threshold, ">": x > threshold, "<": x < threshold}[op]
    sc = scale if scale is not None else max(abs(threshold), 1e-6)
    conf = round(min(0.95, 0.55 + 0.4 * min(1.0, abs(x - threshold) / sc)) * (1 if n >= 20 else 0.5 + n / 40), 3)
    extra = f" (based on {n} co-occurrences)" if n_col else ""
    return ObsResult(bool(val), max(conf, 0.5), f"{key}: {col} = {x:g} ({op} {threshold:g}?){extra}.", {"x": x})


def persistent_local_shift(ctx: Context, table: str, time: str, entity: str, value: str,
                           attributes: list[str], calls: str = 'call_count') -> ObsResult:
    """Hold out alternating samples when locating and testing a sector change.

    A candidate must rise against both its own history and other cells in every
    six-hour part of the day. Daily aggregates avoid treating adjacent counter
    readings as independent. The bounds assume daily samples are independent
    and account for testing several sectors and time blocks; absence of significance is not proof of
    absence and is returned with only neutral confidence.
    """
    frame, inv = ctx.ds.tables.get(table), ctx.inventory
    needed = {time, entity, value}
    if frame is None or inv is None or not needed <= set(frame) or not set(attributes + [entity]) <= set(inv):
        return ObsResult(None, .5, 'Cell measurements or sector inventory unavailable.')
    cols = [time, entity, value] + ([calls] if calls in frame else [])
    df = frame[cols].merge(inv[[entity] + attributes].drop_duplicates(), on=entity, how='inner')
    df[time] = pd.to_datetime(df[time], errors='coerce')
    df[value] = pd.to_numeric(df[value], errors='coerce')
    df = df.dropna(subset=[time, entity, value] + attributes)
    if calls in df:
        df[calls] = pd.to_numeric(df[calls], errors='coerce')
        df = df[df[calls] > 0]
        df['_weight'] = df[calls]
    else:
        df['_weight'] = 1.0
    if df.empty:
        return ObsResult(None, .5, 'No valid cell measurements.')
    df['_day'] = df[time].dt.floor('D')
    df['_block'] = df[time].dt.hour // 6
    # Alternate within each cell independently of its observed rate.
    df = df.sort_values([entity, time])
    df['_split'] = df.groupby(entity).cumcount() % 2
    df['_numerator'] = df[value] * df['_weight']
    keys = ['_split', '_day', '_block']
    totals = df.groupby(keys)[['_numerator', '_weight']].sum()
    sectors = df.groupby(attributes + keys)[['_numerator', '_weight']].sum()
    overall = totals.rename(columns=lambda c: c + '_all').reset_index()
    daily = sectors.reset_index().merge(overall, on=keys)
    daily['_sector'] = daily['_numerator'] / daily['_weight']
    remaining = daily['_weight_all'] - daily['_weight']
    daily['_control'] = (daily['_numerator_all'] - daily['_numerator']) / remaining.where(remaining > 0)
    daily['_contrast'] = daily['_sector'] - daily['_control']
    groups = list(daily.groupby(attributes, dropna=False))
    candidates = []
    for name, g in groups:
        train = g[g['_split'] == 0].groupby('_day')['_contrast'].mean().dropna()
        days = train.index.sort_values()
        for i in range(7, len(days) - 6):
            delta = train.loc[days[i:]].mean() - train.loc[days[:i]].mean()
            candidates.append((delta, name, days[i]))
    if not candidates:
        return ObsResult(None, .5, 'At least one week of baseline and follow-up are required.')
    _, selected, onset = max(candidates, key=lambda item: item[0])
    g = next(g for name, g in groups if name == selected)
    hold = g[g['_split'] == 1]
    bounds, changes = [], []
    for block in range(4):
        part = hold[hold['_block'] == block]
        before, after = part[part['_day'] < onset], part[part['_day'] >= onset]
        if len(before) < 7 or len(after) < 7:
            return ObsResult(None, .5, 'Insufficient independent baseline or follow-up days.')
        for metric in ('_sector', '_contrast'):
            a, b = before[metric].dropna(), after[metric].dropna()
            if len(a) < 7 or len(b) < 7:
                return ObsResult(None, .5, 'Insufficient control measurements.')
            delta = float(b.mean() - a.mean())
            variance = float(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
            # One-sided Chebyshev upper bound, adjusted for all sector/time tests.
            p = 1.0 if delta <= 0 else min(1.0, variance / (variance + delta * delta))
            bounds.append(min(1.0, p * len(groups) * 8))
            changes.append(delta)
    significant = max(bounds) < .05
    confidence = min(.95, 1 - max(bounds)) if significant else .5
    label = ', '.join(map(str, selected if isinstance(selected, tuple) else (selected,)))
    return ObsResult(significant, confidence,
                     f'{label}: change from {onset.date()}, smallest six-hour increase '
                     f'{min(changes):.2f} percentage points against baseline and controls; '
                     f'adjusted bound assuming independent days {max(bounds):.3g}.',
                     {'sector': label, 'onset': str(onset), 'minimum_change_pp': min(changes),
                      'adjusted_bound': max(bounds), 'weighted_by_calls': calls in df})


PRIMITIVES: dict[str, Callable[..., ObsResult]] = {
    "persistent_local_shift": persistent_local_shift,
    "table_flag": table_flag,
    "metric_shift": metric_shift,
    "dominant_metric": dominant_metric,
    "log_error_shift": log_error_shift,
    "time_of_day_share": time_of_day_share,
    "symptom_value_share": symptom_value_share,
    "concentration": concentration,
    "metric_in_windows": metric_in_windows,
    "onset_tracks_reference": onset_tracks_reference,
    "event_near_onset": event_near_onset,
    "alarm_overlap": alarm_overlap,
    "entity_event_precedes": entity_event_precedes,
}
