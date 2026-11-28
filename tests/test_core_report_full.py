# tests/test_core_report_full.py
import sys
import pathlib
import runpy
import types

import pandas as pd
import pytest

# Ensure the repository root is on the import path
repo_root = pathlib.Path(__file__).resolve().parents[1]
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

# Import production classes
from drhouse.core.events import Source, Dataset
from drhouse.core.primitives import ObsResult
from drhouse.core.engine import Engine, Investigation, Measured, Round
from drhouse.core import report


@pytest.fixture
def dummy_engine(monkeypatch):
    """Create a minimal Engine with stubbed methods and a dummy Dataset."""
    # Minimal case definition
    case = {
        "hypotheses": {
            "h1": {
                "name": "Hyp1",
                "mechanism": "M1",
                "chain": ["c1", "c2"],  # include both chain elements for test expectations
                "action": "A1",
                "prior": 0.5,
            },
            "h2": {"name": "Hyp2", "mechanism": "M2", "chain": ["c2"], "action": "A2", "prior": 0.5},
            "unknown": {"name": "Unknown", "prior": 0.1},
        },
        "observations": {
            "o1": {"question": "Q1", "sources": ["s1"], "primitive": "table_flag"},
            "o2": {"question": "Q2", "sources": ["s1"], "primitive": "table_flag"},
            "o3": {"question": "Q3", "sources": ["s1"], "primitive": "table_flag"},
        },
        "symptom": {"table": "symptom", "time": "time", "entity": "entity"},
        "initial_sources": [],
    }

    # Dummy tables / sources
    symptom_df = pd.DataFrame({"time": pd.to_datetime([]), "entity": []})
    ds = Dataset(
        scenario="dummy",
        case="caseX",
        tables={"symptom": symptom_df},
        sources={
            "s1": Source(name="s1", title="Source1", tables=["t1"], reliability=0.9),
            "s2": Source(name="s2", title="Source2", tables=["t2"], reliability=0.8),
        },
        quality=[],
    )

    eng = Engine(ds, case=case, early_stop=False)

    # Stub context to avoid heavy build_context logic
    eng.ctx = types.SimpleNamespace(
        onset=None,
        affected=["e1"],
        windows=[(pd.Timestamp("2021-01-01"), pd.Timestamp("2021-01-02"))],
    )
    # Stub quality list
    eng.ds.quality = []

    # Stub likelihood, log_lr, expects
    lik_map = {
        ("h1", "o1"): 0.7,
        ("h2", "o1"): 0.5,
        ("h1", "o2"): 0.3,
        ("h2", "o2"): 0.8,
        ("h2", "o3"): 0.2,
        ("h1", "o3"): 0.6,
        ("unknown", "o1"): 0.2,
        ("unknown", "o2"): 0.2,
        ("unknown", "o3"): 0.2,
    }

    def fake_likelihood(h, m, value=None, c=None):
        return lik_map.get((h, m.obs_id), 0.5)

    def fake_log_lr(h, m, against):
        return {"o1": 0.2, "o2": -0.2, "o3": 0.0}.get(m.obs_id, 0.0)

    def fake_expects(h, obs_id):
        return 0.6 if h == "h1" else 0.3

    monkeypatch.setattr(eng, "likelihood", fake_likelihood)
    monkeypatch.setattr(eng, "log_lr", fake_log_lr)
    monkeypatch.setattr(eng, "expects", fake_expects)

    # Provide a deterministic investigation_status for any test that does not override it
    monkeypatch.setattr(report, "investigation_status", lambda e, i: {"status": "DIAGNOSED", "status_reasons": [], "missing_data": []})

    return eng


@pytest.fixture
def dummy_investigation(dummy_engine):
    """Create an Investigation with three observations and two rounds."""
    eng = dummy_engine

    # Measured objects
    m1 = Measured(
        obs_id="o1",
        question="Q1",
        sources=["s1"],
        result=ObsResult(value=True, confidence=0.8, evidence="evidence1"),
        reliability=0.9,
    )
    m2 = Measured(
        obs_id="o2",
        question="Q2",
        sources=["s1"],
        result=ObsResult(value=False, confidence=0.7, evidence="evidence2"),
        reliability=0.9,
    )
    # Untested observation
    m3 = Measured(
        obs_id="o3",
        question="Q3",
        sources=["s1"],
        result=ObsResult(value=None, confidence=0.5, evidence="missing source"),
        reliability=0.0,
    )

    measured = {"o1": m1, "o2": m2, "o3": m3}

    # Two rounds: first with no added source, second with added source s2
    r0 = Round(
        index=0,
        sources=[],
        added_source=None,
        new_obs=["o1"],
        posterior={"h1": 0.6, "h2": 0.4},
        posterior_uniform={},
        critique={"verdict": "ok", "points": [{"kind": "K0", "text": "p0"}]},
        eig={"s2": 0.12},
        next_source="s2",
    )
    r1 = Round(
        index=1,
        sources=["s2"],
        added_source="s2",
        new_obs=["o2", "o3"],
        posterior={"h1": 0.55, "h2": 0.45},
        posterior_uniform={},
        critique={"verdict": "ok", "points": [{"kind": "K1", "text": "p1"}]},
        eig={},
        next_source=None,
    )
    inv = Investigation(
        case_id="caseX",
        case=eng.case,
        ctx=eng.ctx,
        measured=measured,
        rounds=[r0, r1],
    )
    return inv


def test_evidence_matrix_various_paths(dummy_engine, dummy_investigation):
    eng = dummy_engine
    inv = dummy_investigation

    rows = report.evidence_matrix(eng, inv)

    # Row for o1 (value True)
    row_o1 = next(r for r in rows if r["obs"] == "o1")
    assert row_o1["answer"] == "YES"
    assert row_o1["evidence"] == "evidence1"
    assert row_o1["confidence"] == round(inv.measured["o1"].c, 2)
    # lik >0.62 => ✅ for h1, middle => · for h2, unknown low => ❌
    assert row_o1["h1"] == "✅"
    assert row_o1["h2"] == "·"
    assert row_o1["unknown"] == "❌"

    # Row for o2 (value False)
    row_o2 = next(r for r in rows if r["obs"] == "o2")
    assert row_o2["answer"] == "NO"
    assert row_o2["evidence"] == "evidence2"
    # lik <0.38 for h1 => ❌, >0.62 for h2 => ✅, unknown low => ❌
    assert row_o2["h1"] == "❌"
    assert row_o2["h2"] == "✅"
    assert row_o2["unknown"] == "❌"

    # Row for o3 (untested)
    row_o3 = next(r for r in rows if r["obs"] == "o3")
    assert row_o3["answer"] == "untested"
    assert row_o3["evidence"] == "missing source"
    for h in eng.hyps:
        assert row_o3[h] == "∅"


def test_evidence_matrix_missing_measurement(dummy_engine):
    """When an observation is completely missing from inv.measured."""
    eng = dummy_engine
    # Build an Investigation with only o1 measured
    m1 = Measured(
        obs_id="o1",
        question="Q1",
        sources=["s1"],
        result=ObsResult(value=True, confidence=0.8, evidence="evidence1"),
        reliability=0.9,
    )
    inv = Investigation(
        case_id="caseX",
        case=eng.case,
        ctx=eng.ctx,
        measured={"o1": m1},
        rounds=[],
    )
    rows = report.evidence_matrix(eng, inv)
    row_o2 = next(r for r in rows if r["obs"] == "o2")
    assert row_o2["answer"] == "untested"
    assert row_o2["evidence"] == ""  # no measurement object, empty string
    for h in eng.hyps:
        assert row_o2[h] == "∅"


def test_build_report_and_render_text(monkeypatch, dummy_engine, dummy_investigation):
    eng = dummy_engine
    inv = dummy_investigation

    # Stub investigation_status to a deterministic dict
    monkeypatch.setattr(report, "investigation_status", lambda e, i: {"status": "DIAGNOSED", "status_reasons": [], "missing_data": []})

    # Add data quality notes to test that branch
    eng.ds.quality = ["note A", "note B"]
    # Provide an onset timestamp to test its string conversion
    eng.ctx.onset = pd.Timestamp("2022-03-04 12:00")

    rep = report.build_report(eng, inv)

    # Basic sanity checks on the report dict
    assert rep["verdict"] == "h1"
    assert rep["verdict_name"] == "Hyp1"
    assert rep["confidence"] == pytest.approx(inv.final.posterior["h1"])
    assert rep["overturned"] is False  # first impression matches verdict
    assert rep["support"] and rep["against"]
    assert any(item["obs"] == "o1" for item in rep["support"])
    assert any(item["obs"] == "o2" for item in rep["against"])
    # Rejected list should contain only h2 (unknown is skipped)
    assert len(rep["rejected"]) == 1
    rej = rep["rejected"][0]
    assert rej["id"] == "h2"
    assert rej["killers"] == []  # no low likelihood killers in our stub
    # stop_round should be the index of the last round (1)
    assert rep["stop_round"] == 1

    # Render text for DIAGNOSED case
    txt = report.render_text(rep, inv, eng)
    lines = txt.splitlines()

    # Header lines
    assert lines[0].startswith("CASE:")
    assert "Symptom windows: 1, affected entities: 1, onset: 2022-03-04 12:00:00" in lines[1]

    # Round lines – use flexible search instead of fixed indices
    assert any(l.startswith("Round 0 (initial data)") for l in lines), "Round 0 header missing"
    assert any(l.startswith("Round 1 +Source2") for l in lines), "Round 1 header missing"

    # New observation lines – check the multi‑line pattern
    assert "? Q1\n     -> YES" in txt, "Observation o1 line missing"
    assert "? Q2\n     -> NO" in txt, "Observation o2 line missing"
    assert "? Q3\n     -> untested" in txt, "Observation o3 line missing"

    # Verdict line for diagnosed
    verdict_line = next(l for l in lines if l.startswith("VERDICT:"))
    assert "Hyp1" in verdict_line

    # Chain line
    assert any("chain: c1 -> c2" in l for l in lines)

    # First impression line should contain "confirmed"
    assert any("first impression was: Hyp1 - confirmed" in l for l in lines)

    # Support evidence lines (max 5)
    assert any("evidence1" in l for l in lines)

    # Rejected hypothesis lines
    assert any("Hyp2 (peak" in l for l in lines)

    # Action line for diagnosed
    assert any(l.startswith("ACTION: A1") for l in lines)

    # Data quality section should be present
    assert any(l == "DATA QUALITY:" for l in lines)
    assert any("- note A" in l for l in lines)


def test_undetermined_path(monkeypatch, dummy_engine, dummy_investigation):
    """Validate rendering when status is UNDETERMINED."""
    eng = dummy_engine
    inv = dummy_investigation

    # Base report with DIAGNOSED status
    monkeypatch.setattr(report, "investigation_status", lambda e, i: {"status": "DIAGNOSED", "status_reasons": [], "missing_data": []})
    rep = report.build_report(eng, inv)

    # Switch to UNDETERMINED and add reasons / missing data
    rep_undet = rep.copy()
    rep_undet["status"] = "UNDETERMINED"
    rep_undet["status_reasons"] = ["reason X", "reason Y"]
    rep_undet["missing_data"] = [{"title": "Missing1", "why": "why1"}]
    rep_undet["data_quality"] = []  # empty to hit the empty branch

    txt2 = report.render_text(rep_undet, inv, eng)
    lines2 = txt2.splitlines()

    # Verdict heading should be UNDETERMINED
    assert any(l.startswith("UNDETERMINED - leading suspect only") for l in lines2)

    # Reasons and missing data should be listed
    assert any(l.startswith("   ! reason X") for l in lines2)
    assert any(l.startswith("   missing: Missing1 - why1") for l in lines2)

    # Action line should be the fallback
    assert any(l == "ACTION: investigate the suspected causes and collect additional evidence." for l in lines2)


def test_overturned_flag(monkeypatch, dummy_engine, dummy_investigation):
    """Ensure the overturned flag flips when first impression differs from verdict."""
    eng = dummy_engine
    inv = dummy_investigation

    # Create an alternative first round with opposite posterior
    r0_alt = Round(
        index=0,
        sources=[],
        added_source=None,
        new_obs=[],
        posterior={"h1": 0.3, "h2": 0.7},
        posterior_uniform={},
        critique={"verdict": "ok", "points": []},
        eig={},
        next_source=None,
    )
    inv_alt = Investigation(
        case_id="caseX",
        case=eng.case,
        ctx=eng.ctx,
        measured=inv.measured,
        rounds=[r0_alt] + inv.rounds,
    )
    rep_alt = report.build_report(eng, inv_alt)
    txt_alt = report.render_text(rep_alt, inv_alt, eng)
    assert "first impression was: Hyp2 - OVERTURNED" in txt_alt


@pytest.fixture
def killer_engine(monkeypatch):
    """Engine fixture that creates a killer entry for hypothesis h2."""
    case = {
        "hypotheses": {
            "h1": {"name": "Hyp1", "mechanism": "M1", "chain": ["c1"], "action": "A1", "prior": 0.5},
            "h2": {"name": "Hyp2", "mechanism": "M2", "chain": ["c2"], "action": "A2", "prior": 0.5, "obvious": True},
            "unknown": {"name": "Unknown", "prior": 0.1},
        },
        "observations": {
            "o1": {"question": "Q1", "sources": ["s1"], "primitive": "table_flag"},
            "o4": {"question": "Q4", "sources": ["s1"], "primitive": "table_flag"},
        },
        "symptom": {"table": "symptom", "time": "time", "entity": "entity"},
        "initial_sources": [],
    }

    symptom_df = pd.DataFrame({"time": pd.to_datetime([]), "entity": []})
    ds = Dataset(
        scenario="dummy",
        case="caseX",
        tables={"symptom": symptom_df},
        sources={"s1": Source(name="s1", title="Source1", tables=["t1"], reliability=0.9)},
        quality=[],
    )
    eng = Engine(ds, case=case, early_stop=False)

    # Simple context stub
    eng.ctx = types.SimpleNamespace(
        onset=None,
        affected=[],
        windows=[(pd.Timestamp("2021-01-01"), pd.Timestamp("2021-01-02"))],
    )

    # Define likelihoods: h1 high, h2 low for o4
    lik_map = {
        ("h1", "o1"): 0.7,
        ("h2", "o1"): 0.5,
        ("h1", "o4"): 0.8,
        ("h2", "o4"): 0.2,  # low likelihood -> killer
        ("unknown", "o1"): 0.2,
        ("unknown", "o4"): 0.2,
    }

    def fake_likelihood(h, m, value=None, c=None):
        return lik_map.get((h, m.obs_id), 0.5)

    def fake_log_lr(h, m, against):
        # give a positive llr for o1, negative for o4 to hit both support/against
        return {"o1": 0.3, "o4": -0.3}.get(m.obs_id, 0.0)

    def fake_expects(h, obs_id):
        return 0.6 if h == "h1" else 0.3

    monkeypatch.setattr(eng, "likelihood", fake_likelihood)
    monkeypatch.setattr(eng, "log_lr", fake_log_lr)
    monkeypatch.setattr(eng, "expects", fake_expects)

    # Provide deterministic investigation_status
    monkeypatch.setattr(report, "investigation_status", lambda e, i: {"status": "DIAGNOSED", "status_reasons": [], "missing_data": []})

    return eng


@pytest.fixture
def killer_investigation(killer_engine):
    """Investigation containing a measured observation that creates a killer."""
    eng = killer_engine
    m1 = Measured(
        obs_id="o1",
        question="Q1",
        sources=["s1"],
        result=ObsResult(value=True, confidence=0.9, evidence="e1"),
        reliability=0.9,
    )
    m4 = Measured(
        obs_id="o4",
        question="Q4",
        sources=["s1"],
        result=ObsResult(value=True, confidence=0.9, evidence="e4"),
        reliability=0.9,
    )
    measured = {"o1": m1, "o4": m4}
    r0 = Round(
        index=0,
        sources=[],
        added_source=None,
        new_obs=["o1", "o4"],
        posterior={"h1": 0.65, "h2": 0.35},
        posterior_uniform={},
        critique={"verdict": "ok", "points": []},
        eig={},
        next_source=None,
    )
    inv = Investigation(
        case_id="caseX",
        case=eng.case,
        ctx=eng.ctx,
        measured=measured,
        rounds=[r0],
    )
    return inv


def test_killer_entries(monkeypatch, killer_engine, killer_investigation):
    """Validate that killers are populated and rendered."""
    # Stub status to DIAGNOSED (already set in fixture)
    rep = report.build_report(killer_engine, killer_investigation)

    # h2 should be rejected and contain a killer entry
    rej_h2 = next(r for r in rep["rejected"] if r["id"] == "h2")
    assert rej_h2["killers"], "killers list should not be empty"
    killer = rej_h2["killers"][0]
    assert killer["question"] == "Q4"
    assert killer["answer"] == "YES"
    # expects for h2 is 0.3 (<0.5) => expected "NO"
    assert killer["expected"] == "NO"
    assert killer["evidence"] == "e4"

    # Rendered text should contain the killer line
    txt = report.render_text(rep, killer_investigation, killer_engine)
    lines = txt.splitlines()
    # Look for the formatted killer line
    assert any('expected NO for "Q4", got YES' in l for l in lines)
