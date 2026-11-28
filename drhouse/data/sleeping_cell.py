"""Adapter for the real cellular Sleeping Cell KPI dataset (ACM TOSN 2022).

Dataset source: https://github.com/mingzhao2019/Sleeping-Cell-KPI-Data

This dataset contains 11 days of real LTE cell KPIs (3 cells, 51 columns each)
without per-row ground-truth labels (unsupervised sleeping-cell detection).
It serves as a real-world stress-test adapter for silent cell outages where no
explicit alarm fires.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, List, Tuple

import pandas as pd

from ..core.events import Dataset, Source

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "external" / "sleeping_cell"
WINDOW_ROWS = 48  # ~6h slices per cell


@lru_cache(maxsize=4)
def _load_cell(cell_num: int) -> pd.DataFrame:
    path = DATA_DIR / f"cell_{cell_num}_KPI_Data.csv"
    df = pd.read_csv(path, encoding="utf-8-sig")
    for col in df.columns:
        if col not in ("SDATE", "CGI", "LNCEL_ID"):
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def list_cases() -> List[str]:
    if not DATA_DIR.is_dir():
        return []
    cases: List[str] = []
    for cell_num in (1, 2, 3):
        p = DATA_DIR / f"cell_{cell_num}_KPI_Data.csv"
        if not p.is_file():
            continue
        df = _load_cell(cell_num)
        n_win = len(df) // WINDOW_ROWS
        for w in range(n_win):
            cases.append(f"cell{cell_num}_w{w:02d}")
    return cases


def load_case(case: str) -> Tuple[Dataset, dict[str, Any]]:
    parts = case.split("_w")
    if len(parts) != 2 or not parts[0].startswith("cell"):
        raise KeyError(f"Unknown sleeping_cell case: {case}")
    cell_num = int(parts[0][4:])
    w_idx = int(parts[1])
    df = _load_cell(cell_num)
    win = df.iloc[w_idx * WINDOW_ROWS : (w_idx + 1) * WINDOW_ROWS]
    if win.empty:
        raise KeyError(f"Window out of range: {case}")

    def _ratio(col: str) -> float:
        if col not in df.columns:
            return 1.0
        base = float(df[col].median())
        cur = float(win[col].median())
        if base <= 0:
            return 1.0
        return cur / base

    rach_ratio = _ratio("LTE_RACH_ATTEMPTS")
    rrc_rate = float(win["LTE_RRC_SETUP_COMPLETES_RATE"].median()) if "LTE_RRC_SETUP_COMPLETES_RATE" in win else 100.0
    traffic_ratio = _ratio("LTE_TRAFFIC_VOL")
    rssi_med = float(win["WORST_RSSI"].median()) if "WORST_RSSI" in win else -110.0

    summary = pd.DataFrame(
        [
            {"source": "rach_access", "rach_ratio": rach_ratio, "traffic_ratio": traffic_ratio},
            {"source": "rrc_signaling", "rrc_rate": rrc_rate},
            {"source": "rf_interference", "worst_rssi": rssi_med},
        ]
    )

    sources = {
        "rach_access": Source("rach_access", "LTE RACH & Traffic volume counters", ["summary"], 0.85),
        "rrc_signaling": Source("rrc_signaling", "LTE RRC setup completion rate", ["summary"], 0.85),
        "rf_interference": Source("rf_interference", "Uplink RSSI / interference monitor", ["summary"], 0.80),
    }

    obs = {
        "rach_access|traffic_collapse": {
            "question": "Has cell traffic volume collapsed below 20% of cell median?",
            "primitive": "table_flag",
            "sources": ["rach_access"],
            "params": {"table": "summary", "key": "rach_access", "col": "traffic_ratio", "op": "<=", "threshold": 0.20, "scale": 0.15, "key_col": "source"},
        },
        "rach_access|rach_collapse": {
            "question": "Have RACH attempts collapsed below 25% of cell median?",
            "primitive": "table_flag",
            "sources": ["rach_access"],
            "params": {"table": "summary", "key": "rach_access", "col": "rach_ratio", "op": "<=", "threshold": 0.25, "scale": 0.15, "key_col": "source"},
        },
        "rrc_signaling|rrc_degraded": {
            "question": "Is RRC setup completion rate below 95%?",
            "primitive": "table_flag",
            "sources": ["rrc_signaling"],
            "params": {"table": "summary", "key": "rrc_signaling", "col": "rrc_rate", "op": "<=", "threshold": 95.0, "scale": 5.0, "key_col": "source"},
        },
        "rf_interference|high_rssi": {
            "question": "Is worst uplink RSSI elevated above -95 dBm?",
            "primitive": "table_flag",
            "sources": ["rf_interference"],
            "params": {"table": "summary", "key": "rf_interference", "col": "worst_rssi", "op": ">=", "threshold": -95.0, "scale": 5.0, "key_col": "source"},
        },
    }

    hyps = {
        "normal_low_traffic": {
            "name": "Normal off-peak / low-demand operation",
            "prior": 0.55,
            "obvious": True,
            "chain": [],
            "mechanism": "Normal cell operation or diurnal low-traffic period.",
            "expects": {
                "rach_access|traffic_collapse": 0.15,
                "rach_access|rach_collapse": 0.15,
                "rrc_signaling|rrc_degraded": 0.05,
                "rf_interference|high_rssi": 0.10,
            },
            "action": "No action needed; normal diurnal profile.",
        },
        "sleeping_cell_outage": {
            "name": "Silent sleeping cell outage (no alarm)",
            "prior": 0.20,
            "obvious": False,
            "chain": ["Cell hangs silently without alarm", "RACH and traffic collapse while RRC degrades"],
            "mechanism": "Silent software/hardware lockup drops traffic and RACH attempts without triggering an alarm.",
            "expects": {
                "rach_access|traffic_collapse": 0.90,
                "rach_access|rach_collapse": 0.90,
                "rrc_signaling|rrc_degraded": 0.80,
                "rf_interference|high_rssi": 0.15,
            },
            "action": "Reset base station cell sector and inspect eNodeB baseband logs.",
        },
        "uplink_interference": {
            "name": "External uplink RF interference",
            "prior": 0.15,
            "obvious": False,
            "chain": ["External UL noise raises RSSI", "RRC setup degrades"],
            "mechanism": "Elevated uplink RSSI degrades RRC setup without full traffic collapse.",
            "expects": {
                "rach_access|traffic_collapse": 0.25,
                "rach_access|rach_collapse": 0.20,
                "rrc_signaling|rrc_degraded": 0.80,
                "rf_interference|high_rssi": 0.90,
            },
            "action": "Run uplink spectrum scan on the affected cell.",
        },
        "unknown": {
            "name": "Unknown cellular anomaly",
            "prior": 0.10,
            "obvious": False,
            "chain": [],
            "mechanism": "Unmodelled LTE cell anomaly.",
            "expects": {},
            "action": "Escalate to RAN optimization team.",
        },
    }

    kb = {
        "title": f"Sleeping Cell KPI – {case}",
        "symptom": {"alert_from_meta": True},
        "initial_sources": ["rach_access"],
        "observations": obs,
        "hypotheses": hyps,
    }
    meta = {
        "title": f"LTE Sleeping Cell Window {case}",
        "symptom_summary": f"6-hour LTE KPI telemetry window on Cell {cell_num}.",
        "alert_time": str(win["SDATE"].iloc[0]) if "SDATE" in win else "2018-09-03",
        "end_time": str(win["SDATE"].iloc[-1]) if "SDATE" in win else "2018-09-03",
        "external": "Ming et al., ACM TOSN 2022 (unlabelled stress-test)",
    }
    truth = {
        "cause": "unlabelled",
        "mode": "unlabelled",
        "explanation": "Unsupervised real-world LTE KPI trace (no per-row ground truth).",
    }
    ds = Dataset(case, case, {"summary": summary}, sources, truth=truth, meta=meta)
    return ds, kb
