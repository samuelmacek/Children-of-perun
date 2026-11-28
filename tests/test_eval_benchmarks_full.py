import importlib
import json
import math
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

# ----------------------------------------------------------------------
# Helpers – fake objects used across many tests
# ----------------------------------------------------------------------
class ListLike(list):
    """List subclass that allows pop by value (string) as well as by index."""
    def pop(self, key=...):
        if isinstance(key, str):
            # remove first occurrence of the value
            for i, v in enumerate(self):
                if v == key:
                    return super().pop(i)
            raise ValueError(f"{key!r} not in list")
        return super().pop(key)

class DummyDataset:
    """Minimal dataset mimicking the real ones used by the benchmarks."""
    def __init__(self, cause: str = "c1"):
        self.truth = {"cause": cause, "service": "svc1", "fault": "faultA"}
        # use ListLike so that pop(lost) works with a string
        self.sources = ListLike(["src1", "src2"])
        self.case = {"initial_sources": []}
        # storm table used by huawei benchmark
        self.tables = {
            "storm": pd.DataFrame(
                {"alarm": [cause, "c2"], "loud_rank": [1, 2]}
            )
        }

class FakeFinal:
    def __init__(self, verdict):
        self.posterior = {verdict: 0.9, "other": 0.1}
        self.critique = {"accept": True}

class FakeRound:
    def __init__(self, verdict):
        self.posterior = {verdict: 0.8, "other": 0.2}
        # include accept key to satisfy benchmark expectations
        self.critique = {"accept": True}

class FakeInv:
    """Fake investigation result used by all benchmarks."""
    def __init__(self, ds: DummyDataset):
        self.verdict = ds.truth["cause"]
        self.final = FakeFinal(self.verdict)
        self.rounds = [FakeRound(self.verdict)]
        self.measured = {}  # may be populated by specific tests

    def stop_round(self):
        return 1

class FakeEngine:
    """Engine stub that simply returns a FakeInv."""
    def __init__(self, ds, kb=None, early_stop: bool = False):
        self.ds = ds
        self.kb = kb
        self.early_stop = early_stop
        self.hyps = {
            "c1": {"prior": 0.6, "service": "svc1"},
            "c2": {"prior": 0.4, "service": "svc2"},
        }
        self.case = {"initial_sources": []}

    def run(self):
        return FakeInv(self.ds)

def fake_make(*args, **kwargs):
    """Generator stub – always returns the same dummy dataset."""
    return DummyDataset()

def fake_investigation_status(eng, inv):
    """Always report a diagnosed status with fixed margins."""
    return {"status": "DIAGNOSED", "raw_margin": 0.5, "flip_margin": 0.2}

def fake_service_ranking(posterior, hyps):
    """Rank services by posterior probability using the hyps mapping."""
    items = [
        (hyps.get(h, {}).get("service", "unknown"), v)
        for h, v in posterior.items()
    ]
    items.sort(key=lambda x: -x[1])
    return items

# ----------------------------------------------------------------------
# Global fixture – ensure the repository root is on sys.path
# ----------------------------------------------------------------------
@pytest.fixture(autouse=True, scope="session")
def add_repo_to_path():
    repo_root = Path(__file__).resolve().parents[1]
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))
    yield

# ----------------------------------------------------------------------
# Benchmark tests
# ----------------------------------------------------------------------
@pytest.fixture(autouse=True)
def patch_benchmark_deps(monkeypatch):
    import drhouse.eval.benchmark as benchmark

    monkeypatch.setattr(benchmark, "make", fake_make, raising=False)
    monkeypatch.setattr(benchmark, "Engine", FakeEngine, raising=False)
    monkeypatch.setattr(
        benchmark,
        "investigation_status",
        fake_investigation_status,
        raising=False,
    )
    monkeypatch.setattr(benchmark, "GENERATORS", {"dummy": None}, raising=False)
    yield

def test_benchmark_run_basic():
    from drhouse.eval import benchmark

    df = benchmark.run(seeds=1, noises=(0.0,), use_llm=False, scenarios=["dummy"])
    # Two modes (hidden, obvious) → two rows
    assert len(df) == 2
    for _, row in df.iterrows():
        assert row["scenario"] == "dummy"
        assert row["mode"] in ("hidden", "obvious")
        assert row["noise"] == 0.0
        assert row["seed"] == 0
        assert row["truth"] == "c1"
        assert row["engine"] == "c1"
        assert row["ok_prior_only"] is True
        assert row["ok_first_impression"] is True
        # LLM fields should be absent
        assert "llm_naive" not in row

def test_benchmark_run_with_llm(monkeypatch):
    from drhouse.eval import benchmark

    # Patch the naive_baseline function inside the already‑imported llm module.
    from drhouse.core import llm as llm_mod
    monkeypatch.setattr(llm_mod, "naive_baseline", lambda ds, eng: ds.truth["cause"])

    df = benchmark.run(seeds=1, noises=(0.0,), use_llm=True, scenarios=["dummy"])
    row = df.iloc[0]
    assert row["llm_naive"] == "c1"
    # ``ok_llm_naive`` may be a NumPy bool; compare truthiness instead of identity.
    assert bool(row["ok_llm_naive"]) is True

def test_benchmark_main(monkeypatch, tmp_path, capsys):
    import drhouse.eval.benchmark as benchmark

    # Provide a minimal DataFrame with required columns for grouping
    fake_df = pd.DataFrame(
        [
            {
                "scenario": "dummy",
                "mode": "hidden",
                "noise": 0.0,
                "ok_engine": True,
                "ok_prior_only": True,
                "ok_first_impression": True,
            }
        ]
    )
    monkeypatch.setattr(benchmark, "run", lambda *a, **k: fake_df)

    monkeypatch.setattr(benchmark, "OUT", tmp_path / "benchmark.csv")

    class DummyArgs:
        seeds = 1
        llm = False
        scenario = None

    monkeypatch.setattr(
        benchmark.argparse.ArgumentParser, "parse_args", lambda self: DummyArgs()
    )

    written = {}

    def fake_to_csv(self, path, index=False):
        written["path"] = path
        written["df"] = self.copy()

    monkeypatch.setattr(pd.DataFrame, "to_csv", fake_to_csv, raising=False)

    benchmark.main()
    captured = capsys.readouterr().out
    assert written["path"] == benchmark.OUT
    assert "hidden" in captured  # aggregation prints mode header

def test_benchmark_main_via_runpy(monkeypatch, tmp_path):
    # Prepare stubs before the module is imported via runpy
    fake_mod = SimpleNamespace(make=fake_make, GENERATORS={"dummy": None})
    monkeypatch.setitem(sys.modules, "drhouse.data.generator", fake_mod)
    monkeypatch.setitem(
        sys.modules, "drhouse.core.engine", SimpleNamespace(Engine=FakeEngine)
    )
    monkeypatch.setitem(
        sys.modules,
        "drhouse.core.status",
        SimpleNamespace(investigation_status=fake_investigation_status),
    )
    # Use seeds=1 to generate rows (avoid empty DataFrame)
    class DummyArgs:
        seeds = 1
        llm = False
        scenario = None

    monkeypatch.setattr(
        "argparse.ArgumentParser.parse_args", lambda self: DummyArgs()
    )
    monkeypatch.setattr(
        pd.DataFrame, "to_csv", lambda self, path, index=False: None, raising=False
    )
    runpy.run_module("drhouse.eval.benchmark", run_name="__main__")

# ----------------------------------------------------------------------
# Huawei benchmark tests
# ----------------------------------------------------------------------
@pytest.fixture(autouse=True)
def patch_huawei_deps(monkeypatch):
    import drhouse.eval.huawei_bench as huawei_bench

    monkeypatch.setattr(
        huawei_bench,
        "list_cases",
        lambda: ["net1_caseA"],
        raising=False,
    )
    monkeypatch.setattr(
        huawei_bench,
        "load_case",
        lambda c: (DummyDataset(cause="c1"), None),
        raising=False,
    )
    monkeypatch.setattr(huawei_bench, "Engine", FakeEngine, raising=False)
    yield

def test_huawei_main(monkeypatch, tmp_path, capsys):
    from drhouse.eval import huawei_bench

    monkeypatch.setattr(huawei_bench, "OUT", tmp_path / "huawei_results.csv")
    written = {}

    def fake_to_csv(self, path, index=False):
        written["path"] = path
        written["df"] = self.copy()

    monkeypatch.setattr(pd.DataFrame, "to_csv", fake_to_csv, raising=False)

    huawei_bench.main()
    out = capsys.readouterr().out
    assert written["path"] == huawei_bench.OUT
    df = written["df"]
    # ``top1`` and ``top3`` are NumPy bools; compare via ``bool``.
    assert bool(df.iloc[0]["top1"]) is True
    assert bool(df.iloc[0]["top3"]) is True
    assert "first_impression" in df.columns
    assert "loudest" in df.columns
    assert "overall" in out

def test_huawei_main_via_runpy(monkeypatch, tmp_path):
    monkeypatch.setitem(
        sys.modules,
        "drhouse.data.huawei_alarms",
        SimpleNamespace(
            list_cases=lambda: ["net1_caseA"],
            load_case=lambda c: (DummyDataset(cause="c1"), None),
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "drhouse.core.engine",
        SimpleNamespace(Engine=FakeEngine),
    )
    import drhouse.eval.huawei_bench as hb

    monkeypatch.setattr(hb, "OUT", tmp_path / "huawei_results.csv")
    monkeypatch.setattr(
        pd.DataFrame, "to_csv", lambda self, path, index=False: None, raising=False
    )
    runpy.run_module("drhouse.eval.huawei_bench", run_name="__main__")

# ----------------------------------------------------------------------
# RCAEval benchmark tests
# ----------------------------------------------------------------------
@pytest.fixture(autouse=True)
def patch_rcaeval_deps(monkeypatch):
    import drhouse.eval.rcaeval_bench as rcaeval

    monkeypatch.setattr(
        rcaeval,
        "list_cases",
        lambda: ["case1", "case2"],
        raising=False,
    )
    monkeypatch.setattr(
        rcaeval,
        "load_case",
        lambda c: (DummyDataset(cause="c1"), None),
        raising=False,
    )
    monkeypatch.setattr(
        rcaeval,
        "service_ranking",
        fake_service_ranking,
        raising=False,
    )
    monkeypatch.setattr(rcaeval, "Engine", FakeEngine, raising=False)
    yield

def test_rcaeval_evaluate_basic(monkeypatch):
    import drhouse.eval.rcaeval_bench as rca

    class EngineWithMeasured(FakeEngine):
        def run(self):
            inv = super().run()
            # Provide measured objects that will trigger max_z logic.
            inv.measured = {
                "svc1|objA": SimpleNamespace(
                    result=SimpleNamespace(details={"z": 2.5})
                ),
                "svc2|objB": SimpleNamespace(
                    result=SimpleNamespace(details={"z": -1.0})
                ),
                # Include a workload entry that must be ignored.
                "svc1|workload": SimpleNamespace(
                    result=SimpleNamespace(details={"z": 5.0})
                ),
            }
            return inv

    monkeypatch.setattr(rca, "Engine", EngineWithMeasured, raising=False)

    res = rca.evaluate("case1")
    assert res["truth_service"] == "svc1"
    assert res["verdict"] == "c1"
    assert res["top_service"] == "svc1"
    assert res["ac1"] is True
    assert res["ac3"] is True
    assert res["fault1"] is True
    assert res["first_ac1"] is True
    # maxz_ac1/3 should be True because svc1 appears in the filtered zs list.
    assert res["maxz_ac1"] is True
    assert res["maxz_ac3"] is True
    assert math.isclose(res["confidence"], 0.9, rel_tol=1e-3)

def test_rcaeval_main(monkeypatch, tmp_path, capsys):
    import drhouse.eval.rcaeval_bench as rca

    monkeypatch.setattr(rca, "OUT", tmp_path / "rcaeval_results.csv")
    written = {}

    def fake_to_csv(self, path, index=False):
        written["path"] = path
        written["df"] = self.copy()

    monkeypatch.setattr(pd.DataFrame, "to_csv", fake_to_csv, raising=False)

    class DummyArgs:
        prefix = None
        limit = None
        llm = False
        out = rca.OUT

    monkeypatch.setattr(
        rca.argparse.ArgumentParser, "parse_args", lambda self: DummyArgs()
    )

    rca.main()
    out = capsys.readouterr().out
    assert written["path"] == rca.OUT
    df = written["df"]
    assert len(df) == 2  # two cases
    assert "overall" in out

def test_rcaeval_main_with_limit(monkeypatch, tmp_path):
    """Ensure the ``--limit`` argument truncates the case list."""
    import drhouse.eval.rcaeval_bench as rca

    monkeypatch.setattr(rca, "OUT", tmp_path / "rcaeval_limited.csv")
    captured = {}

    def fake_to_csv(self, path, index=False):
        captured["df"] = self.copy()

    monkeypatch.setattr(pd.DataFrame, "to_csv", fake_to_csv, raising=False)

    class DummyArgs:
        prefix = None
        limit = 1  # only one case should be processed
        llm = False
        out = rca.OUT

    monkeypatch.setattr(
        rca.argparse.ArgumentParser, "parse_args", lambda self: DummyArgs()
    )

    rca.main()
    df = captured["df"]
    assert len(df) == 1  # limit enforced

def test_rcaeval_main_via_runpy(monkeypatch, tmp_path):
    monkeypatch.setitem(
        sys.modules,
        "drhouse.data.rcaeval",
        SimpleNamespace(
            list_cases=lambda: ["case1"],
            load_case=lambda c: (DummyDataset(cause="c1"), None),
            service_ranking=fake_service_ranking,
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "drhouse.core.engine",
        SimpleNamespace(Engine=FakeEngine),
    )
    import drhouse.eval.rcaeval_bench as rcb

    monkeypatch.setattr(rcb, "OUT", tmp_path / "rcaeval_results.csv")
    monkeypatch.setattr(
        pd.DataFrame, "to_csv", lambda self, path, index=False: None, raising=False
    )
    monkeypatch.setattr(
        rcb.argparse.ArgumentParser,
        "parse_args",
        lambda self: SimpleNamespace(prefix=None, limit=None, llm=False, out=str(tmp_path / 'r.csv')),
    )
    runpy.run_module("drhouse.eval.rcaeval_bench", run_name="__main__")

# ----------------------------------------------------------------------
# Optical benchmark tests
# ----------------------------------------------------------------------
@pytest.fixture(autouse=True)
def patch_optical_deps(monkeypatch):
    import drhouse.eval.optical_bench as optical

    monkeypatch.setattr(
        optical,
        "list_cases",
        lambda: ["opt1", "opt2"],
        raising=False,
    )
    monkeypatch.setattr(
        optical,
        "load_case",
        lambda c: (DummyDataset(cause="c1"), None),
        raising=False,
    )
    monkeypatch.setattr(optical, "Engine", FakeEngine, raising=False)
    monkeypatch.setattr(
        optical,
        "investigation_status",
        fake_investigation_status,
        raising=False,
    )
    yield

def test_optical_run_one():
    from drhouse.eval import optical_bench as opt

    res = opt._run_one("opt1", early_stop=False)
    assert res["case"] == "opt1"
    assert res["early_stop"] is False
    assert res["status"] == "DIAGNOSED"
    assert res["top1_correct"] is True
    assert res["diag_ok"] is True
    assert res["house_contradiction"] is False

def test_optical_main_with_cases(monkeypatch, tmp_path, capsys):
    from drhouse.eval import optical_bench as opt

    monkeypatch.setattr(opt, "RESULT_CSV", tmp_path / "optical_results.csv")

    written = {}

    class DummyWriter:
        def __init__(self, f, fieldnames):
            written["fieldnames"] = fieldnames
            written["rows"] = []

        def writeheader(self):
            pass

        def writerows(self, rows):
            written["rows"].extend(rows)

    monkeypatch.setattr(opt.csv, "DictWriter", DummyWriter)
    opt.main()
    out = capsys.readouterr().out
    assert len(written["rows"]) == 4  # 2 cases × 2 early_stop settings
    assert "Full" in out and "Early-stop" in out

def test_optical_main_no_cases(monkeypatch, capsys):
    from drhouse.eval import optical_bench as opt

    # Override the list_cases function to return an empty list
    monkeypatch.setattr(opt, "list_cases", lambda: [], raising=False)

    opt.main()
    out = capsys.readouterr().out
    assert "No optical cases found" in out

def test_optical_main_via_runpy(monkeypatch, tmp_path):
    monkeypatch.setitem(
        sys.modules,
        "drhouse.data.optical_failure",
        SimpleNamespace(
            list_cases=lambda: ["opt1"],
            load_case=lambda c: (DummyDataset(cause="c1"), None),
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "drhouse.core.engine",
        SimpleNamespace(Engine=FakeEngine),
    )
    monkeypatch.setitem(
        sys.modules,
        "drhouse.core.status",
        SimpleNamespace(investigation_status=fake_investigation_status),
    )
    import drhouse.eval.optical_bench as ob
    monkeypatch.setattr(ob, "RESULT_CSV", tmp_path / "optical_results.csv")
    monkeypatch.setattr(
        ob.csv,
        "DictWriter",
        lambda f, fieldnames: SimpleNamespace(
            writeheader=lambda: None, writerows=lambda rows: None
        ),
    )
    out = tmp_path / "optical_runpy.csv"
    monkeypatch.setattr(sys, "argv", ["optical_bench", "--out", str(out)])
    runpy.run_module("drhouse.eval.optical_bench", run_name="__main__")

# ----------------------------------------------------------------------
# TelecomTS benchmark tests
# ----------------------------------------------------------------------
@pytest.fixture(autouse=True)
def patch_telecomts_deps(monkeypatch):
    import drhouse.eval.telecomts_bench as tt

    monkeypatch.setattr(
        tt,
        "list_cases",
        lambda: ["ts1"],
        raising=False,
    )
    monkeypatch.setattr(
        tt,
        "load_case",
        lambda c: (DummyDataset(cause="c1"), None),
        raising=False,
    )
    monkeypatch.setattr(tt, "Engine", FakeEngine, raising=False)
    monkeypatch.setattr(
        tt,
        "investigation_status",
        fake_investigation_status,
        raising=False,
    )
    yield

def test_telecomts_run_one():
    from drhouse.eval import telecomts_bench as tt

    res = tt._run_one("ts1", early_stop=True)
    assert res["case"] == "ts1"
    assert res["early_stop"] is True
    assert res["top1_correct"] is True
    assert res["diag_ok"] is True
    assert res["house_contradiction"] is False

def test_telecomts_main(monkeypatch, tmp_path, capsys):
    from drhouse.eval import telecomts_bench as tt

    monkeypatch.setattr(tt, "RESULT_CSV", tmp_path / "telecomts_results.csv")

    written = {}

    class DummyWriter:
        def __init__(self, f, fieldnames):
            written["fieldnames"] = fieldnames
            written["rows"] = []

        def writeheader(self):
            pass

        def writerows(self, rows):
            written["rows"].extend(rows)

    monkeypatch.setattr(tt.csv, "DictWriter", DummyWriter)
    tt.main()
    out = capsys.readouterr().out
    assert len(written["rows"]) == 2  # one case × two early_stop settings
    assert "Full" in out and "Early-stop" in out

def test_telecomts_main_no_cases(monkeypatch, capsys):
    from drhouse.eval import telecomts_bench as tt

    # Override the list_cases function to return an empty list
    monkeypatch.setattr(tt, "list_cases", lambda: [], raising=False)

    tt.main()
    out = capsys.readouterr().out
    assert "No TelecomTS cases found" in out

def test_telecomts_main_via_runpy(monkeypatch, tmp_path):
    monkeypatch.setitem(
        sys.modules,
        "drhouse.data.telecomts",
        SimpleNamespace(
            list_cases=lambda: ["ts1"],
            load_case=lambda c: (DummyDataset(cause="c1"), None),
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "drhouse.core.engine",
        SimpleNamespace(Engine=FakeEngine),
    )
    monkeypatch.setitem(
        sys.modules,
        "drhouse.core.status",
        SimpleNamespace(investigation_status=fake_investigation_status),
    )
    import drhouse.eval.telecomts_bench as tb
    monkeypatch.setattr(tb, "RESULT_CSV", tmp_path / "telecomts_results.csv")
    monkeypatch.setattr(
        tb.csv,
        "DictWriter",
        lambda f, fieldnames: SimpleNamespace(
            writeheader=lambda: None, writerows=lambda rows: None
        ),
    )
    out = tmp_path / "telecomts_runpy.csv"
    monkeypatch.setattr(sys, "argv", ["telecomts_bench", "--out", str(out)])
    runpy.run_module("drhouse.eval.telecomts_bench", run_name="__main__")
