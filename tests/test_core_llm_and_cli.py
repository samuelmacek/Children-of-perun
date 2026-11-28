# tests/test_core_llm_and_cli.py
import builtins
import importlib
import json
import os
import re
import sys
import types
from pathlib import Path

import pandas as pd
import pytest
import runpy

# Ensure the project root is on sys.path so that the drhouse package can be imported.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import drhouse.core.llm as llm
import drhouse.cli as cli


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------
@pytest.fixture(autouse=True)
def reset_env_and_cache(monkeypatch):
    """Ensure a clean environment and clear the client cache before each test."""
    original_env = os.environ.copy()
    for key in ("PERUN_BASE_URL", "PERUN_API_KEY", "PERUN_MODEL"):
        os.environ.pop(key, None)
    # clear cache; client may be monkeypatched later, guard with hasattr
    if hasattr(llm.client, "cache_clear"):
        llm.client.cache_clear()
    yield
    os.environ.clear()
    os.environ.update(original_env)
    if hasattr(llm.client, "cache_clear"):
        llm.client.cache_clear()


# ----------------------------------------------------------------------
# llm._load_env tests
# ----------------------------------------------------------------------
def test_load_env_import_error(monkeypatch):
    """When dotenv cannot be imported, _load_env should silently return."""
    real_import = builtins.__import__

    def fake_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "dotenv":
            raise ImportError("no dotenv")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    llm._load_env()


def test_load_env_reads_perun_env(monkeypatch, tmp_path):
    """When a perun.env file exists under ROOT, load_dotenv should be called."""
    calls = []

    def fake_load_dotenv(path, override=False):
        calls.append((Path(path), override))

    dummy_dotenv = types.SimpleNamespace(load_dotenv=fake_load_dotenv)
    monkeypatch.setitem(sys.modules, "dotenv", dummy_dotenv)

    perun_file = tmp_path / "perun.env"
    perun_file.write_text("PERUN_BASE_URL=https://example.com\nPERUN_API_KEY=secret", encoding='utf-8')
    monkeypatch.setattr(llm, "ROOT", tmp_path)

    llm._load_env()
    assert calls == [(perun_file, False)]


# ----------------------------------------------------------------------
# llm.client / available / model tests
# ----------------------------------------------------------------------
def test_client_returns_none_when_missing_env(monkeypatch):
    """client() should return None if required env vars are absent."""
    assert llm.client() is None
    assert not llm.available()


def test_client_returns_openai_instance(monkeypatch):
    """client() should instantiate OpenAI with env vars."""
    os.environ["PERUN_BASE_URL"] = "http://api"
    os.environ["PERUN_API_KEY"] = "key123"

    captured = {}

    class FakeOpenAI:
        def __init__(self, base_url, api_key, timeout):
            captured["base_url"] = base_url
            captured["api_key"] = api_key
            captured["timeout"] = timeout

    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=FakeOpenAI))
    client = llm.client()
    assert isinstance(client, FakeOpenAI)
    assert captured == {"base_url": "http://api", "api_key": "key123", "timeout": 90}
    assert llm.available()


def test_model_default_and_custom(monkeypatch):
    assert llm.model() == llm.DEFAULT_MODEL
    os.environ["PERUN_MODEL"] = "custom-model"
    assert llm.model() == "custom-model"


# ----------------------------------------------------------------------
# llm.chat tests
# ----------------------------------------------------------------------
class _FakeClientFactory:
    """Callable that mimics the cached client function and provides a cache_clear method."""

    def __init__(self, client_instance):
        self._client = client_instance

    def __call__(self):
        return self._client

    def cache_clear(self):
        pass


def test_chat_raises_when_no_client(monkeypatch):
    with pytest.raises(RuntimeError, match="LLM not configured"):
        llm.chat([{"role": "user", "content": "hi"}])


def test_chat_returns_stripped_content(monkeypatch):
    class FakeChoice:
        def __init__(self, content):
            self.message = types.SimpleNamespace(content=content)

    class FakeCompletions:
        def create(self, **kwargs):
            return types.SimpleNamespace(choices=[FakeChoice("  hello world  ")])

    class FakeChat:
        completions = FakeCompletions()

    class FakeClient:
        chat = FakeChat()

    monkeypatch.setattr(llm, "client", _FakeClientFactory(FakeClient()))
    out = llm.chat([{"role": "user", "content": "x"}])
    assert out == "hello world"


def test_chat_returns_empty_string_when_content_none(monkeypatch):
    class FakeChoice:
        def __init__(self):
            self.message = types.SimpleNamespace(content=None)

    class FakeCompletions:
        def create(self, **kwargs):
            return types.SimpleNamespace(choices=[FakeChoice()])

    class FakeChat:
        completions = FakeCompletions()

    class FakeClient:
        chat = FakeChat()

    monkeypatch.setattr(llm, "client", _FakeClientFactory(FakeClient()))
    out = llm.chat([{"role": "user", "content": "x"}])
    assert out == ""


# ----------------------------------------------------------------------
# llm.data_dump tests
# ----------------------------------------------------------------------
class DummyDataset:
    def __init__(self, meta, tables, sources):
        self.meta = meta
        self.tables = tables
        self._sources = sources

    def source_of(self, name):
        return self._sources.get(name)


def test_data_dump_sampling_and_source(monkeypatch):
    df_small = pd.DataFrame({"a": [1, 2]})
    df_large = pd.DataFrame({"b": list(range(20))})
    sources = {"small": types.SimpleNamespace(title="SmallSrc"), "large": None}
    ds = DummyDataset(
        meta={"symptom_summary": "test symptom"},
        tables={"small": df_small, "large": df_large},
        sources=sources,
    )

    out = llm.data_dump(ds, rows_per_table=5)
    assert "PROBLEM: test symptom" in out
    assert "small (" in out and "2 rows" in out
    assert "large (" in out and "20 rows" in out
    large_section = re.search(r"large .*?\n(.+)", out, re.S).group(1)
    # CSV includes a header line, so we expect rows_per_table + 1 lines total.
    assert len(large_section.strip().splitlines()) == 5 + 1


def test_data_dump_no_source(monkeypatch):
    df = pd.DataFrame({"c": [10]})
    ds = DummyDataset(meta={}, tables={"t": df}, sources={})
    out = llm.data_dump(ds, rows_per_table=10)
    assert "t (, 1 rows)" in out


# ----------------------------------------------------------------------
# llm.naive_baseline tests
# ----------------------------------------------------------------------
class DummyEngine:
    def __init__(self, hyps):
        self.hyps = hyps


def make_chat_return(return_value):
    """Utility to monkeypatch llm.chat to return a specific string."""
    return lambda msgs, max_tokens=1500, temperature=0.2, model_name=None: return_value


@pytest.mark.parametrize(
    "chat_output,expected",
    [
        ('{"cause":"h1","reason":"blah"}', "h1"),          # valid JSON, id present
        ('{"cause":"unknown","reason":"x"} h1', "h1"),    # JSON id unknown, fallback to substring
        ('not json but h2 appears', "h2"),               # no JSON, fallback
        ('nothing matches', "unparsed"),                 # fallback fails
    ],
)
def test_naive_baseline_various_paths(monkeypatch, chat_output, expected):
    hyps = {"h1": {"name": "Hyp1"}, "h2": {"name": "Hyp2"}}
    eng = DummyEngine(hyps)
    ds = object()  # not used because data_dump is mocked

    monkeypatch.setattr(llm, "data_dump", lambda ds: "dump")
    monkeypatch.setattr(llm, "chat", make_chat_return(chat_output))

    result = llm.naive_baseline(ds, eng)
    assert result == expected


def test_naive_baseline_error_path(monkeypatch):
    hyps = {"h1": {"name": "Hyp"}}
    eng = DummyEngine(hyps)
    ds = object()
    monkeypatch.setattr(llm, "data_dump", lambda ds: "dump")
    monkeypatch.setattr(
        llm,
        "chat",
        lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("boom")),
    )
    assert llm.naive_baseline(ds, eng) == "error"


def test_naive_baseline_json_decode_error_fallback(monkeypatch):
    """
    Force a regex match that yields invalid JSON, causing JSONDecodeError.
    The function should then fall back to substring detection.
    """
    hyps = {"bad": {"name": "BadHyp"}, "good": {"name": "GoodHyp"}}
    eng = DummyEngine(hyps)
    ds = object()
    monkeypatch.setattr(llm, "data_dump", lambda ds: "dump")
    # Output contains "{bad json}" which matches the regex but is invalid JSON,
    # followed by the valid id "good" later in the string.
    bad_output = "{bad json} some text good"
    monkeypatch.setattr(llm, "chat", make_chat_return(bad_output))

    result = llm.naive_baseline(ds, eng)
    # After JSONDecodeError, fallback returns the first matching hypothesis id,
    # which is "bad" because it appears earlier in the string.
    assert result == "bad"


# ----------------------------------------------------------------------
# llm._facts, house_narrative, brainstorm tests
# ----------------------------------------------------------------------
@pytest.fixture
def sample_rep():
    return {
        "verdict_name": "FAIL",
        "confidence": 0.85,
        "first_impression_name": "Impression",
        "overturned": False,
        "chain": ["A", "B"],
        "support": [
            {"question": "Q1", "answer": "A1", "evidence": "E1"},
            {"question": "Q2", "answer": "A2", "evidence": "E2"},
        ],
        "rejected": [
            {
                "name": "R1",
                "killers": [
                    {"expected": "Eexp1", "question": "Qk1", "answer": "Ans1"},
                    {"expected": "Eexp2", "question": "Qk2", "answer": "Ans2"},
                ],
            }
        ],
        "action": "Do something",
    }


def test_facts_formatting(sample_rep):
    out = llm._facts(sample_rep)
    assert "Verdict: FAIL (posterior 85%)" in out
    assert "First impression: Impression (confirmed)" in out
    assert "Causal chain: A -> B" in out
    assert "- Q1 A1: E1" in out
    assert "- R1: expected Eexp1 for 'Qk1', got Ans1; expected Eexp2 for 'Qk2', got Ans2" in out
    assert "Recommended action: Do something" in out


def test_house_narrative_calls_chat(monkeypatch, sample_rep):
    captured = {}

    def fake_chat(messages, max_tokens=1500, temperature=0.6, model_name=None):
        captured["messages"] = messages
        captured["max_tokens"] = max_tokens
        captured["temperature"] = temperature
        return "narrative"

    monkeypatch.setattr(llm, "chat", fake_chat)
    result = llm.house_narrative(sample_rep, lang="German")
    assert result == "narrative"
    sys_msg = captured["messages"][0]["content"]
    assert "Language: German" in sys_msg
    assert llm._facts(sample_rep) in captured["messages"][1]["content"]


def test_brainstorm_calls_chat(monkeypatch, sample_rep):
    captured = {}

    def fake_chat(messages, max_tokens=1500, temperature=0.5, model_name=None):
        captured["messages"] = messages
        captured["temperature"] = temperature
        return "ideas"

    monkeypatch.setattr(llm, "chat", fake_chat)
    result = llm.brainstorm(sample_rep, case_title="Case X", known=["h1", "h2"])
    assert result == "ideas"
    prompt = captured["messages"][0]["content"]
    assert "Problem: Case X" in prompt
    assert "Known hypotheses already tested: h1, h2." in prompt
    assert "Established facts:\n" in prompt


# ----------------------------------------------------------------------
# CLI tests
# ----------------------------------------------------------------------
class DummyDS:
    def __init__(self, truth=None):
        self.truth = truth


class DummyEngineCLI:
    def __init__(self, ds):
        self.ds = ds

    def run(self):
        return "invocation"


def test_cli_with_truth_correct(monkeypatch, tmp_path, capsys):
    ds = DummyDS(truth={"cause": "c1"})
    rep = {"verdict": "c1"}
    monkeypatch.setattr(cli, "make", lambda target, mode, noise, seed: ds)
    monkeypatch.setattr(cli, "load_dataset", lambda path, with_truth: ds)
    monkeypatch.setattr(cli, "Engine", DummyEngineCLI)
    monkeypatch.setattr(cli, "build_report", lambda eng, inv: rep)
    monkeypatch.setattr(cli, "render_text", lambda rep, inv, eng: "REPORT")
    monkeypatch.setattr(Path, "is_dir", lambda self: False)

    exit_code = cli.main(["scenarioX", "--mode", "hidden", "--noise", "0.0", "--seed", "1"])
    captured = capsys.readouterr().out
    assert exit_code == 0
    assert "REPORT" in captured
    assert "GROUND TRUTH: c1 -> CORRECT" in captured


def test_cli_with_truth_wrong(monkeypatch, tmp_path, capsys):
    ds = DummyDS(truth={"cause": "c1"})
    rep = {"verdict": "c2"}
    monkeypatch.setattr(cli, "make", lambda *a: ds)
    monkeypatch.setattr(cli, "Engine", DummyEngineCLI)
    monkeypatch.setattr(cli, "build_report", lambda eng, inv: rep)
    monkeypatch.setattr(cli, "render_text", lambda *a: "R")
    monkeypatch.setattr(Path, "is_dir", lambda self: False)

    cli.main(["scen", "--mode", "hidden"])
    out = capsys.readouterr().out
    assert "GROUND TRUTH: c1 -> WRONG" in out


def test_cli_without_truth(monkeypatch, capsys):
    ds = DummyDS(truth=None)
    rep = {"verdict": "any"}
    monkeypatch.setattr(cli, "make", lambda *a: ds)
    monkeypatch.setattr(cli, "Engine", DummyEngineCLI)
    monkeypatch.setattr(cli, "build_report", lambda eng, inv: rep)
    monkeypatch.setattr(cli, "render_text", lambda *a: "TXT")
    monkeypatch.setattr(Path, "is_dir", lambda self: False)

    cli.main(["foo"])
    out = capsys.readouterr().out
    assert "GROUND TRUTH" not in out
    assert "TXT" in out


def test_cli_uses_load_dataset_when_dir(monkeypatch, tmp_path, capsys):
    ds = DummyDS(truth=None)
    rep = {"verdict": "x"}
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    monkeypatch.setattr(cli, "load_dataset", lambda path, with_truth: ds)
    monkeypatch.setattr(cli, "Engine", DummyEngineCLI)
    monkeypatch.setattr(cli, "build_report", lambda eng, inv: rep)
    monkeypatch.setattr(cli, "render_text", lambda *a: "DIR")
    # Path.is_dir will be True for the real directory
    exit_code = cli.main([str(data_dir)])
    assert exit_code == 0
    assert "DIR" in capsys.readouterr().out


def test_cli_entrypoint_via_runpy(monkeypatch, tmp_path):
    ds = DummyDS(truth={"cause": "c"})
    rep = {"verdict": "c"}
    monkeypatch.setattr(cli, "make", lambda *a: ds)
    monkeypatch.setattr(cli, "Engine", DummyEngineCLI)
    monkeypatch.setattr(cli, "build_report", lambda eng, inv: rep)
    monkeypatch.setattr(cli, "render_text", lambda *a: "E")

    # No Path.is_dir patch here: runpy re-imports the CLI and the engine needs glob() to find its cases.
    # Set argv as required: single positional target plus mode flag
    monkeypatch.setattr(sys, "argv", ["drhouse.cli", "hero_dsl", "--mode", "hidden"])
    with pytest.raises(SystemExit) as exc:
        runpy.run_module("drhouse.cli", run_name="__main__")
    assert exc.value.code == 0


def test_cli_entrypoint_via_runpy_default_argv(monkeypatch):
    """
    Verify that the __main__ block works when sys.argv mimics the typical
    ``python -m drhouse.cli <target>`` pattern.
    """
    # Import the modules that cli imports so we can monkeypatch them before
    # runpy loads a fresh copy of drhouse.cli.
    import drhouse.data.generator as generator_mod
    import drhouse.core.engine as engine_mod
    import drhouse.core.loaders as loaders_mod
    import drhouse.core.report as report_mod

    ds = DummyDS(truth={"cause": "x"})
    rep = {"verdict": "x"}

    # Stub out the heavy functions at their original import locations.
    monkeypatch.setattr(generator_mod, "make", lambda *a: ds)
    monkeypatch.setattr(engine_mod, "Engine", DummyEngineCLI)
    monkeypatch.setattr(loaders_mod, "load_dataset", lambda path, with_truth: ds)
    monkeypatch.setattr(report_mod, "build_report", lambda eng, inv: rep)
    monkeypatch.setattr(report_mod, "render_text", lambda *a: "OUT")
    monkeypatch.setattr(Path, "is_dir", lambda self: False)

    # Provide a minimal argv: script name and a single target.
    monkeypatch.setattr(sys, "argv", ["drhouse.cli", "some_target"])
    with pytest.raises(SystemExit) as exc:
        runpy.run_module("drhouse.cli", run_name="__main__")
    assert exc.value.code == 0
