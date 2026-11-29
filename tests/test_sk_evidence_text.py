"""Every measurement the workbench can show must read as a Slovak sentence.

The raw engine wording is deliberately kept in the core; these tests pin the
presentation layer to complete sentences and forbid the old numeric fallback
("Namerané hodnoty: ...").
"""
import re

import pytest

from drhouse.core.engine import Measured
from drhouse.core.primitives import ObsResult
from web import sk


def measured(obs, raw, value=True):
    return Measured(obs, obs, ["src"], ObsResult(value, 0.9, raw), 1.0)


def text(obs, raw, value=True):
    return sk.evidence(obs, measured(obs, raw, value))


@pytest.mark.parametrize("obs,raw,expected", [
    ("card_alarms",
     "0/33 complaint windows (0%) have a matching 'CARD|PORT|LINK' alarm. "
     "Other alarms present: {'PSU_WARN': 3, 'LOGIN_FAIL': 3, 'FAN_FAILURE': 1}.",
     ["Zhoda v 0 z 33 okien (0 %)", "Výstraha napájania 3", "Neúspešné prihlásenie 3"]),
    ("onset_sunset",
     "Daily onset moved from 18:30 to 16:30 over 32 days (span 120 min); correlation with sunset "
     "r=0.98, slope 1.05, median offset +23 min.",
     ["z 18:30 na 16:30", "počas 32 sledovaných dní", "so západom slnka", "r = 0,98", "+23 min"]),
    ("rain",
     "mean rain_mm inside complaint windows = 0.2 (outside 0.1); threshold > 0.5.",
     ["Priemer zrážok", "0,2 mm", "mimo 0,1 mm", "0,5 mm"]),
    ("midday",
     "53% of 2004 symptom occurrences fall between 10:00 and 15:00 (busiest hours: 7h, 8h, 9h).",
     ["53 % z 2004 výskytov", "10:00 a 15:00", "7 h, 8 h, 9 h"]),
    ("exit_price",
     "64% of 170 records have exit_reason ~ 'cena|price' (top: cena 64%, zákaznícky servis 15%).",
     ["64 % z 170 záznamov", "dôvod odchodu", "cena alebo price", "cena 64 %"]),
    ("sms_before",
     "98% of 170 affected entities received 'SUSPEN|WARN|DUNN' within 96 h before the symptom "
     "(base rate in population 24%).",
     ["98 % z 170 dotknutých entít", "SUSPEN, WARN alebo DUNN", "96 h", "24 %"]),
    ("tariff_notice",
     "No matching event between 14.10. and 22.10. (onset 21.10. 00:00).",
     ["Nenašla sa zodpovedajúca udalosť", "14. 10.", "22. 10.", "21. 10. 00:00"]),
    ("util_high",
     "uplink_util_pct peaked above 85 in 0/33 complaint windows (0%); median daily peak during "
     "complaints 69.0.",
     ["Hranica 85 %", "0 z 33 okien", "69,0 %"]),
    ("line_errors",
     "during complaint windows crc_errors on affected entities is x22.1 that of unaffected ones in "
     "the same hours (44.3 vs 2.0); threshold > 3.0.",
     ["x22,1", "44,3 oproti 2,0", "hranica nad 3,0"]),
    ("works_electrical",
     "'Výmena verejného osvetlenia za LED svietidlá' at Kvetná on 14.10.2026 - 0.8 days before onset "
     "(14.10. 19:00).",
     ["Výmena verejného osvetlenia", "14. 10. 2026", "0,8 dní pred začiatkom"]),
])
def test_evidence_is_a_readable_sentence(obs, raw, expected):
    result = text(obs, raw)
    assert result.startswith(sk.QUESTIONS[obs])
    for fragment in expected:
        assert fragment in result, result
    assert "Namerané hodnoty" not in result


def test_unknown_engine_wording_never_leaks_raw_numbers():
    result = text("rain", "metric foo = 12.3 and 4/5 windows (80%).")
    assert "Namerané hodnoty" not in result
    assert not re.search(r"\d", result)


def test_all_situations_have_no_numeric_fallback():
    from web import api

    seen = set()
    for identifier in api.SITUATIONS:
        first = api.investigate_situation(identifier, step=0)
        for step in range(first["max_step"] + 1):
            data = api.investigate_situation(identifier, step=step)
            texts = []
            for suspect in data["suspects"]:
                for bucket in ("fits", "does_not_fit", "unknown"):
                    texts += suspect[bucket]
            for history in data["history"]:
                texts += history["findings"]
            texts += [item["text"] for item in data["report"]["support"]]
            for item in data["report"]["rejected"]:
                texts += item["facts"]
            if data["report"].get("second_cause"):
                texts += [item["evidence"] for item in data["report"]["second_cause"]["second_evidence"]]
            seen.update(texts)
    assert seen
    offenders = [value for value in seen if "Namerané hodnoty" in value]
    assert not offenders, offenders[:5]


def test_history_carries_leader_of_each_step():
    from web.api import investigate_situation

    history = investigate_situation('a7', 4)['history']
    assert [h['leader']['id'] for h in history] == ['congestion', 'water_ingress', 'water_ingress', 'rein_led', 'rein_led']
    for step in history:
        assert step['leader']['name']
        assert step['leader']['score'] == max(step['scores'].values())
