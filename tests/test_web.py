import json
from pathlib import Path
import pytest

from web.api import investigate, markdown
from web.server import static_path, STATIC


@pytest.mark.parametrize('case', ['hero_dsl', 'cell_gps', 'churn_sms'])
def test_cases_and_source_gating(case):
    initial = investigate(case)
    assert initial['suspects']
    assert initial['report']['status'] in ('DIAGNOSED', 'UNDETERMINED')
    assert initial['inventory']
    source = initial['sources'][0]['id']
    off = investigate(case, disabled=[source])
    assert not off['inventory']
    assert not off['records']
    assert not off['daily']
    assert all(s['id'] != source or not s['enabled'] for s in off['sources'])
    assert 'truth' not in json.dumps(initial).lower()
    assert 'truth' not in json.dumps(off).lower()
    assert investigate(case, 999)['step'] == initial['max_step']


def test_sources_are_revealed_only_when_consulted():
    first = investigate('hero_dsl')
    assert not any(e['source'] == 'Municipal works calendar' for e in first['events'])
    last = investigate('hero_dsl', 999)
    assert any(e['source'] == 'Municipal works calendar' for e in last['events'])
    off = investigate('hero_dsl', 999, ['city'])
    assert not any(e['source'] == 'Municipal works calendar' for e in off['events'])


def test_validation_and_reports():
    with pytest.raises(ValueError): investigate('invalid')
    with pytest.raises(ValueError): investigate('hero_dsl', disabled=['invalid'])
    with pytest.raises(ValueError): investigate('hero_dsl', variant='invalid')
    data = investigate('hero_dsl')
    assert data['report']['status'] == 'UNDETERMINED'
    assert '## Data to collect' in markdown(data)
    assert '## Work order' not in markdown(data)
    final = investigate('hero_dsl', 999)
    if final['report']['status'] == 'DIAGNOSED':
        assert '## Work order' in markdown(final)


def test_static_paths_cannot_escape():
    assert static_path('/').resolve() == STATIC / 'index.html'
    for path in ['/../api.py', '/%2e%2e/api.py', '/%2e%2e%2fapi.py']:
        with pytest.raises(ValueError): static_path(path)
