import pytest

from drhouse.core.decision import act_or_verify, evidence_cost
from web.api import SITUATIONS, investigate_situation


@pytest.mark.parametrize('identifier', sorted(SITUATIONS))
def test_every_situation_returns_consistent_decision(identifier):
    for step in (0, 99):
        data = investigate_situation(identifier, step)
        decision = data['decision']
        for row in decision['overturn']['scenarios']:
            assert 0 <= row['leader_after'] < row['leader_before'] <= 1
            assert row['flips'] == (row['new_leader'] != decision['overturn']['leader'])
            assert row['question'] and row['new_leader_name']
        consulted = {s['id'] for s in data['sources'] if s['consulted'] or not s['enabled']}
        assert not consulted & {o['source'] for o in decision['cost']['options']}
        if data['report']['status'] != 'DIAGNOSED' and decision['action'] and decision['action']['available']:
            assert decision['action']['recommendation'] == 'verify'


def test_act_or_verify_follows_break_even():
    base = act_or_verify('sw_regression', 0.5, True, 100, 'line')
    above = act_or_verify('sw_regression', min(1, base['break_even'] + .01), True, 100, 'line')
    below = act_or_verify('sw_regression', max(0, base['break_even'] - .01), True, 100, 'line')
    assert (above['recommendation'], below['recommendation']) == ('act', 'verify')
    assert act_or_verify('unknown', .9, True, 100, 'line') == {'available': False}


def test_cheap_source_can_beat_the_most_informative_one():
    result = evidence_cost({'permits': .6, 'crm': .3}, {'permits', 'crm'})
    assert (result['best_value'], result['best_gain']) == ('crm', 'permits')
