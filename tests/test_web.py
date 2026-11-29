import json
from pathlib import Path
import pytest

from web.api import investigate, investigate_situation, markdown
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
    assert '## Najsilnejšie dôkazy' in markdown(data)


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
    api._investigate_cached.cache_clear()  # the patched dataset must not reuse cached results
    monkeypatch.setattr(api, '_investigate_cached', api._investigate_cached.__wrapped__)
    obs = raw['second_evidence'][0]['obs']
    if not translated:
        monkeypatch.delitem(sk.NAMES, raw['id'])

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
        assert second['name'] == raw['name']  # untranslated name falls back to the engine text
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


def test_overview_contains_only_symptom_aggregates():
    from web.api import situation_list, dataset, SITUATIONS
    from drhouse.core.engine import find_case
    for item in situation_list():
        assert set(item) == {'id', 'city', 'symptom', 'x', 'y', 'records', 'affected', 'daily', 'unit', 'type', 'affected_unit'}
        assert set(item['daily'][0]) == {'date', 'count'}
        assert item['records'] == sum(day['count'] for day in item['daily'])
        _, _, case, scenario, seed, _, _ = SITUATIONS[item['id']]
        ds = dataset(case, 'obvious' if scenario == 'obvious' else 'hidden', seed,
                     0.9 if scenario == 'noisy' else 0.3)
        spec = find_case(ds.case)['symptom']
        from drhouse.core.engine import Engine
        ctx = Engine(ds).ctx
        rows = ctx.symptom_rows[ctx.symptom_rows['_in_window']]
        assert item['records'] == len(rows)
        assert item['affected'] == rows[spec['entity']].nunique()
        assert item['affected_unit'] == {'hero_dsl': 'line', 'cell_gps': 'cell', 'churn_sms': 'customer'}[case]
        assert item['type'] == {'hero_dsl': 'internet', 'cell_gps': 'mobil', 'churn_sms': 'zakaznici'}[case]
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
 setAttribute(k,v){this.attributes[k]=v} removeAttribute(k){delete this.attributes[k]} addEventListener(){} querySelectorAll(){return []} focus(){}
}
const elements={}; global.window=global;global.document={createElement:t=>new Element(t),createElementNS:(n,t)=>new Element(t),getElementById:id=>elements[id]||(elements[id]=new Element('div')),querySelector:()=>new Element('div'),querySelectorAll:()=>[],addEventListener(){}};
global.fetch=()=>new Promise(()=>{});global.scrollTo=()=>{};global.addEventListener=()=>{};global.history={pushState(){},back(){}};
for(const file of ['charts.js','overview.js','app.js']) vm.runInThisContext(fs.readFileSync('web/static/'+file,'utf8'),{filename:file});
const input=JSON.parse(fs.readFileSync(0,'utf8'));
DrOverview.render(input.items,{}, {type:'all',status:'all'}, {value:'records'},()=>{});
if(elements.situations.children[0].children[1].children.length!==input.items.length) throw Error('Missing incident rows');
if(elements.totals.children.length!==4 || elements['overview-chart'].children.length!==0 || !elements.slovakia.children.length) throw Error('Missing dashboard panels');

if(elements.totals.children[1].children[0].textContent!=='0') throw Error('Incorrect initial investigation count');
if(elements.totals.children[2].children[0].textContent!=='9') throw Error('Incorrect location count');
DrOverview.render(input.items,{[input.items[0].id]:'proven',[input.items[1].id]:'unproven'}, {type:'all'}, {},()=>{});
if(elements.totals.children[1].children[0].textContent!=='2' || !elements.totals.children[1].children[2].textContent.includes('1 potvrdená · 1 nepotvrdená')) throw Error('Incorrect investigation results');

for (const [key,expected] of Object.entries({line:['linka','linky','liniek'],cell:['bunka','bunky','buniek'],customer:['zákazník','zákazníci','zákazníkov'],complaint:['sťažnosť','sťažnosti','sťažností'],measurement:['hodina-meranie','hodiny-merania','hodín-meraní'],departure:['odchod','odchody','odchodov']})) for (const [n,i] of [[0,2],[1,0],[2,1],[3,1],[4,1],[5,2],[21,2]]) if(DrOverview.unit(n,key)!==expected[i]) throw Error('Wrong plural '+key);
DrCharts.render(new Element('div'),new Element('div'),input.data);
vm.runInThisContext('state.data='+JSON.stringify(input.data)+';state.step=state.data.step;state.mode="street";renderMap();renderFlow();renderSuspects();renderTimeline();renderResult()');
if(!elements['country-map'].children.length||!elements.map.children.length||!elements.result.children.length) throw Error('Missing rendered content');
'''
    result = subprocess.run(['node', '-e', script], input=payload, text=True, capture_output=True, encoding='utf-8')
    assert result.returncode == 0, result.stderr


def test_data_exploration_source_gate_and_filtering():
    from web.data import explore
    listing = explore('a7', before=True)['tables']
    assert listing and all(t['available'] and not t['used'] for t in listing)
    assert all(explore('a7', before=True, table=t['id'])['columns'] for t in listing)
    data = explore('a7', 0, table='inventory')
    assert data['total'] > 25 and len(data['rows']) == 25
    choice = data['choices']['street'][0]
    filtered = explore('a7', 0, table='inventory', column='street', value=choice['value'])
    assert filtered['total'] == choice['count']
    assert all(r['street'] == choice['value'] for r in filtered['rows'])
    assert 'street' in filtered['shares']
    assert not any(x in json.dumps(data).lower() for x in ('truth', 'variant', 'verdict'))


def test_analyst_validation_is_reproducible_and_ids_match():
    from web.validate_analyst import validate
    from web.api import SITUATIONS
    raw = {identifier: [] for identifier in SITUATIONS}
    raw[next(iter(raw))] = ['a fabricated claim not present in any source']
    result = validate(raw)
    assert set(result) == set(SITUATIONS)
    assert sum(x['dropped'] for x in result.values()) == 1
    assert all(not x['statements'] for x in result.values())
    with pytest.raises(ValueError):
        validate({'wrong': {}})


def test_data_module_fake_dom():
    import subprocess
    from web.data import explore
    payload = json.dumps(explore('a7', 0, table='inventory'))
    script = r'''
const fs=require('fs'),vm=require('vm');
class E {constructor(t){this.tagName=t;this.children=[];this.style={};this.attributes={}} append(...v){this.children.push(...v)} replaceChildren(...v){this.children=[...v]} setAttribute(k,v){this.attributes[k]=v}}
global.window=global;global.DrOverview={unit:()=>'',symptomKey:()=>''};global.document={createElement:t=>new E(t),createElementNS:(n,t)=>new E(t)};
vm.runInThisContext(fs.readFileSync('web/static/data.js','utf8'));
const data=JSON.parse(fs.readFileSync(0,'utf8'));const root=new E('div');let pinned;
const module=DrData.create(root,()=>new URLSearchParams(),x=>pinned=x);module.state.data=data;module.state.table='inventory';module.render();
if(!root.children.length)throw Error('No content');
const pin=root.children.find(x=>x.textContent==='Pripnúť aktuálny pohľad');pin.onclick();
if(pinned.total!==data.total||!Array.isArray(pinned.daily))throw Error('Missing snapshot');
DrData.compare(root,[{city:'Nitra',symptom:'Problém',records:2,affected:1}]);if(root.children.length<2)throw Error('Missing comparison');
'''
    result = subprocess.run(['node', '-e', script], input=payload, text=True, capture_output=True, encoding='utf-8')
    assert result.returncode == 0, result.stderr



def test_data_pipeline_tabs_and_partial_counts():
    import subprocess
    from web.data import explore
    payload = json.dumps(explore('a7', 0, table='inventory'))
    script = r"""
const fs=require('fs'),vm=require('vm');
class E {constructor(t){this.tagName=t;this.children=[];this.attributes={};this.hidden=false} append(...v){this.children.push(...v)} replaceChildren(...v){this.children=[...v]} setAttribute(k,v){this.attributes[k]=v} focus(){this.focused=true}}
global.window=global;global.document={createElement:t=>new E(t),createElementNS:(n,t)=>new E(t)};
vm.runInThisContext(fs.readFileSync('web/static/data.js','utf8'));
const data=JSON.parse(fs.readFileSync(0,'utf8'));data.pipeline.tables[0].duplicates=null;
const root=new E('div'),m=DrData.create(root,()=>new URLSearchParams(),()=>{});m.state.data=data;m.state.table='inventory';m.render();
const section=root.children[0], tabs=section.children.find(x=>x.attributes.role==='tablist'),panels=section.children.filter(x=>x.attributes.role==='tabpanel');
if(tabs.children.length!==4||panels.filter(x=>!x.hidden).length!==1||panels[0].hidden)throw Error('Incorrect initial tabs');
let prevented=false;tabs.children[0].onkeydown({key:'ArrowRight',preventDefault(){prevented=true}});
if(!prevented||!panels[0].hidden||panels[1].hidden||tabs.children[1].attributes['aria-selected']!=='true'||!tabs.children[1].focused)throw Error('Keyboard navigation failed');
m.render();const again=root.children[0].children.filter(x=>x.attributes.role==='tabpanel');if(again[1].hidden||again.filter(x=>!x.hidden).length!==1)throw Error('Selection lost on render');
const kpis=section.children.find(x=>x.className==='kpi-grid pipeline-kpis');if(!kpis.children[2].children.some(x=>x.textContent==='Len sprístupnené zdroje'))throw Error('Missing partial count caveat');
"""
    result = subprocess.run(['node', '-e', script], input=payload, text=True, capture_output=True, encoding='utf-8')
    assert result.returncode == 0, result.stderr

def test_static_colours_use_brand_neutrals_and_labelled_status_only():
    import re
    brand = {'e20074', '8f004a', 'f58abd', 'fce4f0'}
    status = {'956000', '247044'}
    for file in STATIC.rglob('*'):
        if file.suffix not in {'.css', '.js', '.html', '.svg'} or 'vendor' in file.parts:  # third-party code
            continue
        text = file.read_text(encoding='utf-8')
        for match in re.finditer(r'#[0-9a-fA-F]{3,8}\b', text):
            value = match.group()[1:].lower()
            if len(value) in (3, 4):
                rgb = ''.join(c * 2 for c in value[:3])
            else:
                rgb = value[:6]
            neutral = len(rgb) == 6 and rgb[:2] == rgb[2:4] == rgb[4:6]
            assert neutral or rgb in brand or rgb == 'f5f5f6' or (file.name == 'style.css' and rgb in status), (file, match.group())
    css = (STATIC / 'style.css').read_text(encoding='utf-8')
    assert '.pending{color:#956000}' in css
    assert '.proven{color:#247044}' in css


def test_dashboard_brand_navigation_and_regions():
    from web.branding import PRODUCT_NAME
    page = (STATIC / 'index.html').read_text(encoding='utf-8')
    css = (STATIC / 'style.css').read_text(encoding='utf-8')
    script = (STATIC / 'app.js').read_text(encoding='utf-8')
    regions = json.loads((STATIC / 'sk-regions.json').read_text(encoding='utf-8'))
    assert PRODUCT_NAME == 'NEXUS'
    assert 'id="more" hidden' in page
    assert "showScreen('start')" in script
    assert 'id="overview-title"' in page
    assert len(regions['regions']) == 8
    assert "fetch('/sk-regions.json')" in (STATIC / 'overview.js').read_text(encoding='utf-8')
    assert '.site-header{height:64px;width:100%;background:#E20074' in css
    assert all(x in css for x in ('max-width:1024px', 'max-width:700px'))
    assert 'drawer' not in page.lower()
    assert all('id="nav-' + x + '"' in page for x in ('start', 'investigation', 'data'))
    for file in list(STATIC.rglob('*.js')) + list(STATIC.rglob('*.html')) + list(STATIC.rglob('*.css')) + list(Path('web').glob('*.py')):
        assert not any(name in file.read_text(encoding='utf-8') for name in ('Dr. House', 'NODUS', 'PRAMEŇ'))


def test_prediction_backtests_and_source_gates():
    from web.predict import prediction
    dsl = investigate_situation('a7', 999)
    result = prediction(dsl, today='2026-11-14')
    assert result['counts']['backtest'] == {'n': 25, 'model_mae': 2.43, 'last_mae': 3.6, 'week_mae': 3.72}
    assert result['counts']['available'] and result['counts']['low'] <= result['counts']['estimate'] <= result['counts']['high']
    assert not result['onset']['available']
    assert result['onset']['backtest']['model_mae'] == 10.71
    mobile = prediction(investigate_situation('c9', 999))['counts']
    assert not mobile['available'] and 'chýbajú dni' in mobile['reason']
    assert not prediction(investigate_situation('e8', 999))['counts']['available']
    for source in ('line', 'env'):
        assert 'backtest' not in prediction(investigate_situation('a7', 999, [source]))['onset']
    assert not prediction(investigate_situation('a7', 999, ['crm']))['counts']['available']


def test_prediction_rolling_no_future_leakage_and_missing_days():
    from datetime import date, timedelta
    from web.predict import counts, onset
    first = date(2026, 1, 1)
    daily = [{'date': str(first + timedelta(days=i)), 'count': i % 4} for i in range(30) if i != 5]
    result = counts(daily)
    assert not result['available'] and 'chýbajú dni' in result['reason']
    rows = [{'date': str(first + timedelta(days=i)), 'sunset': 1000 + (i % 3)*40,
             'onset': 1020 + (i % 3)*40} for i in range(21)]
    target = rows[-1]['date']
    forecast = onset(rows, today=target)
    assert forecast['available'] and forecast['minutes'] == rows[-1]['sunset'] + 20
    rows[-1]['onset'] = 0
    rows.append({'date': '2027-01-01', 'sunset': 0, 'onset': 0})
    assert onset(rows, today=target) == forecast
    assert onset(rows[:-2], today=target, sunsets=[{'date': target, 'sunset': 1080}])['minutes'] == 1100
    assert not onset(rows, today='2026-02-01')['available']  # no sunset for today


def test_quick_check_filters_actual_symptoms_and_group():
    from web.data import explore
    state = investigate_situation('a7', 999)
    rows = explore('a7', 999, table=state['symptom_table'], scope='symptoms')
    assert rows['total'] == len(state['records'])
    grouped = explore('a7', 999, table=state['symptom_table'], scope='symptoms', group_column='street', group_value='Kvetná')
    ids = {x[state['inventory_key']] for x in state['inventory'] if x['street'] == 'Kvetná'}
    assert grouped['total'] == sum(r['entity'] in ids for r in state['records'])
    with pytest.raises(ValueError):
        explore('a7', 999, table='inventory', scope='symptoms')


def test_dashboard_structure_and_investigation_map():
    page = (STATIC / 'index.html').read_text(encoding='utf-8')
    assert all(f'id="{name}"' in page for name in ('totals', 'situations', 'slovakia', 'overview-chart', 'map-open', 'search'))
    assert page.index('id="map"') < page.index('id="timeline"')
    assert 'id="investigation-details"' in page
    assert '>Viac<' not in page

@pytest.mark.parametrize('identifier', ['a7', 'b4', 'c9', 'd2', 'e8', 'f3', 'g6', 'h1', 'j5'])
def test_all_situations_steps_and_data_invariants(identifier):
    from drhouse.core.engine import Engine, find_case
    from web.api import SITUATIONS, dataset, situation_list, symptom_rows
    from web.data import explore
    from web.predict import prediction
    _, _, case, scenario, seed, _, _ = SITUATIONS[identifier]
    ds = dataset(case, 'obvious' if scenario == 'obvious' else 'hidden', seed, .9 if scenario == 'noisy' else .3)
    spec = find_case(ds.case)['symptom']
    rows = symptom_rows(Engine(ds).ctx)
    counts = rows.groupby(rows[spec['time']].dt.strftime('%Y-%m-%d')).size()
    expected_daily = [{'date': str(day), 'count': int(n)} for day, n in counts.items()]
    dashboard = next(x for x in situation_list() if x['id'] == identifier)
    assert dashboard['records'] == len(rows)
    assert dashboard['affected'] == rows[spec['entity']].nunique()
    assert dashboard['daily'] == expected_daily
    last = investigate_situation(identifier, 999)
    for step in range(last['max_step'] + 1):
        state = investigate_situation(identifier, step)
        assert state['step'] == step
        assert len(state['history']) == step + 1
        available = {s['id'] for s in state['sources'] if s['enabled'] and s['consulted']}
        tables = explore(identifier, step)['tables']
        for table in tables:
            if table['available']:
                assert explore(identifier, step, table=table['id'])['columns']
        if spec['source'] in available:
            assert state['daily'] == expected_daily
            assert len(state['records']) == len(rows)
            assert len({r['entity'] for r in state['records']}) == dashboard['affected']
            data = explore(identifier, step, table=spec['table'], scope='symptoms')
            assert data['total'] == len(rows) and data['daily'] == expected_daily
        else:
            assert not state['records'] and not state['daily']
        assert all(x['llr'] > 0 for x in state['report']['support'])
        assert state['report']['support'] == sorted(state['report']['support'], key=lambda x: -x['llr'])
        assert '## Najsilnejšie dôkazy' in markdown(state)
        prediction(state)
    for source in last['sources']:
        off = investigate_situation(identifier, 999, [source['id']])
        assert not next(s for s in off['sources'] if s['id'] == source['id'])['enabled']
        assert all(t['available'] and (t['source'] != source['id'] or not t['used']) for t in explore(identifier, 999, [source['id']])['tables'])
        assert investigate_situation(identifier, 999) == last


def test_cached_result_is_isolated():
    from web.api import _investigate_cached
    _investigate_cached.cache_clear()
    first = investigate_situation('a7', 0, [])
    first['records'].clear()
    second = investigate_situation('a7', 0, [])
    assert second['records']
    assert _investigate_cached.cache_info().hits >= 1


def test_screen_fake_dom_smoke():
    import subprocess
    from web.api import situation_list
    from web.data import explore
    from web.predict import prediction
    state = investigate_situation('a7', 999)
    payload = json.dumps({'items': situation_list(), 'state': state,
                          'tables': explore('a7', 999), 'prediction': prediction(state)})
    script = r'''
const fs=require('fs'),vm=require('vm'),data=JSON.parse(fs.readFileSync(0,'utf8'));
class E {constructor(t){this.tagName=t;this.children=[];this.style={};this.attributes={};this.hidden=true;this.value='3500';this.className='';} append(...a){this.children.push(...a);a.forEach(x=>{if(x&&typeof x==='object')x.parentNode=this})} replaceChildren(...a){this.children=[];this.append(...a)} setAttribute(k,v){this.attributes[k]=v} removeAttribute(k){delete this.attributes[k]} addEventListener(){} click(){if(this.onclick)this.onclick({preventDefault(){}})}}
const elements={};global.window=global;global.scrollTo=()=>{};global.addEventListener=()=>{};global.location={pathname:'/',search:''};global.history={pushState(){},replaceState(){},back(){}};global.localStorage={getItem(){return null},setItem(){}};global.alert=()=>{};
global.document={getElementById:id=>elements[id]||(elements[id]=new E('div')),createElement:t=>new E(t),createElementNS:(n,t)=>new E(t),querySelectorAll:()=>[],addEventListener(){}};
global.fetch=async url=>({ok:true,json:async()=>url.includes('situations')?data.items:url.includes('investigate')?data.state:url.includes('prediction')?data.prediction:url.includes('/api/data')?data.tables:url.includes('regions')?{regions:[]}:{countries:[]},text:async()=>''});
for(const f of ['overview','data','charts','history','app'])vm.runInThisContext(fs.readFileSync('web/static/'+f+'.js','utf8'));
(async()=>{await new Promise(r=>setTimeout(r,0));await vm.runInThisContext("state.id='a7';state.step=0;load()");for(const expr of ["renderMap()","renderTimeline()","renderResult()","showScreen('analytics')","openTools()","$('details').onclick()","$('sources-button').onclick()","$('records').onclick()","showReport()","openData()"]){vm.runInThisContext(expr);await new Promise(r=>setTimeout(r,0))}if(!elements.result.children.length)throw Error('result is empty')})().catch(e=>{console.error(e);process.exitCode=1});
'''
    result = subprocess.run(['node', '-e', script], input=payload, text=True, capture_output=True, encoding='utf-8')
    assert result.returncode == 0, result.stderr

@pytest.mark.parametrize('case,table,source,series', [
    ('hero_dsl', 'nms_util', 'nms', 'uplink'),
    ('cell_gps', 'kpi', 'kpi', 'drop'),
    ('churn_sms', 'sms_log', 'sms', 'sms_log'),
])
def test_chart_series_source_gating_and_values(case, table, source, series):
    from web.api import dataset
    d = investigate(case, 999)
    rows = next(x['rows'] for x in d['chart_series'] if x['id'] == series)
    frame = dataset(case, 'hidden', 0).tables[table]
    first = rows[0]
    if series == 'uplink':
        expected = frame[frame.time.dt.strftime('%Y-%m-%d') == first['date']].uplink_util_pct.mean()
    elif series == 'drop':
        expected = frame[frame.time.dt.hour == first['hour']].drop_rate_pct.mean()
    else:
        expected = (frame.time.dt.strftime('%Y-%m-%d') == first['date']).sum()
    assert first['value'] == pytest.approx(expected)
    off = investigate(case, 999, [source])
    assert not any(x['id'] == series for x in off['chart_series'])


def test_history_chart_fake_dom():
    import subprocess
    payload = json.dumps([investigate(c, 999) for c in ('hero_dsl', 'cell_gps', 'churn_sms')])
    script = r'''
const fs=require('fs'),vm=require('vm');
class E {constructor(tag){this.tag=tag;this.children=[];this.attrs={};this.textContent=''} get lastChild(){return this.children[this.children.length-1]} append(...x){this.children.push(...x)} replaceChildren(...x){this.children=x} setAttribute(k,v){this.attrs[k]=v}}
global.document={createElement:t=>new E(t),createElementNS:(n,t)=>new E(t)};global.window=global;
vm.runInThisContext(fs.readFileSync('web/static/history.js','utf8'));
const data=JSON.parse(fs.readFileSync(0,'utf8'));let clicked=0;
for(const d of data){const root=new E('div');DrHistory.render(root,d,()=>clicked++);const walk=n=>{if(n.onclick)n.onclick();n.children.forEach(walk)};walk(root);if(!root.children.length)throw Error('empty')}
if(clicked<20)throw Error('no drilldowns');
'''
    result = subprocess.run(['node', '-e', script], input=payload, text=True, capture_output=True, encoding='utf-8')
    assert result.returncode == 0, result.stderr


def test_all_situations_render_facts_and_every_data_tab_before_investigation():
    """Exercise the actual DOM renderers with every table and factual analysis."""
    import subprocess
    from web.api import SITUATIONS
    from web.data import explore
    cases = []
    for identifier in SITUATIONS:
        state = investigate_situation(identifier, 999, [])
        state['suspects'] = []
        state['history'] = []
        state['report'] = {'onset': min((r['time'] for r in state['records']), default='')}
        listing = explore(identifier, before=True)['tables']
        cases.append({'state': state, 'tables': [{'id': t['id'], 'data': explore(identifier, before=True, table=t['id'])} for t in listing]})
    script = r'''
const fs=require('fs'),vm=require('vm'),cases=JSON.parse(fs.readFileSync(0,'utf8'));
class E {constructor(t){this.tagName=t;this.children=[];this.style={};this.attributes={}} get lastChild(){return this.children[this.children.length-1]} append(...a){this.children.push(...a);a.forEach(x=>{if(x&&typeof x==='object')x.parentNode=this})} replaceChildren(...a){this.children=[];this.append(...a)} setAttribute(k,v){this.attributes[k]=v}}
global.window=global;global.document={createElement:t=>new E(t),createElementNS:(n,t)=>new E(t)};
global.DrOverview={unit:()=>'',symptomKey:()=>''};
for(const f of ['data','charts','history'])vm.runInThisContext(fs.readFileSync('web/static/'+f+'.js','utf8'));
const raw=['line_stats','nms_util','nms_alarms','city_works','prb_load','oss_alarms','change_log','sms_log','billing_jobs','tariff_notices'];
function check(root,what){const nodes=[];function walk(n){nodes.push(n);(n.children||[]).forEach(walk)}walk(root);const text=nodes.map(n=>n.textContent||'').join(' ').toLowerCase();if(!nodes.some(n=>['svg','table'].includes(n.tagName)))throw Error(what+' lacks chart/table');if(/zamknut|najprv spustite|po prvej stope/.test(text)||raw.some(x=>text.includes(x)))throw Error(what+' contains unfinished text or raw name: '+text)}
for(const c of cases){const charts=new E('div'),head=new E('div'),history=new E('div');DrCharts.render(charts,head,c.state);check(charts,'analysis');DrHistory.render(history,c.state,()=>{});check(history,'history');for(const tab of c.tables){const root=new E('div'),m=DrData.create(root,()=>new URLSearchParams(),()=>{});m.state.data=tab.data;m.state.table=tab.id;m.render();check(root,'data tab')}}
'''
    result = subprocess.run(['node', '-e', script], input=json.dumps(cases), text=True, capture_output=True, encoding='utf-8')
    assert result.returncode == 0, result.stderr
