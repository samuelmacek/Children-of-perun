"""Adapter for the public RCAEval benchmark (real microservice failures, MIT licence).

RCAEval: Pham et al., "RCAEval: A Benchmark for Root Cause Analysis of Microservice
Systems with Telemetry Data", arXiv 2412.17015. https://huggingface.co/datasets/phamquiluan/RCAEval

Each case = one injected fault (cpu, mem, disk, delay, loss, socket) in one service.
We turn it into a Dr. House case:
  * symptom    = the monitoring alert (time of fault injection), what on-call sees first
  * sources    = APM (latency / errors / load) -> infrastructure (cpu, mem, disk, socket) -> logs
  * hypotheses = every (service, fault type) pair + "unknown"
The knowledge base for this domain is generated from the metric names, so the engine
core stays unchanged. Ground truth is used only for scoring.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from ..core.events import Dataset, Source

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "external" / "rcaeval"

APM_KINDS = ["latency-90", "latency-50", "error", "workload"]
INFRA_KINDS = ["cpu", "mem", "diskio", "socket"]
FAULTS = {
    "cpu": "CPU exhaustion",
    "mem": "memory leak / pressure",
    "disk": "disk I/O stress",
    "delay": "network delay",
    "loss": "packet loss",
    "socket": "socket exhaustion",
}
# P(metric of the ROOT service shifts | fault type)
OWN = {
    "cpu": {"cpu": 0.92, "latency-90": 0.6, "latency-50": 0.5},
    "mem": {"mem": 0.92, "latency-90": 0.45},
    "disk": {"diskio": 0.9, "latency-90": 0.5, "cpu": 0.4},
    "socket": {"socket": 0.9, "latency-90": 0.55, "error": 0.4},
    "delay": {"latency-50": 0.92, "latency-90": 0.92, "cpu": 0.15},
    "loss": {"latency-90": 0.8, "latency-50": 0.5, "error": 0.55, "log_errors": 0.7},
}
OWN_DEFAULT = {"cpu": 0.12, "mem": 0.12, "diskio": 0.12, "socket": 0.12, "latency-90": 0.4, "latency-50": 0.35,
               "error": 0.25, "workload": 0.4, "log_errors": 0.35}
# P(metric of ANOTHER service shifts) - propagation / noise
OTHER = {"cpu": 0.08, "mem": 0.08, "diskio": 0.08, "socket": 0.08, "latency-90": 0.3, "latency-50": 0.25,
         "error": 0.2, "workload": 0.35, "log_errors": 0.2}
# P(resource kind is the root service's strongest anomaly | fault)
DOMINANT = {
    "cpu": {"cpu": 0.8, "mem": 0.1, "socket": 0.1, "diskio": 0.1},
    "mem": {"mem": 0.8, "cpu": 0.15, "socket": 0.1, "diskio": 0.1},
    "disk": {"diskio": 0.75, "cpu": 0.25, "mem": 0.1, "socket": 0.1},
    "socket": {"socket": 0.6, "cpu": 0.3, "mem": 0.15, "diskio": 0.1},
    "delay": {"cpu": 0.3, "mem": 0.3, "socket": 0.3, "diskio": 0.2},
    "loss": {"cpu": 0.25, "mem": 0.35, "socket": 0.35, "diskio": 0.1},
}
ENTRY = {"latency-90": 0.65, "latency-50": 0.55, "error": 0.35}  # the entry service (frontend) sees everything


def list_cases(data_dir: Path = DATA_DIR) -> list[str]:
    return sorted(p.name for p in data_dir.glob("re*_*") if (p / "metrics.parquet").exists())


def case_index(data_dir: Path = DATA_DIR) -> pd.DataFrame | None:
    f = data_dir / "cases.parquet"
    return pd.read_parquet(f) if f.exists() else None


def _split(col: str) -> tuple[str, str] | None:
    if "_" not in col:
        return None
    svc, kind = col.rsplit("_", 1)
    return svc, kind


def load_case(case: str, data_dir: Path = DATA_DIR) -> tuple[Dataset, dict[str, Any]]:
    d = data_dir / case
    m = pd.read_parquet(d / "metrics.parquet")
    m["time"] = pd.to_datetime(m["time"], unit="s")
    inject = pd.to_datetime(int(float((d / "inject_time.txt").read_text(encoding='utf-8').strip())), unit="s")
    cols = {c: _split(c) for c in m.columns if c != "time"}
    cols = {c: s for c, s in cols.items() if s}
    apm_cols = [c for c, (_, k) in cols.items() if k in APM_KINDS]
    infra_cols = [c for c, (_, k) in cols.items() if k in INFRA_KINDS]
    tables = {"apm": m[["time"] + apm_cols], "infra": m[["time"] + infra_cols]}
    sources = {
        "apm": Source("apm", "APM: latency, errors, load", ["apm"], 0.9, description="Golden signals per service (what the on-call sees)."),
        "infra": Source("infra", "Infrastructure metrics", ["infra"], 0.95, description="CPU, memory, disk I/O, sockets per container."),
    }
    if (d / "logs.parquet").exists():
        lg = pd.read_parquet(d / "logs.parquet").rename(columns={"timestamp": "time"})
        lg["time"] = pd.to_datetime(lg["time"], unit="s")
        tables["logs"] = lg
        sources["logs"] = Source("logs", "Application logs", ["logs"], 0.8, description="Container logs (free text).")

    services = sorted({s for s, _ in cols.values()})
    roots = sorted({s for s, k in cols.values() if k == "cpu"})  # services we can actually blame
    entry = next((s for s in services if s.startswith("frontend") and "external" not in s), None)

    # ---------------- observations (generated from metric names)
    obs: dict[str, dict] = {}
    for c, (s, k) in cols.items():
        src = "apm" if k in APM_KINDS else "infra"
        obs[f"{s}|{k}"] = {
            "question": f"Did {s} {k} shift after the alert?",
            "primitive": "metric_shift",
            "sources": [src],
            "params": {"table": src, "col": c, "z": 4.0, "direction": "any" if k == "workload" else "up"},
        }
    for s in roots:  # which resource dominates -> separates fault types
        present = [k for k in INFRA_KINDS if f"{s}_{k}" in m.columns]
        for k in present:
            obs[f"{s}|dom_{k}"] = {
                "question": f"Is {k} the strongest anomaly of {s}?",
                "primitive": "dominant_metric",
                "sources": ["infra"],
                "params": {"table": "infra", "service": s, "kind": k, "kinds": present},
            }
    if "logs" in tables:
        for s in sorted(tables["logs"]["container_name"].dropna().unique()):
            obs[f"{s}|log_errors"] = {
                "question": f"Did {s} start logging errors after the alert?",
                "primitive": "log_error_shift",
                "sources": ["logs"],
                "params": {"table": "logs", "service": s},
            }

    # ---------------- hypotheses: (root service, fault) pairs
    hyps: dict[str, dict] = {}
    n = len(roots) * len(FAULTS)
    for s in roots:
        for f, fdesc in FAULTS.items():
            exp = {}
            for o in obs:
                os_, ok = o.split("|")
                if ok.startswith("dom_"):
                    exp[o] = DOMINANT[f].get(ok[4:], 0.15) if os_ == s else 0.5
                    continue
                if os_ == s:
                    exp[o] = OWN[f].get(ok, OWN_DEFAULT.get(ok, 0.3))
                elif os_ == entry and ok in ENTRY:
                    exp[o] = ENTRY[ok]
                else:
                    exp[o] = OTHER.get(ok, 0.2)
            key_metric = max(OWN[f], key=OWN[f].get)
            hyps[f"{s}|{f}"] = {
                "name": f"{s}: {fdesc}",
                "prior": 0.97 / n,
                "mechanism": f"{fdesc.capitalize()} in {s} degrades its {key_metric}; callers wait on it and latency propagates up to the user-facing frontend.",
                "chain": [f"{fdesc} in {s}", f"{s} {key_metric} anomaly", "Callers wait / retry", "Latency alert at the frontend"],
                "action": f"Inspect {s} ({key_metric}); mitigate the {fdesc} (scale / restart / roll back), then verify frontend latency recovers.",
                "expects": exp,
                "service": s,
                "fault": f,
            }
    hyps["unknown"] = {"name": "Something not in our knowledge base", "prior": 0.03, "mechanism": "No (service, fault) pattern fits.",
                       "chain": ["Unknown cause", "Latency alert"], "action": "Escalate.", "expects": {}}

    parts = case.split("_")
    true_svc, true_fault = parts[1], parts[2]
    system = {"ob": "Online Boutique", "ss": "Sock Shop", "tt": "Train Ticket"}.get(parts[0][-2:], parts[0])
    kb_case = {
        "title": f"{system}: latency alert (RCAEval {case})",
        "symptom": {"alert_from_meta": True},
        "initial_sources": ["apm"],
        "observations": obs,
        "hypotheses": hyps,
    }
    meta = {
        "title": f"{system}: user-facing latency alert",
        "symptom_summary": f"Real microservice failure from the public RCAEval benchmark ({case}). An alert fired at {inject:%H:%M:%S} UTC; "
                           f"{len(services)} services, {len(cols)} metrics" + (", logs" if "logs" in tables else "") + ". Which service is the root cause, and why?",
        "alert_time": str(inject),
        "end_time": str(m["time"].max()),
        "external": "RCAEval (MIT), arXiv 2412.17015",
    }
    truth = {"cause": f"{true_svc}|{true_fault}", "service": true_svc, "fault": true_fault, "mode": "real", "explanation":
             f"Injected {FAULTS.get(true_fault, true_fault)} in {true_svc} (RCAEval ground truth)."}
    ds = Dataset(case, case, tables, sources, truth=truth, meta=meta)
    return ds, kb_case


def service_ranking(posterior: dict[str, float], hyps: dict[str, dict]) -> list[tuple[str, float]]:
    """Aggregate (service, fault) posteriors to a per-service ranking."""
    agg: dict[str, float] = {}
    for h, p in posterior.items():
        s = hyps[h].get("service")
        if s:
            agg[s] = agg.get(s, 0.0) + p
    return sorted(agg.items(), key=lambda x: -x[1])
