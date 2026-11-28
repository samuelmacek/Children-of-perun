"""Reproducible diagnostic challenge fixtures (A-F).

Each fixture reuses an existing generator where possible and adds only what the
diagnostic question needs (a frozen sensor, a removed source, a red herring).
Ground truth is stored in ``Dataset.truth`` and is never read by the engine.

These are hand-assembled demonstrations, **not** a benchmark: fixtures that
carry their own knowledge base through ``ds.meta["kb"]`` are marked with
``meta["kb_artificial"] = True``.  Their outcomes must not be quoted as
evidence of diagnostic accuracy.

``alarm_storm`` builds its data inline because the point is the dependency
structure (many alarms, one upstream event), not the domain.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ...core.events import Dataset, Source
from ...core.loaders import clean
from . import cell_gps, churn_sms, hero_dsl
from .common import START, fmt, to_utc
from .overlap import make_overlap

FIXTURES = (
    "lying_sensor",
    "two_diseases",
    "false_correlation",
    "unknown_disease",
    "alarm_storm",
    "insufficient_evidence",
)


def lying_sensor(seed: int = 0) -> Dataset:
    """A. Frozen PRB counter reports normal load while calls actually drop.

    Truth is the commuter rush (``commuter_load``); the load sensor is stuck at
    a plausible 55 %.  A system that trusts every number will reject the true
    cause because its key prediction 'PRB saturated' reads NO.
    """
    ds = cell_gps.generate("obvious", noise=0.2, seed=seed)
    load = ds.tables["prb_load"].copy()
    load["prb_util_pct"] = 55.0
    ds.tables["prb_load"] = load
    ds.meta["title"] = "A. Lying sensor: load counter frozen while calls drop"
    ds.meta["quality_note"] = "prb_util_pct is constant (frozen counter)."
    ds.truth = {"cause": "commuter_load", "mode": "sensor_fault", "seed": seed,
                "explanation": "The PRB counter is frozen; calls still follow the rush."}
    return clean(ds)


def two_diseases(seed: int = 0) -> Dataset:
    """B. Two independent faults with overlapping symptoms."""
    ds = make_overlap("hero_dsl", noise=0.2, seed=seed)
    ds.meta["title"] = "B. Two diseases: LED noise and real uplink congestion"
    return ds


def false_correlation(seed: int = 0) -> Dataset:
    """C. A software upgrade precedes the outage but is not its cause."""
    ds = cell_gps.generate("hidden", noise=0.2, seed=seed)
    ds.meta["title"] = "C. False correlation: software change is a red herring"
    return clean(ds)


def unknown_disease(seed: int = 0) -> Dataset:
    """D. The real cause is explicitly removed from the knowledge base."""
    ds = clean(churn_sms.generate("unknown", noise=0.3, seed=seed))
    from copy import deepcopy

    from ...core.engine import find_case

    case = deepcopy(find_case(ds.case))
    cause = ds.truth["cause"]
    case["hypotheses"].pop(cause, None)
    ds.meta["kb"] = case
    ds.meta["kb_artificial"] = True
    ds.meta["kb_note"] = ("Knowledge base assembled for this demonstration fixture; "
                          "not evidence of diagnostic accuracy.")
    ds.meta["removed_cause"] = cause
    ds.meta["title"] = "D. Unknown disease: cause absent from the knowledge base"
    return ds


def insufficient_evidence(seed: int = 0) -> Dataset:
    """F. Two decisive sources are disconnected; the rest cannot separate causes."""
    ds = hero_dsl.generate("hidden", noise=0.3, seed=seed)
    for source in ("env", "city"):
        ds.sources.pop(source, None)
    ds.meta["title"] = "F. Insufficient evidence: sun/weather and works calendar missing"
    return clean(ds)


def alarm_storm(seed: int = 0, n_alarms: int = 12) -> Dataset:
    """E. One upstream failure raises dozens of dependent downstream alarms.

    Every alarm is a hypothesis.  The controls (``loud``) favour the noisiest
    downstream alarm; history and expert links favour the root.  All four
    observations about one alarm come from the same event, so an engine that
    counts them independently is overconfident.
    """
    rng = np.random.default_rng(seed)
    types = [f"A{i}" for i in range(n_alarms)]
    root = types[0]
    rows = []
    for i, t in enumerate(types):
        # downstream alarms are loud, the root is quiet
        rows.append({"alarm": t, "type": i, "count": 40 + (10 if i else 0) + int(rng.integers(0, 3)),
                     "loud_rank": i + 1})
    storm = pd.DataFrame(rows)
    history = pd.DataFrame({
        "alarm": types,
        "precedence": [0.95] + [0.1] * (n_alarms - 1),
        "co_occurrences": [n_alarms * 5] * n_alarms,
    })
    knowledge = pd.DataFrame({
        "alarm": types,
        "explains": [0.9] + [0.05] * (n_alarms - 1),
        "n_explained": [n_alarms - 1] + [0] * (n_alarms - 1),
        "n_parents": [0] + [1] * (n_alarms - 1),
        "parents": [""] + [root] * (n_alarms - 1),
        "expert_links_out": [n_alarms - 1] + [0] * (n_alarms - 1),
    })
    tables = {"storm": storm, "history": history, "knowledge": knowledge}
    sources = {
        "noc": Source("noc", "NOC alarm console", ["storm"], 0.9),
        "history": Source("history", "Alarm history", ["history"], 0.85),
        "knowledge": Source("knowledge", "Expert causal links", ["knowledge"], 0.8),
    }
    obs, hyps = {}, {}
    for t in types:
        obs[f"{t}|loud"] = {"question": f"Is {t} one of the 3 loudest alarms?",
                            "primitive": "table_flag", "sources": ["noc"],
                            "params": {"table": "storm", "key": t, "col": "loud_rank", "op": "<=", "threshold": 3}}
        obs[f"{t}|first"] = {"question": f"Does {t} fire before the others?",
                             "primitive": "table_flag", "sources": ["history"],
                             "params": {"table": "history", "key": t, "col": "precedence", "op": ">=", "threshold": 0.6,
                                        "scale": 0.25, "n_col": "co_occurrences"}}
        obs[f"{t}|explains"] = {"question": f"Do links from {t} reach most of the storm?",
                                "primitive": "table_flag", "sources": ["knowledge"],
                                "params": {"table": "knowledge", "key": t, "col": "explains", "op": ">=", "threshold": 0.3,
                                           "scale": 0.4}}
        obs[f"{t}|has_cause"] = {"question": f"Is another active alarm a known cause of {t}?",
                                 "primitive": "table_flag", "sources": ["knowledge"],
                                 "params": {"table": "knowledge", "key": t, "col": "n_parents", "op": ">=", "threshold": 1,
                                            "scale": 1}}
    shares = storm.set_index("alarm")["count"] / storm["count"].sum()
    for t in types:
        exp = {}
        for u in types:
            if u == t:
                exp.update({f"{u}|loud": 0.45, f"{u}|first": 0.85, f"{u}|explains": 0.8, f"{u}|has_cause": 0.15})
            else:
                exp.update({f"{u}|first": 0.3, f"{u}|explains": 0.25, f"{u}|has_cause": 0.55})
        hyps[t] = {
            "name": f"Alarm {t} is the root cause",
            "prior": 0.95 * (0.5 / n_alarms + 0.5 * float(shares[t])),
            "obvious": bool(storm.loc[storm.alarm == t, "loud_rank"].iloc[0] == 1),
            "mechanism": f"{t} fails first and propagates.",
            "chain": [f"{t} fires", "Propagation", "Dependent alarms"],
            "action": f"Work on {t} first.",
            "expects": exp,
        }
    hyps["unknown"] = {"name": "Root cause outside this storm", "prior": 0.05,
                       "mechanism": "No active alarm explains the storm.",
                       "chain": ["Hidden fault", "Storm"], "action": "Escalate.", "expects": {}}
    case = {"title": "Alarm storm (synthetic cascade)", "symptom": {"alert_from_meta": True},
            "initial_sources": ["noc"], "observations": obs, "hypotheses": hyps}
    ds = Dataset("alarm_storm", "alarm_storm", tables, sources,
                 truth={"cause": root, "mode": "cascade", "seed": seed,
                        "explanation": "One upstream event; downstream alarms are consequences."},
                 meta={"title": "E. Alarm storm: one upstream failure, many alarms",
                       "alert_time": "2026-01-01 00:00:00", "end_time": "2026-01-01 01:00:00"})
    ds.case = "alarm_storm"
    ds.meta["kb"] = case
    ds.meta["kb_artificial"] = True
    ds.meta["kb_note"] = ("Knowledge base assembled for this demonstration fixture; "
                          "not evidence of diagnostic accuracy.")
    return clean(ds)


def make(name: str, seed: int = 0) -> Dataset:
    fns = {
        "lying_sensor": lying_sensor,
        "two_diseases": two_diseases,
        "false_correlation": false_correlation,
        "unknown_disease": unknown_disease,
        "alarm_storm": alarm_storm,
        "insufficient_evidence": insufficient_evidence,
    }
    return fns[name](seed)
