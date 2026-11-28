from types import SimpleNamespace

import pytest

from drhouse.core.engine import Measured
from drhouse.core.events import Source
from drhouse.core.primitives import ObsResult
from drhouse.core.status import evaluate_status


class EngineWithMissingMeasurement:
    def __init__(self):
        self.ds = SimpleNamespace(sources={
            'known': Source(name='known', title='Known', tables=[]),
            'missing': Source(name='missing', title='Unavailable measurement', tables=[]),
        })
        self.obs_defs = {'support': {'sources': ['known']}, 'gap': {'sources': ['missing']}}

    def expects(self, h, obs):
        return {('A', 'support'): .9, ('B', 'support'): .1,
                ('A', 'gap'): .1, ('B', 'gap'): .9}[h, obs]

    def reliability(self, sources):
        return .9

    def log_lr(self, h, m, against):
        return 1.0


def reading(obs, value, source):
    return Measured(obs, obs, [source], ObsResult(value, .9, 'result'), .9)


@pytest.mark.parametrize('posterior, expected', [
    ({'A': .8, 'B': .2}, 'UNDETERMINED'),
    ({'A': .999, 'B': .001}, 'DIAGNOSED'),
])
def test_consulted_source_with_unavailable_measurement_still_contributes_uncertainty(posterior, expected):
    engine = EngineWithMissingMeasurement()
    observed = {'support': reading('support', True, 'known'),
                'gap': reading('gap', None, 'missing')}
    result = evaluate_status(engine, posterior, observed, {'known', 'missing'}, post_u=posterior)
    assert result['status'] == expected
    assert [item['source'] for item in result['missing_data']] == ['missing']
    assert result['flip_margin'] < result['raw_margin']
    if expected == 'UNDETERMINED':
        assert any('unavailable observations' in reason for reason in result['status_reasons'])
