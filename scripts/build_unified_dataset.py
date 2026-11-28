#!/usr/bin/env python3
"""
scripts/build_unified_dataset.py

Pure‑stdlib script that builds a deterministic unified telco RCA dataset
from the three source collections shipped with the repository:

* Optical failure CSVs (hard & soft)
* TelecomTS 5G JSONL traces (jamming & normal congestion)
* Huawei CSL‑ESPK alarm‑storm datasets (datasets 1,2,3,5,6)

The script never mutates source files; it only writes the unified JSONL
and a compact manifest.  All randomness is seeded with ``random.Random(42)``.
"""

from __future__ import annotations

import argparse
import bisect
import csv
import datetime
import hashlib
import json
import math
import random
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

# --------------------------------------------------------------------------- #
# Helper utilities
# --------------------------------------------------------------------------- #


def _float(val: str) -> float | None:
    """Convert a CSV numeric field to float, returning None for empty strings."""
    try:
        return float(val)
    except ValueError:
        return None


def _int(val: str) -> int | None:
    try:
        return int(val)
    except ValueError:
        return None


def _round(val: float) -> float:
    """Round cleanly while preserving scientific precision for tiny values like BER."""
    if not math.isfinite(val):
        raise ValueError(f"Non-finite float {val}")
    if val != 0.0 and abs(val) < 1e-4:
        return float(f"{val:.6g}")
    return round(val, 6)


def _sha256_of_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_csv(path: Path) -> List[Dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _load_jsonl(path: Path) -> List[Dict[str, Any]]:
    records = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def _parse_iso_to_epoch(s: str) -> float:
    dt = datetime.datetime.fromisoformat(s)
    return dt.timestamp()


def _evenly_spaced_indices(n: int, max_points: int) -> List[int]:
    if n <= max_points:
        return list(range(n))
    step = n / max_points
    return [int(i * step) for i in range(max_points)]


def _truncate(s: str, limit: int = 450) -> str:
    """Truncate text cleanly at a sentence or word boundary (never mid-word)."""
    text = " ".join(s.split())
    if len(text) <= limit:
        return text
    cut = text[:limit]
    # Prefer sentence boundary if reasonably long
    for sep in (". ", "! ", "? "):
        idx = cut.rfind(sep)
        if idx >= limit // 2:
            return cut[: idx + 1]
    # Fallback to word boundary
    sp = cut.rfind(" ")
    if sp >= limit // 2:
        return cut[:sp].rstrip(",;:") + "..."
    return cut.rstrip() + "..."


# --------------------------------------------------------------------------- #
# NPY loader (pure stdlib) – supports 2‑D integer/float arrays, C‑order
# --------------------------------------------------------------------------- #


def load_npy_2d(path: Path) -> List[List[int]]:
    """Parse a subset of the .npy format (2‑D arrays)."""
    with path.open("rb") as f:
        magic = f.read(6)
        if magic != b"\x93NUMPY":
            raise ValueError("Not a .npy file")
        major, minor = f.read(2)
        header_len = struct.unpack("<H", f.read(2))[0] if major == 1 else struct.unpack("<I", f.read(4))[0]
        header = f.read(header_len).decode("latin1")
        import ast

        hdr = ast.literal_eval(header)
        shape = hdr["shape"]
        if len(shape) != 2:
            raise ValueError("Only 2‑D arrays supported")
        fortran = hdr.get("fortran_order", False)
        dtype_str = hdr["descr"]  # e.g. '<i4', '|u1', '>f8'

        # Parse dtype
        endian_char = dtype_str[0]
        if endian_char not in ("<", ">", "|"):
            raise ValueError(f"Unsupported endian specifier in dtype {dtype_str}")
        type_code = dtype_str[1]
        size = int(dtype_str[2:])

        fmt_char = {
            ("i", 1): "b",
            ("i", 2): "h",
            ("i", 4): "i",
            ("i", 8): "q",
            ("u", 1): "B",
            ("u", 2): "H",
            ("u", 4): "I",
            ("u", 8): "Q",
            ("f", 4): "f",
            ("f", 8): "d",
            ("b", 1): "?",
        }.get((type_code, size))
        if fmt_char is None:
            raise ValueError(f"Unsupported dtype {dtype_str}")

        endian_prefix = "" if endian_char == "|" else endian_char
        elem_fmt = f"{endian_prefix}{fmt_char}"
        count = shape[0] * shape[1]
        raw = f.read()
        needed = count * struct.calcsize(elem_fmt)
        data = list(struct.unpack(f"{endian_prefix}{count}{fmt_char}", raw[:needed]))

        if fortran:
            rows = [
                [int(data[i + j * shape[0]]) for j in range(shape[1])]
                for i in range(shape[0])
            ]
        else:
            rows = [
                [int(v) for v in data[i * shape[1] : (i + 1) * shape[1]]]
                for i in range(shape[0])
            ]
        return rows


# --------------------------------------------------------------------------- #
# Optical failure processing
# --------------------------------------------------------------------------- #


def _length_matched_normal_windows(
    fault_runs: List[List[Dict[str, Any]]],
    normal_runs: List[List[Dict[str, Any]]],
    rng: random.Random,
) -> List[List[Dict[str, Any]]]:
    """Cut real normal runs into non-overlapping windows whose row counts follow
    the fault-run row counts of the same file (one normal window per fault run).

    Before v2.1 a fault record was a whole fault run while a normal record was a
    fixed ``max_window`` chunk, so ``row_count`` / ``duration_sec`` alone separated
    the classes.  No rows are invented: every window is a contiguous slice of a
    recorded normal run; windows never share rows.
    """
    targets = sorted(len(r) for r in fault_runs)
    if not targets:
        return []
    order = list(range(len(normal_runs)))
    rng.shuffle(order)
    pool: Dict[int, List[List[Dict[str, Any]]]] = defaultdict(list)
    # Tile each normal run with lengths drawn cyclically from the fault lengths
    lengths = targets[:]
    rng.shuffle(lengths)
    k = 0
    for ri in order:
        run = normal_runs[ri]
        i = 0
        while True:
            L = lengths[k % len(lengths)]
            if i + L > len(run):
                break
            pool[L].append(run[i : i + L])
            i += L
            k += 1
    selected: List[List[Dict[str, Any]]] = []
    for L in targets:
        if pool[L]:
            selected.append(pool[L].pop(rng.randrange(len(pool[L]))))
        else:  # fall back to the closest available length
            avail = [x for x in pool if pool[x]]
            if not avail:
                break
            best = min(avail, key=lambda x: (abs(x - L), x))
            selected.append(pool[best].pop(rng.randrange(len(pool[best]))))
    return selected


def _process_optical_file(
    csv_path: Path,
    subdomain: str,
    max_window: int,
    incident_counter: Dict[str, int],
    rng: random.Random,
    data_dir: Path,
) -> List[Dict[str, Any]]:
    rows_raw = _load_csv(csv_path)
    rows = []
    for row_idx, r in enumerate(rows_raw):
        rows.append(
            {
                "_row": row_idx,
                "Timestamp": int(r["Timestamp"]),
                "Type": r["Type"],
                "ID": r["ID"],
                "BER": _float(r["BER"]),
                "OSNR": _float(r["OSNR"]),
                "InputPower": _float(r["InputPower"]),
                "OutputPower": _float(r["OutputPower"]),
                "Failure": r["Failure"].strip() == "1",
            }
        )
    if not rows:
        return []

    runs: List[List[Dict[str, Any]]] = []
    cur: List[Dict[str, Any]] = []
    cur_flag = rows[0]["Failure"]
    for row in rows:
        if row["Failure"] != cur_flag:
            runs.append(cur)
            cur = [row]
            cur_flag = row["Failure"]
        else:
            cur.append(row)
    if cur:
        runs.append(cur)

    fault_runs = [run for run in runs if run[0]["Failure"]]
    normal_runs = [run for run in runs if not run[0]["Failure"]]

    normal_windows = _length_matched_normal_windows(fault_runs, normal_runs, rng)

    def make_record(run: List[Dict[str, Any]], is_fault: bool) -> Dict[str, Any]:
        run_sorted = sorted(run, key=lambda r: (r["Timestamp"], r["ID"]))
        start_ts = run_sorted[0]["Timestamp"]
        end_ts = run_sorted[-1]["Timestamp"]
        duration = max(0.0, float(end_ts - start_ts))
        ids = sorted({r["ID"] for r in run_sorted})

        def _mean(vals: List[float | None]) -> float | None:
            clean = [v for v in vals if v is not None]
            return _round(sum(clean) / len(clean)) if clean else None

        def _min(vals: List[float | None]) -> float | None:
            clean = [v for v in vals if v is not None]
            return _round(min(clean)) if clean else None

        def _max(vals: List[float | None]) -> float | None:
            clean = [v for v in vals if v is not None]
            return _round(max(clean)) if clean else None

        ber_vals = [r["BER"] for r in run_sorted]
        osnr_vals = [r["OSNR"] for r in run_sorted]
        ip_vals = [r["InputPower"] for r in run_sorted]
        op_vals = [r["OutputPower"] for r in run_sorted]
        osnr_zero_count = sum(1 for v in osnr_vals if v is not None and v == 0.0)

        kpi_summary = {
            "row_count": len(run_sorted),
            "device_count": len(ids),
            "ber_mean": _mean(ber_vals),
            "ber_max": _max(ber_vals),
            "osnr_mean": _mean(osnr_vals),
            "osnr_min": _min(osnr_vals),
            "osnr_zero_count": osnr_zero_count,
            "input_power_mean": _mean(ip_vals),
            "input_power_min": _min(ip_vals),
            "output_power_mean": _mean(op_vals),
            "output_power_min": _min(op_vals),
        }

        idxs = _evenly_spaced_indices(len(run_sorted), 8)
        sample_points = [
            {
                "Timestamp": run_sorted[i]["Timestamp"],
                "BER": run_sorted[i]["BER"],
                "OSNR": run_sorted[i]["OSNR"],
                "InputPower": run_sorted[i]["InputPower"],
                "OutputPower": run_sorted[i]["OutputPower"],
                "ID": run_sorted[i]["ID"],
            }
            for i in idxs
        ]

        entity_counts = Counter(r["ID"] for r in run_sorted)
        per_entity_summary = {}
        for ent, cnt in sorted(entity_counts.items()):
            ent_rows = [r for r in run_sorted if r["ID"] == ent]
            per_entity_summary[ent] = {
                "row_count": cnt,
                "ber_mean": _mean([r["BER"] for r in ent_rows]),
                "osnr_mean": _mean([r["OSNR"] for r in ent_rows]),
                "input_power_mean": _mean([r["InputPower"] for r in ent_rows]),
                "output_power_mean": _mean([r["OutputPower"] for r in ent_rows]),
            }

        if is_fault and subdomain == "hard_failure":
            fault_cat = "optical_hard_failure"
            root_cause = "optical_hard_failure_link_or_edfa"
            obvious = "transponder_ber_alarm"
            severity = "critical"
        elif is_fault and subdomain == "soft_failure":
            fault_cat = "optical_soft_failure"
            root_cause = "optical_soft_failure_osnr_degradation"
            obvious = "transceiver_aging_or_minor_noise"
            severity = "major"
        else:
            fault_cat = "normal_operation"
            root_cause = "normal_optical_operation"
            obvious = "normal_optical_operation"
            severity = "normal"

        # Neutral, leak-free symptom summary (never embeds "fault" or "normal" label)
        parts = [
            f"Optical transport telemetry window on ARNO-SPO1400-Optical "
            f"({len(run_sorted)} samples across {len(ids)} entities, {int(duration)}s span)."
        ]
        metric_notes = []
        if kpi_summary["osnr_min"] is not None:
            metric_notes.append(f"min OSNR {kpi_summary['osnr_min']} dB")
        if kpi_summary["ber_max"] is not None:
            metric_notes.append(f"max BER {kpi_summary['ber_max']}")
        if kpi_summary["input_power_min"] is not None:
            metric_notes.append(f"min input power {kpi_summary['input_power_min']} dBm")
        if metric_notes:
            parts.append("Observed: " + ", ".join(metric_notes) + ".")
        symptom = " ".join(parts)

        record = {
            "incident_id": "",  # assigned neutrally after sorting domain records
            "source_dataset": "optical_failure",
            "domain": "optical",
            "subdomain": "optical_transport",
            "network_or_segment": "ARNO-SPO1400-Optical",
            "timestamp_start": start_ts,
            "timestamp_end": end_ts,
            "duration_sec": _round(duration),
            "time_unit": "epoch_s",
            "symptom_summary": symptom,
            "affected_entities": ids,
            "kpi_summary": kpi_summary,
            "evidence": {
                "sample_points": sample_points,
                "entity_counts": dict(sorted(entity_counts.items())),
                "per_entity_summary": per_entity_summary,
                "entity_types": dict(sorted(Counter(r["Type"] for r in run_sorted).items())),
            },
            "ground_truth": {
                "is_fault": is_fault,
                "fault_category": fault_cat,
                "root_cause": root_cause,
                "obvious_explanation": obvious,
                "is_hidden_cause": is_fault,
                "severity": severity,
                "details": {
                    "source_subset": subdomain,
                },
            },
            "provenance": {
                "source_file": str(csv_path.relative_to(data_dir).as_posix()),
                "source_ref": {"row_first": run[0]["_row"], "row_last": run[-1]["_row"]},
                "license": "Public Research (InRete Lab / Sant'Anna)",
            },
            "split": "",
        }
        return record

    records: List[Dict[str, Any]] = []
    for run in fault_runs:
        records.append(make_record(run, True))
    for run in normal_windows:
        records.append(make_record(run, False))
    return records


def build_optical(data_dir: Path, rng: random.Random) -> List[Dict[str, Any]]:
    incident_counter: Dict[str, int] = defaultdict(int)
    records = []
    hard_csv = data_dir / "external" / "optical_failure" / "HardFailure_dataset.csv"
    soft_csv = data_dir / "external" / "optical_failure" / "SoftFailure_dataset.csv"
    records.extend(
        _process_optical_file(
            hard_csv,
            "hard_failure",
            max_window=80,
            incident_counter=incident_counter,
            rng=rng,
            data_dir=data_dir,
        )
    )
    records.extend(
        _process_optical_file(
            soft_csv,
            "soft_failure",
            max_window=120,
            incident_counter=incident_counter,
            rng=rng,
            data_dir=data_dir,
        )
    )
    # Deterministic, label-neutral ordering and IDs
    records.sort(
        key=lambda r: (
            r["timestamp_start"],
            r["timestamp_end"],
            r["kpi_summary"]["row_count"],
            r["provenance"]["source_file"],
        )
    )
    for idx, rec in enumerate(records, start=1):
        rec["incident_id"] = f"telco-opt-{idx:04d}"
    return records


# --------------------------------------------------------------------------- #
# TelecomTS processing
# --------------------------------------------------------------------------- #


_TELECOMTS_FAULT_MAP: Dict[str, Tuple[str, str, str, str]] = {
    "Jamming": ("rf_jamming", "rf_jamming_interference", "cell_congestion_or_weak_signal", "critical"),
    "Co-Channel Interference (Mild)": ("co_channel_interference_mild", "co_channel_interference_mild", "normal_rf_fluctuation", "minor"),
    "Co-Channel Interference (Severe)": ("co_channel_interference_severe", "co_channel_interference_severe", "weak_coverage_or_congestion", "critical"),
    "Buffer Overflow (Gradual Buildup)": ("buffer_overflow", "buffer_overflow_gradual", "normal_5g_congestion", "major"),
    "Antenna Failure": ("antenna_failure", "antenna_hardware_failure", "weak_coverage_zone", "critical"),
    "Faulty RF Filters (Temporal)": ("faulty_rf_filters", "faulty_rf_filters_temporal", "transient_rf_noise", "major"),
    "High Network Congestion (Gradual Buildup)": ("high_congestion_gradual", "high_network_congestion_gradual", "normal_peak_traffic", "major"),
    "High Network Congestion (Sudden Spike)": ("high_congestion_spike", "high_network_congestion_spike", "normal_burst_traffic", "major"),
    "Doppler Shift (Severe)": ("doppler_shift_severe", "doppler_shift_severe", "weak_coverage_or_interference", "major"),
    "Faulty Handover Algorithm (Too Frequent)": ("faulty_handover", "faulty_handover_ping_pong", "mobility_edge_fading", "major"),
    "Resource Allocation Bugs": ("resource_allocation_bug", "resource_allocation_scheduler_bug", "cell_congestion", "major"),
}


def _process_telecomts_file(
    jsonl_path: Path,
    subdomain: str,
    incident_counter: Dict[str, int],
    rng: random.Random,
    data_dir: Path,
) -> List[Dict[str, Any]]:
    raw = _load_jsonl(jsonl_path)
    records = []
    for line_idx, entry in enumerate(raw):
        start = _parse_iso_to_epoch(entry["start_time"])
        end = _parse_iso_to_epoch(entry["end_time"])
        duration = max(0.0, end - start)
        labels = entry.get("labels", {})
        zone = labels.get("zone", "unknown")
        application = labels.get("application", "unknown")
        anomaly = entry.get("anomalies", {})
        is_fault = bool(anomaly.get("exists", False))

        if is_fault:
            raw_type = str(anomaly.get("type") or "Jamming").strip()
            if raw_type in _TELECOMTS_FAULT_MAP:
                fault_cat, root_cause, obvious, severity = _TELECOMTS_FAULT_MAP[raw_type]
            else:
                slug = "".join(c.lower() if c.isalnum() else "_" for c in raw_type).strip("_") or "telecomts_fault"
                fault_cat = slug
                root_cause = slug
                obvious = "cell_congestion_or_weak_signal"
                severity = "major"
        else:
            cong_flag = str(labels.get("congestion", "Yes")).strip().lower()
            if cong_flag == "no":
                fault_cat = "normal_operation"
                root_cause = "normal_5g_operation"
                obvious = "normal_5g_operation"
            else:
                fault_cat = "normal_congestion"
                root_cause = "normal_5g_congestion"
                obvious = "normal_5g_congestion"
            severity = "normal"

        neutral_subdomain = f"5g_ran_{application.lower()}"

        stats = entry.get("statistics", {})
        kpi_summary = {"sampling_rate_hz": entry.get("sampling_rate")}
        for k, v in stats.items():
            kl = k.lower()
            if isinstance(v, dict) and "mean" in v and v["mean"] is not None:
                kpi_summary[f"{kl}_mean"] = _round(float(v["mean"]))
            if isinstance(v, dict) and "variance" in v and v["variance"] is not None:
                kpi_summary[f"{kl}_variance"] = _round(float(v["variance"]))

        affected_kpis = [k for k in anomaly.get("affected_kpis", []) if isinstance(k, str) and k.strip()]

        stats_compact = {}
        for k, v in stats.items():
            if isinstance(v, dict):
                stats_compact[k] = {
                    "mean": _round(float(v.get("mean", 0.0))),
                    "variance": _round(float(v.get("variance", 0.0))),
                    "trend": v.get("trend", 0),
                }

        clean_desc = _truncate(entry.get("description", ""))
        evidence = {
            "context": {
                "zone": zone,
                "application": application,
                "mobility": labels.get("mobility", "unknown"),
            },
            "statistics_compact": stats_compact,
            "description": clean_desc,
            "qna_count": len(entry.get("QnA", [])),
        }

        record = {
            "incident_id": "",  # assigned neutrally after sorting domain records
            "source_dataset": "telecomts",
            "domain": "telecomts",
            "subdomain": neutral_subdomain,
            "network_or_segment": f"5G-Zone_{zone}",
            "timestamp_start": _round(start),
            "timestamp_end": _round(end),
            "duration_sec": _round(duration),
            "time_unit": "epoch_s",
            "symptom_summary": clean_desc,
            "affected_entities": [f"Zone_{zone}", f"App_{application}"],
            "kpi_summary": kpi_summary,
            "evidence": evidence,
            "ground_truth": {
                "is_fault": is_fault,
                "fault_category": fault_cat,
                "root_cause": root_cause,
                "obvious_explanation": obvious,
                "is_hidden_cause": is_fault,
                "severity": severity,
                "details": {
                    "raw_labels": labels,
                    "troubleshooting_ticket": anomaly.get("troubleshooting_tickets", ""),
                    # annotation of the anomaly itself (empty <=> normal): label-side only
                    "affected_kpis": affected_kpis,
                },
            },
            "provenance": {
                "source_file": str(jsonl_path.relative_to(data_dir).as_posix()),
                "source_ref": {"line": line_idx},
                "license": "MIT",
            },
            "split": "",
        }
        records.append(record)
    return records


def build_telecomts(data_dir: Path, rng: random.Random) -> List[Dict[str, Any]]:
    incident_counter: Dict[str, int] = defaultdict(int)
    records = []
    base = data_dir / "external" / "telecomts"
    # Discover all downloaded chunked.jsonl files deterministically (supports both base 3 and --extended 16)
    jsonl_files = sorted(base.rglob("chunked.jsonl")) if base.is_dir() else []
    for jf in jsonl_files:
        rel_slug = jf.relative_to(base).parent.as_posix().replace("/", "_").lower()
        records.extend(_process_telecomts_file(jf, rel_slug, incident_counter, rng, data_dir))
    records.sort(
        key=lambda r: (
            r["timestamp_start"],
            r["timestamp_end"],
            r["subdomain"],
            r["provenance"]["source_file"],
        )
    )
    for idx, rec in enumerate(records, start=1):
        rec["incident_id"] = f"telco-5g-{idx:04d}"
    return records


# --------------------------------------------------------------------------- #
# Huawei processing (pure‑stdlib)
# --------------------------------------------------------------------------- #


def _load_alarm_csv(path: Path) -> List[Tuple[int, int, int, int]]:
    rows = []
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            rows.append(
                (
                    int(r["alarm_id"]),
                    int(r["device_id"]),
                    int(r["start_timestamp"]),
                    int(r["end_timestamp"]),
                )
            )
    return rows


def _load_rca_prior_csv(path: Path) -> List[Tuple[List[int], int]]:
    rows = []
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            snap = r["simplified_snapshot"].strip("()")
            types = [int(x) for x in snap.split(",") if x.strip()]
            root = int(r["simplified_root_cause"])
            rows.append((types, root))
    return rows


def _pad_causal_prior(causal: List[List[int]], n: int) -> List[List[int]]:
    padded = [[-1] * n for _ in range(n)]
    for i, row in enumerate(causal):
        for j, val in enumerate(row):
            padded[i][j] = val
    return padded


def _bfs_reach(graph: List[List[bool]], src: int, allowed: set[int]) -> set[int]:
    seen = {src}
    stack = [src]
    while stack:
        u = stack.pop()
        for v, linked in enumerate(graph[u]):
            if linked and v in allowed and v not in seen:
                seen.add(v)
                stack.append(v)
    return seen - {src}


def _compute_network_stats(
    alarm_rows: List[Tuple[int, int, int, int]],
    causal_prior: List[List[int]],
    topology: List[List[int]] | None,
    window: int = 120,
    min_types: int = 0,
) -> Dict[str, Any]:
    # Determine number of types
    max_alarm_id = max((a for a, _, _, _ in alarm_rows), default=0)
    n_types = max(max_alarm_id + 1, len(causal_prior), min_types)

    # Pad causal_prior
    causal = _pad_causal_prior(causal_prior, n_types)

    # Build device -> list of (ts, alarm_id)
    dev_map: Dict[int, List[Tuple[int, int]]] = defaultdict(list)
    for alarm_id, dev_id, ts, _ in alarm_rows:
        dev_map[dev_id].append((ts, alarm_id))

    # Sort per device
    for lst in dev_map.values():
        lst.sort(key=lambda x: x[0])

    # Build neighbor map using topology if available
    neighbor_map: Dict[int, List[int]] = {}
    if topology:
        for dev in dev_map.keys():
            nb = [dev]
            if dev < len(topology):
                for other, val in enumerate(topology[dev]):
                    if val and other in dev_map and other != dev:
                        nb.append(other)
                # also check column (undirected)
                for other, row in enumerate(topology):
                    if row[dev] and other in dev_map and other != dev and other not in nb:
                        nb.append(other)
            neighbor_map[dev] = nb
    else:
        for dev in dev_map.keys():
            neighbor_map[dev] = [dev]

    # Initialize first matrix
    first = [[0] * n_types for _ in range(n_types)]

    # Compute first using bisect on merged neighbor lists
    for dev, own_lst in dev_map.items():
        # Merge alarms from neighbors
        merged: List[Tuple[int, int]] = []
        for nb in neighbor_map[dev]:
            merged.extend(dev_map[nb])
        merged.sort(key=lambda x: x[0])  # stable sort by timestamp
        merged_ts = [t for t, _ in merged]
        merged_alarms = [a for _, a in merged]

        for ts_i, a_i in own_lst:
            lo = bisect.bisect_right(merged_ts, ts_i)
            hi = bisect.bisect_right(merged_ts, ts_i + window)
            if hi > lo:
                row_first = first[a_i]
                for a_j in merged_alarms[lo:hi]:
                    row_first[a_j] += 1

    for i in range(n_types):
        first[i][i] = 0

    # Counts per alarm type
    counts = Counter(a for a, _, _, _ in alarm_rows)

    # Compute learned links
    tot = [[first[i][j] + first[j][i] for j in range(n_types)] for i in range(n_types)]
    ratio = [[0.5 for _ in range(n_types)] for _ in range(n_types)]
    for i in range(n_types):
        for j in range(n_types):
            if tot[i][j] > 0:
                ratio[i][j] = first[i][j] / tot[i][j]

    learned = [[False] * n_types for _ in range(n_types)]
    for i in range(n_types):
        for j in range(n_types):
            if ratio[i][j] >= 0.7 and tot[i][j] >= 30 and causal[i][j] != 0:
                learned[i][j] = True

    graph = [[(causal[i][j] == 1) or learned[i][j] for j in range(n_types)] for i in range(n_types)]
    for i in range(n_types):
        graph[i][i] = False

    return {
        "first": first,
        "tot": tot,
        "ratio": ratio,
        "counts": counts,
        "causal": causal,
        "graph": graph,
        "n_types": n_types,
    }


def _alarm_features(
    types: List[int],
    stats: Dict[str, Any],
) -> Dict[int, Dict[str, Any]]:
    counts = stats["counts"]
    # Loud rank
    sorted_by_cnt = sorted(types, key=lambda t: -counts.get(t, 0))
    rank = {t: i + 1 for i, t in enumerate(sorted_by_cnt)}
    features: Dict[int, Dict[str, Any]] = {}
    for t in types:
        others = [o for o in types if o != t]
        tot = sum(stats["tot"][t][o] for o in others)
        first_sum = sum(stats["first"][t][o] for o in others if stats["tot"][t][o] > 0)
        precedence = first_sum / max(tot, 1) if tot > 0 else 0.5
        co_occ = tot
        reach = _bfs_reach(stats["graph"], t, set(types))
        explains = len(reach) / max(len(others), 1) if others else 0.0
        n_explained = len(reach)
        n_parents = sum(1 for o in others if stats["graph"][o][t])
        parents = [f"A{p}" for p in others if stats["graph"][p][t]][:5]
        expert_links_out = sum(1 for o in others if stats["causal"][t][o] == 1)

        features[t] = {
            "count": counts.get(t, 0),
            "loud_rank": rank[t],
            "precedence": _round(precedence),
            "co_occurrences": co_occ,
            "explains": _round(explains),
            "n_explained": n_explained,
            "n_parents": n_parents,
            "parents": ",".join(parents),
            "expert_links_out": expert_links_out,
        }
    return features


def _process_huawei_dataset(
    net: int,
    data_dir: Path,
    incident_counter: Dict[str, int],
    rng: random.Random,
) -> List[Dict[str, Any]]:
    base = data_dir / "external" / "huawei" / "csl_espk" / f"dataset_{net}"
    alarm_path = base / "alarm.csv"
    rca_path = base / "rca_prior.csv"
    causal_path = base / "causal_prior.npy"
    topology_path = base / "topology.npy"

    alarm_rows = _load_alarm_csv(alarm_path)
    rca_rows = _load_rca_prior_csv(rca_path)

    causal_prior = load_npy_2d(causal_path)
    topology = load_npy_2d(topology_path) if topology_path.exists() else None

    max_snap = max((max(t) for t, _ in rca_rows if t), default=0)
    max_root = max((r for _, r in rca_rows), default=0)
    stats = _compute_network_stats(
        alarm_rows, causal_prior, topology, min_types=max(max_snap, max_root) + 1
    )

    all_ts = [ts for _, _, ts, _ in alarm_rows]
    net_start = min(all_ts) if all_ts else 0
    net_end = max(all_ts) if all_ts else 0
    net_duration = max(0.0, net_end - net_start)
    n_devices = len({d for _, d, _, _ in alarm_rows})

    records: List[Dict[str, Any]] = []
    for inc_idx, (types, root) in enumerate(rca_rows):
        inc_id = f"huawei-net{net}-inc{inc_idx:04d}"

        feats = _alarm_features(types, stats)
        if not feats:
            continue
        loudest = min(types, key=lambda t: feats[t]["loud_rank"])
        root_feat = feats.get(root)
        if root_feat is None:
            root_feat = {
                "count": stats["counts"].get(root, 0),
                "loud_rank": len(types) + 1,
                "precedence": 0.5,
                "co_occurrences": 0,
                "explains": 0.0,
                "n_explained": 0,
                "n_parents": 0,
                "parents": "",
                "expert_links_out": 0,
            }
        loudest_feat = feats[loudest]

        fault_cat = "alarm_storm"
        root_cause = f"alarm_A{root}"
        obvious = f"alarm_A{loudest}"
        is_hidden = root != loudest
        severity = "critical" if is_hidden else "major"

        active_alarms = [f"A{t}" for t in sorted(types)]
        ranked_types = sorted(
            types,
            key=lambda t: (-feats[t]["explains"], -feats[t]["precedence"], feats[t]["loud_rank"]),
        )
        top_candidates = [{"alarm": f"A{t}", **feats[t]} for t in ranked_types[:10]]
        top_cand = top_candidates[0]

        # Purely observable KPIs (no root-cause leakage!)
        kpi_summary = {
            "active_alarm_types": len(types),
            "network_alarms": len(alarm_rows),
            "network_devices": n_devices,
            "loudest_precedence": loudest_feat["precedence"],
            "loudest_explains": loudest_feat["explains"],
            "top_candidate_precedence": top_cand["precedence"],
            "top_candidate_explains": top_cand["explains"],
        }

        evidence = {
            "active_alarms": active_alarms,
            "loudest_alarm": f"A{loudest}",
            "loudest_features": {"alarm": f"A{loudest}", **loudest_feat},
            "top_candidates": top_candidates,
        }

        record = {
            "incident_id": "",  # assigned neutrally after collecting all networks
            "source_dataset": "huawei_csl_espk",
            "domain": "huawei",
            "subdomain": f"alarm_storm_net{net}",
            "network_or_segment": f"Huawei-Network-{net}",
            "timestamp_start": net_start,
            "timestamp_end": net_end,
            "duration_sec": _round(net_duration),
            "time_unit": "relative_s",
            "symptom_summary": (
                f"Huawei alarm storm on network {net} with {len(types)} active alarm types; "
                f"loudest alarm is A{loudest} (count={loudest_feat['count']})."
            ),
            "affected_entities": active_alarms,
            "kpi_summary": kpi_summary,
            "evidence": evidence,
            "ground_truth": {
                "is_fault": True,
                "fault_category": fault_cat,
                "root_cause": root_cause,
                "obvious_explanation": obvious,
                "is_hidden_cause": is_hidden,
                "severity": severity,
                "details": {
                    "network": net,
                    "incident_index": inc_idx,
                    "root_alarm": f"A{root}",
                    "root_features": {"alarm": f"A{root}", **root_feat},
                },
            },
            "provenance": {
                "source_file": str(rca_path.relative_to(data_dir).as_posix()),
                "license": "MIT",
            },
            "split": "",
        }
        records.append(record)
    return records


def build_huawei(data_dir: Path, rng: random.Random) -> List[Dict[str, Any]]:
    incident_counter: Dict[str, int] = defaultdict(int)
    records = []
    for net in (1, 2, 3, 5, 6):
        records.extend(_process_huawei_dataset(net, data_dir, incident_counter, rng))
    for idx, rec in enumerate(records, start=1):
        rec["incident_id"] = f"telco-hw-{idx:04d}"
    return records


# --------------------------------------------------------------------------- #
# Optical Soft-Failure (Khan et al., IEEE/Optica JOCN 2023)
# --------------------------------------------------------------------------- #

_OPT_SOFT_MAP: Dict[int, Tuple[str, str, str]] = {
    1: ("soft_class_1_filter_shift", "optical_filter_shift_class1", "major"),
    2: ("soft_class_2_span2_attenuation", "span2_strong_attenuation_class2", "major"),
    3: ("soft_class_3_severe_osnr_ber", "span2_severe_osnr_ber_class3", "critical"),
    4: ("soft_class_4_moderate_ber_deg", "span2_moderate_ber_degradation_class4", "major"),
    5: ("soft_class_5_light_attenuation", "span2_light_attenuation_class5", "minor"),
}


def build_optical_soft(data_dir: Path, rng: random.Random) -> List[Dict[str, Any]]:
    csv_path = data_dir / "external" / "optical_soft" / "data.csv"
    if not csv_path.is_file():
        return []
    rows_raw = _load_csv(csv_path)
    by_ft: Dict[int, List[Tuple[int, Dict[str, float]]]] = defaultdict(list)
    num_cols = ("A1_Pin", "A1_Pout", "A2_Pin", "A2_Pout", "A3_Pin", "A3_Pout", "A4_Pin", "A4_Pout", "CD", "Q-Factor", "OSNR", "BER")
    for idx, r in enumerate(rows_raw):
        ft = _int(r.get("Failure_Type", ""))
        if ft is None:
            continue
        parsed: Dict[str, float] = {}
        for c in num_cols:
            v = _float(r.get(c, ""))
            if v is not None:
                parsed[c] = v
        by_ft[ft].append((idx, parsed))

    win_size = 50
    windows: List[Tuple[int, List[Tuple[int, Dict[str, float]]]]] = []
    n_fault_wins = 0
    for ft in sorted(_OPT_SOFT_MAP):
        items = by_ft.get(ft, [])
        n_eps = len(items) // win_size
        for k in range(n_eps):
            windows.append((ft, items[k * win_size : (k + 1) * win_size]))
            n_fault_wins += 1

    # Length-matched normal windows (non-overlapping, spread across normal stream)
    norm_items = by_ft.get(0, [])
    n_norm_avail = len(norm_items) // win_size
    if n_norm_avail > 0 and n_fault_wins > 0:
        pick_idxs = _evenly_spaced_indices(n_norm_avail, n_fault_wins)
        for k in pick_idxs:
            windows.append((0, norm_items[k * win_size : (k + 1) * win_size]))

    records: List[Dict[str, Any]] = []
    rel_src = str(csv_path.relative_to(data_dir).as_posix())
    for ft, chunk in windows:
        if not chunk:
            continue
        row_first = chunk[0][0]
        row_last = chunk[-1][0]
        is_fault = ft != 0
        if is_fault:
            fault_cat, root_cause, severity = _OPT_SOFT_MAP[ft]
            obvious = "receiver_aging_or_transponder_drift"
        else:
            fault_cat = "normal_operation"
            root_cause = "normal_optical_operation"
            obvious = "normal_optical_operation"
            severity = "normal"

        def _m(col: str) -> float | None:
            vals = [d[col] for _, d in chunk if col in d]
            return _round(sum(vals) / len(vals)) if vals else None

        kpi = {
            "row_count": len(chunk),
            "a1_pin_mean": _m("A1_Pin"),
            "a2_pin_mean": _m("A2_Pin"),
            "a3_pin_mean": _m("A3_Pin"),
            "a4_pin_mean": _m("A4_Pin"),
            "osnr_mean": _m("OSNR"),
            "q_factor_mean": _m("Q-Factor"),
            "ber_mean": _m("BER"),
            "cd_mean": _m("CD"),
        }
        s_idxs = _evenly_spaced_indices(len(chunk), 8)
        sample_points = [
            {
                "Timestamp": chunk[i][0],
                "OSNR": chunk[i][1].get("OSNR"),
                "Q-Factor": chunk[i][1].get("Q-Factor"),
                "BER": chunk[i][1].get("BER"),
                "A2_Pin": chunk[i][1].get("A2_Pin"),
            }
            for i in s_idxs
        ]
        symptom = (
            f"Optical testbed QoT telemetry window ({len(chunk)} samples): "
            f"mean OSNR {kpi['osnr_mean']} dB, Q-Factor {kpi['q_factor_mean']} dB, "
            f"A2_Pin {kpi['a2_pin_mean']} dBm, BER {kpi['ber_mean']}."
        )
        records.append(
            {
                "incident_id": "",
                "source_dataset": "optical_soft_jocn2023",
                "domain": "optical_soft",
                "subdomain": "optical_soft_qot",
                "network_or_segment": "Optical-4Span-Testbed",
                "timestamp_start": float(row_first),
                "timestamp_end": float(row_last),
                "duration_sec": _round(float(row_last - row_first)),
                "time_unit": "sample_idx",
                "symptom_summary": symptom,
                "affected_entities": ["Ampli1", "Ampli2", "Ampli3", "Ampli4", "CoherentRX"],
                "kpi_summary": kpi,
                "evidence": {"sample_points": sample_points},
                "ground_truth": {
                    "is_fault": is_fault,
                    "fault_category": fault_cat,
                    "root_cause": root_cause,
                    "obvious_explanation": obvious,
                    "is_hidden_cause": is_fault,
                    "severity": severity,
                    "details": {"failure_type_code": ft},
                },
                "provenance": {
                    "source_file": rel_src,
                    "source_ref": {"row_first": row_first, "row_last": row_last},
                    "license": "Public Research (Khan et al., IEEE/Optica JOCN 2023)",
                },
                "split": "",
            }
        )

    records.sort(key=lambda r: (r["timestamp_start"], r["timestamp_end"]))
    for idx, rec in enumerate(records, start=1):
        rec["incident_id"] = f"telco-opts-{idx:04d}"
    return records


# --------------------------------------------------------------------------- #
# Cisco IE Streaming Telemetry (ACM SIGCOMM Big-DAMA'18, CDLA-Permissive-1.0)
# --------------------------------------------------------------------------- #


def build_cisco_telemetry(data_dir: Path, rng: random.Random) -> List[Dict[str, Any]]:
    summary_path = data_dir / "external" / "cisco_telemetry" / "events_summary.jsonl"
    if not summary_path.is_file():
        return []
    raw = _load_jsonl(summary_path)
    records: List[Dict[str, Any]] = []
    for idx, item in enumerate(raw):
        t0 = float(item["start"])
        t1 = float(item["end"])
        duration = max(0.0, t1 - t0)
        is_fault = bool(item.get("is_fault", False))
        ev = str(item.get("event", "normal"))
        m = item.get("metrics", {})
        if ev == "clearBGP":
            fault_cat = "bgp_session_clear"
            root_cause = "bgp_session_clear"
            obvious = "core_traffic_congestion"
            severity = "critical"
        elif ev == "portFlap":
            fault_cat = "port_flap"
            root_cause = "port_flap_or_transceiver"
            obvious = "core_traffic_congestion"
            severity = "critical"
        else:
            fault_cat = "normal_operation"
            root_cause = "normal_core_operation"
            obvious = "normal_core_operation"
            severity = "normal"

        prods = list(item.get("producers", []))
        kpi = {
            "row_count": int(item.get("row_count", 0)),
            "router_count": len(prods),
            "bgp_neighbor_drop": _round(float(m.get("bgp_neighbor_drop", 0.0))),
            "active_routes_drop": _round(float(m.get("active_routes_drop", 0.0))),
            "deleted_routes_max": _round(float(m.get("deleted_routes_max", 0.0))),
            "carrier_transitions_delta": _round(float(m.get("carrier_transitions_delta", 0.0))),
            "input_drops_delta": _round(float(m.get("input_drops_delta", 0.0))),
            "output_drops_delta": _round(float(m.get("output_drops_delta", 0.0))),
        }
        symptom = (
            f"Cisco IOS-XR streaming telemetry window across {len(prods)} routers ({int(duration)}s): "
            f"BGP neighbor drop={kpi['bgp_neighbor_drop']}, active route drop={kpi['active_routes_drop']}, "
            f"carrier transitions delta={kpi['carrier_transitions_delta']}, "
            f"output drops delta={kpi['output_drops_delta']}."
        )
        records.append(
            {
                "incident_id": "",
                "source_dataset": "cisco_ie_telemetry",
                "domain": "cisco_telemetry",
                "subdomain": "ip_core_routing",
                "network_or_segment": "Cisco-IOS-XR-SpineLeaf",
                "timestamp_start": t0,
                "timestamp_end": t1,
                "duration_sec": _round(duration),
                "time_unit": "epoch_s",
                "symptom_summary": symptom,
                "affected_entities": prods,
                "kpi_summary": kpi,
                "evidence": {"routers": prods, "metrics": kpi},
                "ground_truth": {
                    "is_fault": is_fault,
                    "fault_category": fault_cat,
                    "root_cause": root_cause,
                    "obvious_explanation": obvious,
                    "is_hidden_cause": is_fault,
                    "severity": severity,
                    "details": {
                        "target_node": item.get("node", ""),
                        "event_subtype": item.get("subtype", ""),
                    },
                },
                "provenance": {
                    "source_file": str(item.get("source_file", "external/cisco_telemetry/events_summary.jsonl")),
                    "source_ref": {"event_id": item.get("id", f"cisco_{idx}")},
                    "license": "CDLA-Permissive-1.0",
                },
                "split": "",
            }
        )

    records.sort(key=lambda r: (r["timestamp_start"], r["timestamp_end"], r["provenance"]["source_file"]))
    for idx, rec in enumerate(records, start=1):
        rec["incident_id"] = f"telco-cisco-{idx:04d}"
    return records


# --------------------------------------------------------------------------- #
# 4G/5G Mobile Network Faults KB (greenwich157, Apache-2.0)
# --------------------------------------------------------------------------- #


def _categorize_5g_fault(error_text: str, cause_text: str) -> str:
    txt = f"{error_text} {cause_text}".lower()
    if any(k in txt for k in ("amf", "smf", "upf", "ausf", "udm", "nrf", "ngap", "n2 ", "n3 ", "n4 ", "pfcp", "pdu", "nas", "core", "ims", "sip", "sctp")):
        return "core_signaling"
    if any(k in txt for k in ("handover", "ho ", "mobility", "x2", "xn", "reselection", "tracking area", "paging")):
        return "mobility_handover"
    if any(k in txt for k in ("backhaul", "transport", "fiber", "optic", "ip ", "routing", "bgp", "vlan", "mtu", "packet loss", "jitter", "latency", "ethernet")):
        return "transport_backhaul"
    if any(k in txt for k in ("power", "fan", "temp", "overheat", "hardware", "board", "psu", "battery", "clock", "gps", "sync")):
        return "hardware_power"
    return "ran_radio"


def build_telco_5g_faults(data_dir: Path, rng: random.Random) -> List[Dict[str, Any]]:
    csv_path = data_dir / "external" / "telco_5g_faults" / "faults.csv"
    if not csv_path.is_file():
        return []
    rows = _load_csv(csv_path)
    records: List[Dict[str, Any]] = []
    rel_src = str(csv_path.relative_to(data_dir).as_posix())
    for idx, r in enumerate(rows):
        err = (r.get("Error") or r.get("\ufeffError") or "").strip()
        cause = (r.get("Cause") or "").strip()
        action = (r.get("Action") or "").strip()
        if not err or not cause:
            continue
        cat = _categorize_5g_fault(err, cause)
        records.append(
            {
                "incident_id": f"telco-5gkb-{idx + 1:04d}",
                "source_dataset": "telco_5g_data_faults",
                "domain": "telco_5g_faults",
                "subdomain": "4g_5g_netops",
                "network_or_segment": "4G-5G-Mobile-Network",
                "timestamp_start": 0.0,
                "timestamp_end": 0.0,
                "duration_sec": 0.0,
                "time_unit": "relative_s",
                "symptom_summary": _truncate(err, 400),
                "affected_entities": ["4G-5G-Network"],
                "kpi_summary": {"symptom_chars": len(err), "symptom_words": len(err.split())},
                "evidence": {"error_report": _truncate(err, 400)},
                "ground_truth": {
                    "is_fault": True,
                    "fault_category": cat,
                    "root_cause": _truncate(cause, 300),
                    "obvious_explanation": f"generic_{cat}_alarm",
                    "is_hidden_cause": True,
                    "severity": "major",
                    "details": {"recommended_action": _truncate(action, 400)},
                },
                "provenance": {
                    "source_file": rel_src,
                    "source_ref": {"row": idx},
                    "license": "Apache-2.0",
                },
                "split": "",
            }
        )
    return records


# --------------------------------------------------------------------------- #
# Optional Huawei NetOp TeleLogs (MIT, HF-gated; loaded when present)
# --------------------------------------------------------------------------- #


def build_telelogs(data_dir: Path, rng: random.Random) -> List[Dict[str, Any]]:
    base = data_dir / "external" / "telelogs"
    if not base.is_dir():
        return []
    records: List[Dict[str, Any]] = []
    idx = 0
    for fname in ("train.json", "test.json"):
        fp = base / fname
        if not fp.is_file():
            continue
        data = json.loads(fp.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            continue
        for row_i, item in enumerate(data):
            question = str(item.get("question") or item.get("prompt") or "").strip()
            answer = str(item.get("answer") or item.get("label") or "").strip()
            if not question or not answer:
                continue
            idx += 1
            records.append(
                {
                    "incident_id": f"telco-tlog-{idx:04d}",
                    "source_dataset": "huawei_telelogs",
                    "domain": "telelogs",
                    "subdomain": "5g_drive_test_rca",
                    "network_or_segment": "5G-gNodeB-DriveTest",
                    "timestamp_start": 0.0,
                    "timestamp_end": 0.0,
                    "duration_sec": 0.0,
                    "time_unit": "relative_s",
                    "symptom_summary": _truncate(question, 450),
                    "affected_entities": ["5G-UE", "5G-gNodeB"],
                    "kpi_summary": {"prompt_chars": len(question)},
                    "evidence": {"drive_test_log": _truncate(question, 450)},
                    "ground_truth": {
                        "is_fault": True,
                        "fault_category": f"telelogs_{answer.lower()}",
                        "root_cause": answer,
                        "obvious_explanation": "5g_throughput_drop",
                        "is_hidden_cause": True,
                        "severity": "major",
                        "details": {"split_source": fname},
                    },
                    "provenance": {
                        "source_file": str(fp.relative_to(data_dir).as_posix()),
                        "source_ref": {"row": row_i},
                        "license": "MIT",
                    },
                    "split": "",
                }
            )
    return records


# --------------------------------------------------------------------------- #
# Split handling (stratified by domain & fault_category)
# --------------------------------------------------------------------------- #


SPLIT_RATIOS = (0.70, 0.15)  # train, val; test = rest
EMBARGO = "embargo"  # boundary windows overlapping another split; in no split


def neutralize_time(records: List[Dict[str, Any]]) -> None:
    """Move absolute capture times to provenance (label side).

    Absolute epoch times were a perfect class proxy (TelecomTS normal captures are
    stamped 2036, jamming 2024).  Observables keep only relative time:
    ``timestamp_start = 0`` and ``timestamp_end = duration_sec``; optical
    ``sample_points`` keep offsets from the window start.
    """
    for rec in records:
        if "timestamp_start" not in rec or "timestamp_end" not in rec:
            continue
        t0, t1 = rec["timestamp_start"], rec["timestamp_end"]
        rec.setdefault("provenance", {})["abs_time"] = {"start": t0, "end": t1, "unit": rec["time_unit"]}
        rec["timestamp_start"] = 0.0
        rec["timestamp_end"] = _round(float(t1 - t0))
        rec["time_unit"] = "relative_s"
        for pt in rec.get("evidence", {}).get("sample_points", []):
            pt["Timestamp"] = pt["Timestamp"] - t0


def _cut(n: int) -> Tuple[int, int]:
    if n < 3:  # too small to cover all splits: keep in train
        return n, 0
    n_train = int(round(SPLIT_RATIOS[0] * n))
    n_val = int(round(SPLIT_RATIOS[1] * n))
    n_train = min(max(n_train, 1), n - 2)
    n_val = min(max(n_val, 1), n - n_train - 1)
    return n_train, n_val


def _label(rec: Dict[str, Any]) -> str:
    gt = rec.get("ground_truth", {})
    return str(gt.get("root_cause", gt.get("fault_category", "")))


def _abs(rec: Dict[str, Any]) -> Tuple[float, float]:
    prov = rec.get("provenance")
    t = prov.get("abs_time", {}) if isinstance(prov, dict) else {}
    return (float(t.get("start", 0.0)), float(t.get("end", 0.0)))


_SHUFFLE_DOMAINS = {"huawei", "telco_5g_faults", "telelogs"}


def _time_clusters(recs: List[Dict[str, Any]]) -> List[List[Dict[str, Any]]]:
    """Partition records from one source file into connected overlapping time clusters."""
    ordered = sorted(recs, key=lambda r: (_abs(r), str(r.get("incident_id", ""))))
    clusters: List[List[Dict[str, Any]]] = []
    cur: List[Dict[str, Any]] = []
    cur_end = float("-inf")
    for rec in ordered:
        s, e = _abs(rec)
        if not cur or s < cur_end:
            cur.append(rec)
            if e > cur_end:
                cur_end = e
        else:
            clusters.append(cur)
            cur = [rec]
            cur_end = e
    if cur:
        clusters.append(cur)
    return clusters


def assign_splits(records: List[Dict[str, Any]], rng: random.Random) -> None:
    """Leak-free splits.

    * Time-series sources (optical, optical_soft, telecomts, cisco_telemetry):
      per (domain, root_cause, source_file) windows are ordered by absolute
      capture time and cut chronologically into train -> val -> test with
      cumulative time-overlap embargo. If a (domain, root_cause, source_file)
      group collapses into <3 non-overlapping time clusters (e.g. a short burst
      in one TelecomTS synthetic file), clusters across all files of that
      (domain, root_cause) are split chronologically as atomic units so every
      fault category covers train/val/test with strictly 0 cross-split overlaps.
    * Non-time-series sources (huawei, telco_5g_faults, telelogs): seeded
      shuffle per (domain, stratum) so every class appears in every split.
    """
    groups: Dict[Tuple[str, ...], List[Dict[str, Any]]] = defaultdict(list)
    for rec in records:
        if rec["domain"] == "huawei":
            key: Tuple[str, ...] = (rec["domain"], str(rec.get("subdomain", "")))
        elif rec["domain"] in _SHUFFLE_DOMAINS:
            key = (rec["domain"], str(rec.get("ground_truth", {}).get("fault_category", "")))
        else:
            key = (rec["domain"], _label(rec), str(rec.get("provenance", {}).get("source_file", "")))
        groups[key].append(rec)

    deferred_clusters: Dict[Tuple[str, str], List[List[Dict[str, Any]]]] = defaultdict(list)

    for key in sorted(groups.keys()):
        group = groups[key]
        n = len(group)
        if key[0] in _SHUFFLE_DOMAINS:
            group.sort(key=lambda r: str(r.get("incident_id", "")))
            rng.shuffle(group)
            n_train, n_val = _cut(n)
            for i, rec in enumerate(group):
                rec["split"] = "train" if i < n_train else "val" if i < n_train + n_val else "test"
            continue

        clusters = _time_clusters(group)
        if len(clusters) < 3 and len(group) < 25:
            # Too few non-overlapping spans in a single file: defer to cross-file cluster split
            deferred_clusters[(key[0], key[1])].extend(clusters)
            continue

        group.sort(key=lambda r: (_abs(r), str(r.get("incident_id", ""))))
        n_train, n_val = _cut(n)
        labels = ["train"] * n_train + ["val"] * n_val + ["test"] * (n - n_train - n_val)
        train_end = max((_abs(r)[1] for r, lab in zip(group, labels) if lab == "train"), default=float("-inf"))
        for i, rec in enumerate(group):
            if labels[i] == "val" and _abs(rec)[0] < train_end:
                labels[i] = EMBARGO
        if "val" not in labels:
            cand_test = [i for i, rec in enumerate(group) if labels[i] == "test" and _abs(rec)[0] >= train_end]
            if len(cand_test) >= 2:
                labels[cand_test[0]] = "val"
        prev_end = max((_abs(r)[1] for r, lab in zip(group, labels) if lab in ("train", "val")), default=float("-inf"))
        for i, rec in enumerate(group):
            if labels[i] == "test" and _abs(rec)[0] < prev_end:
                labels[i] = EMBARGO
        for rec, lab in zip(group, labels):
            rec["split"] = lab

    # Assign atomic time-clusters across source files for bursty classes
    for (_, _), clist in sorted(deferred_clusters.items()):
        clist.sort(key=lambda c: (str(c[0].get("provenance", {}).get("source_file", "")), _abs(c[0])))
        n_cl = len(clist)
        n_tr, n_va = _cut(n_cl)
        for ci, cluster in enumerate(clist):
            lab = "train" if ci < n_tr else "val" if ci < n_tr + n_va else "test"
            for rec in cluster:
                rec["split"] = lab


def cross_split_overlaps(records: List[Dict[str, Any]]) -> int:
    """Window pairs of the same class and source file, in different
    train/val/test splits, whose absolute time ranges overlap.  Must be 0."""
    by_src: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for rec in records:
        prov = rec.get("provenance")
        if (
            rec.get("domain") not in _SHUFFLE_DOMAINS
            and isinstance(prov, dict)
            and "abs_time" in prov
            and rec.get("split") != EMBARGO
        ):
            by_src[(str(prov.get("source_file", "")), _label(rec))].append(rec)
    bad = 0
    for recs in by_src.values():
        recs = sorted(recs, key=_abs)
        for i, a in enumerate(recs):
            a_end = _abs(a)[1]
            for b in recs[i + 1 :]:
                if _abs(b)[0] >= a_end:
                    break
                if a.get("split") != b.get("split"):
                    bad += 1
    return bad


def _flatten(obj: Any, prefix: str = ""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _flatten(v, f"{prefix}.{k}" if prefix else k)
    elif isinstance(obj, list):
        yield prefix + "#len", len(obj)
        if obj and all(isinstance(x, str) for x in obj):
            yield prefix + "#set", "|".join(sorted(obj))
    else:
        yield prefix, obj


def shortcut_audit(records: List[Dict[str, Any]], top: int = 5) -> Dict[str, Any]:
    """Best accuracy one observable feature reaches with a single threshold
    (numeric) or a lookup table (categorical, <=50 % unique values), per domain.

    Values near 1.0 flag a shortcut the benchmark cannot rule out; compare with
    ``majority_rate``.  Mostly-unique free text and per-sample lists
    (``sample_points``, ``per_entity_summary``) are skipped.  In-sample score:
    an upper bound for a one-rule classifier, not a held-out accuracy.
    """
    skip = {"ground_truth", "provenance", "split", "incident_id"}
    out: Dict[str, Any] = {}
    for dom in sorted({r["domain"] for r in records}):
        recs = [r for r in records if r["domain"] == dom]
        y = [_label(r) for r in recs]
        n = len(recs)
        feats: Dict[str, List[Tuple[Any, str]]] = defaultdict(list)
        for r, lab in zip(recs, y):
            obs = {k: v for k, v in r.items() if k not in skip}
            for k, v in _flatten(obs):
                if k.startswith(("evidence.sample_points", "evidence.per_entity_summary")):
                    continue
                feats[k].append((v, lab))
        scores = []
        for k, vals in feats.items():
            if len(vals) != n:
                continue
            if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v, _ in vals):
                vals = sorted(vals, key=lambda t: t[0])
                tot = Counter(lab for _, lab in vals)
                left: Counter = Counter()
                best = max(tot.values())
                for i, (v, lab) in enumerate(vals):
                    left[lab] += 1
                    if i + 1 < n and vals[i + 1][0] == v:
                        continue
                    right = tot - left
                    best = max(best, max(left.values()) + (max(right.values()) if right else 0))
            else:
                table: Dict[str, Counter] = defaultdict(Counter)
                for v, lab in vals:
                    table[str(v)][lab] += 1
                if len(table) > 0.5 * n:
                    continue
                best = sum(max(c.values()) for c in table.values())
            scores.append((round(best / n, 3), k))
        scores.sort(key=lambda t: (-t[0], t[1]))
        out[dom] = {
            "n": n,
            "majority_rate": round(max(Counter(y).values()) / n, 3),
            "top_single_feature_accuracy": [{"feature": k, "accuracy": a} for a, k in scores[:top]],
        }
    return out


# --------------------------------------------------------------------------- #
# Validation
# --------------------------------------------------------------------------- #


def validate_records(records: List[Dict[str, Any]]) -> List[str]:
    errors: List[str] = []
    seen_ids = set()
    required_keys = {
        "incident_id",
        "source_dataset",
        "domain",
        "subdomain",
        "network_or_segment",
        "timestamp_start",
        "timestamp_end",
        "duration_sec",
        "time_unit",
        "symptom_summary",
        "affected_entities",
        "kpi_summary",
        "evidence",
        "ground_truth",
        "provenance",
        "split",
    }
    required_gt_keys = {
        "is_fault",
        "fault_category",
        "root_cause",
        "obvious_explanation",
        "is_hidden_cause",
        "severity",
        "details",
    }
    required_prov_keys = {"source_file", "license"}
    forbidden_evidence_keys = {"root_features", "troubleshooting_ticket", "labels", "affected_kpis"}

    domains = {
        "optical",
        "optical_soft",
        "telecomts",
        "huawei",
        "cisco_telemetry",
        "telco_5g_faults",
        "telelogs",
    }
    splits = {"train", "val", "test"}

    for i, rec in enumerate(records):
        missing = required_keys - rec.keys()
        if missing:
            errors.append(f"Record {i} missing keys: {missing}")

        inc_id = rec.get("incident_id")
        if not inc_id or not isinstance(inc_id, str) or not inc_id.strip():
            errors.append(f"Record {i} has invalid incident_id")
        elif inc_id in seen_ids:
            errors.append(f"Duplicate incident_id {inc_id}")
        else:
            seen_ids.add(inc_id)

        gt = rec.get("ground_truth")
        if not isinstance(gt, dict):
            errors.append(f"Record {inc_id} missing ground_truth dict")
            continue
        missing_gt = required_gt_keys - gt.keys()
        if missing_gt:
            errors.append(f"Record {inc_id} missing ground_truth keys: {missing_gt}")

        prov = rec.get("provenance")
        if not isinstance(prov, dict):
            errors.append(f"Record {inc_id} missing provenance dict")
            continue
        missing_prov = required_prov_keys - prov.keys()
        if missing_prov:
            errors.append(f"Record {inc_id} missing provenance keys: {missing_prov}")

        # non-empty string checks
        if not isinstance(rec.get("symptom_summary"), str) or not rec["symptom_summary"].strip():
            errors.append(f"Record {inc_id} has invalid symptom_summary")
        for key in ("root_cause", "obvious_explanation", "fault_category", "severity"):
            val = gt.get(key)
            if not isinstance(val, str) or not val.strip():
                errors.append(f"Record {inc_id} has invalid ground_truth.{key}")
        for key in ("source_file", "license"):
            val = prov.get(key)
            if not isinstance(val, str) or not val.strip():
                errors.append(f"Record {inc_id} has invalid provenance.{key}")

        # boolean checks
        for bool_key in ("is_fault", "is_hidden_cause"):
            if not isinstance(gt.get(bool_key), bool):
                errors.append(f"Record {inc_id} has non-bool ground_truth.{bool_key}")

        # numeric checks
        for num_key in ("timestamp_start", "timestamp_end", "duration_sec"):
            val = rec.get(num_key)
            if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val):
                errors.append(f"Record {inc_id} has non-finite {num_key}")

        if (
            isinstance(rec.get("timestamp_start"), (int, float))
            and isinstance(rec.get("timestamp_end"), (int, float))
            and rec["timestamp_end"] < rec["timestamp_start"]
        ):
            errors.append(f"Record {inc_id} has end before start")
        if isinstance(rec.get("duration_sec"), (int, float)) and rec["duration_sec"] < 0:
            errors.append(f"Record {inc_id} has negative duration")

        # KPI numeric finiteness & anti-leakage check
        kpi = rec.get("kpi_summary", {})
        for k, v in kpi.items():
            if k.startswith("root_"):
                errors.append(f"Record {inc_id} leaks ground truth in kpi_summary.{k}")
            if isinstance(v, (int, float)) and not isinstance(v, bool) and not math.isfinite(v):
                errors.append(f"Record {inc_id} KPI {k} non-finite")

        # Evidence anti-leakage & optical sample ordering checks
        ev = rec.get("evidence", {})
        leaked_ev = forbidden_evidence_keys & ev.keys()
        if leaked_ev:
            errors.append(f"Record {inc_id} leaks ground truth in evidence: {leaked_ev}")
        if "sample_points" in ev:
            pts = ev["sample_points"]
            ts_seq = [p["Timestamp"] for p in pts]
            if ts_seq != sorted(ts_seq):
                errors.append(f"Record {inc_id} has unsorted evidence.sample_points")

        # split validity
        if rec.get("split") not in splits | {EMBARGO}:
            errors.append(f"Record {inc_id} has invalid split {rec.get('split')}")

        # domain presence
        if rec.get("domain") not in domains:
            errors.append(f"Record {inc_id} has unknown domain {rec.get('domain')}")

    n_overlap = cross_split_overlaps(records)
    if n_overlap:
        errors.append(f"{n_overlap} time-overlapping window pairs fall into different splits")
    for rec in records:
        if rec.get("time_unit") != "relative_s" or rec.get("timestamp_start") != 0.0:
            errors.append(f"Record {rec.get('incident_id')} exposes absolute time in observables")

    # Ensure each domain/fault_category appears in all splits
    domain_fault_split: Dict[Tuple[str, str], set[str]] = defaultdict(set)
    for rec in records:
        if (
            "domain" in rec
            and "split" in rec
            and isinstance(rec.get("ground_truth"), dict)
            and "fault_category" in rec["ground_truth"]
            and rec.get("split") != EMBARGO
        ):
            domain_fault_split[(rec["domain"], rec["ground_truth"]["fault_category"])].add(rec["split"])
    for (domain, fault), split_set in domain_fault_split.items():
        if split_set != splits:
            errors.append(f"Domain {domain} fault {fault} missing splits: {splits - split_set}")

    return errors


# --------------------------------------------------------------------------- #
# Manifest generation
# --------------------------------------------------------------------------- #


def build_manifest(
    records: List[Dict[str, Any]],
    out_path: Path,
    excluded_sources: List[Dict[str, str]],
) -> Dict[str, Any]:
    sha = _sha256_of_file(out_path)
    total_records = len(records)
    file_size = out_path.stat().st_size

    counts_by_domain: Dict[str, int] = Counter(rec["domain"] for rec in records)
    counts_by_fault_category: Dict[str, int] = Counter(rec["ground_truth"]["fault_category"] for rec in records)
    counts_by_split: Dict[str, int] = Counter(rec["split"] for rec in records)

    # domain/fault/split matrix
    matrix: Dict[str, Dict[str, Dict[str, int]]] = defaultdict(lambda: defaultdict(dict))
    for rec in records:
        d = rec["domain"]
        f = rec["ground_truth"]["fault_category"]
        s = rec["split"]
        matrix[d][f][s] = matrix[d][f].get(s, 0) + 1

    licenses = sorted({rec["provenance"]["license"] for rec in records})

    manifest = {
        "schema_version": "2.2",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "dataset_file": str(out_path.name),
        "sha256": sha,
        "total_records": total_records,
        "file_size_bytes": file_size,
        "counts_by_domain": dict(sorted(counts_by_domain.items())),
        "counts_by_fault_category": dict(sorted(counts_by_fault_category.items())),
        "counts_by_split": dict(sorted(counts_by_split.items())),
        "domain_split_matrix": {
            d: {f: dict(sorted(s.items())) for f, s in sorted(fv.items())}
            for d, fv in sorted(matrix.items())
        },
        "fault_vs_normal": {
            "fault": sum(1 for r in records if r["ground_truth"]["is_fault"]),
            "normal": sum(1 for r in records if not r["ground_truth"]["is_fault"]),
        },
        "hidden_vs_obvious_faults": {
            "hidden": sum(
                1 for r in records if r["ground_truth"]["is_fault"] and r["ground_truth"]["is_hidden_cause"]
            ),
            "obvious": sum(
                1 for r in records if r["ground_truth"]["is_fault"] and not r["ground_truth"]["is_hidden_cause"]
            ),
        },
        "observable_fields": [
            "incident_id",
            "source_dataset",
            "domain",
            "subdomain",
            "network_or_segment",
            "timestamp_start",
            "timestamp_end",
            "duration_sec",
            "time_unit",
            "symptom_summary",
            "affected_entities",
            "kpi_summary",
            "evidence",
            "split",
        ],
        "label_fields": ["ground_truth", "provenance"],
        "licenses": licenses,
        "provenance": {
            "source_files": sorted({rec["provenance"]["source_file"] for rec in records}),
        },
        "excluded_sources": excluded_sources,
        "split_strategy": (
            "optical/telecomts: chronological 70/15/15 per (root_cause, source_file) with "
            "time-overlap embargo; huawei: seeded shuffle per network (no per-incident time)"
        ),
        "leakage_audit": {
            "cross_split_time_overlaps": cross_split_overlaps(records),
            "absolute_time_in_observables": False,
            "single_feature_shortcuts": shortcut_audit(records),
        },
        "generated_by": "scripts/build_unified_dataset.py (designed & audited with PERUN gpt-oss-120b, pure stdlib)",
    }
    return manifest


# --------------------------------------------------------------------------- #
# Main orchestration
# --------------------------------------------------------------------------- #


def build_dataset(data_dir: Path) -> Tuple[List[Dict[str, Any]], List[Dict[str, str]]]:
    rng = random.Random(42)
    records: List[Dict[str, Any]] = []
    records.extend(build_optical(data_dir, rng))
    records.extend(build_optical_soft(data_dir, rng))
    records.extend(build_telecomts(data_dir, rng))
    records.extend(build_huawei(data_dir, rng))
    records.extend(build_cisco_telemetry(data_dir, rng))
    # build_telco_5g_faults / build_telelogs are intentionally NOT called: both
    # sources are synthetic (generated Q&A), and the unified dataset holds only
    # real measurements.  See excluded_sources.
    neutralize_time(records)

    # Deterministic ordering before split assignment
    records.sort(key=lambda r: r["incident_id"])
    assign_splits(records, rng)

    excluded = [
        {"source": "dataset_4", "reason": "no rca_prior.csv (unlabelled)"},
        {"source": "huawei/alarm/*.tar.gz", "reason": "archive not processed"},
        {"source": "sleeping_cell/cell_{1,2,3}_KPI_Data.csv", "reason": "unlabelled real LTE trace (used as unsupervised stress-test adapter drhouse.data.sleeping_cell)"},
    ]
    excluded += [
        {
            "source": "telco_5g_faults (greenwich157/telco-5G-data-faults)",
            "reason": "synthetic: README states 'Synthetic test dataset' (generated symptom/cause text, no telemetry)",
        },
        {
            "source": "netop/TeleLogs",
            "reason": "synthetic and HF-gated without redistribution (excluded in data/DATASETS.md)",
        },
    ]
    return records, excluded


def write_outputs(
    records: List[Dict[str, Any]],
    out_path: Path,
    manifest_path: Path,
    excluded_sources: List[Dict[str, str]],
) -> None:
    # Write JSONL first
    records.sort(key=lambda r: r["incident_id"])
    with out_path.open("w", encoding="utf-8", newline="\n") as f:
        for rec in records:
            json.dump(rec, f, ensure_ascii=False)
            f.write("\n")
    # Build and write manifest
    manifest = build_manifest(records, out_path, excluded_sources)
    with manifest_path.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build unified telco RCA dataset")
    repo_root = Path(__file__).resolve().parents[1]
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=repo_root / "data",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=repo_root / "data" / "unified_telco_rca.jsonl",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=repo_root / "data" / "unified_telco_rca_manifest.json",
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="Run integrity checks after building",
    )
    args = parser.parse_args(argv)

    records, excluded = build_dataset(args.data_dir)
    write_outputs(records, args.out, args.manifest, excluded)

    if args.validate:
        errs = validate_records(records)
        if errs:
            for e in errs:
                sys.stderr.write(f"VALIDATION ERROR: {e}\n")
            return 1
        else:
            print("Validation passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())