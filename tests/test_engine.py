import copy

import pandas as pd
import pytest

from drhouse.core.engine import Engine, find_case
from drhouse.core.primitives import in_windows
from drhouse.core.status import investigation_status
from drhouse.data.generator import GENERATORS, make, make_raw
from drhouse.core.loaders import clean


@pytest.mark.parametrize("scenario", list(GENERATORS))
@pytest.mark.parametrize("mode", ["hidden", "obvious"])
def test_engine_finds_ground_truth(scenario, mode):
    ds = make(scenario, mode, noise=0.5, seed=7)
    inv = Engine(ds).run()
    assert inv.verdict == ds.truth["cause"]


@pytest.mark.parametrize("scenario", list(GENERATORS))
def test_obvious_hypothesis_falls(scenario):
    ds = make(scenario, "hidden", noise=0.3, seed=3)
    eng = Engine(ds)
    inv = eng.run()
    obvious = max(eng.hyps, key=lambda h: eng.hyps[h]["prior"])
    assert eng.hyps[obvious].get("obvious")
    assert inv.final.posterior[obvious] < eng.hyps[obvious]["prior"] * 0.6


def test_house_flags_base_rate_bias_in_round_zero():
    ds = make("hero_dsl", "hidden", 0.3, 1)
    inv = Engine(ds).run()
    kinds = {p["kind"] for p in inv.rounds[0].critique["points"]}
    assert "bias" in kinds and "untested" in kinds
    assert not inv.rounds[0].critique["accept"]


def test_utc_source_is_converted_to_local_time():
    raw = make_raw("hero_dsl", "hidden", 0.0, 1)
    first_raw = pd.to_datetime(raw.tables["nms_util"]["time"]).min()
    ds = clean(raw)
    first_clean = ds.tables["nms_util"]["time"].min()
    assert first_clean - first_raw == pd.Timedelta(hours=2)  # CEST
    assert any("UTC" in q for q in ds.quality)


def test_missing_source_is_untested_not_crash():
    ds = make("hero_dsl", "hidden", 0.3, 1)
    ds.sources.pop("line")
    inv = Engine(ds).run()
    assert inv.measured.get("line_errors") is None or inv.measured["line_errors"].result.value is None


def test_in_windows():
    w = [(pd.Timestamp("2026-10-01 10:00"), pd.Timestamp("2026-10-01 12:00"))]
    t = pd.Series(pd.to_datetime(["2026-10-01 09:59", "2026-10-01 10:00", "2026-10-01 11:59", "2026-10-01 12:00"]))
    assert in_windows(t, w).tolist() == [False, True, True, False]


@pytest.mark.parametrize("scenario", list(GENERATORS))
@pytest.mark.parametrize("mode", ["hidden", "obvious"])
def test_full_data_is_diagnosed(scenario, mode):
    eng = Engine(make(scenario, mode, noise=0.3, seed=11))
    assert investigation_status(eng, eng.run())["status"] == "DIAGNOSED"


@pytest.mark.parametrize("scenario", list(GENERATORS))
def test_without_extra_sources_no_cause_is_claimed(scenario):
    ds = make(scenario, "hidden", noise=0.3, seed=11)
    initial = set(Engine(ds).case["initial_sources"])
    for source in set(ds.sources) - initial:
        ds.sources.pop(source)
    eng = Engine(ds)
    status = investigation_status(eng, eng.run())
    assert status["status"] == "UNDETERMINED" and status["status_reasons"] and status["missing_data"]


@pytest.mark.parametrize("scenario", list(GENERATORS))
@pytest.mark.parametrize("mode", ["hidden", "obvious"])
def test_cause_missing_from_knowledge_base_is_not_claimed(scenario, mode):
    ds = make(scenario, mode, noise=0.3, seed=11)
    case = copy.deepcopy(find_case(ds.case))
    case["hypotheses"].pop(ds.truth["cause"])
    eng = Engine(ds, case)
    assert investigation_status(eng, eng.run())["status"] == "UNDETERMINED"


@pytest.mark.parametrize("scenario", list(GENERATORS))
@pytest.mark.parametrize("mode", ["hidden", "obvious"])
def test_house_and_status_never_contradict(scenario, mode):
    from drhouse.core.status import evaluate_status

    ds = make(scenario, mode, noise=0.3, seed=17)
    eng = Engine(ds)
    inv = eng.run()
    # Final round critique matches investigation_status
    final_st = investigation_status(eng, inv)
    assert inv.final.critique["accept"] == (final_st["status"] == "DIAGNOSED")
    # Every intermediate round critique matches evaluate_status on that round's sources
    seen_obs: list[str] = []
    for r in inv.rounds:
        seen_obs.extend(r.new_obs)
        measured_map = {o: inv.measured[o] for o in seen_obs}
        st_r = evaluate_status(eng, r.posterior, measured_map, set(r.sources), post_u=r.posterior_uniform)
        assert r.critique["accept"] == (st_r["status"] == "DIAGNOSED")


@pytest.mark.parametrize("scenario", list(GENERATORS))
@pytest.mark.parametrize("mode", ["hidden", "obvious"])
def test_early_stop_preserves_verdict_and_never_exceeds_full_rounds(scenario, mode):
    ds = make(scenario, mode, noise=0.3, seed=19)
    inv_full = Engine(ds, early_stop=False).run()
    inv_es = Engine(ds, early_stop=True).run()
    assert inv_es.verdict == inv_full.verdict
    assert len(inv_es.rounds) <= len(inv_full.rounds)
    if inv_es.early_stopped:
        assert len(inv_es.rounds) < len(inv_full.rounds)
        assert inv_es.final.critique["accept"] is True


def test_build_report_contract_and_strict_json_serialization():
    import json
    from drhouse.core.report import build_report, evidence_matrix, render_text

    ds = make("hero_dsl", "hidden", noise=0.3, seed=11)
    eng = Engine(ds)
    inv = eng.run()
    rep = build_report(eng, inv)
    for key in ("status", "status_reasons", "missing_data", "verdict", "verdict_name", "raw_margin", "flip_margin", "early_stopped"):
        assert key in rep
    # Must serialize cleanly without NaN or Infinity
    serialized = json.dumps(rep, allow_nan=False)
    assert '"DIAGNOSED"' in serialized
    mat = evidence_matrix(eng, inv)
    assert len(mat) == len(eng.obs_defs)
    txt = render_text(rep, inv, eng)
    assert "VERDICT:" in txt and "WHY NOT:" in txt


def test_single_hypothesis_status_does_not_crash():
    from drhouse.core.status import evaluate_status

    ds = make("hero_dsl", "hidden", noise=0.0, seed=5)
    case = copy.deepcopy(find_case(ds.case))
    keep = ds.truth["cause"]
    case["hypotheses"] = {keep: case["hypotheses"][keep]}
    eng = Engine(ds, case)
    inv = eng.run()
    st = evaluate_status(eng, inv.final.posterior, inv.measured, set(inv.final.sources), post_u=inv.final.posterior_uniform)
    assert st["status"] in ("DIAGNOSED", "UNDETERMINED")
    assert st["flip_margin"] is None

