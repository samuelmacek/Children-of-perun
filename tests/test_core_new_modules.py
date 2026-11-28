"""Tests for the newly wired core modules (completion of task 0).

The modules are deliberately checked with tiny stubs as well as through the
public API: a module that only exists but never influences a report would pass
no test here.
"""
from types import SimpleNamespace
import math

import pandas as pd
import pytest

from drhouse.core import composite, coverage, evidence, openworld, sensitivity
from drhouse.core.engine import Measured
from drhouse.core.primitives import ObsResult


def measured(obs, value=True, sources=("x",), confidence=0.95):
    return Measured(obs, obs, list(sources), ObsResult(value, confidence, obs), 1.0)


class StubEng:
    """Minimal engine exposing only what the core heuristics read."""

    expects_map = {
        "a1": (0.9, 0.1), "a2": (0.9, 0.1), "a3": (0.9, 0.1),
        "b1": (0.1, 0.9), "b2": (0.1, 0.9), "b3": (0.1, 0.9),
        "odd": (0.1, 0.4),
    }
    obs_defs = {
        "a1": {"question": "a1", "sources": ["x"], "group": "ga"},
        "a2": {"question": "a2", "sources": ["y"], "group": "ga"},
        "a3": {"question": "a3", "sources": ["z"], "group": "ga"},
        "b1": {"question": "b1", "sources": ["w"], "group": "gb"},
        "b2": {"question": "b2", "sources": ["v"], "group": "gb"},
        "b3": {"question": "b3", "sources": ["u"], "group": "gb"},
        "odd": {"question": "odd", "sources": ["q"]},
    }

    def __init__(self):
        self.hyps = {"a": {"name": "A"}, "b": {"name": "B"}}
        self.ds = SimpleNamespace(sources={}, tables={})

    def expects(self, h, obs):
        pair = self.expects_map.get(obs, (0.5, 0.5))
        return pair[0] if h == "a" else pair[1]

    def likelihood(self, h, m):
        if m.result.value is None:
            return 0.5
        p = self.expects(h, m.obs_id)
        return p if m.result.value else 1 - p

    def posterior(self, ms, uniform=False):
        scores = {h: 0.5 for h in self.hyps}
        for m in ms:
            for h in self.hyps:
                scores[h] *= self.likelihood(h, m)
        total = sum(scores.values()) or 1.0
        return {h: v / total for h, v in scores.items()}


def test_evidence_groups_and_dependency_tempering():
    eng = StubEng()
    ms = [measured("a1", sources=["x"]), measured("a2", sources=["y"]),
          measured("a3", sources=["z"]), measured("b1", sources=["w"])]
    assert evidence.dependency_group(eng, ms[0]) == "ga"
    assert evidence.dependency_group(eng, measured("A12|loud")) == "A12"
    assert evidence.temper_weights(3) == pytest.approx([1, 1 / 2 ** 0.5, 1 / 3 ** 0.5])
    plain = sum(__import__("math").log(eng.likelihood("a", m)) for m in ms)
    tempered = evidence.aggregate_log_likelihood(eng, "a", ms)
    assert abs(tempered) < abs(plain)
    summary = evidence.summary(evidence.assessment(eng, ms))
    assert summary["groups"] == ["ga", "gb"]
    assert summary["group_count"] == 2


def test_evidence_quality_flags_and_missing_stays_missing():
    eng = StubEng()
    times = pd.date_range("2026-01-01", periods=40, freq="h")
    eng.ds.tables["frozen"] = pd.DataFrame({"time": times, "level": [7] * 40})
    eng.ds.sources["src"] = SimpleNamespace(title="Meracia stanica")
    eng.obs_defs["frozen"] = {"question": "Q", "sources": ["src"],
                              "params": {"table": "frozen", "value": "level"}}
    good = measured("frozen", sources=["src"])
    rec = evidence.assess_measurement(eng, good)
    assert "frozen:level" in rec["flags"]
    assert rec["factor"] < 1.0
    assert rec["provenance"] == ["Meracia stanica (src)"]

    missing = measured("frozen", value=None, sources=["src"])
    assert evidence.assess_measurement(eng, missing)["flags"] == ["not_measurable"]
    assert missing.c == 0.5  # missing telemetry never becomes evidence of absence

    # A stub source without a title must not break quality assessment.
    eng.ds.sources["src"] = SimpleNamespace()
    assert "provenance" in evidence.assess_measurement(eng, good)


def test_evidence_value_checks_run_without_time_column():
    """Frozen, duplicate and impossible values must be found in any table."""
    import math

    eng = StubEng()
    eng.obs_defs['flat'] = {'question': 'Q', 'sources': ['src'],
                            'params': {'table': 'flat', 'value': 'level'}}
    eng.obs_defs['dupes'] = {'question': 'Q', 'sources': ['src'],
                             'params': {'table': 'dupes', 'value': 'load'}}
    eng.obs_defs['odd'] = {'question': 'Q', 'sources': ['src'],
                           'params': {'table': 'odd', 'value': 'util_pct'}}
    eng.ds.tables['flat'] = pd.DataFrame({'level': [7] * 40})
    eng.ds.tables['dupes'] = pd.DataFrame({'load': [1, 2] * 20})
    eng.ds.tables['odd'] = pd.DataFrame({'util_pct': [101, 120] * 20})
    eng.ds.sources['src'] = SimpleNamespace(title='Meranie')

    assert 'frozen:level' in evidence.assess_measurement(eng, measured('flat'))['flags']
    assert 'duplicate_rows' in evidence.assess_measurement(eng, measured('dupes'))['flags']
    assert 'implausible:util_pct' in evidence.assess_measurement(eng, measured('odd'))['flags']


def test_dependency_weights_do_not_depend_on_hypothesis():
    """Every hypothesis must weight the same observation first."""
    eng = StubEng()
    eng.expects_map.update({'g1': (0.99, 0.01), 'g2': (0.01, 0.99)})
    eng.obs_defs['g1'] = {'question': 'g1', 'sources': ['x'], 'group': 'g'}
    eng.obs_defs['g2'] = {'question': 'g2', 'sources': ['y'], 'group': 'g'}
    ms = [measured('g1'), measured('g2')]
    weight = 1 / 2 ** 0.5
    # Deterministic tie-break by obs_id: g1 keeps full weight, g2 is tempered.
    expected = {
        'a': math.log(0.99) + weight * math.log(0.01),
        'b': math.log(0.01) + weight * math.log(0.99),
    }
    for h, value in expected.items():
        assert evidence.aggregate_log_likelihood(eng, h, ms) == pytest.approx(value)
    # The old per-hypothesis order would have made g2 strongest for 'a' and
    # g1 strongest for 'b'; both columns must now use the same order.
    assert evidence._observation_strength(eng, ms[0]) == pytest.approx(
        evidence._observation_strength(eng, ms[1]))


def test_coverage_states_guard_and_negative_evidence():
    eng = StubEng()
    assert coverage.classify(0.9, True) == coverage.EXPLAINED
    assert coverage.classify(0.1, True) == coverage.CONTRADICTED
    assert coverage.classify(0.5, True) == coverage.UNEXPLAINED
    assert coverage.classify(0.9, None) == coverage.UNKNOWN

    odd = [measured("odd")]
    assert [x["obs"] for x in coverage.critical_unexplained(eng, odd)] == ["odd"]
    asserted = [measured("b1"), measured("b2")]
    assert coverage.blocks_acceptance(eng, asserted, "a")
    neg = coverage.negative_evidence(eng, [measured("a1", value=False)], "a")
    assert [x["obs"] for x in neg["expected_but_absent"]] == ["a1"]
    assert not neg["expected_but_unmeasurable"]


def test_sensitivity_detects_flip_and_stable_groups():
    eng = StubEng()
    ms = [measured("a1"), measured("a2"), measured("a3"), measured("b1")]
    result = sensitivity.analyse(eng, ms, "a")
    assert result["leader"] == "a"
    assert result["fragile"]
    rows = {row["group"]: row for row in result["groups"]}
    assert rows["ga"]["flip"] and rows["ga"]["new_leader"] == "b"
    assert not rows["gb"]["flip"]
    assert result["influential"][0]["group"] == "ga"
    assert "fragile" in result["summary"]


def test_openworld_phase_is_additive():
    status = {"status": "DIAGNOSED", "missing_data": []}
    assert openworld.phase(status, remaining_sources=2) == openworld.INVESTIGATING
    assert openworld.phase(status) == openworld.VERIFIED
    assert openworld.phase({"status": "DIAGNOSED", "missing_data": [{"source": "x"}]}) == openworld.PROVISIONAL_DIAGNOSIS
    assert openworld.phase({"status": "UNDETERMINED", "missing_data": [{"source": "x"}]}) == openworld.INSUFFICIENT_EVIDENCE
    assert openworld.phase({"status": "UNDETERMINED", "missing_data": []}) == openworld.INCONCLUSIVE
    assert "x" in openworld.next_question({"status": "UNDETERMINED", "missing_data": [{"source": "x"}]}, openworld.INSUFFICIENT_EVIDENCE)


def test_composite_suspicion_vs_claim():
    eng = StubEng()
    ms = [measured("a1", sources=["x"]), measured("a2", sources=["y"]),
          measured("b1", sources=["w"]), measured("b2", sources=["v"])]
    rows = composite.suspicions(eng, ms, "a")
    assert len(rows) == 1 and rows[0]["other"] == "b"
    assert rows[0]["independent"]
    assert len(rows[0]["support"]["b"]) == 2
    assert composite.evaluate(eng, ms, SimpleNamespace(verdict="a"))["claimable"]

    # Same source for both rival observations: still a suspicion, never a claim.
    ms[-1].sources = ["w"]
    rows = composite.suspicions(eng, ms, "a")
    assert rows and not rows[0]["independent"]
    assert not composite.evaluate(eng, ms, SimpleNamespace(verdict="a"))["claimable"]

    # One odd observation cannot create a second-cause suspicion at all.
    assert not composite.suspicions(eng, [measured("odd")], "a")


@pytest.mark.parametrize("identifier,scores,statuses", [
    ("a7", [57, 31, 42, 83, 89],
     ["UNDETERMINED"] * 3 + ["DIAGNOSED"] * 2),
    ("j5", [67, 76, 71, 64], ["UNDETERMINED"] * 4),
    ("b4", [73, 90, 95, 96, 96],
     ["UNDETERMINED"] + ["DIAGNOSED"] * 4),
])
def test_demo_numbers_and_new_report_contract(identifier, scores, statuses):
    from web import api

    data = api.investigate_situation(identifier, step=0)
    got_scores, got_statuses = [], []
    for step in range(data["max_step"] + 1):
        report = api.investigate_situation(identifier, step=step)["report"]
        got_scores.append(round(report["confidence"] * 100))
        got_statuses.append(report["status"])
        for key in ("coverage", "unexplained", "quality", "sensitivity", "composite",
                    "phase", "next_action"):
            assert key in report
    assert got_scores == scores
    assert got_statuses == statuses
