"""Tests for real TelecomTS 5G and Optical Failure Dr. House adapters."""
from __future__ import annotations

import json
import pytest

from drhouse.core.engine import Engine
from drhouse.core.report import build_report
from drhouse.core.status import investigation_status
from drhouse.data import optical_failure, telecomts

OPTICAL_CASES = optical_failure.list_cases()
TELECOMTS_CASES = telecomts.list_cases()


@pytest.mark.skipif(not OPTICAL_CASES, reason="Optical Failure data not downloaded (python scripts/download_optical_failure.py)")
def test_optical_failure_overturns_spo2_obvious_for_hard_and_soft():
    for prefix, expected_cause in (("hard_ep", "span1_hard_attenuation"), ("soft_ep", "span1_soft_degradation")):
        candidates = [c for c in OPTICAL_CASES if c.startswith(prefix)][:10]
        diagnosed_hits = 0
        for case in candidates:
            ds, kb = optical_failure.load_case(case)
            eng = Engine(ds, kb)
            inv = eng.run()
            st = investigation_status(eng, inv)
            assert inv.final.critique["accept"] == (st["status"] == "DIAGNOSED")
            if st["status"] == "DIAGNOSED" and inv.verdict == expected_cause:
                diagnosed_hits += 1
                rep = build_report(eng, inv)
                assert json.dumps(rep, allow_nan=False)
        assert diagnosed_hits >= 1


@pytest.mark.skipif(not TELECOMTS_CASES, reason="TelecomTS data not downloaded (python scripts/download_telecomts.py)")
def test_telecomts_distinguishes_jamming_and_congestion():
    for prefix, expected_cause in (("jam_file_", "rf_jamming"), ("jam_yt_", "rf_jamming"), ("cong_file_", "cell_congestion")):
        case = next(c for c in TELECOMTS_CASES if c.startswith(prefix))
        ds, kb = telecomts.load_case(case)
        eng_full = Engine(ds, kb, early_stop=False)
        inv_full = eng_full.run()
        eng_es = Engine(ds, kb, early_stop=True)
        inv_es = eng_es.run()
        st = investigation_status(eng_full, inv_full)
        assert inv_full.verdict == expected_cause
        assert inv_es.verdict == expected_cause
        assert len(inv_es.rounds) <= len(inv_full.rounds)
        assert inv_full.final.critique["accept"] == (st["status"] == "DIAGNOSED")
        rep = build_report(eng_full, inv_full)
        assert json.dumps(rep, allow_nan=False)
