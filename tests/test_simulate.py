"""Blind trial: the answer stays on the server until it is revealed."""
import hashlib
import json

from web import simulate


def test_answer_is_not_sent_before_reveal_and_the_seal_matches():
    run = simulate.start('hero_dsl', 'hidden', 'all')
    assert 'truth' not in json.dumps(run)
    answer = simulate.reveal(run['token'])
    assert hashlib.sha256(f"{answer['truth_id']}|{answer['salt']}".encode()).hexdigest() == run['seal']
    assert answer['outcome'] == 'correct' and run['confirmed']


def test_a_cause_missing_from_the_knowledge_base_is_not_confirmed():
    run = simulate.start('cell_gps', 'hidden', 'unknown')
    assert not run['confirmed'] and simulate.reveal(run['token'])['outcome'] == 'abstained'


def test_bad_settings_and_unknown_token_are_refused():
    assert simulate.api('/api/simulate/start', {'network': ['x']})[0] == 400
    assert simulate.api('/api/simulate/reveal', {'token': ['x']})[0] == 400
