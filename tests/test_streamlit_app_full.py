import importlib
import pathlib
import runpy
import sys
import types
import os
from typing import Any, Callable, Dict, List, Tuple

import pandas as pd
import pytest

# ----------------------------------------------------------------------
# Helpers to build a fake Streamlit environment
# ----------------------------------------------------------------------
class _StopRun(Exception):
    """Raised by FakeStreamlit.stop() to abort execution."""


class _FakeColumn:
    def __init__(self, recorder: List[Tuple[str, Any]]):
        self._rec = recorder

    def progress(self, value: float, text: str = ""):
        self._rec.append(("column.progress", (value, text)))

    # Streamlit columns can be used as context managers
    def __enter__(self):
        self._rec.append(("column.enter", None))
        return self

    def __exit__(self, exc_type, exc, tb):
        self._rec.append(("column.exit", None))

    # Additional helpers used by the LLM panel
    def selectbox(self, label: str, options: List[str], **kwargs):
        # Return the first option (e.g., language)
        return options[0] if options else None

    def button(self, label: str, **kwargs):
        self._rec.append(("column.button", label))
        # Simulate a button press
        return True


class _FakeContainer:
    def __init__(self, recorder: List[Tuple[str, Any]]):
        self._rec = recorder

    def __enter__(self):
        self._rec.append(("container.enter", None))
        return self

    def __exit__(self, exc_type, exc, tb):
        self._rec.append(("container.exit", None))


class _FakeExpander:
    def __init__(self, recorder: List[Tuple[str, Any]], label: str):
        self._rec = recorder
        self._label = label

    def __enter__(self):
        self._rec.append(("expander.enter", self._label))
        return self

    def __exit__(self, exc_type, exc, tb):
        self._rec.append(("expander.exit", self._label))


class _FakeSpinner:
    def __init__(self, recorder: List[Tuple[str, Any]], text: str):
        self._rec = recorder
        self._text = text

    def __enter__(self):
        self._rec.append(("spinner.enter", self._text))
        return self

    def __exit__(self, exc_type, exc, tb):
        self._rec.append(("spinner.exit", self._text))


class _FakeTabs:
    def __init__(self, recorder: List[Tuple[str, Any]], names: List[str]):
        self._rec = recorder
        self._names = names

    def __iter__(self):
        for _ in self._names:
            yield _FakeContainer(self._rec)


class _FakeSidebar:
    """Context manager used for ``with st.sidebar:``."""
    def __init__(self, recorder: List[Tuple[str, Any]]):
        self._rec = recorder

    def __enter__(self):
        self._rec.append(("sidebar.enter", None))
        return self

    def __exit__(self, exc_type, exc, tb):
        self._rec.append(("sidebar.exit", None))


class FakeStreamlit:
    """A minimal Streamlit mock that records calls and returns preset UI values."""
    def __init__(self, ui_values: Dict[str, Any]):
        self.session_state: Dict[str, Any] = {}
        self._ui = ui_values
        self._rec: List[Tuple[str, Any]] = []

    # ------------------------------------------------------------------
    # UI element factories
    # ------------------------------------------------------------------
    def set_page_config(self, **kwargs):
        self._rec.append(("set_page_config", kwargs))

    def markdown(self, txt: str, unsafe_allow_html: bool = False):
        self._rec.append(("markdown", (txt, unsafe_allow_html)))

    def title(self, txt: str):
        self._rec.append(("title", txt))

    def caption(self, txt: str):
        self._rec.append(("caption", txt))

    def subheader(self, txt: str):
        self._rec.append(("subheader", txt))

    def info(self, txt: str):
        self._rec.append(("info", txt))

    def success(self, txt: str):
        self._rec.append(("success", txt))

    def error(self, txt: str):
        self._rec.append(("error", txt))

    def write(self, txt: Any):
        self._rec.append(("write", txt))

    def progress(self, value: float, text: str = ""):
        self._rec.append(("progress", (value, text)))

    def dataframe(self, *args, **kwargs):
        self._rec.append(("dataframe", (args, kwargs)))

    def bar_chart(self, *args, **kwargs):
        self._rec.append(("bar_chart", (args, kwargs)))

    def plotly_chart(self, *args, **kwargs):
        self._rec.append(("plotly_chart", (args, kwargs)))

    # ------------------------------------------------------------------
    # Interaction helpers
    # ------------------------------------------------------------------
    def _return(self, key: str, default: Any = None):
        return self._ui.get(key, default)

    def radio(self, label: str, options: List[str], **kwargs):
        if label == "Data":
            return self._return("data_mode", options[0])
        if label.startswith("Ground truth"):
            return self._return("ground_mode", options[0])
        return options[0]

    def selectbox(self, label: str, options: List[str], **kwargs):
        fmt = kwargs.get("format_func")
        if fmt and options:
            fmt(options[0])
        return self._return("case", options[0] if options else None)

    def slider(self, label: str, min_value: float, max_value: float, value: float, step: float, **kwargs):
        return self._return("noise", value)

    def number_input(self, label: str, min_value: int, max_value: int, value: int):
        return self._return("seed", value)

    def toggle(self, label: str, **kwargs):
        return self._return("show_truth", False)

    def button(self, label: str, on_click: Callable = None, args: Tuple = (), **kwargs):
        self._rec.append(("button", label))
        if on_click:
            on_click(*args)
        return self._return(f"button:{label}", True)

    def columns(self, spec, vertical_alignment: str = None):
        n = len(spec) if isinstance(spec, (list, tuple)) else int(spec)
        cols = [_FakeColumn(self._rec) for _ in range(n)]
        self._rec.append(("columns", n))
        return cols

    def tabs(self, names: List[str], **kwargs):
        self._rec.append(("tabs", names))
        return _FakeTabs(self._rec, names)

    # ------------------------------------------------------------------
    # Context managers
    # ------------------------------------------------------------------
    @property
    def sidebar(self):
        return _FakeSidebar(self._rec)

    def container(self, **kwargs):
        return _FakeContainer(self._rec)

    def expander(self, label: str, **kwargs):
        return _FakeExpander(self._rec, label)

    def spinner(self, text: str):
        return _FakeSpinner(self._rec, text)

    def cache_resource(self, **kwargs):
        def decorator(func):
            return func
        return decorator

    def stop(self):
        raise _StopRun()


# ----------------------------------------------------------------------
# Minimal stubs for drhouse modules
# ----------------------------------------------------------------------
def make_stub(scenario: str, mode: str, noise: float, seed: int):
    class DummySource:
        def __init__(self, title):
            self.title = title
            self.tables = ["tbl"]
            self.reliability = "high"
            self.tz = "UTC"
            self.description = "desc"

    class DummyDataset:
        def __init__(self):
            self.meta = {"title": "Demo case", "symptom_summary": "summary"}
            self.scenario = scenario
            self.tables = {"tbl": pd.DataFrame({"col": [1, 2, 3]})}
            self.sources = {"src1": DummySource("Source 1")}
            self.truth = {"cause": "h1", "explanation": "real cause"}
            self.quality = ["quality note"]
            self.meta["signal_plot"] = None

    return DummyDataset()


class DummyEngine:
    def __init__(self, ds, kb=None):
        self.ds = ds
        self.hyps = {
            "h1": {"name": "Hypothesis 1", "obvious": False},
            "h2": {"name": "Hypothesis 2", "obvious": True},
            "h3": {"name": "Hypothesis 3", "obvious": False},
        }
        self.ctx = types.SimpleNamespace(windows=[], affected=[], onset=None)
        self.obs_defs = {
            "obs1": {"primitive": "metric_shift", "params": {"table": "tbl", "col": "c1"}},
            "obs2": {"primitive": "other", "params": {}},
        }

    def run(self):
        class Measured:
            def __init__(self, value, evidence, c, details=None, question="Q?"):
                self.result = types.SimpleNamespace(
                    value=value,
                    evidence=evidence,
                    details=details or {},
                )
                self.c = c
                self.question = question

        class DummyRound:
            def __init__(self, idx):
                self.sources = ["src1"]
                self.new_obs = [] if idx == 0 else ["obs1"]
                self.critique = {
                    "accept": idx % 2 == 0,
                    "points": [{"kind": "yes", "text": "point"}],
                    "verdict": "Verdict text",
                }
                self.next_source = None if idx == 1 else "src1"
                self.eig = {"src1": 0.5}
                self.crit = {"verdict": "Verdict text"}
                self.posterior = {"h1": 0.6, "h2": 0.3, "h3": 0.1}
                self.added_source = "src1"

        rounds = [DummyRound(0), DummyRound(1)]
        inv = types.SimpleNamespace(
            rounds=rounds,
            measured={
                "obs1": Measured(
                    True,
                    "evidence",
                    0.8,
                    {"series": [{"date": "2020-01-01", "onset": 30, "m": 20}]},
                    question="Is something?",
                ),
                "obs2": Measured(None, "evidence2", 0.5, question="Other?"),
            },
            final=types.SimpleNamespace(posterior={"h1": 0.6, "h2": 0.3, "h3": 0.1}),
        )
        return inv


def build_report_stub(eng, inv):
    return {
        "first_impression_name": eng.hyps["h1"]["name"],
        "first_impression": "h1",
        "verdict_name": eng.hyps["h2"]["name"],
        "verdict": "h2",
        "confidence": 0.75,
        "overturned": True,
        "rejected": [
            {"id": "h1", "name": "Hypothesis 1", "killers": [], "posterior": 0.6,
             "obvious": False, "peak": 0.5},
            {"id": "h2", "name": "Hypothesis 2", "killers": [], "posterior": 0.07,
             "obvious": False, "peak": 0.07},
            {"id": "h3", "name": "Hypothesis 3", "killers": [{"expected": "E", "question": "Q",
                                                              "answer": "A", "evidence": "Evi"}],
             "posterior": 0.03, "obvious": False, "peak": 0.03},
            {"id": "h4", "name": "Hypothesis 4", "killers": [], "posterior": 0.02,
             "obvious": False, "peak": 0.02},
        ],
        "chain": ["step1", "step2"],
        "mechanism": "mechanism",
        "action": "action",
        "support": [{"question": "Q1", "answer": "A1", "evidence": "E1", "llr": 1.2}],
        "against": [{"question": "Q2", "answer": "A2", "evidence": "E2", "llr": -0.5}],
    }


def evidence_matrix_stub(eng, inv):
    return [
        {"question": "Q1", "answer": "YES", "h1": "✅", "h2": "❌", "h3": "·"},
        {"question": "Q2", "answer": "NO", "h1": "·", "h2": "✅", "h3": "❌"},
    ]


def timeline_stub(ds):
    return pd.DataFrame()


def list_cases_stub():
    return []


def load_case_stub(case):
    return make_stub("sc", "mode", 0.0, 0), None


def service_ranking_stub(posterior, hyps):
    return [("svc1", 0.6), ("svc2", 0.3)]


def huawei_list_cases_stub():
    return []


def huawei_load_case_stub(case):
    ds = make_stub("sc", "mode", 0.0, 0)
    ds.tables = {
        "storm": pd.DataFrame({"alarm": ["A1"], "loud_rank": [1], "count": [5]}),
        "history": pd.DataFrame({"alarm": ["A1"]}),
        "knowledge": pd.DataFrame({"alarm": ["A1"], "info": ["x"]}),
    }
    ds.truth = {"cause": "A1", "explanation": "real cause"}
    return ds, None


# ----------------------------------------------------------------------
# Fixture to inject the fake environment
# ----------------------------------------------------------------------
@pytest.fixture
def fake_env(monkeypatch):
    """Inject fake Streamlit and monkey‑patch drhouse internals."""
    project_root = pathlib.Path(__file__).resolve().parents[1]
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))

    # Streamlit mock
    ui_values = {}
    st = FakeStreamlit(ui_values)
    monkeypatch.setitem(sys.modules, "streamlit", st)

    # drhouse core stubs
    engine_mod = importlib.import_module("drhouse.core.engine")
    monkeypatch.setattr(engine_mod, "Engine", DummyEngine, raising=False)

    events_mod = importlib.import_module("drhouse.core.events")
    monkeypatch.setattr(events_mod, "timeline", timeline_stub, raising=False)

    report_mod = importlib.import_module("drhouse.core.report")
    monkeypatch.setattr(report_mod, "build_report", build_report_stub, raising=False)
    monkeypatch.setattr(report_mod, "evidence_matrix", evidence_matrix_stub, raising=False)

    # drhouse data stubs
    gen_mod = importlib.import_module("drhouse.data.generator")
    monkeypatch.setattr(gen_mod, "make", make_stub, raising=False)
    monkeypatch.setattr(gen_mod, "GENERATORS", ["sc1"], raising=False)
    monkeypatch.setattr(gen_mod, "SCENARIO_TITLES", {"sc1": "Scenario 1"}, raising=False)

    rca_mod = importlib.import_module("drhouse.data.rcaeval")
    monkeypatch.setattr(rca_mod, "list_cases", list_cases_stub, raising=False)
    monkeypatch.setattr(rca_mod, "load_case", load_case_stub, raising=False)
    monkeypatch.setattr(rca_mod, "service_ranking", service_ranking_stub, raising=False)

    hua_mod = importlib.import_module("drhouse.data.huawei_alarms")
    monkeypatch.setattr(hua_mod, "list_cases", huawei_list_cases_stub, raising=False)
    monkeypatch.setattr(hua_mod, "load_case", huawei_load_case_stub, raising=False)

    # drhouse core.llm stub
    llm_mod = importlib.import_module("drhouse.core.llm")
    monkeypatch.setattr(llm_mod, "available", lambda: False, raising=False)
    monkeypatch.setattr(llm_mod, "model", lambda: "fake-model", raising=False)
    monkeypatch.setattr(llm_mod, "house_narrative", lambda rep, lang: "narrative", raising=False)
    monkeypatch.setattr(llm_mod, "brainstorm", lambda rep, title, hyps: "brainstorm", raising=False)

    # Path.exists stub (default: no benchmark/result files)
    def fake_exists(self):
        return False

    monkeypatch.setattr(pathlib.Path, "exists", fake_exists, raising=False)

    # pandas.read_csv stub
    def fake_read_csv(path, *_, **__):
        if "benchmark" in str(path):
            return pd.DataFrame({"mode": ["hidden"], "noise": [0.3], "ok_1": [0.8], "ok_3": [0.6]})
        if "rcaeval_results" in str(path):
            return pd.DataFrame(
                {
                    "system": ["sys"],
                    "ac1": [0.9],
                    "ac3": [0.7],
                    "fault1": [0.5],
                    "first_ac1": [0.4],
                    "maxz_ac1": [0.3],
                }
            )
        if "huawei_results" in str(path):
            return pd.DataFrame(
                {"net": ["net1"], "top1": [0.8], "top3": [0.6], "loudest": [0.5], "random": [0.2]}
            )
        raise FileNotFoundError

    monkeypatch.setattr(pd, "read_csv", fake_read_csv, raising=False)

    return st, ui_values


# ----------------------------------------------------------------------
# Helper to execute the app with a given UI configuration
# ----------------------------------------------------------------------
def run_app(st: FakeStreamlit, ui: Dict[str, Any], ensure_root: bool = True):
    """Run the streamlit_app module with the supplied UI values."""
    st._ui.update(ui)

    project_root = pathlib.Path(__file__).resolve().parents[1]
    if ensure_root and str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))

    for mod in ("drhouse.app.streamlit_app",):
        sys.modules.pop(mod, None)

    runpy.run_module("drhouse.app.streamlit_app", run_name="__main__")
    return st._rec


# ----------------------------------------------------------------------
# Existing tests (unchanged)
# ----------------------------------------------------------------------
def test_synthetic_unrevealed_path(fake_env):
    st, ui = fake_env
    ui.update(
        {
            "data_mode": "Synthetic telco scenarios",
            "scenario": "sc1",
            "ground_mode": "hidden",
            "noise": 0.3,
            "seed": 1,
            "show_truth": False,
        }
    )
    rec = run_app(st, ui)

    assert any(call[0] == "markdown" and "First impression" in call[1][0] for call in rec)
    assert any(call[0] == "button" and call[1] == "Jump to verdict" for call in rec)

    key = "round::sc1:hidden:0.3:1"
    assert st.session_state.get(key) == 1
    assert st.session_state.get(f"{key}:revealed") is True
    assert st.session_state.get("case_tab") == "🧾 Verdict & evidence chain"


def test_synthetic_revealed_full_path(fake_env):
    st, ui = fake_env
    ui.update(
        {
            "data_mode": "Synthetic telco scenarios",
            "scenario": "sc1",
            "ground_mode": "obvious",
            "noise": 0.0,
            "seed": 42,
            "show_truth": True,
        }
    )
    key = "round::sc1:obvious:0.0:42"
    st.session_state[key] = 1
    st.session_state[f"{key}:revealed"] = True

    rec = run_app(st, ui)

    assert any(call[0] == "markdown" and "First impression overturned" in call[1][0] for call in rec)
    assert any(call[0] == "markdown" and "Dr. House" in call[1][0] for call in rec)
    assert any(call[0] == "write" and "lower posterior" in call[1] for call in rec)
    assert any(call[0] == "markdown" and "expected **E**" in call[1][0] for call in rec)
    assert any(call[0] == "caption" and "LLM voice-over disabled" in call[1] for call in rec)


def test_real_mode_no_cases_triggers_stop(fake_env):
    st, ui = fake_env
    ui.update(
        {
            "data_mode": "Real incidents (RCAEval)",
            "show_truth": False,
        }
    )
    rca_mod = importlib.import_module("drhouse.data.rcaeval")
    rca_mod.list_cases = lambda: []

    with pytest.raises(_StopRun):
        run_app(st, ui)

    assert any(call[0] == "info" and "download rcaeval" in call[1].lower() for call in st._rec)


def test_real_mode_with_case(fake_env):
    st, ui = fake_env
    ui.update(
        {
            "data_mode": "Real incidents (RCAEval)",
            "show_truth": True,
        }
    )
    rca_mod = importlib.import_module("drhouse.data.rcaeval")
    rca_mod.list_cases = lambda: ["sys_service_fault_1"]
    rca_mod.load_case = lambda case: (make_stub("sc", "mode", 0, 0), None)

    key = "round::rcaeval:sys_service_fault_1"
    st.session_state[key] = 1
    st.session_state[f"{key}:revealed"] = True

    rec = run_app(st, ui)

    assert any(call[0] == "info" and "real cause" in call[1] for call in rec)
    assert any(call[0] == "column.progress" for call in rec)
    assert any(call[0] == "subheader" and "Why not the obvious explanation?" in call[1] for call in rec)


def test_huawei_mode_with_case(fake_env):
    st, ui = fake_env
    ui.update(
        {
            "data_mode": "Telco alarm storms (Huawei)",
            "show_truth": False,
        }
    )
    hua_mod = importlib.import_module("drhouse.data.huawei_alarms")
    hua_mod.list_cases = lambda: ["net1_incident1"]
    hua_mod.load_case = huawei_load_case_stub

    key = "round::huawei:net1_incident1"
    st.session_state[key] = 1
    st.session_state[f"{key}:revealed"] = True

    rec = run_app(st, ui)

    assert any(call[0] == "column.progress" for call in rec)
    assert any(call[0] == "dataframe" and isinstance(call[1][0][0], pd.DataFrame) for call in rec)


def test_benchmark_and_results_rendering(fake_env, monkeypatch):
    """Exercise the branches where benchmark, rcaeval and huawei result files exist."""
    st, ui = fake_env
    ui.update(
        {
            "data_mode": "Synthetic telco scenarios",
            "scenario": "sc1",
            "ground_mode": "hidden",
            "noise": 0.0,
            "seed": 0,
            "show_truth": False,
        }
    )

    original_exists = pathlib.Path.exists

    def conditional_exists(self):
        p = str(self)
        if p.endswith("benchmark.csv") or p.endswith("rcaeval_results.csv") or p.endswith("huawei_results.csv"):
            return True
        return original_exists(self)

    monkeypatch.setattr(pathlib.Path, "exists", conditional_exists, raising=False)

    rec = run_app(st, ui)

    assert any(call[0] == "dataframe" and isinstance(call[1][0][0], pd.DataFrame) for call in rec)
    assert any(call[0] == "bar_chart" for call in rec)

    assert any(call[0] == "subheader" and "Real incidents (RCAEval)" in call[1] for call in rec)
    assert any(call[0] == "dataframe" and "ac1" in str(call[1][1].get("column_config", {})) for call in rec)

    assert any(call[0] == "subheader" and "Telco alarm storms (Huawei)" in call[1] for call in rec)
    assert any(call[0] == "dataframe" for call in rec)


def test_llm_panel_enabled(fake_env, monkeypatch):
    """Enable the LLM panel and verify narrative and brainstorm rendering."""
    st, ui = fake_env
    ui.update(
        {
            "data_mode": "Synthetic telco scenarios",
            "scenario": "sc1",
            "ground_mode": "hidden",
            "noise": 0.0,
            "seed": 0,
            "show_truth": False,
        }
    )
    llm_mod = importlib.import_module("drhouse.core.llm")
    monkeypatch.setattr(llm_mod, "available", lambda: True, raising=False)

    key = "round::sc1:hidden:0.0:0"
    st.session_state[key] = 1
    st.session_state[f"{key}:revealed"] = True

    rec = run_app(st, ui)

    assert any(call[0] == "markdown" and "narrative" in call[1][0] for call in rec)
    assert any(call[0] == "markdown" and "brainstorm" in call[1][0] for call in rec)


# ----------------------------------------------------------------------
# Additional tests to hit the remaining uncovered lines
# ----------------------------------------------------------------------
def test_root_path_removed(fake_env, monkeypatch):
    """Temporarily remove ROOT from sys.path before running the app (covers line 10)."""
    st, ui = fake_env
    ui.update(
        {
            "data_mode": "Synthetic telco scenarios",
            "scenario": "sc1",
            "ground_mode": "hidden",
            "noise": 0.0,
            "seed": 0,
            "show_truth": False,
        }
    )
    # Ensure ROOT is not in sys.path at all
    monkeypatch.setattr(sys, "path", [], raising=False)
    # Disable automatic insertion so line 10 is exercised
    rec = run_app(st, ui, ensure_root=False)
    assert any(call[0] == "markdown" and "First impression" in call[1][0] for call in rec)


def test_sys_path_inserts_root_when_missing(fake_env, monkeypatch):
    """Verify that run_app inserts ROOT when it is missing but a similar path exists."""
    st, ui = fake_env
    ui.update(
        {
            "data_mode": "Synthetic telco scenarios",
            "scenario": "sc1",
            "ground_mode": "hidden",
            "noise": 0.0,
            "seed": 0,
            "show_truth": False,
        }
    )
    project_root = pathlib.Path(__file__).resolve().parents[1]
    # Simulate a path that ends with os.sep (e.g., "C:/path/") but not the exact string
    fake_path = str(project_root) + os.sep
    monkeypatch.setattr(sys, "path", [p for p in sys.path if p != str(project_root)], raising=False)
    sys.path.append(fake_path)  # ensure a similar entry exists
    # Run without automatic insertion; the function should add the exact ROOT
    run_app(st, ui, ensure_root=False)
    assert str(project_root) in sys.path


def test_huawei_show_truth_badge(fake_env, monkeypatch):
    """Show truth badge in Huawei mode (covers line 186)."""
    st, ui = fake_env
    ui.update(
        {
            "data_mode": "Telco alarm storms (Huawei)",
            "show_truth": True,
        }
    )
    hua_mod = importlib.import_module("drhouse.data.huawei_alarms")
    hua_mod.list_cases = lambda: ["net1_incident1"]
    hua_mod.load_case = huawei_load_case_stub

    class HuaweiEngine(DummyEngine):
        def __init__(self, ds, kb=None):
            super().__init__(ds, kb)
            self.hyps["A1"] = {"name": "Alarm A1", "obvious": False}

        def run(self):
            inv = super().run()
            inv.rounds[1].posterior = {"A1": 0.9, "h2": 0.1}
            return inv

    engine_mod = importlib.import_module("drhouse.core.engine")
    monkeypatch.setattr(engine_mod, "Engine", HuaweiEngine, raising=False)

    key = "round::huawei:net1_incident1"
    st.session_state[key] = 1
    st.session_state[f"{key}:revealed"] = True

    rec = run_app(st, ui)

    # Look for a progress call whose text contains the ✅ badge
    assert any(
        call[0] == "column.progress"
        and isinstance(call[1][1], str)
        and "✅" in call[1][1]
        for call in rec
    )


def test_render_verdict_no_overturn(fake_env, monkeypatch):
    """Render the verdict panel when the first impression is not overturned (covers line 306)."""
    st, ui = fake_env
    ui.update(
        {
            "data_mode": "Synthetic telco scenarios",
            "scenario": "sc1",
            "ground_mode": "hidden",
            "noise": 0.0,
            "seed": 0,
            "show_truth": False,
        }
    )
    # Patch build_report to set overturned=False
    def build_report_no_overturn(eng, inv):
        rep = build_report_stub(eng, inv).copy()
        rep["overturned"] = False
        return rep

    report_mod = importlib.import_module("drhouse.core.report")
    monkeypatch.setattr(report_mod, "build_report", build_report_no_overturn, raising=False)

    key = "round::sc1:hidden:0.0:0"
    st.session_state[key] = 1
    st.session_state[f"{key}:revealed"] = True

    rec = run_app(st, ui)

    # Verify that st.success was called with the confirmation message
    assert any(call[0] == "success" and "Testing confirmed" in call[1] for call in rec)


def test_timeline_render(fake_env, monkeypatch):
    """Render a non‑empty timeline and ensure onset line is added (covers 381‑387)."""
    st, ui = fake_env
    ui.update(
        {
            "data_mode": "Synthetic telco scenarios",
            "scenario": "sc1",
            "ground_mode": "hidden",
            "noise": 0.0,
            "seed": 0,
            "show_truth": False,
        }
    )
    # Custom Engine that sets ctx.onset
    class EngineWithOnset(DummyEngine):
        def __init__(self, ds, kb=None):
            super().__init__(ds, kb)
            self.ctx.onset = pd.Timestamp("2022-01-01")
            self.ctx.affected = ["id1"]

    engine_mod = importlib.import_module("drhouse.core.engine")
    monkeypatch.setattr(engine_mod, "Engine", EngineWithOnset, raising=False)

    # Timeline returns a populated DataFrame
    def timeline_filled(ds):
        return pd.DataFrame(
            {
                "time": pd.to_datetime(["2022-01-01", "2022-01-02"]),
                "source": ["src1", "src1"],
                "kind": ["event", "event"],
                "entity": ["id1", "id2"],
                "detail": ["detail1", "detail2"],
            }
        )

    events_mod = importlib.import_module("drhouse.core.events")
    monkeypatch.setattr(events_mod, "timeline", timeline_filled, raising=False)

    rec = run_app(st, ui)

    # Verify subheader for timeline and a plotly_chart call
    assert any(call[0] == "subheader" and "Unified timeline" in call[1] for call in rec)
    assert any(call[0] == "plotly_chart" for call in rec)


def test_signal_plot_render(fake_env, monkeypatch):
    """Render signal plot with affected and unaffected rows (covers 392‑400)."""
    st, ui = fake_env
    ui.update(
        {
            "data_mode": "Synthetic telco scenarios",
            "scenario": "sc1",
            "ground_mode": "hidden",
            "noise": 0.0,
            "seed": 0,
            "show_truth": False,
        }
    )

    # Custom make that provides a signal_plot definition and data
    def make_signal(scenario, mode, noise, seed):
        ds = make_stub(scenario, mode, noise, seed)
        ds.meta["signal_plot"] = {
            "title": "Sig",
            "table": "sig",
            "entity": "id",
            "value": "v",
            "time": "time",
        }
        ds.tables["sig"] = pd.DataFrame(
            {
                "time": pd.to_datetime(["2022-01-01", "2022-01-02", "2022-01-03"]),
                "id": ["id1", "id2", "id1"],
                "v": [10, 20, 15],
            }
        )
        return ds

    gen_mod = importlib.import_module("drhouse.data.generator")
    monkeypatch.setattr(gen_mod, "make", make_signal, raising=False)

    # Engine with affected entity list
    class EngineWithAffected(DummyEngine):
        def __init__(self, ds, kb=None):
            super().__init__(ds, kb)
            self.ctx.affected = ["id1"]

    engine_mod = importlib.import_module("drhouse.core.engine")
    monkeypatch.setattr(engine_mod, "Engine", EngineWithAffected, raising=False)

    key = "round::sc1:hidden:0.0:0"
    st.session_state[key] = 1
    st.session_state[f"{key}:revealed"] = True

    rec = run_app(st, ui)

    # Verify subheader for the signal plot and a plotly_chart call
    assert any(call[0] == "subheader" and "Sig" in call[1] for call in rec)
    assert any(call[0] == "plotly_chart" for call in rec)


def test_apm_and_metric_plots(fake_env, monkeypatch):
    """Render APM frontend latency and top metric plots (covers 417‑420, 428‑433, 435‑442)."""
    st, ui = fake_env
    ui.update(
        {
            "data_mode": "Real incidents (RCAEval)",
            "show_truth": True,
        }
    )
    rca_mod = importlib.import_module("drhouse.data.rcaeval")
    rca_mod.list_cases = lambda: ["sys_service_fault_1"]

    # Custom make that supplies apm and metric tables
    def make_apm_metric(scenario, mode, noise, seed):
        ds = make_stub(scenario, mode, noise, seed)
        ds.tables["apm"] = pd.DataFrame(
            {
                "time": pd.to_datetime(["2022-01-01", "2022-01-02"]),
                "frontend_x_latency-90": [100, 120],
            }
        )
        ds.tables["tbl"] = pd.DataFrame(
            {
                "time": pd.to_datetime(["2022-01-01", "2022-01-02"]),
                "c1": [0.5, 0.7],
            }
        )
        return ds

    gen_mod = importlib.import_module("drhouse.data.generator")
    monkeypatch.setattr(gen_mod, "make", make_apm_metric, raising=False)

    # Engine that provides matching metric observation without retaining the original 'obs1' key
    class EngineMetricEngine(DummyEngine):
        def __init__(self, ds, kb=None):
            super().__init__(ds, kb)
            # Observation key matches the service ranking candidate
            self.obs_defs = {"svc1|obs1": {"primitive": "metric_shift", "params": {"table": "tbl", "col": "c1"}}}
            self.ctx.affected = ["id1"]
            self.ctx.onset = pd.Timestamp("2022-01-01")

        def run(self):
            inv = super().run()
            # Replace measured dict with only the qualified observation
            original = inv.measured.get("obs1")
            if original:
                inv.measured = {"svc1|obs1": original}
                inv.measured["svc1|obs1"].result.details["z"] = 5.0
            # Ensure no new observations are processed (avoid KeyError on line 219)
            inv.rounds[1].new_obs = []
            return inv

    engine_mod = importlib.import_module("drhouse.core.engine")
    monkeypatch.setattr(engine_mod, "Engine", EngineMetricEngine, raising=False)

    # Service ranking stub returns a single candidate that matches obs_defs
    rca_mod.service_ranking = lambda posterior, hyps: [("svc1", 0.85)]

    # Also patch load_case to use our make_apm_metric (run_real_case calls load_case)
    rca_mod.load_case = lambda case: (make_apm_metric("sc", "mode", 0, 0), None)

    key = "round::rcaeval:sys_service_fault_1"
    st.session_state[key] = 1
    st.session_state[f"{key}:revealed"] = True

    rec = run_app(st, ui)

    # Verify that the APM plot subheader appears
    assert any(call[0] == "subheader" and "Frontend p90 latency" in call[1] for call in rec)
    # Verify that the metric plot subheader appears (svc1 top metric)
    assert any(call[0] == "subheader" and "svc1 top metric" in call[1] for call in rec)
    # Ensure plotly_chart was called for both plots
    plot_calls = [c for c in rec if c[0] == "plotly_chart"]
    assert len(plot_calls) >= 2


def test_plot_continue_path(fake_env, monkeypatch):
    """Ensure that empty or malformed plot data is skipped (covers line 436)."""
    st, ui = fake_env
    ui.update(
        {
            "data_mode": "Real incidents (RCAEval)",
            "show_truth": True,
        }
    )
    rca_mod = importlib.import_module("drhouse.data.rcaeval")
    rca_mod.list_cases = lambda: ["sys_service_fault_1"]

    # make returns an APM table but without the required 'time' column (so frontend plot is skipped)
    def make_apm_missing_time(scenario, mode, noise, seed):
        ds = make_stub(scenario, mode, noise, seed)
        ds.tables["apm"] = pd.DataFrame(
            {
                "frontend_x_latency-90": [100, 120],  # missing 'time' column
            }
        )
        return ds

    gen_mod = importlib.import_module("drhouse.data.generator")
    monkeypatch.setattr(gen_mod, "make", make_apm_missing_time, raising=False)

    # Engine that provides a service ranking but the metric table is missing
    class EngineMetricSkip(DummyEngine):
        def __init__(self, ds, kb=None):
            super().__init__(ds, kb)
            self.ctx.affected = ["id1"]
            self.ctx.onset = pd.Timestamp("2022-01-01")

        def run(self):
            inv = super().run()
            # Provide a z‑score so the metric path is attempted
            if "obs1" in inv.measured:
                inv.measured["obs1"].result.details["z"] = 5.0
            return inv

    engine_mod = importlib.import_module("drhouse.core.engine")
    monkeypatch.setattr(engine_mod, "Engine", EngineMetricSkip, raising=False)

    # Service ranking returns a candidate that would map to missing table/column
    rca_mod.service_ranking = lambda posterior, hyps: [("svc1", 0.85)]

    key = "round::rcaeval:sys_service_fault_1"
    st.session_state[key] = 1
    st.session_state[f"{key}:revealed"] = True

    rec = run_app(st, ui)

    # APM subheader should be absent, but we still get a plotly_chart call from other parts
    assert any(call[0] == "plotly_chart" for call in rec)


def test_apm_missing_time_continue(fake_env, monkeypatch):
    """Trigger the continue branch by providing an APM table missing the 'time' column (covers line 436)."""
    st, ui = fake_env
    ui.update(
        {
            "data_mode": "Real incidents (RCAEval)",
            "show_truth": False,
        }
    )
    rca_mod = importlib.import_module("drhouse.data.rcaeval")
    rca_mod.list_cases = lambda: ["sys_service_fault_1"]

    # Load case returns a dataset with an APM table that lacks the required 'time' column
    def load_case_missing_time(case):
        ds = make_stub("sc", "mode", 0, 0)
        ds.tables["apm"] = pd.DataFrame(
            {
                "frontend_x_latency-90": [100, 120],  # missing 'time'
            }
        )
        return ds, None

    monkeypatch.setattr(rca_mod, "load_case", load_case_missing_time, raising=False)

    # Use the default DummyEngine (no metric observations)
    engine_mod = importlib.import_module("drhouse.core.engine")
    monkeypatch.setattr(engine_mod, "Engine", DummyEngine, raising=False)

    key = "round::rcaeval:sys_service_fault_1"
    st.session_state[key] = 1
    st.session_state[f"{key}:revealed"] = True

    rec = run_app(st, ui)

    # No subheader for the APM plot should appear, confirming the continue path was taken
    assert not any(call[0] == "subheader" and "Frontend p90 latency" in call[1] for call in rec)
    # Other parts of the app still render (e.g., differential diagnosis plot)
    assert any(call[0] == "plotly_chart" for call in rec)


def test_huawei_show_truth_badge(fake_env, monkeypatch):
    """Show truth badge in Huawei mode (covers line 186)."""
    st, ui = fake_env
    ui.update(
        {
            "data_mode": "Telco alarm storms (Huawei)",
            "show_truth": True,
        }
    )
    hua_mod = importlib.import_module("drhouse.data.huawei_alarms")
    hua_mod.list_cases = lambda: ["net1_incident1"]
    hua_mod.load_case = huawei_load_case_stub

    class HuaweiEngine(DummyEngine):
        def __init__(self, ds, kb=None):
            super().__init__(ds, kb)
            self.hyps["A1"] = {"name": "Alarm A1", "obvious": False}

        def run(self):
            inv = super().run()
            inv.rounds[1].posterior = {"A1": 0.9, "h2": 0.1}
            return inv

    engine_mod = importlib.import_module("drhouse.core.engine")
    monkeypatch.setattr(engine_mod, "Engine", HuaweiEngine, raising=False)

    key = "round::huawei:net1_incident1"
    st.session_state[key] = 1
    st.session_state[f"{key}:revealed"] = True

    rec = run_app(st, ui)

    # Look for a progress call whose text contains the ✅ badge
    assert any(
        call[0] == "column.progress"
        and isinstance(call[1][1], str)
        and "✅" in call[1][1]
        for call in rec
    )
