import pytest

from drhouse.core.engine import Engine
from drhouse.data.rcaeval import list_cases, load_case, service_ranking

CASES = list_cases()
pytestmark = pytest.mark.skipif(not CASES, reason="RCAEval data not downloaded (python scripts/download_rcaeval.py)")


def test_real_case_runs_and_ranks_root_service_high():
    case = next(c for c in CASES if "_cpu_" in c)
    ds, kb = load_case(case)
    inv = Engine(ds, kb).run()
    ranking = [s for s, _ in service_ranking(inv.final.posterior, kb["hypotheses"])]
    assert ds.truth["service"] in ranking[:3]
    assert len(inv.rounds) >= 2  # APM first, then more sources chosen by information gain
