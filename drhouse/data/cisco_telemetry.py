"""Adapter for the Cisco IE Streaming Telemetry datasets (CDLA-Permissive-1.0).

Dataset source: https://github.com/cisco-ie/telemetry
Papers: ACM SIGCOMM Big-DAMA'18, IEEE INFOCOM'18

Covers real IOS-XR spine/leaf/DR router streaming telemetry across three
independent telemetry layers:
  * ``forwarding``  – interface packet drops & forwarding anomalies (obvious)
  * ``bgp_control`` – BGP established neighbors, active & deleted routes
  * ``link_phy``    – physical interface carrier-transitions delta

To keep loading instantaneous during benchmarks and unified-dataset builds,
raw multi-hundred-MB CSV archives (folders 2, 3, 4) are aggregated once into
``data/external/cisco_telemetry/events_summary.jsonl``.
"""
from __future__ import annotations

import csv
import datetime
import gzip
import io
import json
import zipfile
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Tuple

import pandas as pd

from ..core.events import Dataset, Source

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "external" / "cisco_telemetry"
SUMMARY_FILE = DATA_DIR / "events_summary.jsonl"

# Ground-truth events from 3/bgpclear_casedata.txt (8/4/2017 PDT = UTC-7)
_DIR3_EVENTS: list[tuple[str, str, int, int, str]] = [
    ("leaf1", "clearBGP", 1501867200, 1501867320, "single"),
    ("leaf6", "clearBGP", 1501867500, 1501867620, "single"),
    ("spine2", "clearBGP", 1501867800, 1501867920, "single"),
    ("leaf2,leaf8", "clearBGP", 1501868100, 1501868280, "multiple"),
    ("spine1,spine3", "clearBGP", 1501868400, 1501868580, "multiple"),
]

# Ground-truth events from 4/portflap_casedata.txt (9/1/2017 PDT = UTC-7)
_DIR4_EVENTS: list[tuple[str, str, int, int, str]] = [
    ("spine2", "portFlap", 1504286100, 1504286340, "transceiver_pull_local"),
    ("leaf3", "portFlap", 1504286460, 1504286700, "transceiver_pull_remote"),
    ("spine2", "portFlap", 1504286880, 1504287180, "admin_down_local"),
    ("leaf3", "portFlap", 1504287300, 1504287480, "admin_down_remote"),
    ("leaf3", "portFlap", 1504287780, 1504287960, "fiber_pull_local"),
    ("rswA5,leaf3", "portFlap", 1504288080, 1504288200, "fiber_pull_remote"),
]


def _parse_dir2_ground_truth(gt_path: Path) -> list[tuple[str, str, int, int, str]]:
    events: list[tuple[str, str, int, int, str]] = []
    if not gt_path.is_file():
        return events
    with gt_path.open("r", encoding="utf-8", errors="replace") as f:
        for row in csv.DictReader(f):
            node = (row.get("Node") or "").strip()
            ev = (row.get("Event") or "clearBGP").strip()
            tp = (row.get("Type") or "single").strip()
            try:
                t0 = int(row["Start"])
                t1 = int(row["End"])
            except (KeyError, ValueError):
                continue
            events.append((node, ev, t0, t1, tp))
    return events


def _aggregate_archive(
    opener: Callable[[], io.TextIOBase],
    source_rel: str,
    fault_events: list[tuple[str, str, int, int, str]],
    prefix: str,
) -> list[dict[str, Any]]:
    """Single-pass streaming aggregation over a Cisco telemetry CSV archive."""
    if not fault_events:
        return []

    # Build non-overlapping baseline windows before/between fault events
    sorted_evs = sorted(fault_events, key=lambda x: x[2])
    min_ev = sorted_evs[0][2]
    max_ev = sorted_evs[-1][3]
    windows: list[dict[str, Any]] = []
    for idx, (node, ev_type, t0, t1, subtype) in enumerate(sorted_evs):
        windows.append(
            {
                "id": f"{prefix}_ev{idx:02d}",
                "node": node,
                "event": ev_type,
                "subtype": subtype,
                "start": t0,
                "end": t1,
                "is_fault": True,
                "source_file": source_rel,
            }
        )

    # Create normal baseline windows in clean gaps (>= 60s away from any fault)
    dur_default = 120
    clean_spans: list[tuple[int, int]] = [(min_ev - 300, min_ev - 60)]
    for i in range(len(sorted_evs) - 1):
        g0 = sorted_evs[i][3] + 30
        g1 = sorted_evs[i + 1][2] - 30
        if g1 - g0 >= 60:
            clean_spans.append((g0, g1))
    clean_spans.append((max_ev + 60, max_ev + 300))

    n_norm_target = len(sorted_evs)
    norm_idx = 0
    for s0, s1 in clean_spans:
        cur = s0
        while cur + 60 <= s1 and norm_idx < n_norm_target:
            w_end = min(cur + dur_default, s1)
            windows.append(
                {
                    "id": f"{prefix}_norm{norm_idx:02d}",
                    "node": "network_baseline",
                    "event": "normal",
                    "subtype": "clean_baseline",
                    "start": cur,
                    "end": w_end,
                    "is_fault": False,
                    "source_file": source_rel,
                }
            )
            cur = w_end + 10
            norm_idx += 1

    # Accumulators per window index
    acc: list[dict[str, Any]] = [
        {
            "rows": 0,
            "producers": set(),
            "bgp_nbr_min": {},   # producer -> min
            "bgp_nbr_max": {},   # producer -> max
            "routes_min": {},    # producer -> min
            "routes_max": {},    # producer -> max
            "deleted_routes_max": 0.0,
            "carrier_min": {},   # producer -> min
            "carrier_max": {},   # producer -> max
            "in_drops_min": {},  # producer -> min
            "in_drops_max": {},  # producer -> max
            "out_drops_min": {}, # producer -> min
            "out_drops_max": {}, # producer -> max
        }
        for _ in windows
    ]

    w_ranges = [(w["start"], w["end"]) for w in windows]

    def _upd_minmax(dmin: dict[str, float], dmax: dict[str, float], key: str, val: float) -> None:
        if key not in dmin or val < dmin[key]:
            dmin[key] = val
        if key not in dmax or val > dmax[key]:
            dmax[key] = val

    with opener() as handle:
        reader = csv.reader(handle)
        header = next(reader, None)
        if not header:
            return []
        col_idx = {name: i for i, name in enumerate(header)}
        i_time = col_idx.get("time", -1)
        i_prod = col_idx.get("Producer", -1)
        i_intf = col_idx.get("interface-name", -1)
        i_af = col_idx.get("af-name", -1)
        i_bgp = col_idx.get("global__established-neighbors-count-total", -1)
        i_act = col_idx.get("active-routes-count", -1)
        i_del = col_idx.get("deleted-routes-count", -1)
        i_car = col_idx.get("carrier-transitions", -1)
        i_in = col_idx.get("input-drops", -1)
        i_out = col_idx.get("output-drops", -1)
        if i_time < 0:
            return []

        w_min = min(a for a, _ in w_ranges)
        w_max = max(b for _, b in w_ranges)

        for row in reader:
            n_row = len(row)
            if i_time >= n_row:
                continue
            ts_raw = row[i_time]
            if not ts_raw or not ts_raw[0].isdigit():
                continue
            try:
                ts_int = int(ts_raw)
            except ValueError:
                continue
            ts = ts_int // 1000000000 if ts_int > 1000000000000 else ts_int
            if ts < w_min or ts > w_max:
                continue

            matched = [i for i, (a, b) in enumerate(w_ranges) if a <= ts <= b]
            if not matched:
                continue

            prod = row[i_prod] if 0 <= i_prod < n_row and row[i_prod] else "unknown"
            intf = row[i_intf] if 0 <= i_intf < n_row and row[i_intf] else ""
            af = row[i_af] if 0 <= i_af < n_row and row[i_af] else ""
            intf_key = f"{prod}|{intf}" if intf else prod
            rt_key = f"{prod}|{af}" if af else prod

            bgp_nbr = row[i_bgp] if 0 <= i_bgp < n_row else ""
            act_rt = row[i_act] if 0 <= i_act < n_row else ""
            del_rt = row[i_del] if 0 <= i_del < n_row else ""
            carrier = row[i_car] if 0 <= i_car < n_row else ""
            in_drop = row[i_in] if 0 <= i_in < n_row else ""
            out_drop = row[i_out] if 0 <= i_out < n_row else ""

            for wi in matched:
                st = acc[wi]
                st["rows"] += 1
                st["producers"].add(prod)
                if bgp_nbr:
                    try:
                        _upd_minmax(st["bgp_nbr_min"], st["bgp_nbr_max"], prod, float(bgp_nbr))
                    except ValueError:
                        pass
                if act_rt:
                    try:
                        _upd_minmax(st["routes_min"], st["routes_max"], rt_key, float(act_rt))
                    except ValueError:
                        pass
                if del_rt:
                    try:
                        v = float(del_rt)
                        if v > st["deleted_routes_max"]:
                            st["deleted_routes_max"] = v
                    except ValueError:
                        pass
                if carrier:
                    try:
                        _upd_minmax(st["carrier_min"], st["carrier_max"], intf_key, float(carrier))
                    except ValueError:
                        pass
                if in_drop:
                    try:
                        _upd_minmax(st["in_drops_min"], st["in_drops_max"], intf_key, float(in_drop))
                    except ValueError:
                        pass
                if out_drop:
                    try:
                        _upd_minmax(st["out_drops_min"], st["out_drops_max"], intf_key, float(out_drop))
                    except ValueError:
                        pass

    results: list[dict[str, Any]] = []
    for w, st in zip(windows, acc):
        if st["rows"] == 0:
            continue
        bgp_drop = max(
            (st["bgp_nbr_max"][p] - st["bgp_nbr_min"][p] for p in st["bgp_nbr_min"]),
            default=0.0,
        )
        routes_drop = max(
            (st["routes_max"][p] - st["routes_min"][p] for p in st["routes_min"]),
            default=0.0,
        )
        carrier_delta = sum(
            max(0.0, st["carrier_max"][p] - st["carrier_min"][p]) for p in st["carrier_min"]
        )
        in_drops_delta = sum(
            max(0.0, st["in_drops_max"][p] - st["in_drops_min"][p]) for p in st["in_drops_min"]
        )
        out_drops_delta = sum(
            max(0.0, st["out_drops_max"][p] - st["out_drops_min"][p]) for p in st["out_drops_min"]
        )
        results.append(
            {
                **w,
                "row_count": st["rows"],
                "producers": sorted(st["producers"]),
                "metrics": {
                    "bgp_neighbor_drop": round(bgp_drop, 4),
                    "active_routes_drop": round(routes_drop, 4),
                    "deleted_routes_max": round(st["deleted_routes_max"], 4),
                    "carrier_transitions_delta": round(carrier_delta, 4),
                    "input_drops_delta": round(in_drops_delta, 4),
                    "output_drops_delta": round(out_drops_delta, 4),
                },
            }
        )
    return results


def build_events_summary(data_dir: Path = DATA_DIR, out_path: Path | None = None) -> list[dict[str, Any]]:
    """Aggregate Cisco raw archives (folders 2, 3, 4) into a fast JSONL cache."""
    target = out_path or (data_dir / "events_summary.jsonl")
    records: list[dict[str, Any]] = []

    # Folder 2 (zip)
    z2 = data_dir / "2" / "bgpclear.csv.zip"
    gt2 = data_dir / "2" / "bgpclear_ground_truth.txt"
    if z2.is_file() and gt2.is_file():
        def _open_z2() -> io.TextIOBase:
            zf = zipfile.ZipFile(z2, "r")
            name = [n for n in zf.namelist() if n.endswith(".csv") and not n.startswith("__MACOSX")][0]
            return io.TextIOWrapper(zf.open(name), encoding="utf-8", errors="replace")

        records.extend(
            _aggregate_archive(
                _open_z2,
                "external/cisco_telemetry/2/bgpclear.csv.zip",
                _parse_dir2_ground_truth(gt2),
                "cisco_d2",
            )
        )

    # Folder 3 (gzip)
    g3 = data_dir / "3" / "bgpclear08042017.csv.gz"
    if g3.is_file():
        records.extend(
            _aggregate_archive(
                lambda: gzip.open(g3, "rt", encoding="utf-8", errors="replace"),
                "external/cisco_telemetry/3/bgpclear08042017.csv.gz",
                _DIR3_EVENTS,
                "cisco_d3",
            )
        )

    # Folder 4 (gzip)
    g4 = data_dir / "4" / "portflaptypes.csv.gz"
    if g4.is_file():
        records.extend(
            _aggregate_archive(
                lambda: gzip.open(g4, "rt", encoding="utf-8", errors="replace"),
                "external/cisco_telemetry/4/portflaptypes.csv.gz",
                _DIR4_EVENTS,
                "cisco_d4",
            )
        )

    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as f:
        for rec in records:
            json.dump(rec, f, ensure_ascii=False)
            f.write("\n")
    return records


@lru_cache(maxsize=2)
def _load_summary() -> list[dict[str, Any]]:
    if not SUMMARY_FILE.is_file():
        if not DATA_DIR.is_dir():
            return []
        return build_events_summary(DATA_DIR, SUMMARY_FILE)
    out: list[dict[str, Any]] = []
    with SUMMARY_FILE.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def list_cases(include_normal: bool = False) -> List[str]:
    recs = _load_summary()
    if include_normal:
        return [r["id"] for r in recs]
    return [r["id"] for r in recs if r.get("is_fault")]


def load_case(case: str) -> Tuple[Dataset, dict[str, Any]]:
    recs = {r["id"]: r for r in _load_summary()}
    if case not in recs:
        raise KeyError(f"Unknown cisco_telemetry case: {case}")
    rec = recs[case]
    m = rec["metrics"]
    total_drops = float(m.get("input_drops_delta", 0.0)) + float(m.get("output_drops_delta", 0.0))

    summary = pd.DataFrame(
        [
            {"source": "forwarding", "drops_delta": total_drops},
            {
                "source": "bgp_control",
                "bgp_neighbor_drop": float(m.get("bgp_neighbor_drop", 0.0)),
                "active_routes_drop": float(m.get("active_routes_drop", 0.0)),
                "deleted_routes_max": float(m.get("deleted_routes_max", 0.0)),
            },
            {
                "source": "link_phy",
                "carrier_transitions_delta": float(m.get("carrier_transitions_delta", 0.0)),
            },
        ]
    )

    sources = {
        "forwarding": Source(
            "forwarding",
            "Router forwarding plane – interface packet drops",
            ["summary"],
            0.85,
            description="Interface input/output packet drop counters.",
        ),
        "bgp_control": Source(
            "bgp_control",
            "BGP control plane – established peers & RIB route churn",
            ["summary"],
            0.95,
            description="Tracks BGP neighbor drops, active route drops, and deleted routes.",
        ),
        "link_phy": Source(
            "link_phy",
            "Physical link layer – interface carrier transitions",
            ["summary"],
            0.95,
            description="Tracks physical link flaps and transceiver state changes.",
        ),
    }

    obs = {
        "forwarding|packet_drops": {
            "question": "Have interface packet drops increased significantly (>= 100 packets)?",
            "primitive": "table_flag",
            "sources": ["forwarding"],
            "params": {"table": "summary", "key": "forwarding", "col": "drops_delta", "op": ">=", "threshold": 100.0, "scale": 100.0, "key_col": "source"},
        },
        "bgp_control|neighbor_drop": {
            "question": "Did BGP established neighbor count drop (>= 1 peer)?",
            "primitive": "table_flag",
            "sources": ["bgp_control"],
            "params": {"table": "summary", "key": "bgp_control", "col": "bgp_neighbor_drop", "op": ">=", "threshold": 1.0, "scale": 1.0, "key_col": "source"},
        },
        "bgp_control|routes_churn": {
            "question": "Did active BGP routes drop (>= 5 routes) or deleted routes spike?",
            "primitive": "table_flag",
            "sources": ["bgp_control"],
            "params": {"table": "summary", "key": "bgp_control", "col": "active_routes_drop", "op": ">=", "threshold": 5.0, "scale": 5.0, "key_col": "source"},
        },
        "link_phy|carrier_flap": {
            "question": "Did physical interface carrier-transitions increase (>= 1 transition)?",
            "primitive": "table_flag",
            "sources": ["link_phy"],
            "params": {"table": "summary", "key": "link_phy", "col": "carrier_transitions_delta", "op": ">=", "threshold": 1.0, "scale": 1.0, "key_col": "source"},
        },
    }

    hyps = {
        "traffic_congestion": {
            "name": "Core traffic congestion / microburst drops",
            "prior": 0.45,
            "obvious": True,
            "chain": ["1 Tbps traffic burst", "Interface output drops increase"],
            "mechanism": "Pure forwarding-plane congestion without BGP peer teardown or physical carrier flaps.",
            "expects": {
                "forwarding|packet_drops": 0.85,
                "bgp_control|neighbor_drop": 0.05,
                "bgp_control|routes_churn": 0.05,
                "link_phy|carrier_flap": 0.05,
            },
            "action": "Check QoS queues and ECMP load balancing across spine links.",
        },
        "bgp_session_clear": {
            "name": "BGP session clear / control-plane reset",
            "prior": 0.25,
            "obvious": False,
            "chain": ["BGP session reset on spine/leaf router", "Established neighbors & active routes drop", "Physical link stays up (0 carrier transitions)"],
            "mechanism": "Control-plane BGP peer reset drops neighbors and routes while physical interfaces remain stable.",
            "expects": {
                "forwarding|packet_drops": 0.55,
                "bgp_control|neighbor_drop": 0.92,
                "bgp_control|routes_churn": 0.90,
                "link_phy|carrier_flap": 0.05,
            },
            "action": "Inspect BGP daemon logs, route policy changes, and hold-timer events on affected router.",
        },
        "port_flap_or_transceiver": {
            "name": "Physical port flap / transceiver or fiber disconnect",
            "prior": 0.20,
            "obvious": False,
            "chain": ["Transceiver/fiber pull or admin shut", "Carrier transitions spike on link", "Secondary BGP/route reconvergence"],
            "mechanism": "Physical interface state change triggers carrier transitions alongside downstream routing impact.",
            "expects": {
                "forwarding|packet_drops": 0.65,
                "bgp_control|neighbor_drop": 0.65,
                "bgp_control|routes_churn": 0.65,
                "link_phy|carrier_flap": 0.95,
            },
            "action": "Inspect optics/transceiver seating, DOM power levels, and admin-shut audit logs.",
        },
        "unknown": {
            "name": "Unknown IP/core network fault",
            "prior": 0.10,
            "obvious": False,
            "chain": [],
            "mechanism": "Unmodelled router telemetry anomaly.",
            "expects": {},
            "action": "Escalate to IP core engineering.",
        },
    }

    ev_type = rec["event"]
    if ev_type == "clearBGP":
        truth_cause = "bgp_session_clear"
    elif ev_type == "portFlap":
        truth_cause = "port_flap_or_transceiver"
    else:
        truth_cause = "traffic_congestion"

    kb = {
        "title": f"Cisco Core Telemetry – {case}",
        "symptom": {"alert_from_meta": True},
        "initial_sources": ["forwarding"],
        "observations": obs,
        "hypotheses": hyps,
    }
    t0_iso = datetime.datetime.fromtimestamp(rec["start"], tz=datetime.timezone.utc).isoformat()
    t1_iso = datetime.datetime.fromtimestamp(rec["end"], tz=datetime.timezone.utc).isoformat()
    meta = {
        "title": f"Cisco IOS-XR Telemetry {case}",
        "symptom_summary": f"Core router telemetry window across {len(rec['producers'])} routers.",
        "alert_time": t0_iso,
        "end_time": t1_iso,
        "external": "Cisco IE Streaming Telemetry (ACM SIGCOMM Big-DAMA'18)",
    }
    truth = {
        "cause": truth_cause,
        "mode": "real",
        "explanation": f"Ground-truth event={ev_type} ({rec['subtype']}) on {rec['node']}.",
    }
    ds = Dataset(case, case, {"summary": summary}, sources, truth=truth, meta=meta)
    return ds, kb
