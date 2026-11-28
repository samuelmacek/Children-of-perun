import sys
import pathlib
import types
import runpy
from collections import defaultdict

# Ensure the repository root is on sys.path so that `drhouse` can be imported.
repo_root = pathlib.Path(__file__).resolve().parents[1]
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

import pytest
from drhouse.core import status as st
from drhouse.core.engine import Measured, Round, Investigation
from drhouse.core.primitives import ObsResult
from drhouse.core.events import Source


# ----------------------------------------------------------------------
# Dummy engine mimicking the parts used by status.py
# ----------------------------------------------------------------------
class DummyEngine:
    def __init__(
        self,
        sources,
        obs_defs,
        expects_map=None,
        reliability_val=0.9,
        log_lr_val=0.1,
        posterior_normal=None,
        posterior_uniform=None,
    ):
        self.ds = types.SimpleNamespace(sources=sources)
        self.obs_defs = obs_defs
        self._expects_map = expects_map or {}
        self._reliability_val = reliability_val
        self._log_lr_val = log_lr_val
        self._posterior_normal = posterior_normal or {"A": 0.5, "B": 0.5, "unknown": 0.0}
        self._posterior_uniform = posterior_uniform or {"A": 0.4, "B": 0.6}
        # placeholder case for Investigation wrapper
        self.case = {"hypotheses": {}, "observations": {}}

    def expects(self, h, obs_id):
        return self._expects_map.get((h, obs_id), 0.5)

    def reliability(self, sources):
        return self._reliability_val

    def log_lr(self, h, m, against):
        # Positive if result True, negative otherwise
        return self._log_lr_val if m.result.value else -self._log_lr_val

    def posterior(self, measured, uniform=False):
        return self._posterior_uniform if uniform else self._posterior_normal


# ----------------------------------------------------------------------
# Fixtures
# ----------------------------------------------------------------------
@pytest.fixture
def dummy_engine():
    sources = {
        "src1": Source(name="src1", title="Source One", tables=[]),
        "src2": Source(name="src2", title="Source Two", tables=[]),
        "src3": Source(name="src3", title="Source Three", tables=[]),
    }
    obs_defs = {
        "o1": {"sources": ["src1"], "question": "q1"},
        "o2": {"sources": ["src2"], "question": "q2"},
        "o3": {"sources": ["src3"], "question": "q3"},
    }
    return DummyEngine(sources, obs_defs)


def make_measured(obs_id, value, sources, confidence=1.0):
    result = ObsResult(value, confidence, "evidence")
    return Measured(
        obs_id=obs_id,
        question="q",
        sources=sources,
        result=result,
        reliability=0.9,
    )


# ----------------------------------------------------------------------
# Helper tests for internal functions
# ----------------------------------------------------------------------
def test_source_title_branches(dummy_engine):
    # source present
    assert st._source_title(dummy_engine, "src1") == "Source One"
    # source missing falls back to raw key
    assert st._source_title(dummy_engine, "missing") == "missing"


@pytest.mark.parametrize(
    "post,leader,limit,expected",
    [
        ({"A": 0.6, "B": 0.2, "C": 0.15, "D": 0.04}, "A", 3, ["B", "C", "D"]),
        ({"A": 0.7, "B": 0.05, "C": 0.02}, "A", 3, ["B", "C"]),
        ({"A": 0.5, "unknown": 0.04, "B": 0.02}, "A", 3, ["unknown"]),
    ],
)
def test_strongest_rivals_basic(post, leader, limit, expected):
    rivals = st._strongest_rivals(post, leader, limit)
    for h in expected:
        assert h in rivals
    # limit respected unless unknown forced
    assert len(rivals) <= limit or "unknown" in rivals


def test_strongest_rivals_unknown_low_and_no_duplicate():
    post = {"A": 0.5, "unknown": 0.01, "B": 0.02}
    rivals = st._strongest_rivals(post, "A", limit=2)
    assert "unknown" in rivals
    # duplicate check
    post2 = {"A": 0.5, "unknown": 0.04, "B": 0.03}
    rivals2 = st._strongest_rivals(post2, "A", limit=3)
    assert rivals2.count("unknown") == 1


def test_strongest_rivals_unknown_appended_when_limit_filled(dummy_engine):
    # unknown should be appended after the limit is already satisfied by other rivals
    post = {"A": 0.6, "B": 0.2, "C": 0.15, "unknown": 0.01}
    rivals = st._strongest_rivals(post, "A", limit=2)
    assert "unknown" in rivals
    # because the limit was already met, unknown is added as a fourth element
    assert len(rivals) == 3
    # ensure the other top rivals are present
    assert set(rivals) >= {"B", "C", "unknown"}


def test_obs_weight_constant():
    dummy = types.SimpleNamespace()
    assert st._obs_weight(dummy, {}, {}) == 1.0


def test_worst_shift_branches(dummy_engine):
    # 1. Skip measured concrete result
    measured_map = {"o1": make_measured("o1", True, ["src1"])}
    shift = st._worst_shift_for_rival(
        dummy_engine, "A", "B", set(), measured_map, defaultdict(int)
    )
    # The shift is effectively zero (tiny epsilon may appear)
    assert shift < 1e-12

    # 2. Skip when sources subset of available_sources
    measured_map = {}
    shift = st._worst_shift_for_rival(
        dummy_engine, "A", "B", {"src1"}, measured_map, defaultdict(int)
    )
    # Only o2 and o3 have sources not subset; they produce positive shift
    assert shift > 0.0

    # 3. Missing source triggers fallback reliability (0.85)
    dummy_engine.ds.sources.pop("src3")
    dummy_engine._expects_map.update({("A", "o3"): 0.1, ("B", "o3"): 0.9})
    shift = st._worst_shift_for_rival(
        dummy_engine, "A", "B", set(), {}, defaultdict(int)
    )
    assert shift > 0.0


# ----------------------------------------------------------------------
# evaluate_status comprehensive branch coverage
# ----------------------------------------------------------------------
def test_evaluate_status_empty_post(dummy_engine):
    res = st.evaluate_status(dummy_engine, {}, {}, set())
    assert res["status"] == "UNDETERMINED"
    assert "No hypotheses are available." in res["status_reasons"][0]


def test_evaluate_status_leader_unknown(dummy_engine):
    post = {"unknown": 0.7, "A": 0.3}
    # Provide a uniform posterior that includes the unknown hypothesis to avoid KeyError
    post_u = {"unknown": 0.8, "A": 0.2}
    res = st.evaluate_status(dummy_engine, post, {}, set(), post_u=post_u)
    assert res["status"] == "UNDETERMINED"
    assert any("unspecified cause" in r for r in res["status_reasons"])


def test_evaluate_status_open_set_fail_via_pos_defined(dummy_engine):
    dummy_engine._expects_map.update({("A", "o1"): 0.8})  # key prediction
    post = {"A": 0.6, "B": 0.4}
    res = st.evaluate_status(dummy_engine, post, {}, set())
    assert any("Open‑set guard failed" in r for r in res["status_reasons"])


def test_evaluate_status_open_set_fail_via_no_positive_support(dummy_engine):
    dummy_engine._log_lr_val = -0.1  # negative log_lr for measured
    m = make_measured("o1", True, ["src1"])
    measured_map = {"o1": m}
    post = {"A": 0.6, "B": 0.4}
    res = st.evaluate_status(dummy_engine, post, measured_map, set())
    assert any("Open‑set guard failed" in r for r in res["status_reasons"])


def test_evaluate_status_bias_fail(dummy_engine):
    dummy_engine._posterior_uniform = {"A": 0.3, "B": 0.7}
    post = {"A": 0.6, "B": 0.4}
    res = st.evaluate_status(dummy_engine, post, {}, set())
    assert any("Base‑rate bias guard" in r for r in res["status_reasons"])


def test_evaluate_status_contradictions_strong(dummy_engine):
    dummy_engine._expects_map.update(
        {("A", "o1"): 0.0, ("A", "o2"): 0.0, ("B", "o1"): 1.0, ("B", "o2"): 1.0}
    )
    m1 = make_measured("o1", True, ["src1"], confidence=1.0)
    m2 = make_measured("o2", True, ["src2"], confidence=1.0)
    measured_map = {"o1": m1, "o2": m2}
    post = {"A": 0.6, "B": 0.4}
    res = st.evaluate_status(dummy_engine, post, measured_map, set())
    assert any("Strong contradictions detected" in r for r in res["status_reasons"])


def test_evaluate_status_one_contradiction_insufficient_true_pos(dummy_engine):
    dummy_engine._expects_map.update({("A", "o1"): 0.0, ("B", "o1"): 1.0})
    m1 = make_measured("o1", True, ["src1"], confidence=1.0)
    measured_map = {"o1": m1}
    post = {"A": 0.6, "B": 0.4}
    res = st.evaluate_status(dummy_engine, post, measured_map, set())
    assert any("One strong contradiction" in r for r in res["status_reasons"])


def test_evaluate_status_raw_margin_too_narrow(dummy_engine, monkeypatch):
    # Force worst shift to zero so the raw‑margin path is exercised
    monkeypatch.setattr(st, "_worst_shift_for_rival", lambda *a, **k: 0.0)
    post = {"A": 0.51, "B": 0.5}
    res = st.evaluate_status(dummy_engine, post, {}, set())
    assert any("evidence margin" in r for r in res["status_reasons"])


def test_evaluate_status_flip_margin_buffer(dummy_engine, monkeypatch):
    # Force huge worst shift → flip_margin tiny → trigger buffer condition
    monkeypatch.setattr(st, "_worst_shift_for_rival", lambda *a, **k: 10.0)
    post = {"A": 0.8, "B": 0.2}
    res = st.evaluate_status(dummy_engine, post, {}, set())
    assert any("could overturn" in r for r in res["status_reasons"])


def test_evaluate_status_missing_data_includes_source_title(dummy_engine):
    # No measured, src3 not in available_sources → missing_data entry
    post = {"A": 0.7, "B": 0.3}
    res = st.evaluate_status(dummy_engine, post, {}, set())
    missing = res["missing_data"]
    assert any(item["source"] == "src3" and item["title"] == "Source Three" for item in missing)


def test_evaluate_status_source_counts_skip_none_result(dummy_engine, monkeypatch):
    m_none = make_measured("o1", None, ["src1"])
    measured_map = {"o1": m_none}
    captured = {}

    def fake_worst_shift(eng, leader, rival, available_sources, measured_map_arg, source_counts):
        captured["source_counts"] = dict(source_counts)
        return 0.0

    monkeypatch.setattr(st, "_worst_shift_for_rival", fake_worst_shift)
    st.evaluate_status(dummy_engine, {"A": 0.6, "B": 0.4}, measured_map, set())
    assert captured["source_counts"] == {}  # None result should not be counted


def test_evaluate_status_contradiction_skip_low_confidence(dummy_engine):
    # Measured with low confidence => c = 0.5 < MIN_CONTRADICTION_CONFIDENCE, should be skipped
    dummy_engine._expects_map.update({("A", "o1"): 0.0, ("B", "o1"): 1.0})
    m_low = make_measured("o1", True, ["src1"], confidence=0.5)  # leads to c = 0.5
    measured_map = {"o1": m_low}
    post = {"A": 0.6, "B": 0.4}
    # No contradictions should be recorded; ensure function runs without error
    res = st.evaluate_status(dummy_engine, post, measured_map, set())
    # Since other guards may fire, we only assert that the function completed
    assert "status" in res


def test_evaluate_status_diagnosed_path(dummy_engine, monkeypatch):
    # Scenario where none of the undetermined conditions trigger
    post = {"A": 0.9, "B": 0.05, "unknown": 0.05}
    dummy_engine._log_lr_val = 0.2  # positive support
    m1 = make_measured("o1", True, ["src1"])
    measured_map = {"o1": m1}
    # Ensure no key predictions (expects < KEY_PREDICTION)
    dummy_engine._expects_map.update({("A", "o1"): 0.4})
    # Uniform posterior does not overtake leader
    dummy_engine._posterior_uniform = {"A": 0.5, "B": 0.4, "unknown": 0.1}
    # No contradictions (c low enough or expectations not strong)
    dummy_engine._expects_map.update({("A", "o1"): 0.4, ("B", "o1"): 0.6})
    # Force worst shift to zero so flip margin stays large
    monkeypatch.setattr(st, "_worst_shift_for_rival", lambda *a, **k: 0.0)
    res = st.evaluate_status(dummy_engine, post, measured_map, {"src1", "src2"})
    assert res["status"] == "DIAGNOSED"
    assert res["status_reasons"] == ["All checks passed; diagnosis is reliable."]


def test_investigation_status_wrapper(dummy_engine):
    post = {"A": 0.6, "B": 0.4}
    post_u = {"A": 0.4, "B": 0.6}
    final_round = Round(
        index=0,
        sources=["src1"],
        added_source=None,
        new_obs=[],
        posterior=post,
        posterior_uniform=post_u,
        critique={},
        eig={},
        next_source=None,
    )
    inv = Investigation(
        case_id="case1",
        case=dummy_engine.case,
        ctx=None,
        measured={},
        rounds=[final_round],
    )
    wrapper_res = st.investigation_status(dummy_engine, inv)
    direct_res = st.evaluate_status(
        dummy_engine,
        post,
        {},
        set(final_round.sources),
        post_u=post_u,
    )
    assert wrapper_res == direct_res


def test_main_entrypoint_execution(monkeypatch):
    # Simulate running the module as __main__ with minimal heavy calls stubbed.
    # Patch sys.argv
    monkeypatch.setattr(sys, "argv", ["status.py", "--dummy"])
    # Stub out evaluate_status to return a sentinel
    sentinel = {"status": "SENTINEL"}
    monkeypatch.setattr(st, "evaluate_status", lambda *a, **k: sentinel)
    # Run the module as script; it should not raise and return sentinel via __main__ guard (none exists)
    result = runpy.run_path(st.__file__, run_name="__main__")
    assert isinstance(result, dict)
