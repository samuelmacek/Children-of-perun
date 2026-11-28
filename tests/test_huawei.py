import pytest

from drhouse.core.engine import Engine
from drhouse.data.huawei_alarms import list_cases, load_case

CASES = list_cases()
pytestmark = pytest.mark.skipif(not CASES, reason="Huawei data not downloaded (python scripts/download_huawei.py)")


def test_alarm_storm_overturns_loudest_alarm():
    case = next(c for c in CASES if c.startswith("net1"))
    ds, kb = load_case(case)
    inv = Engine(ds, kb).run()
    loudest = ds.tables["storm"].sort_values("loud_rank").alarm.iloc[0]
    first = max(inv.rounds[0].posterior, key=inv.rounds[0].posterior.get)
    assert first == loudest  # on the NOC console alone, the loudest alarm leads
    ranking = sorted(inv.final.posterior, key=inv.final.posterior.get, reverse=True)
    assert ds.truth["cause"] in ranking[:3]
