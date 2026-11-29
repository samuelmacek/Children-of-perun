"""Worksheet keeps the investigation settings and handles incomplete API data."""
import subprocess


def test_worksheet_render_and_settings():
    script = r'''
const fs=require('fs'),vm=require('vm'),assert=require('assert');
class E {
 constructor(tag){this.tagName=tag;this.children=[];this.textContent='';this.className='';}
 append(...xs){this.children.push(...xs)}
 replaceChildren(...xs){this.children=[...xs]}
 setAttribute(){}
}
const calls=[];
const result={title:'Incident',action:'Skontrolovať',report:{status:'UNDETERMINED',verdict_name:'Hypotéza',support:[{text:'slabší',llr:1},{text:'najsilnejší',llr:5},{text:'tretí',llr:2},{text:'druhý',llr:3}]}};
const route={cause_confirmed:false,cause:{name:'Uzol',note:'podozrenie'}};
const context={window:{},document:{createElement:t=>new E(t)},URLSearchParams,atob:s=>Buffer.from(s,'base64').toString('binary'),navigator:{clipboard:{writeText:async()=>{}}},fetch:async u=>{calls.push(u);return {ok:true,json:async()=>u.startsWith('/api/route')?route:result}},Promise};
vm.runInNewContext(fs.readFileSync('web/static/worksheet.js','utf8'),context);
const marker=Buffer.from(JSON.stringify(['a7',3,['line','city']])).toString('hex');
assert.strictEqual(context.window.DrWorksheet.create({description:'starý ticket'}),null);
assert.strictEqual(context.window.DrWorksheet.create({description:'(nexus invalid)'}),null);
const box=context.window.DrWorksheet.create({id:7,title:'Ticket',description:'(nexus '+marker+')'});
setTimeout(()=>{
 const flatten=e=>[e.textContent,...e.children.flatMap(flatten)];
 const texts=flatten(box), joined=texts.join(' ');
 assert(joined.includes('Príčina nie je potvrdená'));
 assert(joined.includes('Miesto na trase nie je potvrdené'));
 assert(joined.includes('skutočnú sieť operátora'));
 assert(joined.includes('Po zásahu znovu skontrolujte merania'));
 assert(texts.indexOf('najsilnejší')<texts.indexOf('druhý'));
 assert(!texts.includes('slabší'));
 assert(calls.every(u=>u.includes('situation=a7')&&u.includes('step=3')&&u.includes('configured=1')&&u.includes('disabled=line')&&u.includes('disabled=city')));
},0);
'''
    subprocess.run(['node', '-e', script], check=True)
