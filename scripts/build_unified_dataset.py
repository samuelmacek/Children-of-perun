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
    for r in rows_raw:
        rows.append(
            {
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

    normal_windows: List[List[Dict[str, Any]]] = []
    for run in normal_runs:
        if len(run) <= max_window:
            normal_windows.append(run)
        else:
            for i in range(0, len(run), max_window):
                window = run[i : i + max_window]
                if window:
                    normal_windows.append(window)

    rng.shuffle(normal_windows)
    normal_windows = normal_windows[: len(fault_runs)]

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


def _process_telecomts_file(
    jsonl_path: Path,
    subdomain: str,
    incident_counter: Dict[str, int],
    rng: random.Random,
    data_dir: Path,
) -> List[Dict[str, Any]]:
    raw = _load_jsonl(jsonl_path)
    records = []
    for entry in raw:
        start = _parse_iso_to_epoch(entry["start_time"])
        end = _parse_iso_to_epoch(entry["end_time"])
        duration = max(0.0, end - start)
        labels = entry.get("labels", {})
        zone = labels.get("zone", "unknown")
        application = labels.get("application", "unknown")
        anomaly = entry.get("anomalies", {})
        is_fault = bool(anomaly.get("exists", False))

        if is_fault:
            fault_cat = "rf_jamming"
            root_cause = "rf_jamming_interference"
            obvious = "cell_congestion_or_weak_signal"
            severity = "critical"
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
            "affected_kpis": affected_kpis,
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
                },
            },
            "provenance": {
                "source_file": str(jsonl_path.relative_to(data_dir).as_posix()),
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
    jam_file = base / "anomalous" / "jammer" / "File" / "processed" / "chunked.jsonl"
    jam_yt = base / "anomalous" / "jammer" / "YouTube" / "processed" / "chunked.jsonl"
    cong = base / "normal" / "stationary" / "Zone_A" / "congestion" / "File" / "processed" / "chunked.jsonl"

    records.extend(_process_telecomts_file(jam_file, "rf_jamming_file", incident_counter, rng, data_dir))
    records.extend(_process_telecomts_file(jam_yt, "rf_jamming_youtube", incident_counter, rng, data_dir))
    records.extend(_process_telecomts_file(cong, "normal_congestion", incident_counter, rng, data_dir))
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
# Split handling (stratified by domain & fault_category)
# --------------------------------------------------------------------------- #


def assign_splits(records: List[Dict[str, Any]], rng: random.Random) -> None:
    groups: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for rec in records:
        groups[(rec["domain"], rec["ground_truth"]["fault_category"])].append(rec)

    for key in sorted(groups.keys()):
        group = groups[key]
        rng.shuffle(group)
        n = len(group)
        n_train = int(round(0.70 * n))
        n_val = int(round(0.15 * n))
        for i, rec in enumerate(group):
            if i < n_train:
                rec["split"] = "train"
            elif i < n_train + n_val:
                rec["split"] = "val"
            else:
                rec["split"] = "test"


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
    forbidden_evidence_keys = {"root_features", "troubleshooting_ticket", "labels"}

    domains = {"optical", "telecomts", "huawei"}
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
        if rec.get("split") not in splits:
            errors.append(f"Record {inc_id} has invalid split {rec.get('split')}")

        # domain presence
        if rec.get("domain") not in domains:
            errors.append(f"Record {inc_id} has unknown domain {rec.get('domain')}")

    # Ensure each domain/fault_category appears in all splits
    domain_fault_split: Dict[Tuple[str, str], set[str]] = defaultdict(set)
    for rec in records:
        if (
            "domain" in rec
            and "split" in rec
            and isinstance(rec.get("ground_truth"), dict)
            and "fault_category" in rec["ground_truth"]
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
        "schema_version": "2.0",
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
    records.extend(build_telecomts(data_dir, rng))
    records.extend(build_huawei(data_dir, rng))

    # Deterministic ordering before split assignment
    records.sort(key=lambda r: r["incident_id"])
    assign_splits(records, rng)

    excluded = [
        {"source": "dataset_4", "reason": "no rca_prior.csv (unlabelled)"},
        {"source": "huawei/alarm/*.tar.gz", "reason": "archive not processed"},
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
    with out_path.open("w", encoding="utf-8") as f:
        for rec in records:
            json.dump(rec, f, ensure_ascii=False)
            f.write("\n")
    # Build and write manifest
    manifest = build_manifest(records, out_path, excluded_sources)
    with manifest_path.open("w", encoding="utf-8") as f:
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