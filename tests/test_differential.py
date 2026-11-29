import json
import subprocess

from web.api import investigate_situation


def test_sensitivity_localized_and_json_safe():
    for case in ('a7', 'j5', 'b4'):
        report = investigate_situation(case, 999)['report']
        for group in report['sensitivity']['influential']:
            assert len(group['observation_texts']) == len(group['observations'])
            assert all(group['observation_texts'])
            if group['flip']:
                assert group['new_leader_name']
            else:
                assert group['effect'] == 'sole_evidence'
                assert group['new_leader_name'] is None
        json.dumps(report, allow_nan=False)


def test_differential_rendering_and_edge_cases():
    script = r'''
const fs=require('fs'),vm=require('vm');
class E{constructor(tag){this.tagName=tag;this.children=[];this.attributes={};this.textContent='';this.className=''}append(...xs){this.children.push(...xs)}setAttribute(k,v){this.attributes[k]=v}}
global.window=global;global.document={createElement:t=>new E(t)};
vm.runInThisContext(fs.readFileSync('web/static/differential.js','utf8'));
const text=n=>n.textContent+' '+n.children.map(text).join(' ');
const history=[{scores:{a:45},sources:['A']},{scores:{a:8},sources:['B']},{scores:{a:7},sources:['C']}];
if(!DrDifferential.weakness(history,'a').includes('B: 45 % → 8 %'))throw Error('largest drop');
if(DrDifferential.weakness(history,'missing')!=='—')throw Error('missing scores');
const root=new E('div'),suspects=Array.from({length:5},(_,i)=>({id:String(i),name:'H'+i,score:50-i,fits:['F1','F2','F3'],does_not_fit:['A1']}));
const d={sources:[{title:'Vypnutý',enabled:false},{title:'Čaká',enabled:true,consulted:false}],history:[],suspects,report:{status:'DIAGNOSED',missing_data:[{title:'Dáta',why:'Dôvod'}],second_cause:{id:'4'}}};
DrDifferential.notice(root,d);DrDifferential.table(root,d);
let t=text(root);for(const s of ['Vypnuté zdroje','Nepreverené zdroje','Dôvod','H4','Možná druhá príčina','F3'])if(!t.includes(s))throw Error('missing '+s);
const expanded=new E('div');
const ranked=[{id:'unknown',name:'Neznáma',score:80,fits:[],does_not_fit:[]},...Array.from({length:6},(_,i)=>({id:'r'+i,name:'R'+i,score:70-i,fits:[],does_not_fit:i===5?['Meranie: 12 z 20']:[]}))];
DrDifferential.table(expanded,{suspects:ranked,history:[{leader:{id:'r5'},scores:{r5:50}},{sources:['Zdroj'],scores:{r5:10}}],report:{}});
const content=text(expanded);for(const value of ['R0','R1','R2','R3','R5','Neznáma','Prvý dojem','Meranie: 12 z 20'])if(!content.includes(value))throw Error('missing '+value);
if(content.includes('R4'))throw Error('extra real hypothesis');
const sole=new E('div');DrDifferential.sensitivity(sole,{sensitivity:{groups:[{}],influential:[{effect:'sole_evidence',flip:false,observation_texts:['Dôkaz']}]}});if(text(sole).includes('zostane na prvom'))throw Error('sole is not stable');
const flip=new E('div');DrDifferential.sensitivity(flip,{sensitivity:{groups:[{}],influential:[{effect:'flip',flip:true,observation_texts:['Dôkaz'],new_leader_name:'Alternatíva'}]}});if(!text(flip).includes('na prvom mieste by bola príčina: Alternatíva'))throw Error('flip');
'''
    result = subprocess.run(['node', '-e', script], text=True, capture_output=True)
    assert result.returncode == 0, result.stderr
