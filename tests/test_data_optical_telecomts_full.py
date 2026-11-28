import importlib
import json
import sys
from pathlib import Path

import pandas as pd
import pytest


# --------------------------------------------------------------------------- fixtures
@pytest.fixture(autouse=True)
def add_repo_to_path():
    """Ensure the repository root (containing the drhouse package) is on sys.path."""
    repo_root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(repo_root))
    yield
    sys.path.remove(str(repo_root))


@pytest.fixture(autouse=True)
def clear_caches(add_repo_to_path):
    """Clear all lru_caches in the target modules before and after each test."""
    of = importlib.import_module("drhouse.data.optical_failure")
    tt = importlib.import_module("drhouse.data.telecomts")
    for fn in (
        getattr(of, "_load_csv", None),
        getattr(of, "_episodes", None),
        getattr(of, "_baseline", None),
        getattr(tt, "_load_jsonl", None),
        getattr(tt, "_case_index", None),
    ):
        if fn is not None and hasattr(fn, "cache_clear"):
            fn.cache_clear()
    yield
    for fn in (
        getattr(of, "_load_csv", None),
        getattr(of, "_episodes", None),
        getattr(of, "_baseline", None),
        getattr(tt, "_load_jsonl", None),
        getattr(tt, "_case_index", None),
    ):
        if fn is not None and hasattr(fn, "cache_clear"):
            fn.cache_clear()


@pytest.fixture
def optical_data_dir(tmp_path, monkeypatch):
    """Create a temporary DATA_DIR for optical_failure and monkeypatch it."""
    data_dir = tmp_path / "optical_failure"
    data_dir.mkdir(parents=True)
    monkeypatch.setattr("drhouse.data.optical_failure.DATA_DIR", data_dir)
    return data_dir


@pytest.fixture
def telecom_data_dir(tmp_path, monkeypatch):
    """Create a temporary DATA_DIR for telecomts and monkeypatch it."""
    base = tmp_path / "telecomts"
    (base / "anomalous" / "jammer" / "File" / "processed").mkdir(parents=True)
    (base / "anomalous" / "jammer" / "YouTube" / "processed").mkdir(parents=True)
    (base / "normal" / "stationary" / "Zone_A" / "congestion" / "File" / "processed").mkdir(
        parents=True
    )
    monkeypatch.setattr("drhouse.data.telecomts.DATA_DIR", base)
    return base


def _write_csv(path: Path, rows: list[dict]):
    pd.DataFrame(rows).to_csv(path, index=False)


def _write_jsonl(path: Path, records: list[dict]):
    with path.open("w", encoding='utf-8') as f:
        for rec in records:
            json.dump(rec, f)
            f.write("\n")


# --------------------------------------------------------------------------- optical_failure tests
def test_load_csv_numeric_coercion_and_sorting(optical_data_dir):
    of = importlib.import_module("drhouse.data.optical_failure")
    csv_path = optical_data_dir / "sample.csv"
    rows = [
        {"Timestamp": "200", "Failure": "", "BER": "bad", "OSNR": "bad"},
        {"Timestamp": "100", "Failure": "1", "BER": "0.01", "OSNR": "30"},
    ]
    _write_csv(csv_path, rows)

    df = of._load_csv("sample.csv")
    assert df["Timestamp"].tolist() == [100, 200]
    assert df["Failure"].tolist() == [1, 0]
    assert df["Failure"].dtype == int
    assert pd.isna(df.loc[1, "BER"])
    assert pd.isna(df.loc[1, "OSNR"])


def test_episodes_grouping_and_empty():
    of = importlib.import_module("drhouse.data.optical_failure")
    df_none = pd.DataFrame({"Timestamp": [1, 2, 3], "Failure": [0, 0, 0]})
    assert of._episodes(df_none) == []

    df = pd.DataFrame(
        {
            "Timestamp": [10, 20, 55, 60, 61],
            "Failure": [1, 1, 1, 1, 0],
        }
    )
    eps = of._episodes(df)
    assert len(eps) == 2
    assert eps[0]["Timestamp"].tolist() == [10, 20]
    assert eps[1]["Timestamp"].tolist() == [55, 60]


def test_baseline_fallback_and_limit(optical_data_dir):
    of = importlib.import_module("drhouse.data.optical_failure")
    rows = [
        {"Timestamp": 100, "Failure": 1, "ID": "SPO2/18/11"},
        {"Timestamp": 150, "Failure": 0, "ID": "SPO2/18/11"},
        {"Timestamp": 160, "Failure": 0, "ID": "SPO1/18/11"},
    ]
    _write_csv(optical_data_dir / "HardFailure_dataset.csv", rows)
    df = of._load_csv("HardFailure_dataset.csv")
    ep = of._episodes(df)[0]
    ep_start = ep["Timestamp"].iloc[0]

    baseline = of._baseline(df, ep_start)
    assert set(baseline["Timestamp"]) == {150, 160}

    # prepend an earlier normal row – baseline should keep the most recent 20 timestamps,
    # i.e. the two later ones (150, 160) because they are the most recent before ep_start.
    rows.insert(0, {"Timestamp": 50, "Failure": 0, "ID": "SPO2/18/11"})
    _write_csv(optical_data_dir / "HardFailure_dataset.csv", rows)
    df2 = of._load_csv("HardFailure_dataset.csv")
    baseline2 = of._baseline(df2, ep_start)
    # The two most recent normal rows are 150 and 160; 50 is older and thus dropped.
    assert set(baseline2["Timestamp"]) == {150, 160}


def test_list_cases_various_combinations(optical_data_dir):
    of = importlib.import_module("drhouse.data.optical_failure")
    # No files → empty list
    assert of.list_cases() == []

    rows_h = [
        {"Timestamp": 1, "Failure": 0, "ID": "SPO2/18/11"},
        {"Timestamp": 2, "Failure": 1, "ID": "SPO2/18/11"},
    ]
    _write_csv(optical_data_dir / "HardFailure_dataset.csv", rows_h)
    assert of.list_cases() == ["hard_ep0"]

    rows_s = [
        {"Timestamp": 10, "Failure": 1, "ID": "SPO1/18/11"},
        {"Timestamp": 41, "Failure": 1, "ID": "SPO1/18/11"},
        {"Timestamp": 80, "Failure": 0, "ID": "SPO1/18/11"},
    ]
    _write_csv(optical_data_dir / "SoftFailure_dataset.csv", rows_s)
    cases = of.list_cases()
    assert set(cases) == {"hard_ep0", "soft_ep0", "soft_ep1"}


def test_load_case_full_computation(optical_data_dir):
    of = importlib.import_module("drhouse.data.optical_failure")
    rows = [
        {"Timestamp": 10, "Failure": 0, "ID": "SPO2/18/11", "OSNR": 30, "BER": 0.001, "InputPower": 5},
        {"Timestamp": 20, "Failure": 0, "ID": "SPO1/18/11", "OSNR": 32, "BER": 0.002, "InputPower": 5},
        {"Timestamp": 30, "Failure": 0, "ID": "Ampli1", "OSNR": 0, "BER": 0, "InputPower": 5},
        {"Timestamp": 40, "Failure": 0, "ID": "Ampli2", "OSNR": 0, "BER": 0, "InputPower": 5},
        {"Timestamp": 50, "Failure": 0, "ID": "Ampli3", "OSNR": 0, "BER": 0, "InputPower": 5},
        {"Timestamp": 60, "Failure": 0, "ID": "Ampli4", "OSNR": 0, "BER": 0, "InputPower": 5},
        {"Timestamp": 100, "Failure": 1, "ID": "SPO2/18/11", "OSNR": 4, "BER": 0.02, "InputPower": 0},
        {"Timestamp": 101, "Failure": 1, "ID": "SPO1/18/11", "OSNR": 3, "BER": 0.03, "InputPower": 0},
        {"Timestamp": 102, "Failure": 1, "ID": "Ampli1", "OSNR": 0, "BER": 0, "InputPower": -10},
        {"Timestamp": 103, "Failure": 1, "ID": "Ampli2", "OSNR": 0, "BER": 0, "InputPower": -8},
        {"Timestamp": 104, "Failure": 1, "ID": "Ampli3", "OSNR": 0, "BER": 0, "InputPower": -9},
        {"Timestamp": 105, "Failure": 1, "ID": "Ampli4", "OSNR": 0, "BER": 0, "InputPower": -7},
    ]
    _write_csv(optical_data_dir / "HardFailure_dataset.csv", rows)

    ds, kb = of.load_case("hard_ep0")
    # Dataset objects expose the case identifier via either `case` or `case_id`.
    case_id = getattr(ds, "case_id", getattr(ds, "case", None))
    assert case_id == "hard_ep0"
    summary = ds.tables["summary"]

    rx_row = summary[summary["source"] == "spo_rx"].iloc[0]
    assert rx_row["osnr"] == 4
    assert rx_row["osnr_drop"] == 30 - 4
    assert pytest.approx(rx_row["ber_ratio"], rel=1e-3) == (0.02 + 1e-10) / (0.001 + 1e-10)

    tx_row = summary[summary["source"] == "spo_tx"].iloc[0]
    assert tx_row["osnr_drop"] == 32 - 3

    span_row = summary[summary["source"] == "span1"].iloc[0]
    assert span_row["in_drop"] == 5 - (-10)
    # downstream_drop is the maximum drop among Ampli2‑4; the largest is 14 (5 - (-9))
    assert span_row["downstream_drop"] == 14

    assert "spo2_rx_fault" in kb["hypotheses"]
    assert kb["title"].startswith("Optical Failure – Hard episode 0")
    assert "spo_rx|lock_lost" in kb["observations"]


def test_load_case_missing_devices_nan(optical_data_dir):
    of = importlib.import_module("drhouse.data.optical_failure")
    rows = [
        {"Timestamp": 10, "Failure": 0, "ID": "SPO2/18/11", "OSNR": 30, "BER": 0.001, "InputPower": 5},
        {"Timestamp": 20, "Failure": 0, "ID": "Ampli2", "OSNR": 0, "BER": 0, "InputPower": 5},
        {"Timestamp": 100, "Failure": 1, "ID": "SPO2/18/11", "OSNR": 5, "BER": 0.02, "InputPower": 0},
        {"Timestamp": 101, "Failure": 1, "ID": "Ampli2", "OSNR": 0, "BER": 0, "InputPower": -12},
    ]
    _write_csv(optical_data_dir / "SoftFailure_dataset.csv", rows)

    ds, kb = of.load_case("soft_ep0")
    span_row = ds.tables["summary"][ds.tables["summary"]["source"] == "span1"].iloc[0]

    assert pd.isna(span_row["in_drop"])
    assert span_row["downstream_drop"] == pytest.approx(5 - (-12))


def test_optical_list_cases_dir_missing(monkeypatch):
    of = importlib.import_module("drhouse.data.optical_failure")
    monkeypatch.setattr("drhouse.data.optical_failure.DATA_DIR", Path("/nonexistent"))
    assert of.list_cases() == []


def test_optical_load_case_unknown_raises(optical_data_dir):
    of = importlib.import_module("drhouse.data.optical_failure")
    rows = [
        {"Timestamp": 1, "Failure": 1, "ID": "SPO2/18/11"},
    ]
    _write_csv(optical_data_dir / "HardFailure_dataset.csv", rows)
    # valid case is "hard_ep0"
    with pytest.raises(IndexError):
        of.load_case("hard_ep1")


# --------------------------------------------------------------------------- telecomts tests
def test_case_index_detection(telecom_data_dir):
    tt = importlib.import_module("drhouse.data.telecomts")
    jam_file = telecom_data_dir / "anomalous" / "jammer" / "File" / "processed" / "chunked.jsonl"
    jam_yt = telecom_data_dir / "anomalous" / "jammer" / "YouTube" / "processed" / "chunked.jsonl"
    cong_file = (
        telecom_data_dir
        / "normal"
        / "stationary"
        / "Zone_A"
        / "congestion"
        / "File"
        / "processed"
        / "chunked.jsonl"
    )

    _write_jsonl(jam_file, [{"statistics": {"PRB_Utilization_DL": {"mean": 40}}}])
    _write_jsonl(jam_yt, [{"statistics": {"PRB_Utilization_DL": {"mean": 20}}}])
    _write_jsonl(cong_file, [{"statistics": {"PRB_Utilization_DL": {"mean": 50}}}])

    idx = tt._case_index()
    ids = {cid for cid, _ in idx}
    assert ids == {"jam_file_0", "jam_yt_0", "cong_file_0"}
    mapping = dict(idx)
    assert mapping["jam_file_0"] == jam_file
    assert mapping["jam_yt_0"] == jam_yt
    assert mapping["cong_file_0"] == cong_file


def test_case_index_partial_files(telecom_data_dir):
    tt = importlib.import_module("drhouse.data.telecomts")
    yt_path = telecom_data_dir / "anomalous" / "jammer" / "YouTube" / "processed" / "chunked.jsonl"
    _write_jsonl(yt_path, [{"statistics": {"PRB_Utilization_DL": {"mean": 15}}}])
    idx = tt._case_index()
    ids = {cid for cid, _ in idx}
    assert ids == {"jam_yt_0"}
    assert dict(idx)["jam_yt_0"] == yt_path


def test_list_cases_empty_when_dir_missing(monkeypatch):
    tt = importlib.import_module("drhouse.data.telecomts")
    monkeypatch.setattr("drhouse.data.telecomts.DATA_DIR", Path("/nonexistent"))
    assert tt.list_cases() == []


def test_load_case_success_and_nan_handling(telecom_data_dir):
    tt = importlib.import_module("drhouse.data.telecomts")
    jam_path = telecom_data_dir / "anomalous" / "jammer" / "File" / "processed" / "chunked.jsonl"
    records = [
        {
            "statistics": {
                "PRB_Utilization_DL": {"mean": 45},
                "UL_MCS": {"mean": 10},
                "RSRP": {"mean": -80},
                "DL_BLER": {"mean": 0.003},
            }
        },
        {
            "statistics": {
                "PRB_Utilization_DL": {"mean": None},
                "UL_MCS": {"mean": 15},
                "RSRP": {"mean": -95},
                "DL_BLER": {"mean": None},
            }
        },
    ]
    _write_jsonl(jam_path, records)

    cases = tt.list_cases()
    assert "jam_file_0" in cases and "jam_file_1" in cases

    ds, kb = tt.load_case("jam_file_1")
    summary = ds.tables["summary"]

    prb = summary[summary["kpi"] == "PRB_Utilization_DL"]["mean"].iloc[0]
    assert pd.isna(prb)

    rsrp = summary[summary["kpi"] == "RSRP"]["mean"].iloc[0]
    assert rsrp == -95.0

    assert "traffic|prb_dl_high" in kb["observations"]
    assert "traffic" in kb["initial_sources"]
    assert "traffic" in ds.sources


def test_load_case_unknown_raises():
    tt = importlib.import_module("drhouse.data.telecomts")
    with pytest.raises(KeyError):
        tt.load_case("does_not_exist")


def test_load_case_truth_and_meta_fields(telecom_data_dir):
    tt = importlib.import_module("drhouse.data.telecomts")
    jam_path = telecom_data_dir / "anomalous" / "jammer" / "File" / "processed" / "chunked.jsonl"
    _write_jsonl(jam_path, [{"statistics": {"PRB_Utilization_DL": {"mean": 40}}}])

    ds, kb = tt.load_case("jam_file_0")
    assert ds.truth["cause"] == "rf_jamming"
    for key in ("title", "symptom_summary", "alert_time", "end_time", "external"):
        assert key in ds.meta

    # Write a new congestion file *after* the previous calls; clear the cache so the new file is seen.
    cong_path = (
        telecom_data_dir
        / "normal"
        / "stationary"
        / "Zone_A"
        / "congestion"
        / "File"
        / "processed"
        / "chunked.jsonl"
    )
    _write_jsonl(cong_path, [{"statistics": {"PRB_Utilization_DL": {"mean": 55}}}])
    # Clear the cached case index to force re‑scanning the directory.
    tt._case_index.cache_clear()
    ds2, _ = tt.load_case("cong_file_0")
    assert ds2.truth["cause"] == "cell_congestion"


def test_load_jsonl_multiple_stats_and_missing_means(telecom_data_dir):
    tt = importlib.import_module("drhouse.data.telecomts")
    path = telecom_data_dir / "anomalous" / "jammer" / "File" / "processed" / "chunked.jsonl"
    records = [
        {
            "statistics": {
                "PRB_Utilization_DL": {"mean": 30},
                "UL_MCS": {"mean": 8},
                "RSRP": {"mean": -85},
                "DL_BLER": {"mean": 0.001},
                "EXTRA": {"mean": None},
            }
        },
        {"statistics": {}},
    ]
    _write_jsonl(path, records)

    df = tt._load_jsonl(path)
    assert df.loc[0, "PRB_Utilization_DL"] == 30
    assert pd.isna(df.loc[0, "EXTRA"])
    assert df.iloc[1].isna().all()
