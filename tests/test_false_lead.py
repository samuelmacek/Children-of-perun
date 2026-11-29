"""Task 4 and 6: misleading leads and simulated repair in the blind trial."""
import json

import pytest

from web import simulate
from web.api import investigate
from web.sk import reason


def test_options_expose_leads_and_repair_labels():
    options = simulate.options()
    assert options['hero_dsl']['leads']['rain']
    assert options['hero_dsl']['leads']['technician']
    assert options['cell_gps']['leads']['technician']
    assert set(simulate.REPAIR_LABELS) == {'correct', 'incorrect'}
    json.dumps(options, ensure_ascii=False, allow_nan=False)


def test_lead_changes_verdict_on_fixed_seed():
    baseline = investigate('cell_gps', 999, (), 'hidden', 0, 'all')
    led = investigate('cell_gps', 999, (), 'hidden', 0, 'all', lead='technician')
    assert baseline['report']['status'] == 'DIAGNOSED'
    assert led['report']['status'] == 'UNDETERMINED'
    # In the missing-source condition the false note becomes the leading cause.
    baseline_missing = investigate('cell_gps', 999, (), 'hidden', 0, 'missing')
    led_missing = investigate('cell_gps', 999, (), 'hidden', 0, 'missing', lead='technician')
    assert baseline_missing['suspects'][0]['id'] == 'hw_fault'
    assert led_missing['suspects'][0]['id'] == 'sw_regression'
    json.dumps(led, ensure_ascii=False, allow_nan=False)


def test_blind_trial_reveals_lead_outcome():
    run = simulate.start('cell_gps', 'hidden', 'missing', 'technician')
    assert run['lead'] == 'technician'
    assert run['lead_name']
    answer = simulate.reveal(run['token'])
    assert answer['lead'] == 'technician'
    assert answer['lead_name']
    assert isinstance(answer['fooled'], bool)
    assert isinstance(answer['changed'], bool)
    assert answer['baseline_verdict']
    assert answer['lead_verdict']
    json.dumps(answer, ensure_ascii=False, allow_nan=False)


@pytest.mark.parametrize('network', ['hero_dsl', 'cell_gps'])
@pytest.mark.parametrize('variant', ['hidden', 'obvious'])
def test_simulated_repair_correct_recedes_and_wrong_does_not(network, variant):
    outcomes = {}
    for kind in ('correct', 'incorrect'):
        ds, onset, repair_at, target_kind, target_value, repaired_value = simulate._repair_dataset(
            network, variant, 0.3, 10000, kind)
        affected, _ = simulate._entity_ids(ds, network, target_kind, target_value)
        symptoms = simulate._symptoms(network, ds, affected, onset, repair_at)
        if network == 'hero_dsl':
            receded = symptoms['after_per_day'] < symptoms['before_per_day'] * 0.6
        else:
            receded = symptoms['after_share'] < symptoms['before_share'] * 0.6
        outcomes[kind] = (receded, symptoms, repaired_value == target_value)
    assert outcomes['correct'][0] is True
    assert outcomes['correct'][2] is True
    assert outcomes['incorrect'][0] is False
    assert outcomes['incorrect'][2] is False
    json.dumps({k: v[1] for k, v in outcomes.items()}, ensure_ascii=False, allow_nan=False)


def test_repair_endpoint_marks_simulation():
    run = simulate.start('hero_dsl', 'hidden', 'all', 'none')
    status, correct = simulate.api('/api/simulate/repair', {'token': [run['token']], 'kind': ['correct']})
    assert status == 200
    assert correct['simulation'] is True
    assert correct['receded'] is True
    assert 'simul' in correct['note'].lower()
    status, wrong = simulate.api('/api/simulate/repair', {'token': [run['token']], 'kind': ['incorrect']})
    assert status == 200
    assert wrong['simulation'] is True
    assert wrong['receded'] is False
    assert wrong['same_element'] is False
    json.dumps(correct, ensure_ascii=False, allow_nan=False)


def test_coverage_status_reason_is_slovak():
    text = reason('Observed symptoms explained by no known hypothesis: '
                  'Does the degradation continue through midday (10-15 h), outside rush hours?.')
    assert 'Príznaky nevysvetľuje' in text
    assert 'Pokračuje zhoršenie aj na poludnie?' in text
    assert 'Observed symptoms' not in text
