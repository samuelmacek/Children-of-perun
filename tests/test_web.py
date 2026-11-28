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


def test_overview_contains_only_symptom_aggregates():
    from web.api import situation_list, dataset, SITUATIONS
    from drhouse.core.engine import find_case
    for item in situation_list():
        assert set(item) == {'id', 'city', 'symptom', 'x', 'y', 'records', 'affected', 'daily'}
        assert set(item['daily'][0]) == {'date', 'count'}
        assert item['records'] == sum(day['count'] for day in item['daily'])
        _, _, case, scenario, seed, _, _ = SITUATIONS[item['id']]
        ds = dataset(case, 'obvious' if scenario == 'obvious' else 'hidden', seed,
                     0.9 if scenario == 'noisy' else 0.3)
        spec = find_case(ds.case)['symptom']
        rows = ds.tables[spec['table']]
        assert item['records'] == len(rows)
        assert item['affected'] == rows[spec['entity']].nunique()
        assert not any(word in json.dumps(item).lower() for word in ('truth', 'variant', 'status', 'verdict', 'diagnos'))


def test_chart_and_map_modules_execute_without_browser():
    import subprocess
    from web.api import situation_list, investigate_situation
    payload = json.dumps({'items': situation_list(), 'data': investigate_situation('a7', 999)})
    script = r'''
const fs=require('fs'), vm=require('vm');
class Element {
 constructor(tag){this.tagName=tag;this.children=[];this.style={};this.attributes={};this.classList={add(){},remove(){},contains(){return false},toggle(){}};}
 append(...xs){xs.forEach(x=>{this.children.push(x);x.parentNode=this})}
 appendChild(x){this.append(x);return x} replaceChildren(...xs){this.children=[];this.append(...xs)}
 setAttribute(k,v){this.attributes[k]=v} addEventListener(){} querySelectorAll(){return []} focus(){}
}
const elements={}; global.window=global;global.document={createElement:t=>new Element(t),createElementNS:(n,t)=>new Element(t),getElementById:id=>elements[id]||(elements[id]=new Element('div')),querySelector:()=>new Element('div'),addEventListener(){}};
global.fetch=()=>new Promise(()=>{});global.scrollTo=()=>{};
for(const file of ['charts.js','overview.js','app.js']) vm.runInThisContext(fs.readFileSync('web/static/'+file,'utf8'),{filename:file});
const input=JSON.parse(fs.readFileSync(0,'utf8'));
DrOverview.render(input.items,{}, {type:'all',status:'all'}, {value:'records'},()=>{});
DrOverview.render(input.items,{}, {type:input.items[0].symptom,status:'new'}, {value:'affected'},()=>{});
DrCharts.render(new Element('div'),new Element('div'),input.data);
vm.runInThisContext('state.data='+JSON.stringify(input.data)+';state.step=state.data.step;state.mode="street";renderMap();renderFlow();renderSuspects();renderTimeline()');
if(!elements.slovakia.children.length||!elements.map.children.length||!elements.flow.children.length) throw Error('Missing rendered content');
'''
    result = subprocess.run(['node', '-e', script], input=payload, text=True, capture_output=True)
    assert result.returncode == 0, result.stderr
