import pytest

from drhouse.core.bias import anchoring_report
from drhouse.core.engine import Engine
from drhouse.data.generator import GENERATORS, make


@pytest.mark.parametrize("scenario", list(GENERATORS))
def test_trap_is_flagged_and_control_is_not(scenario):
    trap = Engine(make(scenario, "hidden", 0.3, 401))
    a = anchoring_report(trap, trap.run())
    assert a["changed"] and a["anchor_risk"] in ("HIGH", "MEDIUM")
    assert a["why_changed"] and a["ads"] > 0
    ctrl = Engine(make(scenario, "obvious", 0.3, 401))
    b = anchoring_report(ctrl, ctrl.run())
    assert not b["changed"] and b["anchor_risk"] == "LOW" and b["why_changed"] == []


def test_report_shape_and_ranges():
    eng = Engine(make("hero_dsl", "hidden", 0.6, 402))
    a = anchoring_report(eng, eng.run())
    for k in ("prior_leader", "first_impression", "final", "ads", "anchor_risk", "evidence_share", "ledger", "headline"):
        assert k in a
    assert 0 <= a["evidence_share"] <= 1
    assert 1 <= len(a["ledger"]) <= 3 and all(l["id"] != "unknown" for l in a["ledger"])
    assert set(a["headline"]) >= {"first_impression", "final_verdict", "why", "bias_warning"}
