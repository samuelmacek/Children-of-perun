from types import SimpleNamespace
import pandas as pd
import pytest
from drhouse.core.engine import Engine, Measured
from drhouse.core.overlap import residual_overlap, shared_change_suspicions
from drhouse.core.primitives import ObsResult
from drhouse.core.status import investigation_status
from drhouse.data.generator.overlap import make_shared_incidents


def fake_case():
    class Eng:
        hyps = {'a': {'name': 'A'}, 'b': {'name': 'B'}}
        def expects(self, h, obs):
            return .9 if obs.startswith(h) else .1
    def measure(obs, source):
        return Measured(obs, obs, [source], ObsResult(True, .95, obs), 1)
    inv = SimpleNamespace(verdict='a', measured={x: measure(x, s) for x, s in [('a1','x'), ('a2','y'), ('b1','z'), ('b2','w')]})
    return Eng(), inv


def test_distinct_independent_positive_evidence_for_both():
    eng, inv = fake_case()
    result = residual_overlap(eng, inv)
    assert result['independent'] and result['id'] == 'b'
    assert [x['obs'] for x in result['second_evidence']] == ['b1', 'b2']
    inv.measured['b2'].sources = ['z']
    assert not residual_overlap(eng, inv)['independent']
    del inv.measured['b2']
    assert residual_overlap(eng, inv) is None


def test_shared_change_requires_identity_order_and_source():
    datasets = make_shared_incidents(100)
    assert [x['incidents'] for x in shared_change_suspicions(datasets)] == [[0, 1]]
    datasets[1].tables['incident_links'].loc[0, 'onset_time'] = datasets[1].tables['incident_links'].loc[0, 'change_time'] - pd.Timedelta(hours=1)
    assert not shared_change_suspicions(datasets)
    datasets = make_shared_incidents(100)
    datasets[1].sources.clear()
    assert not shared_change_suspicions(datasets)
    with pytest.raises(ValueError):
        shared_change_suspicions(datasets, '0h')


def test_status_claim_and_abstention(monkeypatch):
    import drhouse.core.status as status
    eng, inv = fake_case()
    monkeypatch.setattr(status, '_single_status', lambda *args: {'status': 'DIAGNOSED', 'status_reasons': ['supported'], 'missing_data': []})
    result = status.investigation_status(eng, inv)
    assert result['status'] == 'MULTIPLE'
    assert len(result['second_cause']['leader_evidence']) == 2
    inv.measured['b2'].sources = ['z']
    # a valid single diagnosis is kept; the dependent second cause is only reported
    result = status.investigation_status(eng, inv)
    assert result['status'] == 'DIAGNOSED'
    assert 'second_cause' in result
    assert 'Possible second cause' in result['status_reasons'][-1]
    monkeypatch.setattr(status, '_single_status', lambda *args: {'status': 'UNDETERMINED', 'status_reasons': ['narrow'], 'missing_data': []})
    result = status.investigation_status(eng, inv)
    assert result['status'] == 'UNDETERMINED'
    assert 'Possible second cause' in result['status_reasons'][-1]
    inv.measured['b2'].sources = ['w']
    monkeypatch.setattr(status, '_single_status', lambda *args: {'status': 'UNDETERMINED', 'status_reasons': ['missing'], 'missing_data': [{'source': 's'}]})
    assert status.investigation_status(eng, inv)['status'] == 'UNDETERMINED'


def test_coverage_guard_blocks_single_diagnosis(monkeypatch):
    """Regression: the guard sat in an unreachable branch and never ran."""
    import drhouse.core.coverage as coverage
    import drhouse.core.status as status
    eng, inv = fake_case()
    del inv.measured['b1'], inv.measured['b2']
    monkeypatch.setattr(status, '_single_status', lambda *args: {'status': 'DIAGNOSED', 'status_reasons': ['All checks passed; diagnosis is reliable.'], 'missing_data': []})
    monkeypatch.setattr(coverage, 'blocks_acceptance', lambda *args: ['Observed symptoms explained by no known hypothesis: x.'])
    result = status.investigation_status(eng, inv)
    assert result['status'] == 'UNDETERMINED'
    assert result['status_reasons'] == ['Observed symptoms explained by no known hypothesis: x.']
