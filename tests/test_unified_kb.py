"""Learned KB over the unified dataset: no label leakage, engine runs, beats prior-only."""
import pytest

from drhouse.core.engine import Engine
from drhouse.core.status import investigation_status
from drhouse.data import unified, unified_kb

pytestmark = pytest.mark.skipif(not unified.DEFAULT_DATASET_PATH.exists(), reason="unified dataset missing")


def test_fit_uses_only_requested_splits_and_builds_valid_kb():
    model = unified_kb.fit("optical_soft", ("train",))
    assert model.n_train == len(unified_kb.records("optical_soft", "train"))
    assert set(model.priors) == set(model.classes)
    assert abs(sum(model.priors.values()) + unified_kb.UNKNOWN_PRIOR - 1.0) < 1e-9
    for h in model.classes:
        assert all(0.0 < p < 1.0 for p in model.expects[h].values())


def test_load_record_ignores_labels_and_engine_runs():
    model = unified_kb.fit("optical_soft", ("train",))
    rec = unified_kb.records("optical_soft", "val")[0]
    blind = unified.strip_labels(rec)
    ds, kb = unified_kb.load_record(blind, model)
    assert ds.truth is None  # nothing from ground_truth reaches the engine
    ds_l, kb_l = unified_kb.load_record(rec, model)
    assert kb == kb_l  # the case definition does not depend on the label
    eng = Engine(ds, kb)
    inv = eng.run()
    assert inv.verdict in set(model.classes) | {"unknown"}
    assert investigation_status(eng, inv)["status"] in {"DIAGNOSED", "UNDETERMINED", "MULTIPLE"}


def test_learned_kb_beats_prior_only_on_val():
    from drhouse.eval.unified_bench import run, summarize
    s = summarize(run("val", ("train",), ("optical_soft",))).loc["optical_soft"]
    assert s.top1 > s.prior_only + 0.2
    assert s.diag_wrong <= 0.05
