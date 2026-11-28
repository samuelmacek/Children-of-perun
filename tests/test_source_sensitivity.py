import json

import pytest

from drhouse.data.generator import make, GENERATORS
from drhouse.core.engine import Engine
from drhouse.core.report import build_report, source_sensitivity


def test_source_sensitivity_structure():
    # Generate a deterministic synthetic dataset (noise=0.0)
    ds = make(list(GENERATORS)[0], "hidden", 0.0, 100)
    eng = Engine(ds)
    inv = eng.run()

    rep = build_report(eng, inv)

    # The report must contain the source_sensitivity key with a list of dicts
    assert "source_sensitivity" in rep
    ss = rep["source_sensitivity"]
    assert isinstance(ss, list)
    assert ss, "There should be at least one source with observations"

    # Every entry must have the required fields
    required_keys = {
        "source",
        "title",
        "n_obs",
        "leader_without",
        "verdict_depends_on_source",
        "own_log_lr_for_leader",
        "conflicts_with_rest",
    }
    for entry in ss:
        assert required_keys.issubset(entry.keys())
        # numeric fields are of correct type
        assert isinstance(entry["n_obs"], int)
        assert isinstance(entry["own_log_lr_for_leader"], float)


def test_source_sensitivity_negative_lr_after_flip():
    # Use the same deterministic dataset
    ds = make(list(GENERATORS)[0], "hidden", 0.0, 100)
    eng = Engine(ds)
    inv = eng.run()

    # Pick a source that contributed at least one observation and is not the first added source
    ss_initial = source_sensitivity(eng, inv)
    candidate = None
    for entry in ss_initial:
        if entry["n_obs"] > 0:
            candidate = entry["source"]
            break
    assert candidate is not None, "No suitable source found for the test"

    # Flip the boolean result of every measured observation that came from this source
    for m in inv.measured.values():
        if candidate in m.sources and m.result.value is not None:
            m.result.value = not m.result.value

    # Re‑compute source sensitivity after the flip
    ss_after = source_sensitivity(eng, inv)
    flipped_entry = next(e for e in ss_after if e["source"] == candidate)

    # The own_log_lr_for_leader should now be negative (or at least < 0)
    assert flipped_entry["own_log_lr_for_leader"] < 0.0

    # Ensure the whole report can be JSON‑serialised without NaNs
    rep = build_report(eng, inv)
    json_str = json.dumps(rep, allow_nan=False)
    # The dump must succeed; json_str is just to silence unused‑variable warnings
    assert isinstance(json_str, str)
