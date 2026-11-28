import copy
import json

from drhouse.core import abduction
from drhouse.core.engine import find_case
from drhouse.data.generator import make

GOOD = [{"id": "led_noise", "name": "LED street light impulse noise", "mechanism": "LED drivers at dusk inject noise.",
         "chain": ["LED lights", "noise", "CRC errors"], "action": "INP",
         "expects": {"line_errors": 0.95, "onset_sunset": 0.9, "conc_street": 0.88, "works_electrical": 0.75, "util_high": 0.15}}]
BAD = [{"id": "uplink", "name": "Uplink saturation", "mechanism": "too much traffic", "chain": ["peak"], "action": "upgrade",
        "expects": {"util_high": 0.95, "line_errors": 0.05, "onset_sunset": 0.05}}]


def _ablated():
    ds = make("hero_dsl", "hidden", 0.3, 301)
    case = copy.deepcopy(find_case(ds.case))
    case["hypotheses"].pop("rein_led")
    return ds, case


def test_good_proposal_is_tested_and_adopted(monkeypatch):
    monkeypatch.setattr(abduction, "chat", lambda *a, **k: json.dumps(GOOD))
    res = abduction.abduce(*_ablated())
    assert res["triggered"] and res["adopted"] == "llm_led_noise"
    assert res["after"]["status"] == "DIAGNOSED"


def test_refuted_proposal_is_never_claimed(monkeypatch):
    monkeypatch.setattr(abduction, "chat", lambda *a, **k: json.dumps(BAD))
    res = abduction.abduce(*_ablated())
    assert res["adopted"] is None
    assert res["after"]["status"] != "DIAGNOSED" or not res["after"]["verdict"].startswith("llm_")
    assert res["proposals"][0]["refuted_by"]


def test_llm_failure_is_harmless(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("offline")
    monkeypatch.setattr(abduction, "chat", boom)
    res = abduction.abduce(*_ablated())
    assert res["adopted"] is None


def test_intact_kb_does_not_trigger():
    ds = make("hero_dsl", "hidden", 0.3, 301)
    assert abduction.abduce(ds)["triggered"] is False
