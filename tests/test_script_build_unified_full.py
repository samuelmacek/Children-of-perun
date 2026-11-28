# -*- coding: utf-8 -*-
"""
Comprehensive test suite for scripts/build_unified_dataset.py achieving 100% coverage.
All external interactions are stubbed or redirected to temporary paths.
"""
import csv
import json
import math
import pathlib
import random
import runpy
import sys
import struct
import hashlib
from collections import Counter, defaultdict

import pytest

# Ensure the repository root is on sys.path so that `scripts` can be imported as a package.
repo_root = pathlib.Path(__file__).resolve().parents[1]
sys.path.append(str(repo_root))

from scripts import build_unified_dataset as bud


# --------------------------------------------------------------------------- #
# Helper utilities tests
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "inp,expected",
    [
        ("3.14", 3.14),
        ("", None),
        ("nan", math.nan),  # nan is a valid float, not an error
    ],
)
def test_float_helper(inp, expected):
    result = bud._float(inp)
    if isinstance(expected, float) and math.isnan(expected):
        assert math.isnan(result)
    elif expected is None:
        assert result is None
    else:
        assert math.isclose(result, expected)


@pytest.mark.parametrize(
    "inp,expected",
    [("42", 42), ("-7", -7), ("", None), ("notint", None)],
)
def test_int_helper(inp, expected):
    assert bud._int(inp) == expected


def test_round_helper():
    # normal rounding
    assert bud._round(1.23456789) == 1.234568
    # tiny value
    assert bud._round(1e-5) == float(f"{1e-5:.6g}")
    # zero and negative
    assert bud._round(0.0) == 0.0
    assert bud._round(-2.5) == -2.5
    # non‑finite raises
    with pytest.raises(ValueError):
        bud._round(float("inf"))


def test_evenly_spaced_indices():
    # n <= max_points returns full range
    assert bud._evenly_spaced_indices(3, 5) == [0, 1, 2]
    # n == max_points
    assert bud._evenly_spaced_indices(4, 4) == [0, 1, 2, 3]
    # n > max_points
    assert bud._evenly_spaced_indices(10, 4) == [0, 2, 5, 7]


def test_truncate_sentence_boundary():
    txt = "First sentence. Second sentence! Third?"
    # limit after first sentence, should cut at period and add ellipsis per implementation
    # This also exercises line 106 (sentence boundary cut)
    assert bud._truncate(txt, limit=20) == "First sentence."


def test_truncate_word_boundary():
    txt = "word1 word2 word3 word4 word5"
    # limit cuts mid‑word, fallback to word boundary
    assert bud._truncate(txt, limit=12) == "word1 word2..."


def test_truncate_no_cut():
    txt = "short text"
    assert bud._truncate(txt, limit=100) == txt


def test_truncate_fallback_else():
    # No sentence separator, and no space after half the limit → line 111 executed
    txt = "abcdefghij klmnopqrstu vwxyz"
    # limit=10 cuts inside first word, no space before half, so final else path
    assert bud._truncate(txt, limit=10) == "abcdefghij..."


def test_sha256_of_file(tmp_path):
    p = tmp_path / "file.txt"
    content = b"hello world"
    p.write_bytes(content)
    expected = hashlib.sha256(content).hexdigest()
    assert bud._sha256_of_file(p) == expected


def test_load_csv_and_jsonl(tmp_path):
    csv_path = tmp_path / "data.csv"
    rows = [{"a": "1", "b": "x"}, {"a": "2", "b": "y"}]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["a", "b"])
        writer.writeheader()
        writer.writerows(rows)
    assert bud._load_csv(csv_path) == rows

    jsonl_path = tmp_path / "data.jsonl"
    lines = [json.dumps({"c": 3}), "", json.dumps({"c": 4})]
    jsonl_path.write_text("\n".join(lines), encoding='utf-8')
    assert bud._load_jsonl(jsonl_path) == [{"c": 3}, {"c": 4}]


def test_parse_iso_to_epoch():
    iso = "2023-01-01T12:34:56"
    ts = bud._parse_iso_to_epoch(iso)
    import datetime

    expected = datetime.datetime.fromisoformat(iso).timestamp()
    assert ts == expected


def test_pad_causal_prior():
    causal = [[1, 2], [3, 4]]
    padded = bud._pad_causal_prior(causal, 4)
    # first 2x2 block unchanged, rest -1
    assert padded[0][:2] == [1, 2]
    assert padded[2][2] == -1


def test_bfs_reach():
    graph = [
        [False, True, False],
        [True, False, True],
        [False, True, False],
    ]
    reached = bud._bfs_reach(graph, 0, {0, 1, 2})
    assert reached == {1, 2}


# --------------------------------------------------------------------------- #
# NPY loader tests (including fortran order and bool dtype)
# --------------------------------------------------------------------------- #
def test_load_npy_fortran_and_bool(tmp_path):
    import numpy as np

    # Fortran‑ordered int array
    arr_f = np.array([[5, 6], [7, 8]], dtype=np.int32, order="F")
    f_path = tmp_path / "fortran.npy"
    np.save(f_path, arr_f, allow_pickle=False)
    rows_f = bud.load_npy_2d(f_path)
    assert rows_f == [[5, 6], [7, 8]]

    # Bool dtype
    arr_b = np.array([[True, False], [False, True]], dtype=np.bool_)
    b_path = tmp_path / "bool.npy"
    np.save(b_path, arr_b, allow_pickle=False)
    rows_b = bud.load_npy_2d(b_path)
    # bools are converted to int via int(v) in the loader
    assert rows_b == [[1, 0], [0, 1]]


def test_load_npy_invalid_magic(tmp_path):
    bad = tmp_path / "bad.npy"
    bad.write_bytes(b"NOTNUM")
    with pytest.raises(ValueError, match="Not a .npy file"):
        bud.load_npy_2d(bad)


def test_load_npy_non_2d(tmp_path):
    import numpy as np

    one_d = np.arange(5)
    p = tmp_path / "1d.npy"
    np.save(p, one_d, allow_pickle=False)
    with pytest.raises(ValueError, match="Only 2‑D arrays supported"):
        bud.load_npy_2d(p)


def test_load_npy_unsupported_dtype(tmp_path):
    import numpy as np

    # complex dtype is not supported by the loader
    arr = np.array([[1 + 2j, 3 + 4j]], dtype=np.complex64)
    p = tmp_path / "complex.npy"
    np.save(p, arr, allow_pickle=False)
    with pytest.raises(ValueError, match="Unsupported dtype"):
        bud.load_npy_2d(p)


def test_load_npy_unsupported_endian(tmp_path):
    # Manually craft a minimal .npy file with an illegal endian specifier 'x'
    magic = b"\x93NUMPY"
    major, minor = 1, 0
    header_dict = {"descr": "xi4", "fortran_order": False, "shape": (2, 2)}
    header_str = str(header_dict)  # Python literal
    header_bytes = header_str.encode("latin1")
    header_len = len(header_bytes)
    header_len_pack = struct.pack("<H", header_len)
    content = magic + bytes([major, minor]) + header_len_pack + header_bytes
    p = tmp_path / "bad_endian.npy"
    p.write_bytes(content)
    with pytest.raises(ValueError, match="Unsupported endian specifier"):
        bud.load_npy_2d(p)


# --------------------------------------------------------------------------- #
# Optical processing edge cases
# --------------------------------------------------------------------------- #
def test_process_optical_file_empty(tmp_path):
    empty_csv = tmp_path / "empty.csv"
    empty_csv.write_text("Timestamp,Type,ID,BER,OSNR,InputPower,OutputPower,Failure\n", encoding='utf-8')
    recs = bud._process_optical_file(
        empty_csv,
        subdomain="hard_failure",
        max_window=10,
        incident_counter={},
        rng=bud.random.Random(0),
        data_dir=tmp_path,
    )
    assert recs == []


def test_process_optical_file_with_fault_and_normal(tmp_path):
    """One fault row followed by a longer normal run; ensures both fault and normal records are emitted."""
    csv_path = tmp_path / "mix.csv"
    rows = []
    # fault row
    rows.append(
        {
            "Timestamp": "1000",
            "Type": "TX",
            "ID": "A",
            "BER": "0.001",
            "OSNR": "30",
            "InputPower": "0.5",
            "OutputPower": "0.6",
            "Failure": "1",
        }
    )
    # normal rows (10 rows)
    for i in range(10):
        rows.append(
            {
                "Timestamp": str(1010 + i * 10),
                "Type": "TX",
                "ID": "A",
                "BER": "0.001",
                "OSNR": "30",
                "InputPower": "0.5",
                "OutputPower": "0.6",
                "Failure": "0",
            }
        )
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "Timestamp",
                "Type",
                "ID",
                "BER",
                "OSNR",
                "InputPower",
                "OutputPower",
                "Failure",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    recs = bud._process_optical_file(
        csv_path,
        subdomain="soft_failure",
        max_window=3,
        incident_counter={},
        rng=bud.random.Random(0),
        data_dir=tmp_path,
    )
    # Expect one fault record and one normal window (since only one fault run)
    assert len(recs) == 2
    fault = next(r for r in recs if r["ground_truth"]["is_fault"])
    normal = next(r for r in recs if not r["ground_truth"]["is_fault"])
    assert fault["ground_truth"]["is_fault"] is True
    assert normal["ground_truth"]["is_fault"] is False
    # sample points must be sorted by timestamp
    pts = normal["evidence"]["sample_points"]
    ts_seq = [p["Timestamp"] for p in pts]
    assert ts_seq == sorted(ts_seq)


# --------------------------------------------------------------------------- #
# TelecomTS processing edge cases
# --------------------------------------------------------------------------- #
def test_process_telecomts_file_non_fault(tmp_path):
    jsonl_path = tmp_path / "ts.jsonl"
    entry = {
        "start_time": "2023-01-01T00:00:00",
        "end_time": "2023-01-01T00:00:30",
        "labels": {"zone": "Z9", "application": "AppY"},
        "anomalies": {"exists": False},
        "statistics": {"Throughput": {"mean": 50, "variance": 2}},
        "description": "Short desc.",
        "QnA": [],
        "sampling_rate": 5,
    }
    jsonl_path.write_text(json.dumps(entry) + "\n", encoding='utf-8')
    recs = bud._process_telecomts_file(
        jsonl_path,
        subdomain="normal_congestion",
        incident_counter={},
        rng=bud.random.Random(0),
        data_dir=tmp_path,
    )
    assert len(recs) == 1
    rec = recs[0]
    assert rec["ground_truth"]["is_fault"] is False
    assert rec["ground_truth"]["fault_category"] == "normal_congestion"
    assert rec["symptom_summary"].startswith("Short desc.")


def test_process_telecomts_file_fault(tmp_path):
    jsonl_path = tmp_path / "ts_fault.jsonl"
    entry = {
        "start_time": "2023-01-01T01:00:00",
        "end_time": "2023-01-01T01:00:10",
        "labels": {"zone": "Z1", "application": "AppX"},
        "anomalies": {
            "exists": True,
            "affected_kpis": ["Throughput"],
            "troubleshooting_tickets": "T1",
        },
        "statistics": {"Throughput": {"mean": 100, "variance": 5}},
        "description": "Faulty description.",
        "QnA": [{"q": "a"}],
        "sampling_rate": 10,
    }
    jsonl_path.write_text(json.dumps(entry) + "\n", encoding='utf-8')
    recs = bud._process_telecomts_file(
        jsonl_path,
        subdomain="rf_jamming_file",
        incident_counter={},
        rng=bud.random.Random(0),
        data_dir=tmp_path,
    )
    rec = recs[0]
    assert rec["ground_truth"]["is_fault"] is True
    assert rec["ground_truth"]["fault_category"] == "rf_jamming"
    assert rec["evidence"]["qna_count"] == 1
    # KPI keys are lower‑cased
    assert "throughput_mean" in rec["kpi_summary"]
    assert "throughput_variance" in rec["kpi_summary"]


# --------------------------------------------------------------------------- #
# CSV loaders for Huawei
# --------------------------------------------------------------------------- #
def test_load_alarm_and_rca_csv(tmp_path):
    alarm_path = tmp_path / "alarm.csv"
    alarm_rows = [
        {"alarm_id": "1", "device_id": "10", "start_timestamp": "100", "end_timestamp": "200"},
        {"alarm_id": "2", "device_id": "20", "start_timestamp": "150", "end_timestamp": "250"},
    ]
    with alarm_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["alarm_id", "device_id", "start_timestamp", "end_timestamp"])
        writer.writeheader()
        writer.writerows(alarm_rows)
    loaded = bud._load_alarm_csv(alarm_path)
    assert loaded == [(1, 10, 100, 200), (2, 20, 150, 250)]

    rca_path = tmp_path / "rca_prior.csv"
    rca_rows = [
        {"simplified_snapshot": "(1,2)", "simplified_root_cause": "3"},
        {"simplified_snapshot": "(4)", "simplified_root_cause": "5"},
    ]
    with rca_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["simplified_snapshot", "simplified_root_cause"])
        writer.writeheader()
        writer.writerows(rca_rows)
    loaded_rca = bud._load_rca_prior_csv(rca_path)
    assert loaded_rca == [([1, 2], 3), ([4], 5)]


# --------------------------------------------------------------------------- #
# Network stats and alarm features
# --------------------------------------------------------------------------- #
def test_compute_network_stats_learned_link():
    # Build many co‑occurring alarms to satisfy tot>=30 and ratio>=0.7
    alarm_rows = []
    for i in range(30):
        alarm_rows.append((0, 0, i, 0))          # type 0 early timestamps
        alarm_rows.append((1, 0, i + 1000, 0))   # type 1 far later timestamps
    causal_prior = [[0, 1], [0, 0]]  # causal direction 0->1
    topology = [[0, 1], [1, 0]]
    stats = bud._compute_network_stats(
        alarm_rows,
        causal_prior,
        topology,
        window=2000,
        min_types=0,
    )
    # learned link should be True for (0,1) – line 684 exercised
    assert stats["graph"][0][1] is True
    assert stats["graph"][1][0] is False


def test_compute_network_stats_no_topology():
    alarm_rows = [(0, 0, 0, 0), (1, 1, 1, 0)]
    causal_prior = [[0, 0], [0, 0]]
    stats = bud._compute_network_stats(
        alarm_rows,
        causal_prior,
        topology=None,
        window=10,
        min_types=0,
    )
    # neighbor_map should contain only self‑neighbors
    assert stats["graph"][0][0] is False
    assert stats["graph"][1][1] is False


def test_compute_network_stats_column_neighbor():
    # topology where column adds neighbor but row does not (hits line 639)
    alarm_rows = [(0, 0, 0, 0), (1, 1, 1, 0)]
    causal_prior = [[0, 0], [0, 0]]
    topology = [[0, 0], [1, 0]]  # only topology[1][0] == 1
    stats = bud._compute_network_stats(
        alarm_rows,
        causal_prior,
        topology,
        window=10,
        min_types=0,
    )
    # Ensure neighbor added via column path
    # For dev 0, neighbor_map should contain dev 1 due to column condition
    # The graph entry for (0,1) will be False (no causal, no learned)
    assert stats["graph"][0][1] is False


def test_alarm_features_basic():
    alarm_rows = [(0, 0, 0, 0), (1, 0, 1, 0)]
    causal_prior = [[0, 1], [1, 0]]
    topology = None
    stats = bud._compute_network_stats(alarm_rows, causal_prior, topology, window=10, min_types=0)
    feats = bud._alarm_features([0, 1], stats)
    for t in (0, 1):
        f = feats[t]
        for key in (
            "count",
            "loud_rank",
            "precedence",
            "co_occurrences",
            "explains",
            "n_explained",
            "n_parents",
            "parents",
            "expert_links_out",
        ):
            assert key in f


# --------------------------------------------------------------------------- #
# Optical build integration
# --------------------------------------------------------------------------- #
def test_build_optical_integration(tmp_path):
    # Create minimal hard and soft CSVs with one fault and one normal row each
    base = tmp_path / "external" / "optical_failure"
    base.mkdir(parents=True)
    hard = base / "HardFailure_dataset.csv"
    soft = base / "SoftFailure_dataset.csv"
    rows = [
        {
            "Timestamp": "1000",
            "Type": "TX",
            "ID": "A",
            "BER": "0.001",
            "OSNR": "30",
            "InputPower": "0.5",
            "OutputPower": "0.6",
            "Failure": "1",
        },
        {
            "Timestamp": "1010",
            "Type": "TX",
            "ID": "A",
            "BER": "0.001",
            "OSNR": "30",
            "InputPower": "0.5",
            "OutputPower": "0.6",
            "Failure": "0",
        },
    ]
    for path in (hard, soft):
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(
                f,
                fieldnames=[
                    "Timestamp",
                    "Type",
                    "ID",
                    "BER",
                    "OSNR",
                    "InputPower",
                    "OutputPower",
                    "Failure",
                ],
            )
            writer.writeheader()
            writer.writerows(rows)

    records = bud.build_optical(tmp_path, bud.random.Random(0))
    # Two files each produce a fault and a normal record → 4 records total
    assert len(records) == 4
    ids = [r["incident_id"] for r in records]
    assert ids == ["telco-opt-0001", "telco-opt-0002", "telco-opt-0003", "telco-opt-0004"]
    for r in records:
        assert r["domain"] == "optical"
        assert r["subdomain"] == "optical_transport"


# --------------------------------------------------------------------------- #
# TelecomTS build integration
# --------------------------------------------------------------------------- #
def test_build_telecomts_integration(tmp_path):
    base = tmp_path / "external" / "telecomts"
    (base / "anomalous" / "jammer" / "File" / "processed").mkdir(parents=True)
    (base / "anomalous" / "jammer" / "YouTube" / "processed").mkdir(parents=True)
    (base / "normal" / "stationary" / "Zone_A" / "congestion" / "File" / "processed").mkdir(parents=True)

    # jam file (fault)
    jam_path = base / "anomalous" / "jammer" / "File" / "processed" / "chunked.jsonl"
    jam_entry = {
        "start_time": "2023-01-01T00:00:00",
        "end_time": "2023-01-01T00:00:10",
        "labels": {"zone": "Z1", "application": "AppX"},
        "anomalies": {"exists": True},
        "statistics": {"Throughput": {"mean": 100, "variance": 5}},
        "description": "Jam fault.",
        "QnA": [],
        "sampling_rate": 10,
    }
    jam_path.write_text(json.dumps(jam_entry) + "\n", encoding='utf-8')

    # youtube file (fault)
    yt_path = base / "anomalous" / "jammer" / "YouTube" / "processed" / "chunked.jsonl"
    yt_path.write_text(jam_path.read_text(encoding='utf-8'), encoding='utf-8')

    # normal congestion file
    cong_path = base / "normal" / "stationary" / "Zone_A" / "congestion" / "File" / "processed" / "chunked.jsonl"
    normal_entry = {
        "start_time": "2023-01-01T01:00:00",
        "end_time": "2023-01-01T01:00:20",
        "labels": {"zone": "Z2", "application": "AppY"},
        "anomalies": {"exists": False},
        "statistics": {"Throughput": {"mean": 50, "variance": 2}},
        "description": "Normal traffic.",
        "QnA": [],
        "sampling_rate": 5,
    }
    cong_path.write_text(json.dumps(normal_entry) + "\n", encoding='utf-8')

    records = bud.build_telecomts(tmp_path, bud.random.Random(0))
    # Expect three records
    assert len(records) == 3
    # Verify incident IDs are sequential
    assert [r["incident_id"] for r in records] == ["telco-5g-0001", "telco-5g-0002", "telco-5g-0003"]
    # Verify each domain
    assert set(r["domain"] for r in records) == {"telecomts"}


# --------------------------------------------------------------------------- #
# Huawei processing integration
# --------------------------------------------------------------------------- #
def _write_numpy(tmp_path, name, array):
    import numpy as np

    p = tmp_path / name
    np.save(p, array, allow_pickle=False)
    return p


def test_process_huawei_dataset(tmp_path):
    net = 1
    base = tmp_path / "external" / "huawei" / "csl_espk" / f"dataset_{net}"
    base.mkdir(parents=True)

    # alarm.csv
    alarm_path = base / "alarm.csv"
    alarm_rows = [
        {"alarm_id": "0", "device_id": "0", "start_timestamp": "0", "end_timestamp": "10"},
        {"alarm_id": "1", "device_id": "0", "start_timestamp": "1", "end_timestamp": "11"},
    ]
    with alarm_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["alarm_id", "device_id", "start_timestamp", "end_timestamp"])
        writer.writeheader()
        writer.writerows(alarm_rows)

    # rca_prior.csv
    rca_path = base / "rca_prior.csv"
    rca_rows = [
        {"simplified_snapshot": "(0,1)", "simplified_root_cause": "0"},
    ]
    with rca_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["simplified_snapshot", "simplified_root_cause"])
        writer.writeheader()
        writer.writerows(rca_rows)

    # causal_prior.npy (2x2)
    causal = [[0, 1], [0, 0]]
    _write_numpy(base, "causal_prior.npy", causal)

    # topology.npy (2x2)
    topology = [[0, 1], [1, 0]]
    _write_numpy(base, "topology.npy", topology)

    records = bud._process_huawei_dataset(net, tmp_path, defaultdict(int), bud.random.Random(0))
    # Should produce a single record
    assert len(records) == 1
    rec = records[0]
    assert rec["domain"] == "huawei"
    assert rec["ground_truth"]["is_fault"] is True
    assert rec["ground_truth"]["fault_category"] == "alarm_storm"
    assert rec["incident_id"] == ""  # not yet assigned by build_huawei


def test_process_huawei_dataset_root_not_in_types(tmp_path):
    """Root alarm not present in the snapshot types triggers the fallback path."""
    net = 9
    base = tmp_path / "external" / "huawei" / "csl_espk" / f"dataset_{net}"
    base.mkdir(parents=True)

    # alarm.csv (only type 0)
    alarm_path = base / "alarm.csv"
    alarm_rows = [
        {"alarm_id": "0", "device_id": "0", "start_timestamp": "0", "end_timestamp": "10"},
    ]
    with alarm_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["alarm_id", "device_id", "start_timestamp", "end_timestamp"])
        writer.writeheader()
        writer.writerows(alarm_rows)

    # rca_prior.csv: snapshot contains type 0, root is 1 (missing)
    rca_path = base / "rca_prior.csv"
    rca_rows = [
        {"simplified_snapshot": "(0)", "simplified_root_cause": "1"},
    ]
    with rca_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["simplified_snapshot", "simplified_root_cause"])
        writer.writeheader()
        writer.writerows(rca_rows)

    causal = [[0, 0], [0, 0]]
    topology = [[0, 0], [0, 0]]
    _write_numpy(base, "causal_prior.npy", causal)
    _write_numpy(base, "topology.npy", topology)

    records = bud._process_huawei_dataset(net, tmp_path, defaultdict(int), bud.random.Random(0))
    assert len(records) == 1
    rec = records[0]
    # root_feat should have been generated via the fallback branch
    root_feat = rec["ground_truth"]["details"]["root_features"]
    assert isinstance(root_feat, dict)


def test_process_huawei_dataset_empty_snapshot(tmp_path):
    """Snapshot empty triggers the early‑continue (line 773)."""
    net = 11
    base = tmp_path / "external" / "huawei" / "csl_espk" / f"dataset_{net}"
    base.mkdir(parents=True)

    # alarm.csv (minimal)
    alarm_path = base / "alarm.csv"
    with alarm_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["alarm_id", "device_id", "start_timestamp", "end_timestamp"])
        writer.writeheader()

    # rca_prior.csv with empty snapshot
    rca_path = base / "rca_prior.csv"
    with rca_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["simplified_snapshot", "simplified_root_cause"])
        writer.writeheader()
        writer.writerow({"simplified_snapshot": "()", "simplified_root_cause": "0"})

    causal = [[0]]
    topology = [[0]]
    _write_numpy(base, "causal_prior.npy", causal)
    _write_numpy(base, "topology.npy", topology)

    records = bud._process_huawei_dataset(net, tmp_path, defaultdict(int), bud.random.Random(0))
    # No records because the snapshot list is empty and the loop continues
    assert records == []


def test_build_huawei_integration(tmp_path, monkeypatch):
    # Create datasets 1 and 2 (others can be empty)
    for net in (1, 2):
        base = tmp_path / "external" / "huawei" / "csl_espk" / f"dataset_{net}"
        base.mkdir(parents=True)
        alarm_path = base / "alarm.csv"
        alarm_rows = [
            {"alarm_id": "0", "device_id": "0", "start_timestamp": "0", "end_timestamp": "10"},
        ]
        with alarm_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["alarm_id", "device_id", "start_timestamp", "end_timestamp"])
            writer.writeheader()
            writer.writerows(alarm_rows)

        rca_path = base / "rca_prior.csv"
        rca_rows = [
            {"simplified_snapshot": "(0)", "simplified_root_cause": "0"},
        ]
        with rca_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["simplified_snapshot", "simplified_root_cause"])
            writer.writeheader()
            writer.writerows(rca_rows)

        causal = [[0]]
        topology = [[0]]
        _write_numpy(base, "causal_prior.npy", causal)
        _write_numpy(base, "topology.npy", topology)

    # Monkeypatch the internal helper to return empty for missing nets (3,5,6)
    original = bud._process_huawei_dataset

    def wrapper(net, data_dir, incident_counter, rng):
        if net in (1, 2):
            return original(net, data_dir, incident_counter, rng)
        return []

    monkeypatch.setattr(bud, "_process_huawei_dataset", wrapper)

    records = bud.build_huawei(tmp_path, bud.random.Random(0))
    # Two records expected (nets 1 and 2)
    assert len(records) == 2
    assert [r["incident_id"] for r in records] == ["telco-hw-0001", "telco-hw-0002"]


# --------------------------------------------------------------------------- #
# Split assignment deterministic test
# --------------------------------------------------------------------------- #
def test_assign_splits_deterministic():
    rng = bud.random.Random(123)
    recs = [
        {"domain": "optical", "ground_truth": {"fault_category": "optical_hard_failure"}, "split": ""},
        {"domain": "optical", "ground_truth": {"fault_category": "optical_hard_failure"}, "split": ""},
        {"domain": "optical", "ground_truth": {"fault_category": "normal_operation"}, "split": ""},
        {"domain": "telecomts", "ground_truth": {"fault_category": "rf_jamming"}, "split": ""},
    ]
    bud.assign_splits(recs, rng)
    splits = Counter(r["split"] for r in recs)
    assert splits["train"] >= 1
    for r in recs:
        assert r["split"] in {"train", "val", "test", "embargo"}


def test_assign_splits_val_path():
    rng = bud.random.Random(0)
    # 10 records in same group to force a val split (line 893)
    recs = [
        {"domain": "optical", "ground_truth": {"fault_category": "optical_hard_failure"}, "split": ""}
        for _ in range(10)
    ]
    bud.assign_splits(recs, rng)
    counts = Counter(r["split"] for r in recs)
    assert counts["val"] > 0
    assert counts["train"] > 0
    assert counts["test"] > 0


# --------------------------------------------------------------------------- #
# Validation tests – success and error paths
# --------------------------------------------------------------------------- #
def make_valid_record():
    return {
        "incident_id": "id-001",
        "source_dataset": "optical_failure",
        "domain": "optical",
        "subdomain": "optical_transport",
        "network_or_segment": "seg",
        "timestamp_start": 0.0,
        "timestamp_end": 100.0,
        "duration_sec": 100,
        "time_unit": "relative_s",
        "symptom_summary": "symptom",
        "affected_entities": ["A"],
        "kpi_summary": {"row_count": 1},
        "evidence": {"sample_points": [{"Timestamp": 0}]},
        "ground_truth": {
            "is_fault": True,
            "fault_category": "cat",
            "root_cause": "rc",
            "obvious_explanation": "obv",
            "is_hidden_cause": False,
            "severity": "critical",
            "details": {},
        },
        "provenance": {"source_file": "src.csv", "license": "MIT"},
        "split": "train",
    }


def test_validate_records_success():
    # Provide three records covering all splits for the same domain/fault combo
    recs = [make_valid_record() for _ in range(3)]
    recs[0]["incident_id"] = "id-001"
    recs[0]["split"] = "train"
    recs[1]["incident_id"] = "id-002"
    recs[1]["split"] = "val"
    recs[2]["incident_id"] = "id-003"
    recs[2]["split"] = "test"
    errors = bud.validate_records(recs)
    assert errors == []


def test_validate_records_errors():
    bad = make_valid_record()
    bad["incident_id"] = ""  # invalid
    bad["ground_truth"]["is_fault"] = "yes"  # non‑bool
    bad["kpi_summary"]["root_leak"] = 1  # leak detection
    errors = bud.validate_records([bad])
    assert any("invalid incident_id" in e for e in errors)
    assert any("non-bool ground_truth.is_fault" in e for e in errors)
    assert any("leaks ground truth in kpi_summary.root_leak" in e for e in errors)


def test_validate_records_missing_splits():
    # Same domain/fault, but only train and val present
    rec1 = make_valid_record()
    rec2 = make_valid_record()
    rec1["incident_id"] = "id-001"
    rec2["incident_id"] = "id-002"
    rec1["split"] = "train"
    rec2["split"] = "val"
    errors = bud.validate_records([rec1, rec2])
    assert any("missing splits" in e for e in errors)


def test_validate_records_duplicate_id():
    rec1 = make_valid_record()
    rec2 = make_valid_record()
    rec1["incident_id"] = "dup"
    rec2["incident_id"] = "dup"
    errors = bud.validate_records([rec1, rec2])
    assert any("Duplicate incident_id dup" in e for e in errors)


def test_validate_records_missing_ground_truth():
    rec = make_valid_record()
    del rec["ground_truth"]
    errors = bud.validate_records([rec])
    assert any("missing ground_truth dict" in e for e in errors)


def test_validate_records_missing_ground_truth_keys():
    rec = make_valid_record()
    del rec["ground_truth"]["root_cause"]
    errors = bud.validate_records([rec])
    assert any("missing ground_truth keys" in e for e in errors)


def test_validate_records_missing_provenance():
    rec = make_valid_record()
    del rec["provenance"]
    errors = bud.validate_records([rec])
    assert any("missing provenance dict" in e for e in errors)


def test_validate_records_missing_provenance_keys():
    rec = make_valid_record()
    del rec["provenance"]["license"]
    errors = bud.validate_records([rec])
    assert any("missing provenance keys" in e for e in errors)


def test_validate_records_invalid_symptom_summary():
    rec = make_valid_record()
    rec["symptom_summary"] = "   "
    errors = bud.validate_records([rec])
    assert any("invalid symptom_summary" in e for e in errors)


def test_validate_records_invalid_ground_truth_strings():
    rec = make_valid_record()
    rec["ground_truth"]["root_cause"] = ""
    errors = bud.validate_records([rec])
    assert any("invalid ground_truth.root_cause" in e for e in errors)


def test_validate_records_invalid_provenance_strings():
    rec = make_valid_record()
    rec["provenance"]["license"] = ""
    errors = bud.validate_records([rec])
    assert any("invalid provenance.license" in e for e in errors)


def test_validate_records_non_finite_numeric():
    rec = make_valid_record()
    rec["timestamp_start"] = float("nan")
    errors = bud.validate_records([rec])
    assert any("non-finite timestamp_start" in e for e in errors)


def test_validate_records_end_before_start():
    rec = make_valid_record()
    rec["timestamp_end"] = 50
    rec["timestamp_start"] = 100
    errors = bud.validate_records([rec])
    assert any("end before start" in e for e in errors)


def test_validate_records_negative_duration():
    rec = make_valid_record()
    rec["duration_sec"] = -5
    errors = bud.validate_records([rec])
    assert any("negative duration" in e for e in errors)


def test_validate_records_kpi_non_finite():
    rec = make_valid_record()
    rec["kpi_summary"]["bad"] = float("inf")
    errors = bud.validate_records([rec])
    assert any("KPI bad non-finite" in e for e in errors)


def test_validate_records_evidence_leak():
    rec = make_valid_record()
    rec["evidence"]["root_features"] = {}
    errors = bud.validate_records([rec])
    assert any("leaks ground truth in evidence" in e for e in errors)


def test_validate_records_unsorted_sample_points():
    rec = make_valid_record()
    rec["evidence"]["sample_points"] = [{"Timestamp": 200}, {"Timestamp": 100}]
    errors = bud.validate_records([rec])
    assert any("unsorted evidence.sample_points" in e for e in errors)


def test_validate_records_invalid_split():
    rec = make_valid_record()
    rec["split"] = "unknown"
    errors = bud.validate_records([rec])
    assert any("invalid split unknown" in e for e in errors)


def test_validate_records_unknown_domain():
    rec = make_valid_record()
    rec["domain"] = "alien"
    errors = bud.validate_records([rec])
    assert any("unknown domain alien" in e for e in errors)


# --------------------------------------------------------------------------- #
# Manifest generation tests
# --------------------------------------------------------------------------- #
def test_build_manifest_with_excluded(tmp_path, monkeypatch):
    out_path = tmp_path / "out.jsonl"
    out_path.write_text("line1\nline2\n", encoding='utf-8')
    monkeypatch.setattr(bud, "_sha256_of_file", lambda p: "deadbeef")
    recs = [
        {
            "domain": "optical",
            "ground_truth": {"fault_category": "cat1", "is_fault": True, "is_hidden_cause": False},
            "split": "train",
            "provenance": {"license": "MIT", "source_file": "optical.csv"},
        },
        {
            "domain": "telecomts",
            "ground_truth": {"fault_category": "cat2", "is_fault": False, "is_hidden_cause": False},
            "split": "val",
            "provenance": {"license": "MIT", "source_file": "telecomts.csv"},
        },
    ]
    excluded = [{"source": "foo", "reason": "bar"}]
    manifest = bud.build_manifest(recs, out_path, excluded_sources=excluded)
    assert manifest["sha256"] == "deadbeef"
    assert manifest["total_records"] == 2
    assert manifest["excluded_sources"] == excluded
    assert manifest["counts_by_domain"] == {"optical": 1, "telecomts": 1}
    assert manifest["domain_split_matrix"]["optical"]["cat1"]["train"] == 1


# --------------------------------------------------------------------------- #
# Write outputs test
# --------------------------------------------------------------------------- #
def test_write_outputs(tmp_path):
    out_path = tmp_path / "data.jsonl"
    manifest_path = tmp_path / "manifest.json"
    recs = [
        {
            "incident_id": "id-001",
            "source_dataset": "optical_failure",
            "domain": "optical",
            "subdomain": "optical_transport",
            "network_or_segment": "seg",
            "timestamp_start": 0,
            "timestamp_end": 10,
            "duration_sec": 10,
            "time_unit": "epoch_s",
            "symptom_summary": "sym",
            "affected_entities": ["A"],
            "kpi_summary": {"row_count": 1},
            "evidence": {"sample_points": [{"Timestamp": 0}]},
            "ground_truth": {
                "is_fault": True,
                "fault_category": "cat",
                "root_cause": "rc",
                "obvious_explanation": "obv",
                "is_hidden_cause": False,
                "severity": "critical",
                "details": {},
            },
            "provenance": {"source_file": "src.csv", "license": "MIT"},
            "split": "train",
        }
    ]
    bud.write_outputs(recs, out_path, manifest_path, [])
    # Verify JSONL content
    lines = out_path.read_text(encoding='utf-8').strip().splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["incident_id"] == "id-001"
    # Verify manifest content
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    assert manifest["total_records"] == 1
    assert manifest["counts_by_domain"] == {"optical": 1}


# --------------------------------------------------------------------------- #
# Build dataset orchestration test
# --------------------------------------------------------------------------- #
def test_build_dataset_monkeypatched(tmp_path, monkeypatch):
    # stub the three builders
    optical = [{"incident_id": "a", "domain": "optical", "ground_truth": {"fault_category": "f1", "is_fault": True}, "split": ""}]
    telecom = [{"incident_id": "b", "domain": "telecomts", "ground_truth": {"fault_category": "f2", "is_fault": False}, "split": ""}]
    huawei = [{"incident_id": "c", "domain": "huawei", "ground_truth": {"fault_category": "f3", "is_fault": True}, "split": ""}]
    monkeypatch.setattr(bud, "build_optical", lambda data_dir, rng: optical)
    monkeypatch.setattr(bud, "build_telecomts", lambda data_dir, rng: telecom)
    monkeypatch.setattr(bud, "build_huawei", lambda data_dir, rng: huawei)

    records, excluded = bud.build_dataset(tmp_path)
    # ordering should be by incident_id after sorting
    assert [r["incident_id"] for r in records] == ["a", "b", "c"]
    # excluded list is static
    assert isinstance(excluded, list)
    assert {"dataset_4", "huawei/alarm/*.tar.gz"} <= {e["source"] for e in excluded}
    # splits should be assigned (non‑empty)
    for r in records:
        assert r["split"] in {"train", "val", "test"}


# --------------------------------------------------------------------------- #
# Main orchestration tests (success and failure)
# --------------------------------------------------------------------------- #
def test_main_success(monkeypatch, tmp_path):
    # stub heavy functions
    dummy_records = [
        {"incident_id": "x", "domain": "optical", "ground_truth": {"fault_category": "cat", "is_fault": True}, "split": "train"}
    ]
    dummy_excluded = [{"source": "s", "reason": "r"}]

    monkeypatch.setattr(bud, "build_dataset", lambda data_dir: (dummy_records, dummy_excluded))
    captured = {}

    def fake_write_outputs(records, out_path, manifest_path, excluded):
        captured["records"] = records
        captured["out_path"] = out_path
        captured["manifest_path"] = manifest_path
        captured["excluded"] = excluded

    monkeypatch.setattr(bud, "write_outputs", fake_write_outputs)
    monkeypatch.setattr(bud, "validate_records", lambda records: [])

    ret = bud.main(["--data-dir", str(tmp_path), "--out", str(tmp_path / "out.jsonl"),
                    "--manifest", str(tmp_path / "manifest.json")])
    assert ret == 0
    assert captured["records"] == dummy_records
    assert captured["excluded"] == dummy_excluded


def test_main_success_validate(monkeypatch, tmp_path, capsys):
    dummy_records = [
        {"incident_id": "x", "domain": "optical", "ground_truth": {"fault_category": "cat", "is_fault": True}, "split": "train"}
    ]
    dummy_excluded = [{"source": "s", "reason": "r"}]

    monkeypatch.setattr(bud, "build_dataset", lambda data_dir: (dummy_records, dummy_excluded))
    monkeypatch.setattr(bud, "write_outputs", lambda *a, **k: None)
    monkeypatch.setattr(bud, "validate_records", lambda records: [])

    ret = bud.main(["--data-dir", str(tmp_path), "--out", str(tmp_path / "out.jsonl"),
                    "--manifest", str(tmp_path / "manifest.json"), "--validate"])
    out = capsys.readouterr()
    assert ret == 0
    assert "Validation passed." in out.out


def test_main_failure(monkeypatch, tmp_path, capsys):
    dummy_records = [
        {"incident_id": "x", "domain": "optical", "ground_truth": {"fault_category": "cat", "is_fault": True}, "split": "train"}
    ]
    dummy_excluded = []
    monkeypatch.setattr(bud, "build_dataset", lambda data_dir: (dummy_records, dummy_excluded))
    monkeypatch.setattr(bud, "write_outputs", lambda *a, **k: None)
    monkeypatch.setattr(bud, "validate_records", lambda records: ["error 1", "error 2"])

    ret = bud.main(["--data-dir", str(tmp_path), "--out", str(tmp_path / "out.jsonl"),
                    "--manifest", str(tmp_path / "manifest.json"), "--validate"])
    captured = capsys.readouterr()
    assert ret == 1
    assert "VALIDATION ERROR: error 1" in captured.err
    assert "VALIDATION ERROR: error 2" in captured.err


# --------------------------------------------------------------------------- #
# __main__ entrypoint test via runpy
# --------------------------------------------------------------------------- #
def test_entrypoint_via_runpy(tmp_path, monkeypatch):
    """
    Run the script as ``__main__`` using runpy.run_path.
    Minimal data is created for all required datasets so that the script
    finishes without raising.
    """
    data_dir = tmp_path / "data"
    # optical
    (data_dir / "external" / "optical_failure").mkdir(parents=True)
    for name in ("HardFailure_dataset.csv", "SoftFailure_dataset.csv"):
        p = data_dir / "external" / "optical_failure" / name
        with p.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(
                f,
                fieldnames=[
                    "Timestamp",
                    "Type",
                    "ID",
                    "BER",
                    "OSNR",
                    "InputPower",
                    "OutputPower",
                    "Failure",
                ],
            )
            writer.writeheader()
            writer.writerow(
                {
                    "Timestamp": "1000",
                    "Type": "TX",
                    "ID": "A",
                    "BER": "0.001",
                    "OSNR": "30",
                    "InputPower": "0.5",
                    "OutputPower": "0.6",
                    "Failure": "0",
                }
            )

    # telecomts
    base = data_dir / "external" / "telecomts"
    (base / "anomalous" / "jammer" / "File" / "processed").mkdir(parents=True)
    (base / "anomalous" / "jammer" / "YouTube" / "processed").mkdir(parents=True)
    (base / "normal" / "stationary" / "Zone_A" / "congestion" / "File" / "processed").mkdir(parents=True)

    jam_path = base / "anomalous" / "jammer" / "File" / "processed" / "chunked.jsonl"
    jam_entry = {
        "start_time": "2023-01-01T00:00:00",
        "end_time": "2023-01-01T00:00:10",
        "labels": {"zone": "Z1", "application": "AppX"},
        "anomalies": {"exists": True},
        "statistics": {"Throughput": {"mean": 100, "variance": 5}},
        "description": "Jam fault.",
        "QnA": [],
        "sampling_rate": 10,
    }
    jam_path.write_text(json.dumps(jam_entry) + "\n", encoding='utf-8')

    yt_path = base / "anomalous" / "jammer" / "YouTube" / "processed" / "chunked.jsonl"
    yt_path.write_text(jam_path.read_text(encoding='utf-8'), encoding='utf-8')

    cong_path = base / "normal" / "stationary" / "Zone_A" / "congestion" / "File" / "processed" / "chunked.jsonl"
    normal_entry = {
        "start_time": "2023-01-01T01:00:00",
        "end_time": "2023-01-01T01:00:20",
        "labels": {"zone": "Z2", "application": "AppY"},
        "anomalies": {"exists": False},
        "statistics": {"Throughput": {"mean": 50, "variance": 2}},
        "description": "Normal traffic.",
        "QnA": [],
        "sampling_rate": 5,
    }
    cong_path.write_text(json.dumps(normal_entry) + "\n", encoding='utf-8')

    # huawei – create datasets 1‑6 (empty alarm/rca, trivial npy)
    for net in (1, 2, 3, 5, 6):
        h_base = data_dir / "external" / "huawei" / "csl_espk" / f"dataset_{net}"
        h_base.mkdir(parents=True)
        # alarm.csv with header only
        alarm_path = h_base / "alarm.csv"
        with alarm_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["alarm_id", "device_id", "start_timestamp", "end_timestamp"])
            writer.writeheader()
        # rca_prior.csv with header only
        rca_path = h_base / "rca_prior.csv"
        with rca_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["simplified_snapshot", "simplified_root_cause"])
            writer.writeheader()
        # trivial numpy files (1x1 zero matrix)
        import numpy as np

        np.save(h_base / "causal_prior.npy", np.array([[0]], dtype=np.int32), allow_pickle=False)
        np.save(h_base / "topology.npy", np.array([[0]], dtype=np.int32), allow_pickle=False)

    # Ensure argparse sees only the script name
    monkeypatch.setattr(sys, "argv", [
        str(repo_root / "scripts" / "build_unified_dataset.py"),
        "--data-dir", str(data_dir),
        "--out", str(tmp_path / "unified.jsonl"),
        "--manifest", str(tmp_path / "manifest.json"),
    ])

    # Run the script as __main__, expecting a SystemExit (exit code 0 or 1)
    with pytest.raises(SystemExit) as exc:
        runpy.run_path(str(repo_root / "scripts" / "build_unified_dataset.py"), run_name="__main__")
    assert exc.value.code in (0, 1)


# --------------------------------------------------------------------------- #
# v2.1 leakage fixes
# --------------------------------------------------------------------------- #
def _ts_rec(i, start, end, label="rf_jamming_interference", src="a.jsonl"):
    return {
        "incident_id": f"r{i:03d}",
        "domain": "telecomts",
        "ground_truth": {"root_cause": label, "fault_category": label},
        "provenance": {"source_file": src, "abs_time": {"start": start, "end": end}},
        "split": "",
    }


def test_assign_splits_chronological_with_embargo():
    # 30 sliding windows (>= 25: per-file chronological path), 12 s long, stride 5 s
    recs = [_ts_rec(i, 5.0 * i, 5.0 * i + 12.0) for i in range(30)]
    bud.assign_splits(recs, bud.random.Random(0))
    order = [r["split"] for r in sorted(recs, key=lambda r: r["provenance"]["abs_time"]["start"])]
    seen = [s for s in order if s != "embargo"]
    assert seen == sorted(seen, key=["train", "val", "test"].index)
    assert {"train", "val", "test", "embargo"} == set(order)
    assert bud.cross_split_overlaps(recs) == 0


def test_cross_split_overlaps_detects_leak():
    recs = [_ts_rec(0, 0.0, 10.0), _ts_rec(1, 5.0, 15.0)]
    recs[0]["split"], recs[1]["split"] = "train", "test"
    assert bud.cross_split_overlaps(recs) == 1
    recs[1]["split"] = "embargo"
    assert bud.cross_split_overlaps(recs) == 0


def test_neutralize_time_moves_absolute_time_to_provenance():
    rec = {
        "timestamp_start": 1000.0,
        "timestamp_end": 1012.5,
        "time_unit": "epoch_s",
        "evidence": {"sample_points": [{"Timestamp": 1000}, {"Timestamp": 1010}]},
        "provenance": {},
    }
    bud.neutralize_time([rec])
    assert rec["timestamp_start"] == 0.0 and rec["timestamp_end"] == 12.5
    assert rec["time_unit"] == "relative_s"
    assert rec["provenance"]["abs_time"]["start"] == 1000.0
    assert [p["Timestamp"] for p in rec["evidence"]["sample_points"]] == [0, 10]


def test_validate_rejects_affected_kpis_and_absolute_time():
    rec = make_valid_record()
    rec["evidence"]["affected_kpis"] = ["DL_BLER"]
    rec["timestamp_start"], rec["time_unit"] = 5, "epoch_s"
    errors = bud.validate_records([rec])
    assert any("affected_kpis" in e for e in errors)
    assert any("absolute time" in e for e in errors)


def test_length_matched_normal_windows_no_overlap():
    rng = bud.random.Random(1)
    fault_runs = [[{"_row": i}] * n for i, n in enumerate((3, 5, 4))]
    normal_runs = [[{"_row": 100 + i} for i in range(40)]]
    wins = bud._length_matched_normal_windows(fault_runs, normal_runs, rng)
    assert sorted(len(w) for w in wins) == [3, 4, 5]
    rows = [r["_row"] for w in wins for r in w]
    assert len(rows) == len(set(rows))


def test_shortcut_audit_flags_perfect_feature():
    recs = []
    for i in range(10):
        lab = "a" if i < 5 else "b"
        recs.append({"domain": "d", "incident_id": str(i), "kpi_summary": {"x": i, "noise": i % 2},
                     "ground_truth": {"root_cause": lab}, "provenance": {}, "split": "train"})
    out = bud.shortcut_audit(recs)
    assert out["d"]["top_single_feature_accuracy"][0] == {"feature": "kpi_summary.x", "accuracy": 1.0}
    assert out["d"]["majority_rate"] == 0.5
