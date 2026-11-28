import importlib
import runpy
import sys
from pathlib import Path

import pandas as pd
import pytest

# Direct imports as required
from drhouse.data import rcaeval
from drhouse.core.engine import Engine

# ----------------------------------------------------------------------
# Monkeypatch pandas parquet I/O to use pickle (avoids pyarrow dependency)
# ----------------------------------------------------------------------
@pytest.fixture(autouse=True)
def patch_parquet(monkeypatch):
    monkeypatch.setattr(pd.DataFrame, "to_parquet", lambda self, path, **kw: self.to_pickle(path))
    monkeypatch.setattr(pd, "read_parquet", lambda path, **kw: pd.read_pickle(path))
    yield


def write_parquet(df: pd.DataFrame, path: Path):
    df.to_parquet(path)


# ----------------------------------------------------------------------
# Fixtures for synthetic data directories
# ----------------------------------------------------------------------
@pytest.fixture
def synthetic_data_dir(tmp_path: Path):
    data_dir = tmp_path / "rcaeval"
    data_dir.mkdir()

    # case 1: with logs, entry service "frontend"
    case1 = data_dir / "reob_frontend_cpu"
    case1.mkdir()
    metrics = pd.DataFrame({
        "time": [1, 2, 3],
        "frontend_cpu": [0.5, 0.6, 0.7],
        "frontend_latency-90": [100, 110, 120],
        "svc1_cpu": [0.2, 0.3, 0.4],
        "svc1_mem": [0.1, 0.2, 0.3],
        "badcol": [1, 2, 3],  # ignored (no underscore)
        "frontend_external_latency-90": [200, 210, 220],  # not entry
    })
    write_parquet(metrics, case1 / "metrics.parquet")
    (case1 / "inject_time.txt").write_text("1", encoding='utf-8')
    logs = pd.DataFrame({
        "timestamp": [1, 2],
        "container_name": ["frontend", "svc1"],
        "message": ["error A", "error B"],
    })
    write_parquet(logs, case1 / "logs.parquet")

    # case 2: missing metrics.parquet (should be ignored by list_cases)
    case2 = data_dir / "reob_missing_metrics"
    case2.mkdir()

    # case 3: another valid case, no logs, different system prefix "ss"
    case3 = data_dir / "ress_frontend_mem"
    case3.mkdir()
    metrics3 = pd.DataFrame({
        "time": [1, 2],
        "frontend_mem": [0.5, 0.6],
        "frontend_latency-50": [50, 55],
    })
    write_parquet(metrics3, case3 / "metrics.parquet")
    (case3 / "inject_time.txt").write_text("2", encoding='utf-8')

    # cases.parquet for case_index
    cases_df = pd.DataFrame({
        "case": ["reob_frontend_cpu", "ress_frontend_mem"],
        "description": ["desc1", "desc2"],
    })
    write_parquet(cases_df, data_dir / "cases.parquet")
    return data_dir


# ----------------------------------------------------------------------
# Tests for utility functions
# ----------------------------------------------------------------------
def test_split_function():
    _split = rcaeval._split
    assert _split("svc_metric") == ("svc", "metric")
    assert _split("no_underscore") == ("no", "underscore")
    assert _split("nosplit") is None
    # underscore at end
    assert _split("svc_") == ("svc", "")


def test_list_cases_filters_correctly(synthetic_data_dir: Path):
    cases = rcaeval.list_cases(synthetic_data_dir)
    assert cases == ["reob_frontend_cpu", "ress_frontend_mem"]


def test_case_index_returns_dataframe(synthetic_data_dir: Path):
    df = rcaeval.case_index(synthetic_data_dir)
    assert isinstance(df, pd.DataFrame)
    assert set(df["case"]) == {"reob_frontend_cpu", "ress_frontend_mem"}
    (synthetic_data_dir / "cases.parquet").unlink()
    assert rcaeval.case_index(synthetic_data_dir) is None


# ----------------------------------------------------------------------
# Tests for load_case – without logs
# ----------------------------------------------------------------------
def test_load_case_without_logs(tmp_path: Path):
    case_dir = tmp_path / "reob_frontend_cpu"
    case_dir.mkdir()
    metrics = pd.DataFrame({
        "time": [10, 20],
        "frontend_cpu": [0.1, 0.2],
        "frontend_latency-90": [30, 40],
        "svc1_cpu": [0.3, 0.4],
        "svc1_mem": [0.5, 0.6],
    })
    write_parquet(metrics, case_dir / "metrics.parquet")
    (case_dir / "inject_time.txt").write_text("10", encoding='utf-8')
    ds, kb = rcaeval.load_case("reob_frontend_cpu", data_dir=tmp_path)

    # tables and sources
    assert set(ds.tables.keys()) == {"apm", "infra"}
    assert "frontend_latency-90" in ds.tables["apm"].columns
    assert "frontend_cpu" in ds.tables["infra"].columns
    assert set(ds.sources.keys()) == {"apm", "infra"}

    # entry detection
    assert any(o.startswith("frontend|") for o in kb["observations"])

    # roots detection
    assert any(ds.truth["cause"].startswith(svc) for svc in ("frontend", "svc1"))

    # meta title system mapping
    assert "Online Boutique" in kb["title"]


# ----------------------------------------------------------------------
# Tests for load_case – with logs and entry‑external handling
# ----------------------------------------------------------------------
def test_load_case_with_logs_and_entry_external(synthetic_data_dir: Path):
    ds, kb = rcaeval.load_case("reob_frontend_cpu", data_dir=synthetic_data_dir)

    # logs table and source added
    assert "logs" in ds.tables
    assert "logs" in ds.sources

    # log_errors observations for both services
    log_obs = {k for k in kb["observations"] if k.endswith("|log_errors")}
    assert log_obs == {"frontend|log_errors", "svc1|log_errors"}

    # system mapping for "ob" prefix
    assert kb["title"].startswith("Online Boutique")

    # unknown system prefix handling
    fake_case = "rexy_frontend_cpu"
    fake_dir = synthetic_data_dir / fake_case
    fake_dir.mkdir()
    write_parquet(pd.DataFrame({"time": [1], "frontend_cpu": [0.1]}), fake_dir / "metrics.parquet")
    (fake_dir / "inject_time.txt").write_text("1", encoding='utf-8')
    _, fake_kb = rcaeval.load_case(fake_case, data_dir=synthetic_data_dir)
    assert fake_kb["title"].startswith("rexy")


# ----------------------------------------------------------------------
# Tests for system prefix handling (ob, ss, tt, unknown)
# ----------------------------------------------------------------------
@pytest.mark.parametrize(
    "case_name,expected_system",
    [
        ("reob_frontend_cpu", "Online Boutique"),
        ("ress_frontend_mem", "Sock Shop"),
        ("rett_frontend_delay", "Train Ticket"),
        ("rexy_frontend_cpu", "rexy"),
    ],
)
def test_system_prefix_mapping(synthetic_data_dir: Path, case_name, expected_system):
    case_dir = synthetic_data_dir / case_name
    if not case_dir.exists():
        case_dir.mkdir()
        write_parquet(pd.DataFrame({"time": [1], "frontend_cpu": [0.1]}), case_dir / "metrics.parquet")
        (case_dir / "inject_time.txt").write_text("1", encoding='utf-8')
    _, kb = rcaeval.load_case(case_name, data_dir=synthetic_data_dir)
    assert kb["title"].startswith(expected_system)


# ----------------------------------------------------------------------
# Test dominant metric observations and expectations
# ----------------------------------------------------------------------
def test_dominant_observations_and_expectations(tmp_path: Path):
    case_dir = tmp_path / "reob_frontend_cpu"
    case_dir.mkdir()
    # Provide both cpu and mem for the root service to generate two dom observations
    metrics = pd.DataFrame({
        "time": [1, 2],
        "frontend_cpu": [0.2, 0.3],
        "frontend_mem": [0.4, 0.5],
        "svc1_cpu": [0.1, 0.2],
    })
    write_parquet(metrics, case_dir / "metrics.parquet")
    (case_dir / "inject_time.txt").write_text("1", encoding='utf-8')
    ds, kb = rcaeval.load_case("reob_frontend_cpu", data_dir=tmp_path)

    obs = kb["observations"]
    hyps = kb["hypotheses"]
    # dominant observations for both cpu and mem
    assert "frontend|dom_cpu" in obs
    assert "frontend|dom_mem" in obs

    # pick a root hypothesis (any non‑unknown key)
    root_key = next(k for k in hyps if k != "unknown")
    fault = hyps[root_key]["fault"]
    exp = hyps[root_key]["expects"]

    # expectations for dominant metrics should come from DOMINANT dict
    assert exp["frontend|dom_cpu"] == rcaeval.DOMINANT[fault].get("cpu", 0.15)
    assert exp["frontend|dom_mem"] == rcaeval.DOMINANT[fault].get("mem", 0.15)


# ----------------------------------------------------------------------
# Test service_ranking aggregation and ignoring hypotheses without service
# ----------------------------------------------------------------------
def test_service_ranking_aggregation():
    posterior = {
        "frontend|cpu": 0.4,
        "frontend|mem": 0.1,
        "svc1|cpu": 0.2,
        "unknown": 0.3,
    }
    hyps = {
        "frontend|cpu": {"service": "frontend"},
        "frontend|mem": {"service": "frontend"},
        "svc1|cpu": {"service": "svc1"},
        "unknown": {"service": None},
    }
    ranking = rcaeval.service_ranking(posterior, hyps)
    assert ranking == [("frontend", 0.5), ("svc1", 0.2)]


# ----------------------------------------------------------------------
# Test __main__ entrypoint runs without side‑effects
# ----------------------------------------------------------------------
def test_module_main_entrypoint(monkeypatch, tmp_path: Path):
    # Prepare a minimal synthetic data dir with a single case
    data_dir = tmp_path / "rcaeval"
    data_dir.mkdir()
    case = data_dir / "reob_frontend_cpu"
    case.mkdir()
    metrics = pd.DataFrame({
        "time": [1],
        "frontend_cpu": [0.1],
    })
    write_parquet(metrics, case / "metrics.parquet")
    (case / "inject_time.txt").write_text("1", encoding='utf-8')
    # create cases.parquet so case_index works
    cases_df = pd.DataFrame({"case": ["reob_frontend_cpu"], "description": ["d"]})
    write_parquet(cases_df, data_dir / "cases.parquet")

    # Monkeypatch DATA_DIR to point to our temporary directory
    monkeypatch.setattr(rcaeval, "DATA_DIR", data_dir)

    # Run the module as __main__
    argv = ["drhouse.data.rcaeval"]
    monkeypatch.setattr(sys, "argv", argv)
    result = runpy.run_module("drhouse.data.rcaeval", run_name="__main__")
    # The module does not produce output; just ensure it executed without error
    assert isinstance(result, dict)
