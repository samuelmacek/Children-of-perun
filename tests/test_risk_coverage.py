import math

import pandas as pd
import pytest

from scripts.risk_coverage import brier, ece, risk_coverage, summarize, wilson


def test_wilson_bounds():
    lo, hi = wilson(0, 10)
    assert lo == 0.0 and 0.25 < hi < 0.35
    lo, hi = wilson(10, 10)
    assert hi == 1.0 and 0.65 < lo < 0.75
    assert all(math.isnan(x) for x in wilson(0, 0))


def test_risk_coverage_perfect_ranking_beats_reverse():
    correct = [True, True, False, False]
    _, _, good = risk_coverage(correct, [4, 3, 2, 1])
    _, _, bad = risk_coverage(correct, [1, 2, 3, 4])
    assert good < bad
    cov, risk, _ = risk_coverage(correct, [4, 3, 2, 1])
    assert list(cov) == [0.25, 0.5, 0.75, 1.0]
    assert risk[-1] == 0.5


def test_brier_and_ece():
    assert brier([True, False], [1.0, 0.0]) == 0.0
    assert ece([True, False], [1.0, 0.0]) == 0.0
    assert ece([True, True], [0.5, 0.5]) == pytest.approx(0.5)


def test_summarize_engine_csv_filters_early_stop(tmp_path):
    p = tmp_path / "x_results.csv"
    pd.DataFrame({
        "case": ["a", "a", "b", "b"],
        "early_stop": [False, True, False, True],
        "status": ["DIAGNOSED", "DIAGNOSED", "UNDETERMINED", "DIAGNOSED"],
        "top1_correct": [True, True, False, False],
        "diag_wrong": [False, False, False, True],
        "raw_margin": [2.0, 2.0, 0.1, 0.1],
    }).to_csv(p, index=False)
    row, curve = summarize(p)
    assert row["n"] == 2
    assert row["wrong_claims"].startswith("0.0 %")
    assert "brier" not in row  # margins are not probabilities
    assert len(curve) == 2
