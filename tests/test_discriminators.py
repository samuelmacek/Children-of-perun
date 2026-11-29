from types import SimpleNamespace
from web.discriminators import discriminating_observations


def test_discriminators_do_not_measure_unconsulted_sources():
    engine = SimpleNamespace(
        obs_defs={
            'pending': {'question': 'Pending?', 'sources': ['a']},
            'disabled': {'question': 'Disabled?', 'sources': ['b']},
            'measured': {'question': 'Measured?', 'sources': ['a']},
            'same': {'question': 'Same?', 'sources': ['a']},
        },
        hyps={'one': {'name': 'One'}, 'two': {'name': 'Two'}},
        ds=SimpleNamespace(sources={'a': object()}),
        expects=lambda hyp, obs: 0.5 if obs == 'same' else (0.9 if hyp == 'one' else 0.1),
    )
    investigation = SimpleNamespace(
        final=SimpleNamespace(posterior={'one': .6, 'two': .4}),
        measured={'measured': SimpleNamespace(result=SimpleNamespace(value=True))},
    )
    result = discriminating_observations(engine, investigation, set())
    assert [r['question'] for r in result] == ['Pending?', 'Disabled?']
    assert [r['status'] for r in result] == ['pending', 'disabled']
    assert result[0]['hypotheses'][0]['expected_yes'] == 90
