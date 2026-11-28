import runpy
import pytest
from drhouse.core import house, status
from drhouse.core.primitives import ObsResult
from drhouse.core.events import Dataset, Source


# --------------------------------------------------------------------------- #
# Helper classes (same as original test suite)
# --------------------------------------------------------------------------- #
class DummyMeasured:
    def __init__(self, obs_id, question, value, confidence=1.0, c=0.6):
        self.obs_id = obs_id
        self.question = question
        self.result = ObsResult(value, confidence, "")
        self._c = c

    @property
    def c(self):
        return self._c


class DummyEngine:
    def __init__(self, hyps, obs_defs, ds, expects_map=None):
        self.hyps = hyps
        self.obs_defs = obs_defs
        self.ds = ds
        self._expects_map = expects_map or {}

    def expects(self, h, obs_id):
        return self._expects_map.get(
            (h, obs_id),
            self.hyps[h].get("expects", {}).get(obs_id, 0.5),
        )


def dummy_dataset(source_titles):
    srcs = {
        k: Source(name=k, title=v, tables=[])
        for k, v in source_titles.items()
    }
    return Dataset(scenario="test", case="case", tables={}, sources=srcs)


def test_yn():
    assert house._yn(0.5) == "YES"
    assert house._yn(0.49) == "NO"
    assert house._yn(1.0) == "YES"
    assert house._yn(0.0) == "NO"


def test_critique_base_rate_and_obvious(monkeypatch):
    hyps = {
        "A": {"name": "Alpha", "prior": 0.6, "obvious": True},
        "B": {"name": "Beta", "prior": 0.4},
    }
    ds = dummy_dataset({"src": "Source X"})
    eng = DummyEngine(hyps, {}, ds)

    monkeypatch.setattr(house, "measured_support", lambda e, h, m: False)

    post = {"A": 0.7, "B": 0.3}
    post_u = {"A": 0.2, "B": 0.8}
    measured = []
    available = set()
    eig = {}

    monkeypatch.setattr(
        status,
        "evaluate_status",
        lambda eng, post, measured_map, available, post_u=None: {
            "status": "DIAGNOSED",
            "status_reasons": [],
            "missing_data": [],
            "raw_margin": None,
            "flip_margin": None,
        },
    )

    out = house.critique(eng, post, post_u, measured, available, eig)
    kinds = [p["kind"] for p in out["points"]]
    assert kinds.count("bias") == 2
    texts = " ".join(p["text"] for p in out["points"])
    assert "Alpha" in texts and "Beta" in texts
    assert out["accept"] is True
    assert "Fine." in out["verdict"]


def test_critique_rival_explains_better(monkeypatch):
    hyps = {
        "A": {"name": "Alpha", "prior": 0.5},
        "B": {"name": "Beta", "prior": 0.5},
    }
    ds = dummy_dataset({})
    eng = DummyEngine(hyps, {}, ds)

    measured = [DummyMeasured("obs1", "Q1", True, confidence=1.0, c=0.9)]
    eng._expects_map = {("A", "obs1"): 0.1, ("B", "obs1"): 0.9}

    post = {"A": 0.6, "B": 0.4}
    post_u = {"A": 0.5, "B": 0.5}
    available = set()
    eig = {}

    monkeypatch.setattr(
        status,
        "evaluate_status",
        lambda eng, post, measured_map, available, post_u=None: {
            "status": "PENDING",
            "status_reasons": [],
            "missing_data": [],
            "raw_margin": None,
            "flip_margin": None,
        },
    )

    out = house.critique(eng, post, post_u, measured, available, eig)
    rival_points = [p for p in out["points"] if p["kind"] == "rival"]
    assert len(rival_points) == 1
    assert "Beta" in rival_points[0]["text"]
    assert out["accept"] is False
    assert "does not hold up yet" in out["verdict"]


def test_critique_untested_predictions_and_contradictions(monkeypatch):
    hyps = {
        "A": {"name": "Alpha", "prior": 0.7},
        "B": {"name": "Beta", "prior": 0.3},
    }
    obs_defs = {
        "obs_missing": {
            "sources": ["src_missing"],
            "question": "Missing source question",
        },
        "obs_contra": {
            "sources": ["src_ok"],
            "question": "Contradiction question",
        },
    }
    ds = dummy_dataset({"src_ok": "OK Source", "src_missing": "Missing Source"})
    eng = DummyEngine(hyps, obs_defs, ds)

    measured = [
        DummyMeasured("obs_contra", "Q2", True, confidence=1.0, c=0.9),
        DummyMeasured("obs_missing", "Q3", None, confidence=0.5, c=0.5),
    ]
    eng._expects_map = {
        ("A", "obs_contra"): 0.1,
        ("B", "obs_contra"): 0.2,
        ("A", "obs_missing"): 0.9,
        ("B", "obs_missing"): 0.2,
    }

    post = {"A": 0.6, "B": 0.4}
    post_u = {"A": 0.6, "B": 0.4}
    available = set()
    eig = {}

    monkeypatch.setattr(
        status,
        "evaluate_status",
        lambda eng, post, measured_map, available, post_u=None: {
            "status": "PENDING",
            "status_reasons": [],
            "missing_data": [],
            "raw_margin": None,
            "flip_margin": None,
        },
    )

    out = house.critique(eng, post, post_u, measured, available, eig)

    untested = [p for p in out["points"] if p["kind"] == "untested"]
    assert len(untested) == 1
    assert "Missing Source" in untested[0]["text"]

    contr = [p for p in out["points"] if p["kind"] == "contradiction"]
    assert len(contr) == 1
    assert "1 strong contradiction" in contr[0]["text"]

    assert "We are not done until the leader's predictions are tested." in out["verdict"]


def test_measured_support_true_and_false():
    hyps = {"A": {"name": "Alpha"}, "B": {"name": "Beta"}}
    ds = dummy_dataset({})
    eng = DummyEngine(hyps, {}, ds)

    # advantage > 0.25 -> True
    measured_true = [DummyMeasured("obs1", "Q1", True, confidence=1.0, c=0.9)]
    eng._expects_map = {("A", "obs1"): 0.9, ("B", "obs1"): 0.4}
    assert house.measured_support(eng, "A", measured_true) is True

    # advantage not enough -> False
    measured_false = [DummyMeasured("obs2", "Q2", True, confidence=1.0, c=0.9)]
    eng._expects_map = {("A", "obs2"): 0.55, ("B", "obs2"): 0.5}
    assert house.measured_support(eng, "A", measured_false) is False

    # no others -> False
    measured_no_others = [DummyMeasured("obs3", "Q3", True, confidence=1.0, c=0.9)]
    eng.hyps = {"A": {"name": "Alpha"}}
    eng._expects_map = {("A", "obs3"): 0.9}
    assert house.measured_support(eng, "A", measured_no_others) is False

    # result.value None -> False
    measured_none = [DummyMeasured("obs4", "Q4", None, confidence=0.5, c=0.5)]
    eng.hyps = {"A": {"name": "Alpha"}, "B": {"name": "Beta"}}
    eng._expects_map = {("A", "obs4"): 0.9, ("B", "obs4"): 0.1}
    assert house.measured_support(eng, "A", measured_none) is False


def test_critique_single_hypothesis_and_ask_next(monkeypatch):
    hyps = {"A": {"name": "Alpha", "prior": 1.0}}
    ds = dummy_dataset({})
    eng = DummyEngine(hyps, {}, ds)

    post = {"A": 1.0}
    post_u = {"A": 1.0}
    measured = []
    available = set()
    eig = {"src1": 0.1, "src2": 0.3}

    monkeypatch.setattr(
        status,
        "evaluate_status",
        lambda eng, post, measured_map, available, post_u=None: {
            "status": "PENDING",
            "status_reasons": [],
            "missing_data": [],
            "raw_margin": None,
            "flip_margin": None,
        },
    )

    out = house.critique(eng, post, post_u, measured, available, eig)
    assert out["leader"] == "A"
    assert out["rival"] == "A"
    assert out["ask_next"] == "src2"
    assert out["points"] == []


def test_critique_verdict_variants(monkeypatch):
    hyps = {
        "A": {"name": "Alpha", "prior": 0.5},
        "B": {"name": "Beta", "prior": 0.5},
    }
    ds = dummy_dataset({})
    eng = DummyEngine(hyps, {}, ds)

    post = {"A": 0.6, "B": 0.4}
    post_u = {"A": 0.6, "B": 0.4}
    measured = []
    available = set()
    eig = {}

    # DIAGNOSED -> accept True
    monkeypatch.setattr(
        status,
        "evaluate_status",
        lambda eng, post, measured_map, available, post_u=None: {
            "status": "DIAGNOSED",
            "status_reasons": [],
            "missing_data": [],
            "raw_margin": None,
            "flip_margin": None,
        },
    )
    out1 = house.critique(eng, post, post_u, measured, available, eig)
    assert out1["accept"] is True
    assert out1["verdict"].startswith("Fine.")

    # PENDING with untested -> specific verdict
    obs_defs2 = {"obsX": {"sources": ["src_missing"], "question": "QX"}}
    eng2 = DummyEngine(hyps, obs_defs2, ds)
    eng2._expects_map = {("A", "obsX"): 0.9, ("B", "obsX"): 0.2}
    monkeypatch.setattr(
        status,
        "evaluate_status",
        lambda eng, post, measured_map, available, post_u=None: {
            "status": "PENDING",
            "status_reasons": [],
            "missing_data": [],
            "raw_margin": None,
            "flip_margin": None,
        },
    )
    out2 = house.critique(eng2, post, post_u, measured, available, eig)
    assert out2["accept"] is False
    assert "We are not done until the leader's predictions are tested." in out2["verdict"]

    # PENDING with no untested -> default verdict
    eng3 = DummyEngine(hyps, {}, ds)
    out3 = house.critique(eng3, post, post_u, measured, available, eig)
    assert out3["accept"] is False
    assert out3["verdict"].startswith("'Alpha' does not hold up yet")


def test_entrypoint_main_guard():
    result = runpy.run_path(house.__file__, run_name="__main__")
    assert isinstance(result, dict)


def test_critique_no_base_rate_bias_and_no_obvious_bias(monkeypatch):
    """u_leader == leader and measured_support returns True -> no bias points."""
    hyps = {
        "A": {"name": "Alpha", "prior": 0.5, "obvious": True},
        "B": {"name": "Beta", "prior": 0.5},
    }
    ds = dummy_dataset({})
    eng = DummyEngine(hyps, {}, ds)

    # measured_support returns True, so the "obvious" bias is suppressed
    monkeypatch.setattr(house, "measured_support", lambda e, h, m: True)

    post = {"A": 0.8, "B": 0.2}
    post_u = {"A": 0.8, "B": 0.2}
    measured = []
    available = set()
    eig = {}

    monkeypatch.setattr(
        status,
        "evaluate_status",
        lambda eng, post, measured_map, available, post_u=None: {
            "status": "DIAGNOSED",
            "status_reasons": [],
            "missing_data": [],
            "raw_margin": None,
            "flip_margin": None,
        },
    )

    out = house.critique(eng, post, post_u, measured, available, eig)
    assert all(p["kind"] != "bias" for p in out["points"])
    assert out["accept"] is True


def test_critique_rival_explains_better_not_triggered(monkeypatch):
    """Rival exists but fit condition not satisfied -> no rival point."""
    hyps = {
        "A": {"name": "Alpha"},
        "B": {"name": "Beta"},
    }
    ds = dummy_dataset({})
    eng = DummyEngine(hyps, {}, ds)

    measured = [DummyMeasured("obs1", "Q1", True, confidence=1.0, c=0.9)]
    eng._expects_map = {("A", "obs1"): 0.45, ("B", "obs1"): 0.75}

    post = {"A": 0.5, "B": 0.5}
    post_u = {"A": 0.5, "B": 0.5}
    available = set()
    eig = {}

    monkeypatch.setattr(
        status,
        "evaluate_status",
        lambda eng, post, measured_map, available, post_u=None: {
            "status": "PENDING",
            "status_reasons": [],
            "missing_data": [],
            "raw_margin": None,
            "flip_margin": None,
        },
    )

    out = house.critique(eng, post, post_u, measured, available, eig)
    assert not any(p["kind"] == "rival" for p in out["points"])
    assert out["accept"] is False


def test_critique_untested_predictions_skipped_when_sources_available(monkeypatch):
    """If all sources for an observation are available, the untested branch is skipped."""
    hyps = {"A": {"name": "Alpha"}, "B": {"name": "Beta"}}
    obs_defs = {
        "obs1": {"sources": ["src1"], "question": "Q"},
    }
    ds = dummy_dataset({"src1": "Source 1"})
    eng = DummyEngine(hyps, obs_defs, ds)

    available = {"src1"}

    post = {"A": 0.6, "B": 0.4}
    post_u = {"A": 0.6, "B": 0.4}
    measured = []
    eig = {}

    monkeypatch.setattr(
        status,
        "evaluate_status",
        lambda eng, post, measured_map, available, post_u=None: {
            "status": "PENDING",
            "status_reasons": [],
            "missing_data": [],
            "raw_margin": None,
            "flip_margin": None,
        },
    )

    out = house.critique(eng, post, post_u, measured, available, eig)
    assert not any(p["kind"] == "untested" for p in out["points"])


def test_critique_contradictions_none_added(monkeypatch):
    """Measured with low confidence or not meeting contradiction condition should not add a point."""
    hyps = {"A": {"name": "Alpha"}, "B": {"name": "Beta"}}
    obs_defs = {"obs1": {"sources": ["src"], "question": "Q"}}
    ds = dummy_dataset({"src": "Source"})
    eng = DummyEngine(hyps, obs_defs, ds)

    measured_low_c = [DummyMeasured("obs1", "Q", True, confidence=1.0, c=0.5)]
    measured_no_contra = [DummyMeasured("obs1", "Q", True, confidence=1.0, c=0.9)]
    eng._expects_map = {("A", "obs1"): 0.6, ("B", "obs1"): 0.6}

    post = {"A": 0.5, "B": 0.5}
    post_u = {"A": 0.5, "B": 0.5}
    available = set()
    eig = {}

    monkeypatch.setattr(
        status,
        "evaluate_status",
        lambda eng, post, measured_map, available, post_u=None: {
            "status": "PENDING",
            "status_reasons": [],
            "missing_data": [],
            "raw_margin": None,
            "flip_margin": None,
        },
    )

    measured = measured_low_c + measured_no_contra
    out = house.critique(eng, post, post_u, measured, available, eig)
    assert not any(p["kind"] == "contradiction" for p in out["points"])
    assert out["accept"] is False


def test_critique_rival_explains_better_with_none_result(monkeypatch):
    """Ensure the loop skips measured items with result.value is None."""
    hyps = {
        "A": {"name": "Alpha"},
        "B": {"name": "Beta"},
    }
    ds = dummy_dataset({})
    eng = DummyEngine(hyps, {}, ds)

    measured = [
        DummyMeasured("obs_none", "Q0", None, confidence=0.5, c=0.6),
        DummyMeasured("obs1", "Q1", True, confidence=1.0, c=0.9),
    ]
    eng._expects_map = {("A", "obs1"): 0.9, ("B", "obs1"): 0.1}

    post = {"A": 0.4, "B": 0.6}
    post_u = {"A": 0.4, "B": 0.6}
    available = set()
    eig = {}

    monkeypatch.setattr(
        status,
        "evaluate_status",
        lambda eng, post, measured_map, available, post_u=None: {
            "status": "PENDING",
            "status_reasons": [],
            "missing_data": [],
            "raw_margin": None,
            "flip_margin": None,
        },
    )

    out = house.critique(eng, post, post_u, measured, available, eig)
    rival_points = [p for p in out["points"] if p["kind"] == "rival"]
    assert len(rival_points) == 1
    assert "Alpha" in rival_points[0]["text"]


def test_critique_multiple_contradictions(monkeypatch):
    """Two measured items both trigger contradictions, resulting in a count of 2."""
    hyps = {"A": {"name": "Alpha"}, "B": {"name": "Beta"}}
    obs_defs = {"obs1": {"sources": ["src"], "question": "Q"}}
    ds = dummy_dataset({"src": "Source"})
    eng = DummyEngine(hyps, obs_defs, ds)

    measured = [
        DummyMeasured("obs1", "Q", True, confidence=1.0, c=0.9),
        DummyMeasured("obs2", "Q", False, confidence=1.0, c=0.9),
    ]
    eng._expects_map = {
        ("A", "obs1"): 0.1,
        ("A", "obs2"): 0.9,
        ("B", "obs1"): 0.5,
        ("B", "obs2"): 0.5,
    }

    post = {"A": 0.5, "B": 0.5}
    post_u = {"A": 0.5, "B": 0.5}
    available = set()
    eig = {}

    monkeypatch.setattr(
        status,
        "evaluate_status",
        lambda eng, post, measured_map, available, post_u=None: {
            "status": "PENDING",
            "status_reasons": [],
            "missing_data": [],
            "raw_margin": None,
            "flip_margin": None,
        },
    )

    out = house.critique(eng, post, post_u, measured, available, eig)
    contr = [p for p in out["points"] if p["kind"] == "contradiction"]
    assert len(contr) == 1
    assert "2 strong contradiction" in contr[0]["text"]


def test_critique_ask_next_none(monkeypatch):
    """When eig dict is empty, ask_next should be None."""
    hyps = {"A": {"name": "Alpha", "prior": 0.5}, "B": {"name": "Beta", "prior": 0.5}}
    ds = dummy_dataset({})
    eng = DummyEngine(hyps, {}, ds)

    post = {"A": 0.5, "B": 0.5}
    post_u = {"A": 0.5, "B": 0.5}
    measured = []
    available = set()
    eig = {}

    monkeypatch.setattr(
        status,
        "evaluate_status",
        lambda eng, post, measured_map, available, post_u=None: {
            "status": "PENDING",
            "status_reasons": [],
            "missing_data": [],
            "raw_margin": None,
            "flip_margin": None,
        },
    )

    out = house.critique(eng, post, post_u, measured, available, eig)
    assert out["ask_next"] is None
