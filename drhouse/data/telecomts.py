"""Adapter for the TelecomTS 5G test‑bed datasets.

The data lives under ``data/external/telecomts`` and consists of three
JSONL files (jammer – File, jammer – YouTube, and normal congestion).
Each line contains a ``statistics`` dictionary with KPI means.

The knowledge base defines four hypotheses:
  * ``cell_congestion`` (obvious, prior 0.50)
  * ``rf_jamming``      (prior 0.25)
  * ``weak_coverage``  (prior 0.15)
  * ``unknown``        (prior 0.10)

Only the ``table_flag`` primitive is used.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, List, Tuple, Dict
from functools import lru_cache
import json
import pandas as pd

from ..core.events import Dataset, Source

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "external" / "telecomts"

# --------------------------------------------------------------------------- helpers
@lru_cache(maxsize=8)
def _load_jsonl(path: Path) -> pd.DataFrame:
    """Read a JSONL file and return a DataFrame with flattened KPI means."""
    rows: List[Dict[str, Any]] = []
    with path.open(encoding='utf-8') as f:
        for line in f:
            rec = json.loads(line)
            stats = rec.get("statistics", {})
            flat = {k: v.get("mean") for k, v in stats.items()}
            rows.append(flat)
    return pd.DataFrame(rows)


@lru_cache(maxsize=8)
def _case_index() -> List[Tuple[str, Path]]:
    """Return a list of (case_id, file_path) tuples."""
    out: List[Tuple[str, Path]] = []

    # jammer – File
    p = DATA_DIR / "anomalous" / "jammer" / "File" / "processed" / "chunked.jsonl"
    if p.is_file():
        df = _load_jsonl(p)
        for i in range(df.shape[0]):
            out.append((f"jam_file_{i}", p))

    # jammer – YouTube
    p = DATA_DIR / "anomalous" / "jammer" / "YouTube" / "processed" / "chunked.jsonl"
    if p.is_file():
        df = _load_jsonl(p)
        for i in range(df.shape[0]):
            out.append((f"jam_yt_{i}", p))

    # normal congestion
    p = (
        DATA_DIR
        / "normal"
        / "stationary"
        / "Zone_A"
        / "congestion"
        / "File"
        / "processed"
        / "chunked.jsonl"
    )
    if p.is_file():
        df = _load_jsonl(p)
        for i in range(df.shape[0]):
            out.append((f"cong_file_{i}", p))

    return out


# --------------------------------------------------------------------------- public API
def list_cases() -> List[str]:
    """Deterministic list of case identifiers."""
    if not DATA_DIR.is_dir():
        return []
    return [cid for cid, _ in _case_index()]


def load_case(case: str) -> Tuple[Dataset, dict[str, Any]]:
    """
    Load a single record and construct a ``Dataset`` together with a
    knowledge‑base dictionary (``kb``) that uses only ``table_flag``.
    """
    mapping = {cid: p for cid, p in _case_index()}
    if case not in mapping:
        raise KeyError(f"Unknown case {case}")

    path = mapping[case]
    df = _load_jsonl(path)

    # each case corresponds to a single row in the DataFrame
    row_idx = int(case.split("_")[-1])
    row = df.iloc[row_idx]

    # ------------------------------------------------------------------- tables
    summary = pd.DataFrame(
        [
            {"kpi": k, "mean": float(v) if v is not None else float("nan")}
            for k, v in row.items()
        ]
    )
    tables = {"summary": summary}

    # ------------------------------------------------------------------- sources
    sources = {
        "traffic": Source(
            "traffic",
            "User traffic metrics (throughput, buffer, etc.)",
            ["summary"],
            0.9,
            description="Aggregated traffic‑related KPIs.",
        ),
        "mac_sched": Source(
            "mac_sched",
            "MAC scheduler metrics (PRB utilization, MCS)",
            ["summary"],
            0.85,
            description="Scheduler‑level resource usage.",
        ),
        "rf_phy": Source(
            "rf_phy",
            "RF/PHY layer metrics (RSRP, BLER, SNR)",
            ["summary"],
            0.8,
            description="Physical‑layer signal quality indicators.",
        ),
    }

    # ------------------------------------------------------------------- observations (table_flag only)
    obs: dict[str, dict[str, Any]] = {}

    # traffic – high PRB utilization
    obs["traffic|prb_dl_high"] = {
        "question": "Is downlink PRB utilization ≥ 35 %?",
        "primitive": "table_flag",
        "sources": ["traffic"],
        "params": {
            "table": "summary",
            "key": "PRB_Utilization_DL",
            "col": "mean",
            "op": ">=",
            "threshold": 35.0,
            "scale": 15.0,
            "key_col": "kpi",
        },
    }

    # MAC scheduler – low UL MCS
    obs["mac_sched|ul_mcs_drop"] = {
        "question": "Is uplink MCS ≤ 12?",
        "primitive": "table_flag",
        "sources": ["mac_sched"],
        "params": {
            "table": "summary",
            "key": "UL_MCS",
            "col": "mean",
            "op": "<=",
            "threshold": 12.0,
            "scale": 3.0,
            "key_col": "kpi",
        },
    }

    # RF PHY – strong RSRP (good coverage)
    obs["rf_phy|strong_rsrp"] = {
        "question": "Is RSRP ≥ ‑90 dBm?",
        "primitive": "table_flag",
        "sources": ["rf_phy"],
        "params": {
            "table": "summary",
            "key": "RSRP",
            "col": "mean",
            "op": ">=",
            "threshold": -90.0,
            "scale": 8.0,
            "key_col": "kpi",
        },
    }

    # RF PHY – elevated DL BLER
    obs["rf_phy|dl_bler_elevated"] = {
        "question": "Is downlink BLER ≥ 0.002?",
        "primitive": "table_flag",
        "sources": ["rf_phy"],
        "params": {
            "table": "summary",
            "key": "DL_BLER",
            "col": "mean",
            "op": ">=",
            "threshold": 0.002,
            "scale": 0.002,
            "key_col": "kpi",
        },
    }

    # ------------------------------------------------------------------- hypotheses
    hyps: dict[str, dict[str, Any]] = {}

    hyps["cell_congestion"] = {
        "name": "Cell congestion",
        "prior": 0.50,
        "obvious": True,
        "chain": [],
        "mechanism": "High traffic load leads to PRB saturation and low MCS.",
        "expects": {
            "traffic|prb_dl_high": 0.85,
            "mac_sched|ul_mcs_drop": 0.25,
            "rf_phy|strong_rsrp": 0.35,
            "rf_phy|dl_bler_elevated": 0.10,
        },
        "action": "Balance load, schedule additional resources.",
    }

    hyps["rf_jamming"] = {
        "name": "RF jamming",
        "prior": 0.25,
        "obvious": False,
        "chain": [],
        "mechanism": "External interference raises BLER despite good signal strength.",
        "expects": {
            "traffic|prb_dl_high": 0.50,
            "mac_sched|ul_mcs_drop": 0.55,
            "rf_phy|strong_rsrp": 0.90,
            "rf_phy|dl_bler_elevated": 0.88,
        },
        "action": "Identify and mitigate the jammer source.",
    }

    hyps["weak_coverage"] = {
        "name": "Weak coverage",
        "prior": 0.15,
        "obvious": False,
        "chain": [],
        "mechanism": "Low RSRP leads to degraded link quality.",
        "expects": {
            "traffic|prb_dl_high": 0.25,
            "mac_sched|ul_mcs_drop": 0.70,
            "rf_phy|strong_rsrp": 0.10,
            "rf_phy|dl_bler_elevated": 0.75,
        },
        "action": "Improve antenna placement or increase transmit power.",
    }

    hyps["unknown"] = {
        "name": "Unknown root cause",
        "prior": 0.10,
        "obvious": False,
        "chain": [],
        "mechanism": "The observed metrics do not match any known pattern.",
        "expects": {},
        "action": "Escalate for deeper analysis.",
    }

    # ------------------------------------------------------------------- knowledge base dict
    kb = {
        "title": f"TelecomTS 5G case {case}",
        "symptom": {"alert_from_meta": True},
        "initial_sources": ["traffic"],
        "observations": obs,
        "hypotheses": hyps,
    }

    # ------------------------------------------------------------------- meta & truth
    meta = {
        "title": f"TelecomTS 5G case {case}",
        "symptom_summary": "5G KPI snapshot – either congestion or RF jamming.",
        "alert_time": "2026-01-01 00:00:00",
        "end_time": "2026-01-01 01:00:00",
        "external": "MIT TelecomTS 5G test‑bed",
    }

    # Ground‑truth cause derived from the folder name
    truth_cause = "cell_congestion" if case.startswith("cong_") else "rf_jamming"
    truth = {
        "cause": truth_cause,
        "mode": "real",
        "explanation": f"Ground‑truth label inferred from dataset path ({truth_cause}).",
    }

    ds = Dataset(case, case, tables, sources, truth=truth, meta=meta)
    return ds, kb
