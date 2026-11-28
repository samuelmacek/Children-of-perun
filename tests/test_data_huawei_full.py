# -*- coding: utf-8 -*-
"""
Hermetic pytest suite achieving 100% statement coverage for
`drhouse/data/huawei_alarms.py`.

All imports are performed after adjusting ``sys.path`` so that the
drhouse package (a sibling of the ``tests`` directory) can be
imported without relying on the environment's PYTHONPATH.
"""
import sys
from pathlib import Path

# Ensure the project root (parent of the tests directory) is on sys.path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import runpy
import numpy as np
import pandas as pd
import pytest

from drhouse.core.events import Dataset, Source
from drhouse.data import huawei_alarms


@pytest.fixture(autouse=True)
def clear_network_stats_cache():
    """Clear the lru_cache before and after each test."""
    huawei_alarms.network_stats.cache_clear()
    yield
    huawei_alarms.network_stats.cache_clear()


# ----------------------------------------------------------------------
# Fixtures for two minimal dataset variants
# ----------------------------------------------------------------------
@pytest.fixture
def dataset_dir_full(tmp_path, monkeypatch):
    """
    Full dataset (used by most tests) containing three alarm types
    (0, 1, 2) so that ``n_types`` becomes 3 and the prior matrix is
    padded (lines 66‑68).
    """
    base = tmp_path / "dataset_1"
    base.mkdir()

    # alarm log – three types, two devices
    alarm_df = pd.DataFrame(
        {
            "alarm_id": [0, 1, 0, 2],
            "device_id": [1, 1, 2, 2],
            "start_timestamp": [0, 10, 5, 200],
        }
    )
    alarm_df.to_csv(base / "alarm.csv", index=False)

    # causal prior – 2×2, will be padded to 3×3
    causal = np.array([[1, 0], [0, 1]], dtype=int)
    np.save(base / "causal_prior.npy", causal)

    # incident labels
    rca = pd.DataFrame(
        {
            "simplified_snapshot": ["(0,1)"],
            "simplified_root_cause": [0],
        }
    )
    rca.to_csv(base / "rca_prior.csv", index=False)

    # topology – devices 1 and 2 are neighbours
    topology = np.array([[0, 1], [1, 0]], dtype=int)
    np.save(base / "topology.npy", topology)

    # point the module to the temporary data directory
    monkeypatch.setattr(huawei_alarms, "DATA_DIR", tmp_path)
    monkeypatch.setattr(huawei_alarms, "NETWORKS", [1])

    return base


@pytest.fixture
def dataset_dir_no_pad(tmp_path, monkeypatch):
    """
    Minimal dataset where ``n_types`` equals the size of the causal prior
    (2). This exercises the branch where the prior matrix is **not**
    padded (lines 66‑68 are skipped).
    """
    base = tmp_path / "dataset_2"
    base.mkdir()

    # alarm log – only types 0 and 1
    alarm_df = pd.DataFrame(
        {
            "alarm_id": [0, 1, 0],
            "device_id": [1, 1, 2],
            "start_timestamp": [0, 10, 5],
        }
    )
    alarm_df.to_csv(base / "alarm.csv", index=False)

    # causal prior – already 2×2, matches n_types
    causal = np.array([[1, -1], [-1, 1]], dtype=int)
    np.save(base / "causal_prior.npy", causal)

    # incident labels – still required for ``list_cases`` etc.
    rca = pd.DataFrame(
        {
            "simplified_snapshot": ["(0,1)"],
            "simplified_root_cause": [0],
        }
    )
    rca.to_csv(base / "rca_prior.csv", index=False)

    # No topology file – forces ``topo`` to be ``None``
    # (the file is simply omitted)

    monkeypatch.setattr(huawei_alarms, "DATA_DIR", tmp_path)
    monkeypatch.setattr(huawei_alarms, "NETWORKS", [2])

    return base


# ----------------------------------------------------------------------
# Basic parsing utilities
# ----------------------------------------------------------------------
def test_incidents_parsing(dataset_dir_full):
    inc = huawei_alarms.incidents(1)
    assert isinstance(inc, pd.DataFrame)
    # one row, types parsed as list of ints, root as int
    assert inc.iloc[0]["types"] == [0, 1]
    assert inc.iloc[0]["root"] == 0


def test_list_cases(dataset_dir_full):
    cases = huawei_alarms.list_cases()
    assert cases == ["net1_inc0"]


def test_reach_simple():
    graph = np.array(
        [[False, True, False], [False, False, True], [False, False, False]]
    )
    allowed = {0, 1, 2}
    # from 0 we can reach 1, then from 1 we can reach 2
    reach = huawei_alarms._reach(graph, 0, allowed)
    assert reach == {1, 2}


# ----------------------------------------------------------------------
# network_stats – with and without topology, with and without padding
# ----------------------------------------------------------------------
def test_network_stats_without_topology(dataset_dir_full, monkeypatch):
    # remove topology file to test the branch where topology is None
    (dataset_dir_full / "topology.npy").unlink()
    stats = huawei_alarms.network_stats(1)

    # first matrix: only same‑device co‑occurrences
    # device 1: alarm 0 at 0, alarm 1 at 10 -> 0 before 1
    assert stats["first"][0, 1] == 1
    assert stats["first"][1, 0] == 0

    # prior should be padded to (3,3) with -1 where undefined
    prior = stats["prior"]
    assert prior.shape == (3, 3)
    np.testing.assert_array_equal(prior[:2, :2], np.array([[1, 0], [0, 1]]))
    assert (prior[2, :] == -1).all()
    assert (prior[:, 2] == -1).all()


def test_network_stats_with_topology(dataset_dir_full):
    stats = huawei_alarms.network_stats(1)

    # neighbour expansion should cause cross‑device co‑occurrences,
    # but only for alarms that start *after* the current one.
    # In our synthetic data, alarm 1 (type 1) starts after alarm 0 on device 2,
    # so there is no later alarm within the window, thus first[1,0] stays 0.
    assert stats["first"][1, 0] == 0

    # verify that the graph contains the expert links (prior == 1)
    graph = stats["graph"]
    # diagonal cleared
    assert not graph[0, 0]
    assert not graph[1, 1]

    # no learned edges because counts are low; graph should equal prior==1
    # after clearing the diagonal (the prior matrix has True on the diagonal)
    expected = (stats["prior"] == 1)
    np.fill_diagonal(expected, False)
    np.testing.assert_array_equal(graph, expected)


def test_network_stats_no_padding(dataset_dir_no_pad):
    """
    Ensure the branch where ``prior.shape[0] >= n_types`` (no padding)
    is exercised.
    """
    stats = huawei_alarms.network_stats(2)

    # n_types should be 2 (max alarm id 1 + 1)
    assert stats["n_types"] == 2
    # prior must retain its original shape
    assert stats["prior"].shape == (2, 2)
    # because we omitted topology, only same‑device co‑occurrences exist
    # device 1: alarm 0 at 0, alarm 1 at 10 -> first[0,1] == 1
    assert stats["first"][0, 1] == 1
    # graph should be exactly prior == 1 with diagonal cleared (i.e. all False)
    expected = np.zeros_like(stats["prior"], dtype=bool)
    np.testing.assert_array_equal(stats["graph"], expected)


# ----------------------------------------------------------------------
# features dataframe
# ----------------------------------------------------------------------
def test_features_dataframe(dataset_dir_full):
    # use the same types that appear in the incident
    types = [0, 1]
    feat = huawei_alarms.features(1, types)

    # check column presence
    expected_cols = {
        "alarm",
        "type",
        "count",
        "loud_rank",
        "precedence",
        "co_occurrences",
        "explains",
        "n_explained",
        "n_parents",
        "parents",
        "expert_links_out",
    }
    assert set(feat.columns) == expected_cols

    # counts: alarm 0 appears twice, alarm 1 once
    row0 = feat[feat.type == 0].iloc[0]
    row1 = feat[feat.type == 1].iloc[0]
    assert row0["count"] == 2
    assert row1["count"] == 1

    # loud_rank: alarm 0 should be rank 1 (most frequent)
    assert row0["loud_rank"] == 1
    assert row1["loud_rank"] == 2

    # precedence: for alarm 0 vs 1 we have first[0,1]=1, tot=1 => prec=1.0
    assert pytest.approx(row0["precedence"], rel=1e-3) == 1.0
    # for alarm 1 vs 0 we have first[1,0]=0, tot=0 => default 0.5 -> rounded to 0.0
    assert pytest.approx(row1["precedence"], rel=1e-3) == 0.0

    # explains: no reachable nodes in the graph (only self‑links), so 0
    assert row0["explains"] == 0.0
    assert row1["explains"] == 0.0

    # parents: no incoming expert links
    assert row0["n_parents"] == 0
    assert row1["n_parents"] == 0
    assert row0["parents"] == ""
    assert row1["parents"] == ""

    # expert_links_out: each alarm has one self‑link (prior==1) but diagonal cleared,
    # so there are no outgoing expert links to other types
    assert row0["expert_links_out"] == 0
    assert row1["expert_links_out"] == 0


# ----------------------------------------------------------------------
# load_case + Engine run (stubbed primitives & critique)
# ----------------------------------------------------------------------
def test_load_case_structure_and_engine_run(dataset_dir_full, monkeypatch):
    case_str = "net1_inc0"
    ds, kb = huawei_alarms.load_case(case_str)

    # basic Dataset sanity
    assert isinstance(ds, Dataset)
    assert ds.scenario == case_str
    assert ds.case == case_str
    # tables contain the three expected views
    assert set(ds.tables.keys()) == {"storm", "history", "knowledge"}

    # truth should reference the root cause from rca_prior.csv
    assert ds.truth["cause"] == "A0"

    # KB should contain a hypothesis per alarm type plus "unknown"
    assert set(kb["hypotheses"].keys()) == {"A0", "A1", "unknown"}
    hyp0 = kb["hypotheses"]["A0"]
    # obvious flag true because A0 is the loudest (rank 1)
    assert hyp0["obvious"] is True
    # prior should be >0 and <1
    assert 0 < hyp0["prior"] < 1

    # -----------------------------------------------------------------
    # Run the Engine on the generated Dataset/Kb with minimal primitives
    # -----------------------------------------------------------------
    class DummyResult:
        """Simple ObsResult‑like object used by the stub primitive."""
        def __init__(self, value=True, confidence=0.9):
            self.value = value
            self.confidence = confidence

    dummy_primitive = lambda ctx, **params: DummyResult()

    # Monkey‑patch Engine internals that would otherwise require the full
    # drhouse.primitives and drhouse.house modules.
    monkeypatch.setattr(
        "drhouse.core.engine.PRIMITIVES",
        {"table_flag": dummy_primitive},
        raising=False,
    )
    monkeypatch.setattr(
        "drhouse.core.engine.build_context",
        lambda ds, case: {},  # context is unused by our dummy primitive
        raising=False,
    )
    # Stub critique to return an empty dict (no early‑stop)
    monkeypatch.setitem(
        sys.modules,
        "drhouse.core.engine.house",
        type("StubHouse", (), {"critique": lambda *a, **kw: {}})(),
    )

    from drhouse.core.engine import Engine

    engine = Engine(ds, kb)
    inv = engine.run()

    # The investigation should contain at least one round and a non‑empty posterior
    assert inv.rounds
    final_post = inv.rounds[-1].posterior
    assert isinstance(final_post, dict)
    # The root‑cause hypothesis "A0" must have the highest posterior probability
    assert max(final_post, key=final_post.get) == "A0"


# ----------------------------------------------------------------------
# Ensure the module's ``__main__`` entrypoint runs without side‑effects.
# ----------------------------------------------------------------------
def test_module_main_execution(monkeypatch):
    """
    Execute the module as ``__main__`` via ``runpy.run_module``.
    All heavy I/O functions are monkey‑patched to avoid real file access.
    """
    # Stub out the heavy functions used in the entrypoint.
    monkeypatch.setattr(huawei_alarms, "DATA_DIR", Path("/nonexistent"))
    monkeypatch.setattr(huawei_alarms, "NETWORKS", [])
    # Running as a module ensures the package context is correct for relative imports.
    runpy.run_module("drhouse.data.huawei_alarms", run_name="__main__")
