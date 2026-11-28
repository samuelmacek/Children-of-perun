"""Knowledge base learned from the TRAIN split of the unified telco RCA dataset.

The hand-written adapters (``telecomts.py``, ``optical_failure.py`` ...) only know
a few causes each. The unified dataset v2.2 has 23 fault categories over five
real domains, so here the case definition is *learned* per domain:

* observations: binary KPI checks ``kpi >= t`` / ``kpi <= t``; thresholds are
  train-split quantiles chosen by information gain about the fault category,
* ``expects[h][o]``: Laplace-smoothed P(check true | category h) on train,
* priors: smoothed train frequencies, shrunk towards uniform so the base-rate
  guard still has meaning,
* sources: KPIs are grouped into data sources (RF/PHY, MAC, traffic, optical
  power, ...), so the engine still investigates source by source.

Only ``kpi_summary`` (an observable field) is read at inference time. Labels are
used exclusively to fit the model on the training split and, in benchmarks,
to score a verdict after it has been produced.

    >>> model = fit("telecomts")                      # learns on split == "train"
    >>> ds, kb = load_record(record, model)           # record from load_unified()
    >>> inv = Engine(ds, kb).run()
"""
from __future__ import annotations

import copy
import math
from collections import Counter
from functools import lru_cache
from dataclasses import dataclass, field
from typing import Any, Iterable

import numpy as np
import pandas as pd

from ..core.events import Dataset, Source
from . import unified

# Domains whose category is a real cause class. Huawei labels are a root alarm
# id inside one category (alarm_storm) and stay with ``huawei_alarms``.
DOMAINS = ("telecomts", "optical", "optical_soft", "cisco_telemetry")

QUANTILES = (0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95)
MAX_OBS = 16              # minimum learned checks per domain
OBS_PER_CLASS = 0         # checks reserved per class (val grid: >0 adds correlated checks, more wrong claims)
MAX_PER_FEATURE = 2       # at most two thresholds on one KPI
EXPECT_CLIP = (0.03, 0.97)
PRIOR_SHRINK = 0.5        # prior = (1-s) * train frequency + s * uniform
UNKNOWN_PRIOR = 0.04
SKIP = {"sampling_rate_hz", "row_count", "router_count", "device_count"}

# keyword -> (source id, title, reliability); first match wins
SOURCE_RULES: tuple[tuple[tuple[str, ...], str, str, float], ...] = (
    (("rsrp", "rsrq", "sinr", "snr", "bler", "cqi", "ri_"), "rf_phy", "RF / PHY layer (RSRP, SNR, BLER)", 0.85),
    (("mcs", "prb", "nprb", "sched", "harq"), "mac_sched", "MAC scheduler (MCS, PRB)", 0.85),
    (("bytes", "buffer", "throughput", "tx_", "rx_", "latency", "delay"), "traffic", "User traffic (bytes, buffer, latency)", 0.9),
    (("osnr", "ber", "q_factor", "cd_"), "qot", "Optical quality of transmission (OSNR, BER, Q)", 0.9),
    (("power", "pin", "pout"), "optical_power", "Amplifier / channel optical power", 0.9),
    (("bgp", "route", "routes"), "routing", "Routing control plane (BGP, routes)", 0.9),
    (("carrier", "drops", "flap", "interface"), "interfaces", "Interface counters (drops, carrier)", 0.9),
)


def _source_for(feature: str) -> tuple[str, str, float]:
    f = feature.lower()
    for keys, sid, title, rel in SOURCE_RULES:
        if any(k in f for k in keys):
            return sid, title, rel
    return "metrics", "Other KPIs", 0.85


@dataclass
class Check:
    obs_id: str
    feature: str
    op: str
    threshold: float
    scale: float
    source: str
    gain: float


@dataclass
class Model:
    domain: str
    classes: list[str]
    priors: dict[str, float]
    checks: list[Check]
    expects: dict[str, dict[str, float]]
    sources: dict[str, tuple[str, float]]
    obvious: str
    n_train: int
    initial_source: str
    notes: list[str] = field(default_factory=list)


def _numeric_kpis(rec: dict[str, Any]) -> dict[str, float]:
    out = {}
    for k, v in (rec.get("kpi_summary") or {}).items():
        if k in SKIP or isinstance(v, bool):
            continue
        if isinstance(v, (int, float)) and math.isfinite(float(v)):
            out[k] = float(v)
    return out


def _entropy(counts: Iterable[int]) -> float:
    c = np.asarray(list(counts), dtype=float)
    n = c.sum()
    if n <= 0:
        return 0.0
    p = c[c > 0] / n
    return float(-(p * np.log2(p)).sum())


@lru_cache(maxsize=2)
def _all_records(path: str | None = None) -> tuple[dict[str, Any], ...]:
    return tuple(unified.load_unified(path or unified.DEFAULT_DATASET_PATH, include_labels=True))


def records(domain: str, split: str, path: str | None = None, include_labels: bool = True) -> list[dict[str, Any]]:
    """Records of one domain and split (deep copies; labels stripped on request)."""
    out = [r for r in _all_records(path) if r["domain"] == domain and r["split"] == split]
    return [copy.deepcopy(r) if include_labels else unified.strip_labels(r) for r in out]


def fit(domain: str, splits: tuple[str, ...] = ("train",), path: str | None = None) -> Model:
    """Learn checks, expectations and priors for one domain from labelled splits."""
    recs = [r for s in splits for r in records(domain, s, path)]
    if not recs:
        raise ValueError(f"no records for domain={domain} splits={splits}")
    y = [r["ground_truth"]["fault_category"] for r in recs]
    X = pd.DataFrame([_numeric_kpis(r) for r in recs])
    keep = [c for c in X.columns if X[c].notna().mean() >= 0.8 and X[c].nunique(dropna=True) > 1]
    X = X[keep]
    classes = sorted(set(y))
    yi = np.array([classes.index(v) for v in y])
    h0 = _entropy(np.bincount(yi, minlength=len(classes)))

    cands: list[Check] = []
    for feat in X.columns:
        col = X[feat].to_numpy(dtype=float)
        ok = ~np.isnan(col)
        vals = col[ok]
        iqr = float(np.subtract(*np.percentile(vals, [75, 25]))) or float(np.std(vals)) or 1.0
        seen: set[float] = set()
        for q in QUANTILES:
            t = float(np.quantile(vals, q))
            if t in seen:
                continue
            seen.add(t)
            flag = col[ok] >= t
            if flag.all() or (~flag).all():
                continue
            yo = yi[ok]
            n = len(yo)
            hc = (flag.sum() / n) * _entropy(np.bincount(yo[flag], minlength=len(classes))) + \
                 ((~flag).sum() / n) * _entropy(np.bincount(yo[~flag], minlength=len(classes)))
            gain = (h0 - hc) * ok.mean()
            op = ">=" if q >= 0.5 else "<="  # phrase low quantiles as "is low"
            sid = _source_for(feat)[0]
            cands.append(Check(f"{sid}|{feat}_{'hi' if op == '>=' else 'lo'}_{q:g}", feat, op, t,
                               max(iqr / 2.0, 1e-9), sid, gain))

    # one-vs-rest score: how well a check separates class k from the rest,
    # with both groups weighted equally so that small classes get checks too
    def ovr(c: Check, k: int) -> float:
        col = X[c.feature].to_numpy(dtype=float)
        ok = ~np.isnan(col)
        flag = (col >= c.threshold) if c.op == ">=" else (col <= c.threshold)
        pos, neg = ok & (yi == k), ok & (yi != k)
        if pos.sum() == 0 or neg.sum() == 0:
            return 0.0
        a = (flag[pos].sum() + 1) / (pos.sum() + 2)
        b = (flag[neg].sum() + 1) / (neg.sum() + 2)
        return abs(math.log(a / b)) + abs(math.log((1 - a) / (1 - b)))

    budget = max(MAX_OBS, OBS_PER_CLASS * len(classes))
    chosen: list[Check] = []
    per_feat: Counter[str] = Counter()

    def take(c: Check) -> bool:
        if c in chosen or per_feat[c.feature] >= MAX_PER_FEATURE:
            return False
        if any(o.feature == c.feature and abs(o.threshold - c.threshold) <= 0.25 * c.scale for o in chosen):
            return False
        chosen.append(c)
        per_feat[c.feature] += 1
        return True

    ranked = {k: sorted(cands, key=lambda c, k=k: -ovr(c, k)) for k in range(len(classes))}
    for rnd in range(OBS_PER_CLASS):
        for k in range(len(classes)):
            for c in ranked[k]:
                if take(c):
                    break
    for c in sorted(cands, key=lambda c: -c.gain):
        if len(chosen) >= budget:
            break
        take(c)

    expects: dict[str, dict[str, float]] = {h: {} for h in classes}
    for c in chosen:
        col = X[c.feature].to_numpy(dtype=float)
        ok = ~np.isnan(col)
        flag = (col >= c.threshold) if c.op == ">=" else (col <= c.threshold)
        for k, h in enumerate(classes):
            m = ok & (yi == k)
            p = (flag[m].sum() + 1.0) / (m.sum() + 2.0)
            expects[h][c.obs_id] = float(min(EXPECT_CLIP[1], max(EXPECT_CLIP[0], p)))

    freq = Counter(y)
    k = len(classes)
    priors = {h: (1 - PRIOR_SHRINK) * (freq[h] + 1) / (len(y) + k) + PRIOR_SHRINK / k for h in classes}
    z = sum(priors.values())
    priors = {h: (1 - UNKNOWN_PRIOR) * p / z for h, p in priors.items()}

    sources: dict[str, tuple[str, float]] = {}
    for c in chosen:
        sid, title, rel = _source_for(c.feature)
        sources[sid] = (title, rel)
    gain_by_src: Counter[str] = Counter()
    for c in chosen:
        gain_by_src[c.source] += c.gain
    # start where an operator would look first: the source with the weakest
    # single signal, so that the engine has to go beyond the first impression
    initial = min(gain_by_src, key=lambda s: (gain_by_src[s], s)) if len(gain_by_src) > 1 else next(iter(gain_by_src))
    return Model(domain, classes, priors, chosen, expects, sources, freq.most_common(1)[0][0], len(recs), initial)


def load_record(record: dict[str, Any], model: Model) -> tuple[Dataset, dict[str, Any]]:
    """Build a Dataset + case definition for one unified record (labels ignored)."""
    kpis = _numeric_kpis(record)
    summary = pd.DataFrame([{"kpi": k, "mean": v} for k, v in kpis.items()])
    if summary.empty:
        summary = pd.DataFrame(columns=["kpi", "mean"])
    tables = {"summary": summary}
    sources = {sid: Source(sid, title, ["summary"], rel, description=f"Learned KPI group '{sid}'.")
               for sid, (title, rel) in model.sources.items()}

    obs: dict[str, dict[str, Any]] = {}
    for c in model.checks:
        word = "at least" if c.op == ">=" else "at most"
        obs[c.obs_id] = {
            "question": f"Is {c.feature} {word} {c.threshold:.4g}?",
            "primitive": "table_flag",
            "sources": [c.source],
            "params": {"table": "summary", "key": c.feature, "col": "mean", "op": c.op,
                       "threshold": c.threshold, "scale": c.scale, "key_col": "kpi"},
        }

    hyps: dict[str, dict[str, Any]] = {}
    for h in model.classes:
        hyps[h] = {
            "name": h.replace("_", " ").capitalize(),
            "prior": model.priors[h],
            "obvious": h == model.obvious,
            "chain": [],
            "mechanism": f"Pattern of KPI checks learned for '{h}' on {model.n_train} training incidents.",
            "expects": dict(model.expects[h]),
            "action": "",
        }
    hyps["unknown"] = {"name": "Unknown root cause", "prior": UNKNOWN_PRIOR, "obvious": False, "chain": [],
                       "mechanism": "None of the learned patterns explains the KPIs.", "expects": {}, "action": "Escalate."}

    iid = record.get("incident_id", "record")
    kb = {"title": f"{model.domain} incident {iid}", "symptom": {"alert_from_meta": True},
          "initial_sources": [model.initial_source], "observations": obs, "hypotheses": hyps}
    gt = record.get("ground_truth")
    truth = {"cause": gt["fault_category"], "mode": "real", "explanation": "unified ground truth"} if gt else None
    meta = {"title": kb["title"], "symptom_summary": record.get("symptom_summary", ""),
            "alert_time": "2026-01-01 00:00:00", "end_time": "2026-01-01 01:00:00",
            "external": record.get("source_dataset", "")}
    return Dataset(iid, iid, tables, sources, truth=truth, meta=meta), kb
