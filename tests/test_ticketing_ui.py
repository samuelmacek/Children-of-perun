from pathlib import Path
import subprocess
import textwrap


ROOT = Path(__file__).resolve().parents[1]


def test_result_button_permissions_and_lost_response_retry(tmp_path):
    """The result action must not be offered to a viewer and a retried link must not duplicate work."""
    script = textwrap.dedent(r'''
        const fs=require('fs'),vm=require('vm'),assert=require('assert');
        let seq=0;
        class E{
         constructor(tag){this.tagName=tag;this.children=[];this.style={};this.attributes={};this.dataset={};this.hidden=false;this.value='';this.className='';this.textContent='';this.parentNode=null;this.disabled=false;this.checked=false;this.type='';this.placeholder='';this.maxLength=0;this.rows=0;}
         append(...a){for(const x of a){if(x&&typeof x==='object'){x.parentNode=this;this.children.push(x)}else if(x!==null&&x!==undefined){this.textContent+=String(x)}}}
         replaceChildren(...a){this.children=[];this.textContent='';this.append(...a)}
         setAttribute(k,v){this.attributes[k]=String(v)}
         removeAttribute(k){delete this.attributes[k]}
         addEventListener(){}
         remove(){if(this.parentNode){const i=this.parentNode.children.indexOf(this);if(i>=0)this.parentNode.children.splice(i,1)}}
         querySelector(){return null}
         querySelectorAll(){return []}
         closest(){return null}
         focus(){}
         scrollIntoView(){}
         click(){return this.onclick?this.onclick({preventDefault(){}}):undefined}
         get childElementCount(){return this.children.length}
         get text(){return this.textContent+this.children.map(c=>c.text).join(' ')}
        }
        function walk(el,fn){if(fn(el))return el;for(const c of el.children||[]){const found=walk(c,fn);if(found)return found}return null}
        function textOf(el){let s=el.textContent||'';for(const c of el.children||[])s+=' '+textOf(c);return s.replace(/\s+/g,' ').trim()}
        function load(role){
         const elements={};
         const document={getElementById:id=>elements[id]||(elements[id]=new E('div')),createElement:t=>new E(t),createElementNS:(n,t)=>new E(t),querySelectorAll:()=>[],addEventListener(){}};
         const route={value:null},calls=[];let linkCount=0;
         const response=(status,body)=>({ok:status>=200&&status<300,status,json:async()=>body,text:async()=>JSON.stringify(body)});
         const ctx={console,document,localStorage:{getItem:k=>k==='nodus-role'?role:null,setItem(){}},crypto:{randomUUID:()=>'k'+(++seq)},setTimeout,clearTimeout,Event:function(t){this.type=t},location:{hash:'#result/a7'},history:{replaceState(){},pushState(){}},window:null,showScreen(){},fetch:async(url,opts={})=>{
          const method=(opts.method||'GET').toUpperCase();
          calls.push({url,method,body:opts.body?JSON.parse(opts.body):null});
          if(url==='/api/tickets'&&method==='POST')return response(201,{id:7});
          if(url==='/api/tasks'&&method==='POST')return response(201,{id:9});
          if(url==='/api/links'&&method==='POST'){linkCount++;return linkCount===1?response(500,{error:{code:'DATABASE_ERROR'}}):response(409,{error:{code:'CONFLICT'}})}
          return response(200,{});
         }};
         ctx.window=ctx;ctx.global=ctx;
         ctx.node=(tag,text,cls)=>{const e=new E(tag);if(tag==='button')e.type='button';if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e};
         ctx.$=id=>document.getElementById(id);
         ctx.DrRoute={set:r=>{route.value=r}};
         for(const id of ['result-screen','tickets-screen','ticket-detail','task-detail'])document.getElementById(id).hidden=true;
         vm.createContext(ctx);
         vm.runInContext(fs.readFileSync('web/static/tickets.js','utf8'),ctx,{filename:'tickets.js'});
         const picker=document.getElementById('ticket-role');picker.value=role;picker.onchange();
         return {ctx,calls,route};
        }
        (async()=>{
         {
          const {ctx,calls,route}=load('viewer');
          const root=new E('div');
          ctx.DrTickets.resultButton(root,{action:'Oprava',title:'Titulok'},{verdict_name:'Príčina'});
          assert.strictEqual(walk(root,e=>e.tagName==='button'&&textOf(e).includes('Vytvoriť ticket a opravu')),null);
          assert.match(textOf(root),/Pozorovateľ/);
          assert.strictEqual(calls.length,0);assert.strictEqual(route.value,null);
         }
         {
          const {ctx,calls,route}=load('supervisor');
          const root=new E('div');
          ctx.DrTickets.resultButton(root,{action:'Oprava',title:'Titulok'},{verdict_name:'Príčina'});
          const btn=walk(root,e=>e.tagName==='button');
          assert.ok(btn);
          await btn.click();
          assert.match(textOf(root),/Databáza/);
          assert.strictEqual(route.value,null);
          await btn.click();
          assert.strictEqual(route.value,'ticket/7');
          assert.strictEqual(calls.filter(c=>c.url==='/api/tickets'&&c.method==='POST').length,1);
          assert.strictEqual(calls.filter(c=>c.url==='/api/tasks'&&c.method==='POST').length,1);
          assert.strictEqual(calls.filter(c=>c.url==='/api/links'&&c.method==='POST').length,2);
          assert.strictEqual(textOf(root).includes('Databáza'),false);
         }
         {
          const {ctx,calls,route}=load('supervisor');
          const root=new E('div');
          ctx.DrTickets.resultButton(root,{action:'Oprava',title:'Titulok'},{verdict_name:'Príčina'});
          const role=ctx.document.getElementById('ticket-role');role.value='viewer';role.onchange();
          const btn=walk(root,e=>e.tagName==='button');
          await btn.click();
          assert.strictEqual(calls.length,0);assert.strictEqual(route.value,null);
          assert.match(textOf(root),/nemáte oprávnenie/);
         }
         {
          const {ctx,calls,route}=load('supervisor');
          ctx.document.getElementById('result-screen').hidden=false;
          const data={action:'Oprava',title:'Titulok'},report={verdict_name:'Príčina'};
          const first=new E('div');
          ctx.DrTickets.resultButton(first,data,report);
          await walk(first,e=>e.tagName==='button').click();
          assert.match(textOf(first),/Databáza/);
          const second=new E('div');
          ctx.window.renderResult=()=>ctx.DrTickets.resultButton(second,data,report);
          const role=ctx.document.getElementById('ticket-role');
          role.value='viewer';role.onchange();
          assert.strictEqual(walk(second,e=>e.tagName==='button'),null);
          role.value='supervisor';role.onchange();
          await walk(second,e=>e.tagName==='button').click();
          assert.strictEqual(route.value,'ticket/7');
          assert.strictEqual(calls.filter(c=>c.url==='/api/tickets'&&c.method==='POST').length,1);
          assert.strictEqual(calls.filter(c=>c.url==='/api/tasks'&&c.method==='POST').length,1);
         }
        })().catch(e=>{console.error(e);process.exit(1)});
    ''')
    path = tmp_path / 'tickets-ui.js'
    path.write_text(script, encoding='utf-8')
    result = subprocess.run(['node', str(path)], cwd=ROOT, text=True, capture_output=True, encoding='utf-8')
    assert result.returncode == 0, result.stderr
