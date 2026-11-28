"""Adapter for Huawei telco alarm datasets (gCastle / NeurIPS 2023 CSL competition, MIT licence).

Source: https://github.com/gcastle-hub/dataset (csl_espk/dataset_*).
Each labelled incident is an *alarm storm*: a set of alarm types that fired together, with
one ground-truth root-cause alarm type (rca_prior.csv). We also have the raw alarm log
(alarm type, device, start/end), partial expert knowledge of causal links between alarm
types (causal_prior.npy: 1 = known link, 0 = known no-link, -1 = unknown) and the device
topology.

Dr. House framing:
  obvious answer  = the loudest alarm (most frequent in the network) - what a NOC operator blames
  hidden cause    = the alarm that fires FIRST on the affected devices and causally EXPLAINS the rest
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ..core.events import Dataset, Source

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "external" / "huawei" / "csl_espk"
NETWORKS = [1, 2, 3, 5, 6]  # datasets that ship incident labels
WINDOW = 120  # time units: two alarms "co-occur" when they start within this window on the same / adjacent device


@lru_cache(maxsize=8)
def network_stats(net: int) -> dict[str, Any]:
    """History statistics learned from the raw alarm log (no incident labels used)."""
    d = DATA_DIR / f"dataset_{net}"
    a = pd.read_csv(d / "alarm.csv").sort_values("start_timestamp")
    max_snap = max((max(t) for t in incidents(net)["types"] if t), default=0) if (d / "rca_prior.csv").exists() else 0
    n_types = int(max(a.alarm_id.max() + 1, np.load(d / "causal_prior.npy").shape[0], max_snap + 1))
    topo_f = d / "topology.npy"
    topo = np.load(topo_f) if topo_f.exists() else None
    first = np.zeros((n_types, n_types))  # first[i, j] = # times i started before j (co-occurring)
    dev = a.device_id.to_numpy()
    typ = a.alarm_id.to_numpy()
    ts = a.start_timestamp.to_numpy()
    by_dev: dict[int, np.ndarray] = {}
    for dv in np.unique(dev):
        by_dev[int(dv)] = np.flatnonzero(dev == dv)
    neigh: dict[int, list[int]] = {}
    for dv in by_dev:
        nb = [dv]
        if topo is not None and dv < topo.shape[0]:
            nb += [int(x) for x in np.flatnonzero(topo[dv] + topo[:, dv]) if x in by_dev and x != dv]
        neigh[dv] = nb
    for dv, idx in by_dev.items():
        pool = np.concatenate([by_dev[x] for x in neigh[dv]])
        pool = pool[np.argsort(ts[pool], kind="stable")]
        pts, ptyp = ts[pool], typ[pool]
        for i in idx:
            lo = np.searchsorted(pts, ts[i], side="right")
            hi = np.searchsorted(pts, ts[i] + WINDOW, side="right")
            if hi > lo:
                np.add.at(first, (typ[i], ptyp[lo:hi]), 1)
    np.fill_diagonal(first, 0)
    counts = np.bincount(typ, minlength=n_types)
    prior = np.load(d / "causal_prior.npy").astype(int)
    if prior.shape[0] < n_types:
        p2 = -np.ones((n_types, n_types), int)
        p2[: prior.shape[0], : prior.shape[1]] = prior
        prior = p2
    # learned links: i -> j when i clearly tends to start before j (and experts did not rule it out)
    tot = first + first.T
    ratio = np.divide(first, tot, out=np.full_like(first, 0.5), where=tot > 0)
    learned = (ratio >= 0.7) & (tot >= 30) & (prior != 0)
    graph = (prior == 1) | learned
    np.fill_diagonal(graph, False)
    return {"first": first, "ratio": ratio, "tot": tot, "counts": counts, "prior": prior, "graph": graph,
            "n_alarms": len(a), "n_devices": int(a.device_id.nunique()), "n_types": n_types}


def incidents(net: int) -> pd.DataFrame:
    r = pd.read_csv(DATA_DIR / f"dataset_{net}" / "rca_prior.csv")
    r["types"] = r.simplified_snapshot.str.strip("()").str.split(",").map(lambda xs: [int(x) for x in xs if x.strip()])
    r["root"] = r.simplified_root_cause.astype(int)
    return r[["types", "root"]]


def list_cases() -> list[str]:
    out = []
    for net in NETWORKS:
        f = DATA_DIR / f"dataset_{net}" / "rca_prior.csv"
        if f.exists():
            out += [f"net{net}_inc{i}" for i in range(len(incidents(net)))]
    return out


def _reach(graph: np.ndarray, src: int, allowed: set[int]) -> set[int]:
    seen, stack = {src}, [src]
    while stack:
        u = stack.pop()
        for v in np.flatnonzero(graph[u]):
            v = int(v)
            if v in allowed and v not in seen:
                seen.add(v)
                stack.append(v)
    return seen - {src}


def features(net: int, types: list[int]) -> pd.DataFrame:
    st = network_stats(net)
    S = set(types)
    rows = []
    cnt = st["counts"]
    rank = {t: i for i, t in enumerate(sorted(types, key=lambda t: -cnt[t]))}
    for r in types:
        others = [x for x in types if x != r]
        tot = st["tot"][r, others]
        w = tot > 0
        prec = float((st["first"][r, others][w].sum()) / max(tot[w].sum(), 1)) if w.any() else 0.5
        reach = _reach(st["graph"], r, S)
        parents = [x for x in others if st["graph"][x, r]]
        rows.append({
            "alarm": f"A{r}", "type": r, "count": int(cnt[r]), "loud_rank": rank[r] + 1,
            "precedence": round(prec, 3), "co_occurrences": int(tot.sum()),
            "explains": round(len(reach) / max(len(others), 1), 3), "n_explained": len(reach),
            "n_parents": len(parents), "parents": ",".join(f"A{p}" for p in parents[:5]),
            "expert_links_out": int((st["prior"][r, others] == 1).sum()),
        })
    return pd.DataFrame(rows)


def load_case(case: str) -> tuple[Dataset, dict[str, Any]]:
    net, inc = case.split("_")
    net_i, inc_i = int(net[3:]), int(inc[3:])
    row = incidents(net_i).iloc[inc_i]
    types, root = row["types"], int(row["root"])
    st = network_stats(net_i)
    feat = features(net_i, types)
    tables = {"storm": feat[["alarm", "type", "count", "loud_rank"]], "history": feat[["alarm", "precedence", "co_occurrences"]],
              "knowledge": feat[["alarm", "explains", "n_explained", "n_parents", "parents", "expert_links_out"]]}
    sources = {
        "noc": Source("noc", "NOC alarm console", ["storm"], 0.9, description="Which alarm types are active and how loud they are."),
        "history": Source("history", "Alarm history (per device & neighbours)", ["history"], 0.85,
                          description=f"{st['n_alarms']:,} historical alarms on {st['n_devices']} devices: who usually fires first."),
        "knowledge": Source("knowledge", "Expert causal links + topology", ["knowledge"], 0.8,
                            description="Partial expert knowledge of which alarm causes which, plus links learned from history."),
    }
    n = len(types)
    obs, hyps = {}, {}
    for t in types:
        a = f"A{t}"
        obs[f"{a}|loud"] = {"question": f"Is {a} one of the 3 loudest alarms in the storm?", "primitive": "table_flag",
                            "sources": ["noc"], "params": {"table": "storm", "key": a, "col": "loud_rank", "op": "<=", "threshold": 3}}
        obs[f"{a}|first"] = {"question": f"Does {a} usually fire BEFORE the other alarms of this storm?", "primitive": "table_flag",
                             "sources": ["history"], "params": {"table": "history", "key": a, "col": "precedence", "op": ">=", "threshold": 0.6,
                                                                "scale": 0.25, "n_col": "co_occurrences"}}
        obs[f"{a}|explains"] = {"question": f"Do known causal links from {a} reach a large part (≥30 %) of the storm?", "primitive": "table_flag",
                                "sources": ["knowledge"], "params": {"table": "knowledge", "key": a, "col": "explains", "op": ">=", "threshold": 0.3, "scale": 0.4}}
        obs[f"{a}|has_cause"] = {"question": f"Is another alarm in the storm a known cause of {a}?", "primitive": "table_flag",
                                 "sources": ["knowledge"], "params": {"table": "knowledge", "key": a, "col": "n_parents", "op": ">=", "threshold": 1, "scale": 1}}
    loud_share = feat.set_index("type")["count"] / feat["count"].sum()
    for t in types:
        a = f"A{t}"
        exp = {}
        for u in types:
            b = f"A{u}"
            if u == t:
                exp.update({f"{b}|loud": 0.45, f"{b}|first": 0.85, f"{b}|explains": 0.8, f"{b}|has_cause": 0.15})
            else:
                exp.update({f"{b}|first": 0.3, f"{b}|explains": 0.25, f"{b}|has_cause": 0.55})
        hyps[a] = {
            "name": f"Alarm {a} is the root cause",
            # what a NOC operator does: blame what is loudest
            "prior": 0.95 * (0.5 / n + 0.5 * float(loud_share[t])),
            "obvious": bool(feat.loc[feat.type == t, "loud_rank"].iloc[0] == 1),
            "mechanism": f"{a} fails first; the failure propagates over device links and triggers the other alarms of the storm.",
            "chain": [f"{a} fires first", "Failure propagates to linked devices", "Dependent alarms fire", "Alarm storm in the NOC"],
            "action": f"Work on {a} first; suppress the dependent alarms it explains.",
            "expects": exp,
            "alarm": t,
        }
    hyps["unknown"] = {"name": "Root cause outside this storm", "prior": 0.05, "mechanism": "None of the active alarms explains the storm.",
                       "chain": ["Hidden fault", "Alarm storm"], "action": "Escalate.", "expects": {}}
    kb = {"title": f"Telco alarm storm (Huawei network {net_i}, incident {inc_i})", "symptom": {"alert_from_meta": True},
          "initial_sources": ["noc"], "observations": obs, "hypotheses": hyps}
    loudest = feat.sort_values("loud_rank").alarm.iloc[0]
    meta = {
        "title": f"Alarm storm: {n} alarm types at once (network {net_i})",
        "symptom_summary": f"Real Huawei telco network (gCastle, MIT). {n} alarm types are firing together; the loudest is {loudest}. "
                           f"Which one is the root cause?",
        "alert_time": "2026-01-01 00:00:00", "end_time": "2026-01-01 01:00:00",
        "external": "Huawei gCastle CSL datasets (MIT)",
    }
    truth = {"cause": f"A{root}", "mode": "real", "explanation": f"Ground truth root-cause alarm: A{root} (Huawei label)."}
    return Dataset(case, case, tables, sources, truth=truth, meta=meta), kb
