"""Adapter for the Optical Failure datasets (Ericsson SPO / ARNO testbed).

Provides a Dr‑House style knowledge base that uses only the ``table_flag``
primitive.  Each incident (episode) is identified by a contiguous block of
rows where ``Failure == 1`` and the gap between successive timestamps is
> 30 s.

The knowledge base defines five hypotheses:
  * ``spo2_rx_fault``                – obvious, high prior (0.45)
  * ``spo1_tx_fault``                – lower prior (0.15)
  * ``span1_hard_attenuation``       – hard‑failure specific (0.15)
  * ``span1_soft_degradation``       – soft‑failure specific (0.15)
  * ``unknown``                      – catch‑all (0.10)
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, List, Tuple
from functools import lru_cache

import pandas as pd

from ..core.events import Dataset, Source

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "external" / "optical_failure"

# --------------------------------------------------------------------------- helpers
@lru_cache(maxsize=4)
def _load_csv(name: str) -> pd.DataFrame:
    """Read a CSV, coerce numeric columns and keep Timestamp as integer epoch."""
    path = DATA_DIR / name
    df = pd.read_csv(path)

    # numeric conversion (coerce errors to NaN)
    for col in ["Timestamp", "Failure", "BER", "OSNR", "InputPower", "OutputPower"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # ensure proper types
    if "Failure" in df.columns:
        df["Failure"] = df["Failure"].fillna(0).astype(int)

    # sort by timestamp for deterministic processing
    df = df.sort_values("Timestamp").reset_index(drop=True)
    return df


def _episodes(df: pd.DataFrame) -> List[pd.DataFrame]:
    """Split the dataframe into contiguous failure episodes."""
    # timestamps where a failure is reported
    fail_ts = sorted(df.loc[df["Failure"] == 1, "Timestamp"].unique())
    if not fail_ts:
        return []

    # group into episodes – a new episode starts when gap > 30 s
    episodes: List[Tuple[int, int]] = []  # (start_ts, end_ts)
    cur_start = fail_ts[0]
    cur_prev = cur_start
    for ts in fail_ts[1:]:
        if ts - cur_prev > 30:
            episodes.append((cur_start, cur_prev))
            cur_start = ts
        cur_prev = ts
    episodes.append((cur_start, cur_prev))

    # build DataFrames for each episode
    out: List[pd.DataFrame] = []
    for start, end in episodes:
        ep = df[(df["Timestamp"] >= start) & (df["Timestamp"] <= end)].copy()
        out.append(ep.reset_index(drop=True))
    return out


def _baseline(df: pd.DataFrame, ep_start: int) -> pd.DataFrame:
    """Return up‑to‑20 most recent normal (Failure==0) rows before ep_start."""
    normal = df[(df["Failure"] == 0) & (df["Timestamp"] < ep_start)]
    if normal.empty:
        # fallback – all normal rows in the file
        normal = df[df["Failure"] == 0]
    # keep only the last 20 distinct timestamps
    normal = normal.drop_duplicates(subset=["Timestamp"]).sort_values("Timestamp")
    return normal.tail(20).reset_index(drop=True)


# --------------------------------------------------------------------------- public API
def list_cases() -> List[str]:
    """Return deterministic case IDs for all hard and soft episodes."""
    if not DATA_DIR.is_dir():
        return []

    cases: List[str] = []
    for fname, prefix in [
        ("HardFailure_dataset.csv", "hard"),
        ("SoftFailure_dataset.csv", "soft"),
    ]:
        path = DATA_DIR / fname
        if not path.is_file():
            continue
        df = _load_csv(fname)
        eps = _episodes(df)
        cases += [f"{prefix}_ep{i}" for i in range(len(eps))]
    return cases


def load_case(case: str) -> Tuple[Dataset, dict[str, Any]]:
    """
    Load a single episode and construct a ``Dataset`` together with a
    knowledge‑base dictionary (``kb``) compatible with the engine.
    """
    kind, idx_str = case.split("_ep")
    idx = int(idx_str)

    fname = "HardFailure_dataset.csv" if kind == "hard" else "SoftFailure_dataset.csv"
    df = _load_csv(fname)
    eps = _episodes(df)
    episode = eps[idx]                     # rows belonging to the episode
    ep_start = episode["Timestamp"].iloc[0]

    # ------------------------------------------------------------------- baseline
    baseline_df = _baseline(df, ep_start)

    # ------------------------------------------------------------------- helper to compute medians per device
    def _median(series: pd.Series) -> float:
        return float(series.median()) if not series.empty else float("nan")

    # devices of interest
    DEV_RX = "SPO2/18/11"
    DEV_TX = "SPO1/18/11"
    DEV_AMPLI = ["Ampli1", "Ampli2", "Ampli3", "Ampli4"]

    # ----- episode statistics -------------------------------------------------
    ep_rx = episode[episode["ID"] == DEV_RX]
    ep_tx = episode[episode["ID"] == DEV_TX]
    ep_ampli = episode[episode["ID"].isin(DEV_AMPLI)]

    # ----- baseline statistics ------------------------------------------------
    base_rx = baseline_df[baseline_df["ID"] == DEV_RX]
    base_tx = baseline_df[baseline_df["ID"] == DEV_TX]
    base_ampli = baseline_df[baseline_df["ID"].isin(DEV_AMPLI)]

    # ----- compute peak episode metrics vs normal baseline median --------------
    def _min(series: pd.Series) -> float:
        s = series.dropna()
        return float(s.min()) if not s.empty else float("nan")

    def _max(series: pd.Series) -> float:
        s = series.dropna()
        return float(s.max()) if not s.empty else float("nan")

    # SPO2 receiver (peak degradation during episode)
    ep_rx_osnr = _min(ep_rx["OSNR"])
    base_rx_osnr = _median(base_rx["OSNR"])
    ep_rx_ber = _max(ep_rx["BER"])
    base_rx_ber = _median(base_rx["BER"])

    # SPO1 transmitter
    ep_tx_osnr = _min(ep_tx["OSNR"])
    base_tx_osnr = _median(base_tx["OSNR"])

    # Span (Ampli1 peak input power drop during episode)
    ep_ampli1_in = _min(ep_ampli[ep_ampli["ID"] == "Ampli1"]["InputPower"])
    base_ampli1_in = _median(base_ampli[base_ampli["ID"] == "Ampli1"]["InputPower"])

    # downstream drop – max drop among Ampli2‑4 input powers
    def _max_drop(dev_name: str) -> float:
        ep_val = _median(ep_ampli[ep_ampli["ID"] == dev_name]["InputPower"])
        base_val = _median(base_ampli[base_ampli["ID"] == dev_name]["InputPower"])
        return float(base_val - ep_val) if pd.notna(base_val) and pd.notna(ep_val) else float("nan")

    downstream_drop = max(
        [_max_drop(d) for d in DEV_AMPLI if d != "Ampli1"],
        default=float("nan"),
    )

    # ------------------------------------------------------------------- summary table
    rows = [
        {
            "source": "spo_rx",
            "osnr": ep_rx_osnr,
            "osnr_drop": base_rx_osnr - ep_rx_osnr,
            "ber_ratio": (ep_rx_ber + 1e-10) / (base_rx_ber + 1e-10),
        },
        {
            "source": "spo_tx",
            "osnr_drop": base_tx_osnr - ep_tx_osnr,
        },
        {
            "source": "span1",
            "in_drop": base_ampli1_in - ep_ampli1_in,
            "downstream_drop": downstream_drop,
        },
    ]
    summary = pd.DataFrame(rows)

    tables = {"summary": summary}

    # ------------------------------------------------------------------- sources
    sources = {
        "spo_rx": Source(
            "spo_rx",
            "SPO2 receiver (RX) – OSNR / BER monitor",
            ["summary"],
            0.9,
            description="Monitors optical signal quality at the receiver.",
        ),
        "spo_tx": Source(
            "spo_tx",
            "SPO1 transmitter (TX) – health monitor",
            ["summary"],
            0.85,
            description="Monitors transmitter health (OSNR, BER).",
        ),
        "span1": Source(
            "span1",
            "Span (Ampli1‑4) – input power monitor",
            ["summary"],
            0.8,
            description="Tracks input power of the first amplifier and downstream drop.",
        ),
    }

    # ------------------------------------------------------------------- observations (table_flag only)
    obs: dict[str, dict[str, Any]] = {}

    # spo_rx|lock_lost (osnr <= 5.0)
    obs["spo_rx|lock_lost"] = {
        "question": "Is the receiver OSNR unusually low (possible lock loss)?",
        "primitive": "table_flag",
        "sources": ["spo_rx"],
        "params": {
            "table": "summary",
            "key": "spo_rx",
            "col": "osnr",
            "op": "<=",
            "threshold": 5.0,
            "scale": 2.0,
            "key_col": "source",
        },
    }

    # spo_rx|osnr_degraded (osnr_drop >= 4.0)
    obs["spo_rx|osnr_degraded"] = {
        "question": "Has the receiver OSNR dropped significantly?",
        "primitive": "table_flag",
        "sources": ["spo_rx"],
        "params": {
            "table": "summary",
            "key": "spo_rx",
            "col": "osnr_drop",
            "op": ">=",
            "threshold": 4.0,
            "scale": 2.0,
            "key_col": "source",
        },
    }

    # spo_rx|ber_spike (ber_ratio >= 10.0)
    obs["spo_rx|ber_spike"] = {
        "question": "Has the receiver BER spiked?",
        "primitive": "table_flag",
        "sources": ["spo_rx"],
        "params": {
            "table": "summary",
            "key": "spo_rx",
            "col": "ber_ratio",
            "op": ">=",
            "threshold": 10.0,
            "scale": 1.0,
            "key_col": "source",
        },
    }

    # spo_tx|tx_degraded (osnr_drop >= 3.0)
    obs["spo_tx|tx_degraded"] = {
        "question": "Has the transmitter OSNR dropped?",
        "primitive": "table_flag",
        "sources": ["spo_tx"],
        "params": {
            "table": "summary",
            "key": "spo_tx",
            "col": "osnr_drop",
            "op": ">=",
            "threshold": 3.0,
            "scale": 2.0,
            "key_col": "source",
        },
    }

    # span1|hard_drop (in_drop >= 12.0)
    obs["span1|hard_drop"] = {
        "question": "Has the span input power dropped hard (>12 dB)?",
        "primitive": "table_flag",
        "sources": ["span1"],
        "params": {
            "table": "summary",
            "key": "span1",
            "col": "in_drop",
            "op": ">=",
            "threshold": 12.0,
            "scale": 3.0,
            "key_col": "source",
        },
    }

    # span1|soft_drop (in_drop >= 5.0)
    obs["span1|soft_drop"] = {
        "question": "Has the span input power dropped soft (>5 dB)?",
        "primitive": "table_flag",
        "sources": ["span1"],
        "params": {
            "table": "summary",
            "key": "span1",
            "col": "in_drop",
            "op": ">=",
            "threshold": 5.0,
            "scale": 2.0,
            "key_col": "source",
        },
    }

    # ------------------------------------------------------------------- hypotheses
    hyps: dict[str, dict[str, Any]] = {}

    hyps["spo2_rx_fault"] = {
        "name": "Receiver (SPO2) fault",
        "prior": 0.45,
        "obvious": True,
        "chain": ["SPO2 receiver degrades", "Receiver OSNR drops / BER alarms fire"],
        "mechanism": "Local receiver transponder fault degrades OSNR/BER without upstream span attenuation.",
        "expects": {
            "spo_rx|lock_lost": 0.65,
            "spo_rx|osnr_degraded": 0.90,
            "spo_rx|ber_spike": 0.65,
            "spo_tx|tx_degraded": 0.05,
            "span1|hard_drop": 0.05,
            "span1|soft_drop": 0.05,
        },
        "action": "Inspect the SPO2 receiver muxponder module and local patch cord.",
    }

    hyps["spo1_tx_fault"] = {
        "name": "Transmitter (SPO1) fault",
        "prior": 0.15,
        "obvious": False,
        "chain": ["SPO1 laser degrades", "Transmitter OSNR drops", "Downstream SPO2 degrades"],
        "mechanism": "Transmitter laser degradation lowers OSNR already at SPO1.",
        "expects": {
            "spo_rx|lock_lost": 0.30,
            "spo_rx|osnr_degraded": 0.85,
            "spo_rx|ber_spike": 0.60,
            "spo_tx|tx_degraded": 0.90,
            "span1|hard_drop": 0.15,
            "span1|soft_drop": 0.25,
        },
        "action": "Check the SPO1 transmitter laser bias and launch power.",
    }

    hyps["span1_hard_attenuation"] = {
        "name": "Hard fiber attenuation on Span 1 (before Ampli1)",
        "prior": 0.15,
        "obvious": False,
        "chain": ["Severe fiber attenuation before Ampli1 (-15 dB)", "Ampli1 AGC injects ASE noise", "SPO2 loses optical lock (OSNR -> 0)"],
        "mechanism": "Hard attenuation on Span 1 drops Ampli1 InputPower by >=12 dB; AGC keeps OutputPower flat with ASE noise so downstream amplifiers look normal while SPO2 loses lock.",
        "expects": {
            "spo_rx|lock_lost": 0.90,
            "spo_rx|osnr_degraded": 0.95,
            "spo_rx|ber_spike": 0.10,
            "spo_tx|tx_degraded": 0.05,
            "span1|hard_drop": 0.95,
            "span1|soft_drop": 0.95,
        },
        "action": "Inspect fiber splice/attenuator before Ampli1 (OTDR trace); do not replace SPO2.",
    }

    hyps["span1_soft_degradation"] = {
        "name": "Soft optical degradation on Span 1 (before Ampli1)",
        "prior": 0.15,
        "obvious": False,
        "chain": ["Moderate attenuation/filter shift before Ampli1 (-9 dB)", "OSNR degrades at SPO2 without losing lock", "Coherent BER spikes >10x"],
        "mechanism": "Moderate Span 1 attenuation (5-12 dB) degrades OSNR and spikes BER at SPO2 while keeping the receiver locked.",
        "expects": {
            "spo_rx|lock_lost": 0.10,
            "spo_rx|osnr_degraded": 0.90,
            "spo_rx|ber_spike": 0.90,
            "spo_tx|tx_degraded": 0.05,
            "span1|hard_drop": 0.10,
            "span1|soft_drop": 0.90,
        },
        "action": "Clean Span 1 optical connectors and inspect WSS/filter before Ampli1.",
    }

    hyps["unknown"] = {
        "name": "Unknown root cause",
        "prior": 0.10,
        "obvious": False,
        "chain": ["Unmodelled optical fault", "Receiver alarm"],
        "mechanism": "The failure is not captured by the current optical telemetry.",
        "expects": {},
        "action": "Escalate to optical transport engineering.",
    }

    # ------------------------------------------------------------------- knowledge base dict
    kb = {
        "title": f"Optical Failure – {kind.capitalize()} episode {idx}",
        "symptom": {"alert_from_meta": True},
        "initial_sources": ["spo_rx"],
        "observations": obs,
        "hypotheses": hyps,
    }

    # ------------------------------------------------------------------- meta & truth
    meta = {
        "title": f"Optical {kind.capitalize()} Failure Episode {idx}",
        "symptom_summary": f"Failure detected in {'Hard' if kind == 'hard' else 'Soft'} dataset.",
        "alert_time": pd.to_datetime(int(episode["Timestamp"].iloc[0]), unit="s").isoformat(),
        "end_time": pd.to_datetime(int(episode["Timestamp"].iloc[-1]), unit="s").isoformat(),
        "external": "Ericsson SPO 1400 / ARNO testbed",
    }

    truth_cause = (
        "span1_hard_attenuation" if kind == "hard" else "span1_soft_degradation"
    )
    truth = {
        "cause": truth_cause,
        "mode": "real",
        "explanation": f"Ground‑truth root cause for {kind} failure (provided by dataset).",
    }

    ds = Dataset(
        case,
        case,
        tables,
        sources,
        truth=truth,
        meta=meta,
    )
    return ds, kb
