"""Adapter for the Experimental Optical Soft-Failure dataset (Khan et al., JOCN 2023).

Dataset source:
https://github.com/larebzarkhan/Experimental-dataset-for-ML_based-failure-identification-of-Optical-Networks

Provides a Dr-House style knowledge base using only ``table_flag`` over three
independent optical telemetry sources:
  * ``receiver_rx``  – coherent receiver OSNR, Q-Factor, and BER
  * ``span_ampli``   – amplifier input power drops (A1_Pin..A4_Pin) vs baseline
  * ``optical_link`` – chromatic dispersion & amplifier output power stability

Each of the 5 soft-failure classes (Failure_Type 1..5, ~1 000 samples each) is
sliced into non-overlapping 50-sample episodes (20 episodes per class = 100
episodes total).
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, List, Tuple

import pandas as pd

from ..core.events import Dataset, Source

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "external" / "optical_soft"
EPISODE_SIZE = 50

FAILURE_LABELS: dict[int, tuple[str, str]] = {
    1: ("soft_class_1_filter_shift", "Optical filter shift / mild OSNR soft degradation (Class 1)"),
    2: ("soft_class_2_span2_attenuation", "Strong Span-2 attenuation with intact BER (Class 2)"),
    3: ("soft_class_3_severe_osnr_ber", "Severe Span-2 attenuation with OSNR collapse & BER spike (Class 3)"),
    4: ("soft_class_4_moderate_ber_deg", "Moderate Span-2 degradation with elevated BER (Class 4)"),
    5: ("soft_class_5_light_attenuation", "Light Span-2 attenuation / minor power drop (Class 5)"),
}


@lru_cache(maxsize=2)
def _load_df() -> pd.DataFrame:
    path = DATA_DIR / "data.csv"
    df = pd.read_csv(path)
    for col in df.columns:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["Failure_Type"] = df["Failure_Type"].fillna(0).astype(int)
    return df


@lru_cache(maxsize=2)
def _baseline_medians() -> dict[str, float]:
    df = _load_df()
    normal = df[df["Failure_Type"] == 0]
    cols = ["A1_Pin", "A2_Pin", "A3_Pin", "A4_Pin", "OSNR", "Q-Factor", "BER", "CD"]
    return {c: float(normal[c].median()) for c in cols if c in normal.columns}


def list_cases() -> List[str]:
    if not (DATA_DIR / "data.csv").is_file():
        return []
    df = _load_df()
    cases: List[str] = []
    for ft in sorted(FAILURE_LABELS):
        n = int((df["Failure_Type"] == ft).sum())
        n_eps = n // EPISODE_SIZE
        for idx in range(n_eps):
            cases.append(f"ft{ft}_ep{idx:02d}")
    return cases


def load_case(case: str) -> Tuple[Dataset, dict[str, Any]]:
    parts = case.split("_ep")
    if len(parts) != 2 or not parts[0].startswith("ft"):
        raise KeyError(f"Unknown optical_soft case: {case}")
    ft = int(parts[0][2:])
    idx = int(parts[1])
    if ft not in FAILURE_LABELS:
        raise KeyError(f"Unknown Failure_Type {ft} in case {case}")

    df = _load_df()
    sub = df[df["Failure_Type"] == ft].reset_index(drop=True)
    start = idx * EPISODE_SIZE
    ep = sub.iloc[start : start + EPISODE_SIZE]
    if ep.empty:
        raise KeyError(f"Episode index out of range: {case}")

    base = _baseline_medians()
    osnr_med = float(ep["OSNR"].median())
    q_med = float(ep["Q-Factor"].median())
    ber_med = float(ep["BER"].median())
    a2_drop = float(base["A2_Pin"] - ep["A2_Pin"].median())
    osnr_drop = float(base["OSNR"] - osnr_med)
    cd_delta = float(abs(ep["CD"].median() - base["CD"]))

    summary = pd.DataFrame(
        [
            {
                "source": "receiver_rx",
                "osnr": osnr_med,
                "osnr_drop": osnr_drop,
                "q_factor": q_med,
                "ber": ber_med,
            },
            {
                "source": "span_ampli",
                "a2_drop": a2_drop,
            },
            {
                "source": "optical_link",
                "cd_delta": cd_delta,
            },
        ]
    )

    sources = {
        "receiver_rx": Source(
            "receiver_rx",
            "Coherent receiver – OSNR, Q-Factor & BER",
            ["summary"],
            0.90,
            description="Optical receiver quality-of-transmission telemetry.",
        ),
        "span_ampli": Source(
            "span_ampli",
            "Amplifier chain (A1–A4) – input power monitor",
            ["summary"],
            0.90,
            description="Tracks amplifier input power drops relative to normal baseline.",
        ),
        "optical_link": Source(
            "optical_link",
            "Optical link dispersion & stability monitor",
            ["summary"],
            0.80,
            description="Tracks chromatic dispersion drift.",
        ),
    }

    obs: dict[str, dict[str, Any]] = {
        "receiver_rx|osnr_degraded": {
            "question": "Has receiver OSNR dropped by >= 2.5 dB from baseline?",
            "primitive": "table_flag",
            "sources": ["receiver_rx"],
            "params": {"table": "summary", "key": "receiver_rx", "col": "osnr_drop", "op": ">=", "threshold": 2.5, "scale": 1.0, "key_col": "source"},
        },
        "receiver_rx|osnr_severe": {
            "question": "Has receiver OSNR collapsed below 18.2 dB?",
            "primitive": "table_flag",
            "sources": ["receiver_rx"],
            "params": {"table": "summary", "key": "receiver_rx", "col": "osnr", "op": "<=", "threshold": 18.2, "scale": 1.0, "key_col": "source"},
        },
        "receiver_rx|q_low": {
            "question": "Is receiver Q-Factor <= 11.4 dB?",
            "primitive": "table_flag",
            "sources": ["receiver_rx"],
            "params": {"table": "summary", "key": "receiver_rx", "col": "q_factor", "op": "<=", "threshold": 11.4, "scale": 0.6, "key_col": "source"},
        },
        "receiver_rx|ber_elevated": {
            "question": "Is pre-FEC BER >= 5e-5?",
            "primitive": "table_flag",
            "sources": ["receiver_rx"],
            "params": {"table": "summary", "key": "receiver_rx", "col": "ber", "op": ">=", "threshold": 5e-5, "scale": 5e-5, "key_col": "source"},
        },
        "receiver_rx|ber_severe": {
            "question": "Is pre-FEC BER >= 4e-4?",
            "primitive": "table_flag",
            "sources": ["receiver_rx"],
            "params": {"table": "summary", "key": "receiver_rx", "col": "ber", "op": ">=", "threshold": 4e-4, "scale": 2e-4, "key_col": "source"},
        },
        "span_ampli|a2_drop_mild": {
            "question": "Has Amplifier 2 input power dropped by >= 1.9 dB?",
            "primitive": "table_flag",
            "sources": ["span_ampli"],
            "params": {"table": "summary", "key": "span_ampli", "col": "a2_drop", "op": ">=", "threshold": 1.9, "scale": 0.4, "key_col": "source"},
        },
        "span_ampli|a2_drop_moderate": {
            "question": "Has Amplifier 2 input power dropped by >= 3.5 dB?",
            "primitive": "table_flag",
            "sources": ["span_ampli"],
            "params": {"table": "summary", "key": "span_ampli", "col": "a2_drop", "op": ">=", "threshold": 3.5, "scale": 0.6, "key_col": "source"},
        },
        "span_ampli|a2_drop_strong": {
            "question": "Has Amplifier 2 input power dropped by >= 5.5 dB?",
            "primitive": "table_flag",
            "sources": ["span_ampli"],
            "params": {"table": "summary", "key": "span_ampli", "col": "a2_drop", "op": ">=", "threshold": 5.5, "scale": 0.6, "key_col": "source"},
        },
    }

    hyps: dict[str, dict[str, Any]] = {
        "receiver_aging": {
            "name": "Local receiver aging / transponder drift",
            "prior": 0.30,
            "obvious": True,
            "chain": ["Receiver degrades locally", "OSNR/Q-Factor alarm fires"],
            "mechanism": "Local receiver fault without upstream amplifier power drop.",
            "expects": {
                "receiver_rx|osnr_degraded": 0.85,
                "receiver_rx|osnr_severe": 0.25,
                "receiver_rx|q_low": 0.70,
                "receiver_rx|ber_elevated": 0.35,
                "receiver_rx|ber_severe": 0.15,
                "span_ampli|a2_drop_mild": 0.05,
                "span_ampli|a2_drop_moderate": 0.05,
                "span_ampli|a2_drop_strong": 0.05,
            },
            "action": "Inspect local coherent receiver module.",
        },
        "soft_class_1_filter_shift": {
            "name": FAILURE_LABELS[1][1],
            "prior": 0.12,
            "obvious": False,
            "chain": ["WSS filter narrowing/shift", "Q-Factor drops to ~11 dB with minimal A2 power loss"],
            "mechanism": "Filter impairment lowers Q-Factor and OSNR while A2 input power drops < 1.9 dB and BER stays near zero.",
            "expects": {
                "receiver_rx|osnr_degraded": 0.92,
                "receiver_rx|osnr_severe": 0.08,
                "receiver_rx|q_low": 0.90,
                "receiver_rx|ber_elevated": 0.08,
                "receiver_rx|ber_severe": 0.05,
                "span_ampli|a2_drop_mild": 0.15,
                "span_ampli|a2_drop_moderate": 0.05,
                "span_ampli|a2_drop_strong": 0.05,
            },
            "action": "Re-center WSS filter passband on Span 2.",
        },
        "soft_class_2_span2_attenuation": {
            "name": FAILURE_LABELS[2][1],
            "prior": 0.12,
            "obvious": False,
            "chain": ["Strong Span-2 attenuation (~6.3 dB)", "OSNR drops to ~19.7 dB while Q stays ~12 and BER ~0"],
            "mechanism": "Strong A2 input power drop (>5.5 dB) without severe BER spike or Q collapse.",
            "expects": {
                "receiver_rx|osnr_degraded": 0.92,
                "receiver_rx|osnr_severe": 0.10,
                "receiver_rx|q_low": 0.15,
                "receiver_rx|ber_elevated": 0.10,
                "receiver_rx|ber_severe": 0.05,
                "span_ampli|a2_drop_mild": 0.95,
                "span_ampli|a2_drop_moderate": 0.95,
                "span_ampli|a2_drop_strong": 0.92,
            },
            "action": "Inspect Span-2 fiber connector attenuation before Ampli2.",
        },
        "soft_class_3_severe_osnr_ber": {
            "name": FAILURE_LABELS[3][1],
            "prior": 0.12,
            "obvious": False,
            "chain": ["Severe Span-2 attenuation (>7 dB)", "OSNR collapses to ~17 dB", "BER spikes to ~9e-4"],
            "mechanism": "Severe span loss triggers simultaneous strong A2 drop, OSNR collapse, low Q-Factor, and high BER.",
            "expects": {
                "receiver_rx|osnr_degraded": 0.95,
                "receiver_rx|osnr_severe": 0.92,
                "receiver_rx|q_low": 0.95,
                "receiver_rx|ber_elevated": 0.95,
                "receiver_rx|ber_severe": 0.92,
                "span_ampli|a2_drop_mild": 0.95,
                "span_ampli|a2_drop_moderate": 0.95,
                "span_ampli|a2_drop_strong": 0.95,
            },
            "action": "Dispatch OTDR inspection on Span 2 and switch protection path.",
        },
        "soft_class_4_moderate_ber_deg": {
            "name": FAILURE_LABELS[4][1],
            "prior": 0.12,
            "obvious": False,
            "chain": ["Moderate Span-2 degradation (~4.5 dB)", "Q drops to ~11 dB and BER rises to ~1e-4"],
            "mechanism": "Moderate A2 drop (3.5–5.5 dB) with elevated BER (5e-5..4e-4) and degraded Q-Factor.",
            "expects": {
                "receiver_rx|osnr_degraded": 0.92,
                "receiver_rx|osnr_severe": 0.12,
                "receiver_rx|q_low": 0.90,
                "receiver_rx|ber_elevated": 0.88,
                "receiver_rx|ber_severe": 0.12,
                "span_ampli|a2_drop_mild": 0.95,
                "span_ampli|a2_drop_moderate": 0.92,
                "span_ampli|a2_drop_strong": 0.12,
            },
            "action": "Clean Span-2 splices and check Ampli2 gain tilt.",
        },
        "soft_class_5_light_attenuation": {
            "name": FAILURE_LABELS[5][1],
            "prior": 0.12,
            "obvious": False,
            "chain": ["Light Span-2 attenuation (~2.3 dB)", "OSNR dips to ~20.6 dB with Q ~12 and BER ~0"],
            "mechanism": "Light A2 power drop (1.9–3.5 dB) with preserved Q-Factor and zero BER.",
            "expects": {
                "receiver_rx|osnr_degraded": 0.88,
                "receiver_rx|osnr_severe": 0.05,
                "receiver_rx|q_low": 0.15,
                "receiver_rx|ber_elevated": 0.08,
                "receiver_rx|ber_severe": 0.05,
                "span_ampli|a2_drop_mild": 0.92,
                "span_ampli|a2_drop_moderate": 0.10,
                "span_ampli|a2_drop_strong": 0.05,
            },
            "action": "Monitor Span-2 attenuation trend and schedule preventive maintenance.",
        },
        "unknown": {
            "name": "Unknown optical impairment",
            "prior": 0.10,
            "obvious": False,
            "chain": [],
            "mechanism": "Unmodelled optical soft failure.",
            "expects": {},
            "action": "Escalate to optical engineering.",
        },
    }

    kb = {
        "title": f"Optical Soft Failure (JOCN 2023) – {case}",
        "symptom": {"alert_from_meta": True},
        "initial_sources": ["receiver_rx"],
        "observations": obs,
        "hypotheses": hyps,
    }
    meta = {
        "title": f"Optical Soft Failure {case}",
        "symptom_summary": "Optical transport soft-failure QoT degradation.",
        "alert_time": "2023-01-01T00:00:00",
        "end_time": "2023-01-01T00:05:00",
        "external": "Khan et al., IEEE/Optica JOCN 2023",
    }
    truth = {
        "cause": FAILURE_LABELS[ft][0],
        "mode": "real",
        "explanation": f"Ground-truth Failure_Type={ft} from JOCN 2023 optical testbed.",
    }
    ds = Dataset(case, case, {"summary": summary}, sources, truth=truth, meta=meta)
    return ds, kb
