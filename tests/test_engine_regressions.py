import pytest
from drhouse.core.engine import Engine
from drhouse.core.primitives import PRIMITIVES
from drhouse.core.status import investigation_status
from drhouse.data.generator import make, GENERATORS


def _run_and_check(eng):
    """Helper that runs the engine and returns the status dict."""
    inv = eng.run()
    return investigation_status(eng, inv)


def test_failed_observation_appears_in_missing_data_unique_primitive(monkeypatch):
    # Use the first generator (any synthetic scenario)
    ds = make(list(GENERATORS)[0], "hidden", 0.0, 100)
    eng = Engine(ds)

    # Find an observation whose primitive is *unique* (no other obs shares it)
    primitive_counts = {}
    for odef in eng.obs_defs.values():
        primitive_counts[odef["primitive"]] = primitive_counts.get(odef["primitive"], 0) + 1

    unique_obs = None
    for obs_id, odef in eng.obs_defs.items():
        if primitive_counts[odef["primitive"]] == 1:
            unique_obs = obs_id
            break
    assert unique_obs is not None, "No uniquely‑primitive observation found in this scenario."

    # Monkey‑patch the primitive to raise an exception
    def boom(*_, **__):
        raise RuntimeError("boom")

    primitive_name = eng.obs_defs[unique_obs]["primitive"]
    monkeypatch.setitem(PRIMITIVES, primitive_name, boom)

    status = _run_and_check(eng)

    # The source(s) of the failing observation must appear in missing_data
    failing_sources = set(eng.obs_defs[unique_obs]["sources"])
    missing_sources = {item["source"] for item in status["missing_data"]}
    assert failing_sources & missing_sources, "Failed observation's source not reported as missing."

    # The exception text must be recorded in dataset quality
    assert any("boom" in q for q in ds.quality), "Exception message not found in ds.quality."

    # The status reasons must not contain the generic success message
    assert not any("All checks passed" in r for r in status["status_reasons"])


def test_failed_observation_appears_in_missing_data_shared_primitive(monkeypatch):
    # Use a different synthetic scenario to increase coverage
    ds = make(list(GENERATORS)[1], "hidden", 0.0, 101)
    eng = Engine(ds)

    # Find a primitive that is used by more than one observation
    primitive_counts = {}
    for odef in eng.obs_defs.values():
        primitive_counts[odef["primitive"]] = primitive_counts.get(odef["primitive"], 0) + 1

    shared_obs = None
    for obs_id, odef in eng.obs_defs.items():
        if primitive_counts[odef["primitive"]] > 1:
            shared_obs = obs_id
            break
    assert shared_obs is not None, "No shared‑primitive observation found in this scenario."

    # Create a new primitive key so we don't affect the other observations
    new_prim = f"boom_{shared_obs}"
    def boom(*_, **__):
        raise RuntimeError("boom")

    # Register the new primitive and point the chosen observation to it
    monkeypatch.setitem(PRIMITIVES, new_prim, boom)
    eng.obs_defs[shared_obs]["primitive"] = new_prim

    status = _run_and_check(eng)

    # Verify source appears in missing_data
    failing_sources = set(eng.obs_defs[shared_obs]["sources"])
    missing_sources = {item["source"] for item in status["missing_data"]}
    assert failing_sources & missing_sources, "Failed observation's source not reported as missing (shared primitive)."

    # Verify exception recorded
    assert any("boom" in q for q in ds.quality), "Exception message not recorded in ds.quality (shared primitive)."

    # Ensure generic success reason is absent
    assert not any("All checks passed" in r for r in status["status_reasons"])
