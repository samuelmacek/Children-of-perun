"""Task 2: short result page with a top summary and collapsed detail."""
import json
import subprocess

import pytest

from web.api import SITUATIONS, investigate_situation


@pytest.mark.parametrize('identifier', list(SITUATIONS))
def test_supporting_no_answers_explain_expects(identifier):
    report = investigate_situation(identifier, 999)['report']
    for item in report['support']:
        if not item['against_rivals']:
            continue
        why = item.get('why_supports')
        assert why, (identifier, item['obs'])
        assert 'nie' in why.lower()
        assert 'očakáv' in why.lower()
    json.dumps(report['support'], ensure_ascii=False, allow_nan=False)


def test_result_puts_two_evidence_and_step_on_top():
    from pathlib import Path

    static = Path(__file__).resolve().parents[1] / 'web' / 'static'
    app = (static / 'app.js').read_text(encoding='utf-8')
    assert "'Čo sme zistili'" in app
    assert '(r.support||[]).slice(0,2)' in app
    assert "'Odporúčaný krok'" in app
    for title in ("Prečo tento záver a celé znenie dôkazov",
                  "Oplatí sa opravovať a za akú cenu",
                  "Podobné situácie", "Overenie po oprave",
                  "Ako engine vyberal zdroje"):
        assert "addDetails('" + title + "'" in app


def test_empty_missing_section_is_not_rendered():
    from pathlib import Path

    text = (Path(__file__).resolve().parents[1] / 'web' / 'static' /
            'diagnostic-explanation.js').read_text(encoding='utf-8')
    assert "if(uncertain.length)list(section,'Čo ešte chýba'" in text
    assert "list(section,'Čo ešte chýba',uncertain,'Ďalší chýbajúci zdroj nie je uvedený.')" not in text


def _render_summary(identifier):
    state = investigate_situation(identifier, 999)
    payload = json.dumps({'state': state}, ensure_ascii=False, allow_nan=False)
    script = r'''
const fs=require('fs'),vm=require('vm'),data=JSON.parse(fs.readFileSync(0,'utf8'));
class E{constructor(t){this.tagName=t;this.children=[];this.style={};this.attributes={};this.hidden=true;this.value='3500';this.className='';this.open=false}
 append(...a){this.children.push(...a)} replaceChildren(...a){this.children=[];this.append(...a)}
 setAttribute(k,v){this.attributes[k]=String(v)} removeAttribute(k){delete this.attributes[k]}
 addEventListener(n,f){if(n==='toggle')this.ontoggle=f} click(){if(this.onclick)this.onclick({preventDefault(){}})}}
const elements={};global.window=global;global.scrollTo=()=>{};global.addEventListener=()=>{};
global.location={pathname:'/',search:''};global.history={pushState(){},replaceState(){},back(){}};
global.localStorage={getItem(){return null},setItem(){}};global.alert=()=>{};
global.document={getElementById:id=>elements[id]||(elements[id]=new E('div')),createElement:t=>new E(t),createElementNS:(n,t)=>new E(t),querySelectorAll:()=>[],addEventListener(){}};
global.fetch=async()=>({ok:false,json:async()=>({})});
vm.runInThisContext(fs.readFileSync('web/static/app.js','utf8'));
state.data=data.state;state.step=data.state.step;state.id='a7';overview.items=[];overview.statuses={};
renderResult();
const root=elements.result;
let summary=null;const find=n=>{if(n.className==='result-summary')summary=n;(n.children||[]).forEach(find)};find(root);
if(!summary)throw Error('missing summary');
const brief=summary.children[0];if(brief.className!=='result-brief'||brief.children.length>3)throw Error('brief position or length');
const briefText=brief.children.map(n=>n.textContent).join(' ');
if(!briefText.includes('overiť v teréne pred zásahom'))throw Error('missing field verification');
const first=data.state.history[0].leader, firstSuspect=data.state.suspects.find(s=>s.id===first.id);
const verdict=data.state.suspects.find(s=>s.name===data.state.report.verdict_name);
if(first.id===verdict.id&&!briefText.includes('zhoduje'))throw Error('matching impression');
const brf=t=>{const m=String(t).match(/^(.+?\?)\s*(Áno|Nie)\./);return m?m[1]+' '+m[2]:String(t).replace(/\.$/,'')};
if(first.id!==verdict.id&&firstSuspect.does_not_fit.length&&!briefText.includes(brf(firstSuspect.does_not_fit[0])))throw Error('missing strongest contradiction');
const against=first.id!==verdict.id?firstSuspect.does_not_fit[0]:null,otherFit=verdict.fits.find(x=>x!==against);
if(verdict.fits.length&&!briefText.includes(otherFit?brf(otherFit):'zároveň podporuje'))throw Error('missing strongest support');

let text='';const walk=n=>{if(n.className==='opinion-path')return;text+=(n.textContent||'')+' ';(n.children||[]).forEach(walk)};walk(summary);
if(!/Čo sme zistili/.test(text))throw Error('missing top evidence');
if(!/Odporúčaný krok/.test(text))throw Error('missing step');
const third=data.state.report.support[2];
if(third&&text.includes(third.text))throw Error('third evidence leaked to summary');
let details=0;const count=n=>{if(n.tagName==='details')details++;(n.children||[]).forEach(count)};count(root);
if(details<5)throw Error('expected collapsed sections, got '+details);
console.log('result summary ok');
'''
    result = subprocess.run(['node', '-e', script], input=payload, text=True,
                            capture_output=True, encoding='utf-8')
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize('identifier', ['a7', 'j5', 'b4'])
def test_result_summary_fake_dom(identifier):
    _render_summary(identifier)
