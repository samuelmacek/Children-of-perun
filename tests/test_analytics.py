"""Analytics workspace: source gating, payload shape and renderer smoke tests."""
import json
import re

import pytest

from web.analytics import analytics_markdown
from web.api import SITUATIONS, investigate_situation

FORBIDDEN = re.compile(r'\b(?:the|source|verified|collect|threshold|affected|window|windows)\b', re.I)


def _obs(analytics):
    return {row['obs'] for row in analytics['why']['matrix']}


@pytest.mark.parametrize('identifier', list(SITUATIONS))
def test_analytics_payload_is_complete_and_json_safe(identifier):
    state = investigate_situation(identifier, 0)
    analytics = state['analytics']
    for key in ('timing', 'who', 'concurrence', 'why', 'next'):
        assert key in analytics
    assert analytics['why']['leader']['name']
    assert analytics['next_action'] and not FORBIDDEN.search(analytics['next_action'])
    assert 'Súbeh v čase nie je dôkaz príčiny' in analytics['concurrence']['note']
    json.dumps(state, ensure_ascii=False, allow_nan=False)


def test_only_consulted_sources_appear():
    early = investigate_situation('a7', 0)['analytics']
    assert 'util_high' not in _obs(early)
    assert 'line_errors' not in _obs(early)
    assert not early['timing']['control']['available']
    assert 'Diagnostika liniek DSL' in early['timing']['control']['reason']
    assert 'ešte nebol preverený' in early['timing']['control']['reason']

    off = investigate_situation('a7', 999, ['line'])['analytics']
    assert not off['timing']['control']['available']
    assert 'Diagnostika liniek DSL' in off['timing']['control']['reason']
    assert 'je vypnutý' in off['timing']['control']['reason']
    assert 'line_errors' not in _obs(off)
    assert 'onset_sunset' not in _obs(off)
    assert not any(row['table'] == 'line_stats' for row in off['concurrence']['rows'])
    assert not any(series['id'] == 'crc' for series in investigate_situation('a7', 999, ['line'])['chart_series'])


def test_analytics_breakdown_matches_inventory_and_symptom():
    state = investigate_situation('a7', 999)
    analytics = state['analytics']
    assert analytics['who']['available']
    street = next(item for item in analytics['who']['attributes'] if item['id'] == 'street')
    row = next(item for item in street['rows'] if item['value'] == 'Kvetná')
    members = [item for item in state['inventory'] if item['street'] == 'Kvetná']
    affected = {record['entity'] for record in state['records']}
    assert row['group_total'] == len(members)
    assert row['affected'] == sum(item[state['inventory_key']] in affected for item in members)
    assert row['share_group'] == pytest.approx(row['affected'] / row['group_total'], abs=0.001)
    assert analytics['who']['total_affected'] == len(affected)
    assert row['lift'] == pytest.approx((16 / 35) / (20 / 120), abs=0.01)


def test_final_analytics_shows_why_and_next():
    analytics = investigate_situation('a7', 999)['analytics']
    why = analytics['why']
    assert why['matrix'] and why['coverage']['leader']['coverage'] == 1.0
    assert why['quality']['summary']['measurements'] >= 1
    assert 'tlmenie závislých dôkazov sa neuplatňuje' in why['quality']['dependency_note']
    assert why['sensitivity']['groups']
    assert analytics['next']['decision']['overturn']['scenarios']
    assert analytics['next']['decision']['cost']['options'] == []
    assert analytics['phase_label'] == 'Overené dostupnými zdrojmi'


def test_analytics_markdown_is_slovak_and_has_all_sections():
    state = investigate_situation('a7', 999)
    text = analytics_markdown(state)
    for heading in ('## Čo sa stalo a kedy', '## Koho to zasiahlo',
                    '## Súbeh udalostí', '## Prečo', '## Čo ďalej'):
        assert heading in text
    assert 'Namerané hodnoty' not in text
    assert 'verify' not in text and 'DIAGNOSED' not in text
    assert 'Ukážkové' in text or 'ukážkové' in text
    assert not re.search(r'#[0-9a-fA-F]{3,8}', text)


@pytest.mark.parametrize('identifier', ['a7', 'c9', 'e8', 'j5'])
def test_analytics_renderer_handles_every_click(identifier):
    """Exercise the real renderer and every click handler in a fake DOM."""
    import subprocess

    payload = json.dumps([investigate_situation(identifier, step)
                          for step in (0, 2, 999)], ensure_ascii=False, allow_nan=False)
    script = r'''
const fs=require('fs'),vm=require('vm'),states=JSON.parse(fs.readFileSync(0,'utf8'));
class E{constructor(t){this.tagName=t;this.children=[];this.style={};this.attributes={};this.textContent=''}
 get lastChild(){return this.children[this.children.length-1]}
 append(...a){this.children.push(...a);a.forEach(x=>{if(x&&typeof x==='object')x.parentNode=this})}
 replaceChildren(...a){this.children=[...a]} setAttribute(k,v){this.attributes[k]=String(v)}}
global.window=global;global.document={createElement:t=>new E(t),createElementNS:(n,t)=>new E(t)};
vm.runInThisContext(fs.readFileSync('web/static/analytics.js','utf8'));
let opened=0,grouped=0;
for(const state of states){const head=new E('div'),root=new E('div');
 DrAnalytics.render(head,root,state,{open:()=>opened++,group:()=>grouped++,reportUrl:'/x'});
 if(!root.children.length)throw Error('empty analytics');
 const walk=n=>{if(n.onclick)n.onclick();(n.children||[]).forEach(walk)};
 walk(root);walk(head);
 const text=[head,root].map(box=>{let out='';const go=n=>{out+=(n.textContent||'')+' ';(n.children||[]).forEach(go)};go(box);return out}).join(' ');
 if(/Namerané hodnoty/.test(text))throw Error('raw numeric fallback');
 if(/crc_errors|uplink_util_pct|drop_rate_pct|line_stats|nms_util/.test(text))throw Error('raw table name in UI');
}
if(!opened||!grouped)throw Error('no drilldowns');
'''
    result = subprocess.run(['node', '-e', script], input=payload, text=True,
                            capture_output=True, encoding='utf-8')
    assert result.returncode == 0, result.stderr
