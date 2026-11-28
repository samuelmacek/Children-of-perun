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
    assert not any(e['source'] == 'Kalendár mestských prác' for e in first['events'])
    last = investigate('hero_dsl', 999)
    assert any(e['source'] == 'Kalendár mestských prác' for e in last['events'])
    off = investigate('hero_dsl', 999, ['city'])
    assert not any(e['source'] == 'Kalendár mestských prác' for e in off['events'])


def test_validation_and_reports():
    with pytest.raises(ValueError): investigate('invalid')
    with pytest.raises(ValueError): investigate('hero_dsl', disabled=['invalid'])
    with pytest.raises(ValueError): investigate('hero_dsl', variant='invalid')
    data = investigate('hero_dsl')
    assert data['report']['status'] == 'UNDETERMINED'
    assert '## Dáta na doplnenie' in markdown(data)
    assert '## Odporúčaný postup' not in markdown(data)
    final = investigate('hero_dsl', 999)
    if final['report']['status'] == 'DIAGNOSED':
        assert '## Odporúčaný postup' in markdown(final)


def test_static_paths_cannot_escape():
    assert static_path('/').resolve() == STATIC / 'index.html'
    for path in ['/../api.py', '/%2e%2e/api.py', '/%2e%2e%2fapi.py']:
        with pytest.raises(ValueError): static_path(path)


@pytest.mark.parametrize('case', ['hero_dsl', 'cell_gps', 'churn_sms'])
@pytest.mark.parametrize('situation', ['all', 'obvious', 'missing', 'interrupt', 'unknown', 'noisy'])
def test_situations_and_slovak_engine_text(case, situation):
    import re
    final = investigate(case, 999, situation=situation)
    if situation in ('missing', 'unknown'):
        assert final['report']['status'] == 'UNDETERMINED'
    if situation == 'obvious':
        assert final['report']['status'] == 'DIAGNOSED'
    # Inspect every human-facing engine sentence at every step, including the report.
    for step in range(final['max_step'] + 1):
        d = investigate(case, step, situation=situation)
        texts = [d['title'], d['next_source'] or '', d['action'] or '',
                 *d['report']['status_reasons'], d['report']['verdict_name'], markdown(d)]
        texts += [x['title'] + ' ' + x['why'] for x in d['report']['missing_data']]
        texts += [s['title'] for s in d['sources']]
        for suspect in d['suspects']:
            texts += [suspect['name'], *suspect['fits'], *suspect['does_not_fit'], *suspect['unknown']]
        texts += [e['kind'] + ' ' + e['detail'] + ' ' + e['source'] for e in d['events']]
        texts += [r['detail'] for r in d['records']]
        text = ' '.join(texts)
        assert not re.search(r'\b(?:the|of|during|complaint|windows|threshold|affected|source|missing|leading|hypothesis|evidence|records|failure|processed|stale|upgrade|unavailable|onset|other|alarms|price_sensitive)\b', text, re.I), text

@pytest.mark.parametrize('case,source', [('hero_dsl','line'), ('cell_gps','oss'), ('churn_sms','sms')])
def test_source_restoration_changes_result(case, source):
    missing = investigate(case, 999, situation='missing')
    restored = investigate(case, 999)
    assert not next(s for s in missing['sources'] if s['id'] == source)['enabled']
    assert missing['report']['status'] == 'UNDETERMINED'
    assert restored['report']['status'] == 'DIAGNOSED'
    assert missing['report']['missing_data']



def test_slovakia_situations_are_safe_and_reproducible():
    from web.api import situation_list, investigate_situation
    situations = situation_list()
    assert len(situations) == 9
    assert len({s['id'] for s in situations}) == len(situations)
    for item in situations:
        data = investigate_situation(item['id'], 999)
        assert item['city'] in data['title']
        assert 'truth' not in json.dumps(data).lower()
        assert 'variant' not in json.dumps(data).lower()
    with pytest.raises(ValueError):
        investigate_situation('invalid')


def test_preset_source_can_be_restored():
    from web.api import investigate_situation
    initial = investigate_situation('g6', 999)
    restored = investigate_situation('g6', 999, [])
    assert not next(s for s in initial['sources'] if s['id'] == 'city')['enabled']
    assert next(s for s in restored['sources'] if s['id'] == 'city')['enabled']
    assert not any(e['source'] == 'Kalendár mestských prác' for e in initial['events'])
    assert any(e['source'] == 'Kalendár mestských prác' for e in restored['events'])


def test_all_situations_every_step_and_source_gate():
    from web.api import situation_list, investigate_situation
    for item in situation_list():
        identifier = item['id']
        last = investigate_situation(identifier, 999)
        for step in range(last['max_step'] + 1):
            d = investigate_situation(identifier, step)
            assert len(d['history']) == step + 1
            assert d['history'][-1]['scores'] == {s['id']: s['score'] for s in d['suspects']}
            assert 'truth' not in json.dumps(d).lower()
            assert 'variant' not in json.dumps(d).lower()
            if d['sunset_series']:
                assert all(next(s for s in d['sources'] if s['id'] == name)['consulted'] for name in ('line', 'env'))
            for source in d['sources']:
                off = investigate_situation(identifier, step, [source['id']])
                assert not next(s for s in off['sources'] if s['id'] == source['id'])['consulted']
                assert all(e['source'] != source['title'] for e in off['events'])
                if source['id'] in ('line', 'env'):
                    assert not off['sunset_series']


def test_markdown_without_suspects():
    data = investigate('hero_dsl')
    data['suspects'] = []
    assert '## Dôkazy' in markdown(data)


@pytest.mark.parametrize('translated', [True, False])
def test_second_cause_in_api_and_markdown(monkeypatch, translated):
    from drhouse.core.engine import Engine
    from drhouse.core.report import build_report
    from drhouse.data.generator.overlap import make_overlap
    from web import api, sk

    ds = make_overlap('cell_gps', seed=100)
    eng = Engine(ds)
    raw = build_report(eng, eng.run())['second_cause']
    monkeypatch.setattr(api, 'dataset', lambda *args: ds)
    obs = raw['second_evidence'][0]['obs']
    if not translated:
        monkeypatch.delitem(sk.NAMES, raw['id'])
        monkeypatch.delitem(sk.QUESTIONS, obs)

    data = api.investigate_situation('c9', 999)
    second = json.loads(json.dumps(data, allow_nan=False))['report']['second_cause']
    assert second['id'] == raw['id'] == 'gps_timing'
    assert second['leader_evidence']
    item = second['second_evidence'][0]
    if translated:
        assert second['name'] == sk.NAMES[raw['id']]
        assert item['question'] == sk.QUESTIONS[obs]
        assert item['evidence'] != raw['second_evidence'][0]['evidence']
    else:
        assert second['name'] == raw['name']
        assert item == raw['second_evidence'][0]
    assert f"## Možná druhá príčina: {second['name']}" in markdown(data)
    assert item['evidence'] in markdown(data)


@pytest.mark.parametrize('case', ['hero_dsl', 'cell_gps'])
def test_streamlit_evidence_renders_one_map(case):
    from streamlit.testing.v1 import AppTest

    page = Path(__file__).resolve().parents[1] / 'drhouse/app/pages/investigation.py'
    app = AppTest.from_file(page, default_timeout=15)
    app.session_state['selected_incident'] = case
    app.run()
    assert not app.exception
    app.button(key='step_2').click().run()
    assert not app.exception
    assert any(header.value == 'What does the evidence say?' for header in app.header)
    assert sum(widget.label == 'Colour points by' for widget in app.selectbox) == 1
