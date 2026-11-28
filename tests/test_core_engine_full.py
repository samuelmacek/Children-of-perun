import sys
import pathlib
import math
import runpy
import importlib
import pytest

# Ensure the repository root is on the import path so that `drhouse` can be imported.
repo_root = pathlib.Path(__file__).parent.parent
sys.path.append(str(repo_root))

# Import the module under test after the path adjustment.
engine = importlib.import_module("drhouse.core.engine")
primitives = importlib.import_module("drhouse.core.primitives")
events = importlib.import_module("drhouse.core.events")


# ---------- Helpers ----------
class DummySource:
    def __init__(self, reliability: float):
        self.reliability = reliability


class DummyDataset(events.Dataset):
    """A minimal Dataset subclass that satisfies Engine's expectations."""
    def __init__(self, case: str, sources: dict, meta: dict | None = None):
        # Provide empty tables and quality; meta must contain alert_time/end_time for alert_from_meta.
        if meta is None:
            meta = {"alert_time": "2026-01-01 00:00:00", "end_time": "2026-01-01 01:00:00"}
        super().__init__(scenario="test", case=case, tables={}, sources=sources, meta=meta)


# ---------- Fixtures ----------
@pytest.fixture
def tmp_kb_dir(tmp_path, monkeypatch):
    """Create a temporary KB directory with yaml files and patch engine.KB_DIR."""
    kb_dir = tmp_path / "kb"
    kb_dir.mkdir()
    (kb_dir / "telco.yaml").write_text(
        """cases:
  c1:
    id: c1
    symptom:
      alert_from_meta: true
""", encoding='utf-8'
    )
    (kb_dir / "other.yaml").write_text(
        """cases:
  c2:
    id: c2
    symptom:
      alert_from_meta: true
""", encoding='utf-8'
    )
    monkeypatch.setattr(engine, "KB_DIR", kb_dir)
    return kb_dir


@pytest.fixture
def dummy_primitives(monkeypatch):
    """Patch PRIMITIVES with deterministic primitives and stub build_context."""
    # Primitive that always succeeds
    def good_primitive(ctx, **params):
        return primitives.ObsResult(True, 0.9, "ok")

    # Primitive that raises
    def bad_primitive(ctx, **params):
        raise RuntimeError("boom")

    monkeypatch.setattr(engine, "PRIMITIVES", {"good": good_primitive, "bad": bad_primitive})
    # Stub build_context to a simple dict (Engine never inspects its contents in these tests)
    monkeypatch.setattr(engine, "build_context", lambda ds, case: {"dummy": True})
    return engine.PRIMITIVES


# ---------- Tests ----------
def test_load_kb(tmp_kb_dir):
    kb = engine.load_kb("telco")
    assert isinstance(kb, dict)
    assert "cases" in kb
    assert kb["cases"]["c1"]["id"] == "c1"


def test_find_case_success(tmp_kb_dir):
    case = engine.find_case("c2")
    assert case["id"] == "c2"


def test_find_case_keyerror(tmp_kb_dir):
    with pytest.raises(KeyError) as exc:
        engine.find_case("nonexistent")
    assert "nonexistent" in str(exc.value)


def test_measured_c_none():
    m = engine.Measured(
        obs_id="o1",
        question="q?",
        sources=["s1"],
        result=primitives.ObsResult(value=None, confidence=0.7, evidence="missing"),
        reliability=0.8,
    )
    assert m.c == 0.5


def test_measured_c_computed():
    m = engine.Measured(
        obs_id="o1",
        question="q?",
        sources=["s1"],
        result=primitives.ObsResult(value=True, confidence=0.9, evidence="ok"),
        reliability=0.6,
    )
    # Expected: 0.5 + (0.9-0.5)*0.6 = 0.74, clipped between 0.5 and 0.99
    assert math.isclose(m.c, 0.74)


def test_investigation_properties_and_stop_round():
    dummy_ctx = {}
    measured = {}
    r1 = engine.Round(0, [], None, [], {}, {}, {}, None)
    r2 = engine.Round(1, [], None, [], {}, {}, {"accept": True}, None)
    inv = engine.Investigation("cid", {}, dummy_ctx, measured, [r1, r2])
    assert inv.final is r2
    r2.posterior = {"h1": 0.2, "h2": 0.8}
    assert inv.verdict == "h2"
    assert inv.stop_round() == 1
    inv_no_accept = engine.Investigation("cid", {}, dummy_ctx, measured, [r1])
    assert inv_no_accept.stop_round() == 0


def test_engine_measure_missing_source(dummy_primitives):
    ds = DummyDataset("caseX", sources={})
    eng = engine.Engine(
        ds,
        case={"hypotheses": {}, "observations": {"obs1": {"question": "Q", "sources": ["s_missing"], "primitive": "good"}}},
    )
    measured = eng.measure("obs1")
    assert measured.result.value is None
    assert "not available" in measured.result.evidence
    # caching
    assert eng.measure("obs1") is measured


def test_engine_measure_primitive_exception(dummy_primitives):
    ds = DummyDataset("caseX", sources={"src": DummySource(0.9)})
    eng = engine.Engine(
        ds,
        case={"hypotheses": {}, "observations": {"obs2": {"question": "Q2", "sources": ["src"], "primitive": "bad"}}},
    )
    measured = eng.measure("obs2")
    assert measured.result.value is None
    assert "RuntimeError" in measured.result.evidence
    # caching
    assert eng.measure("obs2") is measured


def test_engine_reliability_and_expects():
    ds = DummyDataset(
        "caseX",
        sources={"a": DummySource(0.8), "b": DummySource(0.6)},
    )
    case = {
        "hypotheses": {"h1": {"prior": 0.5, "expects": {"obs": 0.9}}},
        "observations": {},
        "symptom": {"alert_from_meta": True},
    }
    eng = engine.Engine(ds, case=case)
    assert eng.reliability(["a", "b"]) == 0.6
    assert eng.reliability(["unknown"]) == 0.0
    assert eng.expects("h1", "obs") == 0.9
    assert eng.expects("h1", "unknown") == 0.5
    eng.hyps["h1"]["expects"]["obs"] = 0.01
    assert eng.expects("h1", "obs") == engine.P_CLIP[0]


def test_engine_likelihood_branches():
    ds = DummyDataset("caseX", sources={"src": DummySource(0.9)})
    case = {
        "hypotheses": {"h": {"prior": 0.5, "expects": {"o": 0.7}}},
        "observations": {"o": {"question": "Q", "sources": ["src"], "primitive": "good"}},
        "symptom": {"alert_from_meta": True},
    }
    eng = engine.Engine(ds, case=case)
    m = engine.Measured("o", "Q", ["src"], primitives.ObsResult(True, 0.8, ""), reliability=0.9)
    m_none = engine.Measured("o", "Q", ["src"], primitives.ObsResult(None, 0.8, ""), reliability=0.9)
    assert eng.likelihood("h", m_none, value=None) == 1.0

    lik = eng.likelihood("h", m, value=True)
    p = eng.expects("h", "o")
    c = m.c
    expected = c * p + (1 - c) * (1 - p)
    assert math.isclose(lik, expected)

    lik_false = eng.likelihood("h", m, value=False)
    assert math.isclose(lik_false, 1 - expected)

    lik_override = eng.likelihood("h", m, value=True, c=0.5)
    expected_override = 0.5 * p + (1 - 0.5) * (1 - p)
    assert math.isclose(lik_override, expected_override)


def test_engine_posterior_and_log_lr():
    ds = DummyDataset("caseX", sources={"src": DummySource(0.9)})
    case = {
        "hypotheses": {
            "h1": {"prior": 0.6, "expects": {}},
            "h2": {"prior": 0.4, "expects": {}},
        },
        "observations": {},
        "symptom": {"alert_from_meta": True},
    }
    eng = engine.Engine(ds, case=case)

    post = eng.posterior([])
    total = 0.6 + 0.4
    assert math.isclose(post["h1"], 0.6 / total)
    assert math.isclose(post["h2"], 0.4 / total)

    post_u = eng.posterior([], uniform=True)
    assert post_u["h1"] == post_u["h2"] == 0.5

    m = engine.Measured("o", "Q", [], primitives.ObsResult(True, 0.5, ""), reliability=1.0)
    llr = eng.log_lr("h1", m, {"h1": 1.0})
    assert llr == 0.0

    against = {"h1": 0.7, "h2": 0.3}
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(eng, "likelihood", lambda h, m, value=None, c=None: 0.8 if h == "h1" else 0.2)
    llr2 = eng.log_lr("h1", m, against)
    assert math.isclose(llr2, math.log(0.8 / 0.2))
    monkeypatch.undo()


def test_entropy_and_source_weight():
    assert engine.entropy({"a": 0.0, "b": 0.0}) == 0.0
    p = {"a": 0.5, "b": 0.5}
    expected = -sum(v * math.log2(v) for v in p.values())
    assert math.isclose(engine.entropy(p), expected)
    eng = engine.Engine(DummyDataset("c", {}), case={"hypotheses": {}, "observations": {}, "symptom": {"alert_from_meta": True}})
    assert eng._source_weight("any", {}) == 1.0


def test_expected_info_gain_branches(monkeypatch):
    ds = DummyDataset("caseX", sources={"src": DummySource(0.9)})
    case = {"hypotheses": {"h": {"prior": 1.0, "expects": {}}}, "observations": {}, "symptom": {"alert_from_meta": True}}
    eng = engine.Engine(ds, case=case)

    assert eng.expected_info_gain({"h": 1.0}, [], [], "src") == 0.0

    cur_zero = {"h1": 0.0, "h2": 0.0}
    monkeypatch.setattr(eng, "expects", lambda h, o: 0.5)
    assert eng.expected_info_gain(cur_zero, [], ["o1"], "src") == 0.0

    many_obs = [f"o{i}" for i in range(9)]
    sentinel = 1.2345
    monkeypatch.setattr(eng, "_eig_sampled", lambda cur, obs, c0, h0, n=150: sentinel)
    result = eng.expected_info_gain({"h": 1.0}, [], many_obs, "src")
    assert result == sentinel


def test_eig_sampled_direct_execution():
    ds = DummyDataset("caseX", sources={"src": DummySource(0.9)})
    case = {"hypotheses": {"h1": {"prior": 0.5}, "h2": {"prior": 0.5}}, "observations": {}, "symptom": {"alert_from_meta": True}}
    eng = engine.Engine(ds, case=case)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(eng, "expects", lambda h, o: 0.6)

    current = {"h1": 0.5, "h2": 0.5}
    new_obs = ["o1", "o2"]
    c0 = 0.9
    h0 = engine.entropy(current)

    eig = eng._eig_sampled(current, new_obs, c0, h0, n=30)  # small n for speed
    assert isinstance(eig, float)
    assert 0.0 <= eig <= h0
    monkeypatch.undo()


def test_obs_for_sources():
    ds = DummyDataset("caseX", sources={})
    case = {
        "hypotheses": {},
        "observations": {
            "obs_a": {"question": "Qa", "sources": ["s1"], "primitive": "good"},
            "obs_b": {"question": "Qb", "sources": ["s1", "s2"], "primitive": "good"},
            "obs_c": {"question": "Qc", "sources": [], "primitive": "good"},
        },
        "symptom": {"alert_from_meta": True},
    }
    eng = engine.Engine(ds, case=case)
    assert set(eng.obs_for_sources({"s1"})) == {"obs_a", "obs_c"}
    assert set(eng.obs_for_sources({"s1", "s2"})) == {"obs_a", "obs_b", "obs_c"}
    assert eng.obs_for_sources(set()) == ["obs_c"]


def test_early_stop_true_and_false(monkeypatch):
    src1 = events.Source(name="s1", title="S1", tables=["t1"], reliability=0.9)
    src2 = events.Source(name="s2", title="S2", tables=["t2"], reliability=0.9)
    ds = DummyDataset("caseX", sources={"s1": src1, "s2": src2})

    base_case = {
        "hypotheses": {"lead": {"prior": 1.0, "expects": {"obs1": 0.9, "obs2": 0.5}}},
        "observations": {
            "obs1": {"question": "Q1", "sources": ["s1"], "primitive": "good"},
            "obs2": {"question": "Q2", "sources": ["s2"], "primitive": "good"},
        },
        "initial_sources": ["s1"],
        "symptom": {"alert_from_meta": True},
    }

    good = lambda ctx, **p: primitives.ObsResult(True, 0.9, "")
    monkeypatch.setattr(engine, "PRIMITIVES", {"good": good})
    monkeypatch.setattr(engine, "build_context", lambda ds, case: {})

    def critique_accept(engine_self, post, post_u, measured, available, eig):
        return {"accept": True, "leader": "lead"}

    monkeypatch.setattr("drhouse.core.house.critique", critique_accept, raising=False)

    case1 = dict(base_case)
    eng1 = engine.Engine(ds, case=case1, early_stop=True)
    inv1 = eng1.run()
    assert inv1.early_stopped is True
    assert len(inv1.rounds) == 1
    assert inv1.rounds[0].added_source is None

    case2 = dict(base_case)
    case2["hypotheses"]["lead"]["expects"]["obs2"] = 0.85
    eng2 = engine.Engine(ds, case=case2, early_stop=True)
    inv2 = eng2.run()
    assert inv2.early_stopped is False
    assert len(inv2.rounds) == 2
    assert inv2.rounds[1].added_source == "s2"


def test_investigate_entrypoint(monkeypatch):
    sentinel = object()

    class DummyEngine:
        def __init__(self, ds):
            self.ds = ds

        def run(self):
            return sentinel

    monkeypatch.setattr(engine, "Engine", DummyEngine)
    ds = DummyDataset("caseX", sources={})
    result = engine.investigate(ds)
    assert result is sentinel


def test_main_entrypoint(monkeypatch, tmp_path):
    """Run the module as a script and ensure it executes without error."""
    sentinel = "sentinel"
    monkeypatch.setattr(engine, "investigate", lambda ds: sentinel)

    dummy_ds_path = tmp_path / "dummy_ds.json"
    dummy_ds_path.write_text('{"case": "c1", "sources": {}}', encoding='utf-8')

    sys_argv = ["drhouse.core.engine", str(dummy_ds_path)]
    monkeypatch.setattr(sys, "argv", sys_argv)

    mod = runpy.run_module("drhouse.core.engine", run_name="__main__")
    assert "Engine" in mod
    assert "investigate" in mod
