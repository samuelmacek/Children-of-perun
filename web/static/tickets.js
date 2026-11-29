'use strict';
// Tickets and tasks. The server decides everything (closing, permissions); this file only shows its answers.
(()=>{
const TICKET={OPEN:'Otvorený',IN_PROGRESS:'Rieši sa',PENDING_APPROVAL:'Čaká na schválenie',CLOSED:'Uzavretý',CANCELLED:'Zrušený',ARCHIVED:'Archivovaný'};
const TASK={OPEN:'Nový',IN_PROGRESS:'Prebieha',DONE:'Hotový',FAILED:'Neúspešný',CANCELLED:'Zrušený'};
const KIND={DIAGNOSTIC:'Diagnostika',REPAIR:'Oprava'};
const ROLE_NAME={viewer:'Pozorovateľ',operator:'Operátor',supervisor:'Supervízor'};
const REASON={TERMINAL_STATE:'Ticket je už uzavretý alebo zrušený.',NEEDS_MANUAL_APPROVAL:'Vyžaduje ručné schválenie.',AUTO_CLOSE_DISABLED:'Automatické uzatváranie je vypnuté.',PENDING_REQUIRED_REPAIR:'Čaká na ďalšiu povinnú opravu.',NO_REQUIRED_LINKS:'Nemá nastavenú povinnú opravu.',AWAITING_CONFIRMATION:'Čaká na potvrdenie povinnej opravy.',TASK_NOT_CONFIRMABLE:'Task sa v tomto stave nedá potvrdiť.'};
const ERRORS={400:'Neplatné údaje.',403:'Na túto akciu nemáte oprávnenie.',404:'Záznam neexistuje alebo k nemu nemáte prístup.',409:'Údaje sa medzitým zmenili. Načítali sme aktuálny stav, skúste to znova.',422:'Táto požiadavka už bola odoslaná s inými údajmi.'};
const OFFLINE='Tickety potrebujú bežiaci server. Statická verzia ich nevie ukladať.';
const TERMINAL=['CLOSED','CANCELLED','ARCHIVED'], ACTIVE=['OPEN','IN_PROGRESS'];
const TICKET_FILTERS={open:['Otvorené',s=>s.group!=='done'],todo:['Vyžadujú zásah',s=>s.group==='todo'],waiting:['Čakajú na opravu',s=>s.group==='waiting'],done:['Vyriešené',s=>s.group==='done'],all:['Všetky',()=>true]};
const TASK_FILTERS={open:['Aktívne',t=>ACTIVE.includes(t.status)],done:['Hotové',t=>t.status==='DONE'],failed:['Neúspešné a zrušené',t=>t.status==='FAILED'||t.status==='CANCELLED'],all:['Všetky',()=>true]};

const LEVEL={critical:['Kritická','crit'],high:['Vysoká','warn'],medium:['Stredná','brand'],low:['Nízka','neutral']};
const SEVERITIES=[['','Neurčená (odhadne sa z popisu)'],['4','Kritická'],['3','Vysoká'],['2','Stredná'],['1','Nízka']];
const tags=/\s*\((?:(?:miesto|zavaznost) \d+|nexus [0-9a-f]+)\)/g;
// ASCII-only payload keeps the metadata separate from human-readable priority terms.
function incidentMarker(data){
 if(!data.id||!Array.isArray(data.sources)||!Number.isInteger(data.step))return '';
 const disabled=data.sources.filter(s=>!s.enabled).map(s=>s.id);
 if(!/^[a-zA-Z0-9_-]+$/.test(data.id)||!disabled.every(s=>typeof s==='string'&&/^[a-zA-Z0-9_-]+$/.test(s)))return '';
 return '\n(nexus '+Array.from(JSON.stringify([data.id,data.step,disabled]),c=>c.charCodeAt(0).toString(16).padStart(2,'0')).join('')+')';
}
const withSeverity=(description,value)=>{const clean=(description||'').replace(/\s*\(zavaznost \d+\)/g,'').trim();return value?(clean+'\n(zavaznost '+value+')').trim():clean};
const levelPill=rank=>rank?pill('Závažnosť: '+LEVEL[rank.level][0],LEVEL[rank.level][1]):null;
let role='supervisor', tab='tickets', current=null, sequence=0, notice=null, confirming=null, creating=false, search='', sort='priority';
const filters={tickets:'open',tasks:'open'}, keys={}, drafts={};
const boss=()=>role==='supervisor', writer=()=>role!=='viewer';

async function api(method,url,body,headers){
 let response,data;
 try{response=await fetch(url,{method,headers:{'X-User':'samko','X-Role':role,'X-Project':'demo',...(body?{'Content-Type':'application/json'}:{}),...headers},body:body?JSON.stringify(body):undefined});data=await response.json()}
 catch(e){const error=Error(OFFLINE);error.status=0;throw error}
 if(!response.ok){const error=Error(ERRORS[response.status]||(data.error?.code==='DATABASE_ERROR'?'Databáza ticketov nie je dostupná.':OFFLINE));error.status=response.status;throw error}
 return data;
}
// A repeated link after a lost response means the first request already succeeded.
const linkOnce=body=>api('POST','/api/links',body).catch(error=>{if(error.status!==409)throw error});

// Small DOM helpers
const el=(tag,cls,...children)=>{const e=node(tag,undefined,cls);e.append(...children.filter(Boolean));return e};
const text=(tag,value,cls)=>node(tag,value,cls);
const button=(label,fn,cls='secondary')=>{const b=node('button',label,cls);b.onclick=fn;return b};
const submit=(label,cls='primary')=>{const b=node('button',label,cls);b.type='submit';return b};
const pill=(label,tone='neutral')=>node('span',label,'pill pill-'+tone);
const note=value=>text('p',value,'ticket-note');
function field(label,control,hint){control.setAttribute('aria-label',label);return el('label','ticket-field',text('span',label),control,hint?text('small',hint):null)}
const input=(placeholder='')=>{const i=node('input');i.placeholder=placeholder;i.maxLength=500;return i};
const area=(placeholder='')=>{const a=node('textarea');a.rows=3;a.placeholder=placeholder;return a};
const select=(options,value)=>{const s=node('select');options.forEach(([id,label])=>{const o=node('option',label);o.value=id;s.append(o)});if(value!==undefined)s.value=value;return s};
function check(label,hint,checked,disabled){const box=node('input');box.type='checkbox';box.checked=checked;box.disabled=disabled;box.setAttribute('aria-label',label);return {box,view:el('label','ticket-check',box,el('span','',text('strong',label),hint?text('small',hint):null))}}
const when=value=>value?new Date(value).toLocaleString('sk-SK',{day:'numeric',month:'numeric',hour:'2-digit',minute:'2-digit'}):'';
const plural=(n,one,few,many)=>n+' '+(n===1?one:n>1&&n<5?few:many);
const uid=()=>crypto.randomUUID?crypto.randomUUID():Date.now()+'-'+Math.random().toString(36).slice(2);
const kindSelect=()=>select([['REPAIR','Oprava'],['DIAGNOSTIC','Diagnostika']],'REPAIR');
const taskTone=status=>status==='DONE'?'ok':ACTIVE.includes(status)?'brand':'warn';

// Screens
const roots={'tickets-screen':'tickets-content','ticket-detail':'ticket-detail-content','task-detail':'task-detail-content'};
const visible=()=>Object.keys(roots).find(id=>!$(id).hidden);
function say(value,tone='error'){const screen=visible();if(!screen)return;const box=$(roots[screen]).querySelector('.ticket-message');if(!box)return;box.textContent=value;box.className='ticket-message '+tone;box.scrollIntoView({block:'nearest'})}
// Draw a screen from fresh server data. A newer request always wins over an older one.
async function draw(screen,build){
 const n=++sequence,root=$(roots[screen]);
 // Only an empty screen shows a placeholder, so a reload after an action does not jump.
 if(!root.childElementCount)root.replaceChildren(el('div','ticket-card ticket-loading',text('p','Načítavajú sa aktuálne údaje…')));
 try{const parts=await build();if(n!==sequence)return;const message=node('p',undefined,'ticket-message');message.setAttribute('role','status');root.replaceChildren(message,...parts.filter(Boolean))}
 catch(e){if(n!==sequence)return;root.replaceChildren(el('div','ticket-card empty',text('p',e.message),button('Skúsiť znova',()=>refresh())))}
}
// Run a write. On success reload and say what happened. On failure keep what the user typed (except on a conflict).
async function act(control,fn,success,reloadOnError=false){
 if(control.dataset.busy)return;control.dataset.busy='1';control.disabled=true;
 const form=control.closest('form'),draftKey=form?.dataset.draft,values=draftKey?Array.from(form.querySelectorAll('input, textarea, select')).map(x=>({value:x.value,checked:x.checked})):null;
 try{await fn();await refresh();if(success)say(success,'success')}
 catch(e){
  if(e.status===409||reloadOnError){
   await refresh();
   if(values){
    const root=$(roots[visible()]),restored=Array.from(root.querySelectorAll('form')).find(x=>x.dataset.draft===draftKey);
    if(restored){restored.closest('details')?.setAttribute('open','');Array.from(restored.querySelectorAll('input, textarea, select')).forEach((x,i)=>{if(values[i]!==undefined){x.value=values[i].value;if(x.type==='checkbox')x.checked=values[i].checked;x.dispatchEvent(new Event('input'));if(x.tagName==='SELECT')x.dispatchEvent(new Event('change'))}})}
    else{const saved=area();saved.value=values.map(x=>x.value).join('\n');saved.setAttribute('aria-label','Zachovaný rozpísaný text');root.append(el('div','ticket-card',text('h3','Rozpísaný text'),note('Aktuálny stav už formulár neumožňuje zobraziť. Text môžete skopírovať.'),saved))}
   }
  }
  say(e.message);
 }
 delete control.dataset.busy;control.disabled=false;
}
function refresh(){if(!current)return list();return current.type==='ticket'?showTicket(current.id):showTask(current.id)}
function open(screen){showScreen(screen);$('nav-tickets').setAttribute('aria-current','page')}
function leave(){notice=null;confirming=null}
function openList(name){if(name){tab=name;search=''}leave();current=null;open('tickets-screen');return list()}
function openTicket(id){leave();current={type:'ticket',id};open('ticket-detail');window.DrRoute?.set('ticket/'+id);$('ticket-detail-content').replaceChildren();return showTicket(id)}
function openTask(id){leave();current={type:'task',id};open('task-detail');window.DrRoute?.set('task/'+id);$('task-detail-content').replaceChildren();return showTask(id)}
const link=(type,id,label,cls='text-button')=>button(label,()=>type==='ticket'?openTicket(id):openTask(id),cls);

// What a ticket needs next, derived only from what the server returned.
function situation(t){
 if(t.status==='CLOSED')return {group:'done',tone:'ok',label:'Uzavretý',next:(t.close_origin==='AUTO'?'Vyriešené potvrdenou opravou':'Zavreté ručne')+(t.close_reason?': '+t.close_reason:'')};
 if(TERMINAL.includes(t.status))return {group:'done',tone:'neutral',label:TICKET[t.status],next:TICKET[t.status]};
 const required=t.links.filter(l=>l.role==='REQUIRED_REPAIR'),done=required.filter(l=>l.satisfied).length,missing=required.filter(l=>!l.satisfied);
 const base={required:required.length,done};
 if(t.status==='PENDING_APPROVAL')return {...base,group:'todo',tone:'warn',label:TICKET[t.status],next:'Supervízor musí ticket schváliť a zavrieť ručne.'};
 if(!t.auto_close_enabled)return {...base,group:'todo',tone:'warn',label:'Znovu na posúdenie',next:'Automatické uzatváranie je vypnuté. Rozhodnúť musí supervízor.'};
 const broken=missing.find(l=>l.task.status==='FAILED'||l.task.status==='CANCELLED');
 if(broken)return {...base,group:'todo',tone:'warn',label:'Oprava nevyšla',next:'Oprava „'+broken.task.title+'“ nevyšla alebo je zrušená. Skúste ju znova alebo určite inú.'};
 if(!required.length)return {...base,group:'todo',tone:'warn',label:'Chýba povinná oprava',next:t.links.length?'Určte, ktorá oprava musí problém vyriešiť.':'Pridajte opravu, ktorá má problém vyriešiť.'};
 if(missing.length)return {...base,group:'waiting',tone:'brand',label:'Čaká na opravu',next:'Treba potvrdiť: '+missing.map(l=>l.task.title).join(', ')};
 return {...base,group:'todo',tone:'warn',label:'Treba nové potvrdenie',next:'Potvrďte opravu znova alebo ticket zavrite ručne.'};
}
const progress=s=>{if(!s.required)return null;const fill=node('span');fill.style.width=100*s.done/s.required+'%';return el('span','ticket-progress',el('span','ticket-bar',fill),text('small','Potvrdené povinné opravy: '+s.done+' z '+s.required))};

function chips(definitions,rows,selected,choose){
 const row=el('div','ticket-chips');
 Object.entries(definitions).forEach(([id,[label,match]])=>{const b=button(label+' ('+rows.filter(match).length+')',()=>choose(id),'chip');b.setAttribute('aria-pressed',String(id===selected));row.append(b)});
 return row;
}
function rowCard(onOpen,main,side){const b=button(undefined,onOpen,'ticket-card ticket-item');b.append(el('span','ticket-item-main',...main),el('span','ticket-item-side',...side));return b}

function list(){
 ['tickets','tasks'].forEach(name=>$('tab-'+name).setAttribute('aria-pressed',String(tab===name)));
 if(!$('tickets-screen').hidden)window.DrRoute?.set(tab);
 return draw('tickets-screen',async()=>{
  const kindOfList=tab,isTickets=kindOfList==='tickets',base=isTickets?'/api/tickets':'/api/tasks';
  const details=await Promise.all((await api('GET',base)).map(r=>api('GET',base+'/'+r.id)));
  const definitions=isTickets?TICKET_FILTERS:TASK_FILTERS;
  // Priority is an extra: the list still works when it cannot be computed.
  const triage=isTickets?await api('GET','/api/triage').catch(()=>null):null;
  const ranks=new Map((triage?.ranked||[]).map((r,i)=>[r.id,{...r,position:i}]));
  const rows=details.map(r=>isTickets?{...r,s:situation(r)}:r);
  const key=r=>isTickets?r.s:r;
  const items=el('div','ticket-list');
  const paint=()=>{
   const [,match]=definitions[filters[kindOfList]],query=search.trim().toLowerCase();
   const shown=rows.filter(r=>match(key(r))&&(!query||('#'+r.id+' '+r.title).toLowerCase().includes(query)));
   const place_=r=>ranks.get(r.id)?.position??1e9;
   shown.sort((a,b)=>sort==='priority'&&isTickets?place_(a)-place_(b)||b.id-a.id:sort==='oldest'?a.id-b.id:sort==='title'?a.title.localeCompare(b.title,'sk')||b.id-a.id:sort==='updated'?(b.updated_at||'').localeCompare(a.updated_at||'')||b.id-a.id:b.id-a.id);
   if(!shown.length){items.replaceChildren(el('div','ticket-card empty',text('p',!rows.length?(isTickets?'Zatiaľ žiadne tickety.':'Zatiaľ žiadne tasky.'):'Tomuto výberu nič nezodpovedá.'),!rows.length&&isTickets&&writer()?note('Vytvorte ticket tlačidlom hore, alebo priamo z výsledku vyšetrovania incidentu.'):rows.length?note('Skúste zmeniť filter alebo hľadaný text.'):null));return}
   items.replaceChildren(...shown.map(r=>{
    if(isTickets){const rank=ranks.get(r.id),why=rank?.reasons.length?text('span','Prečo: '+rank.reasons.slice(0,3).map(x=>x.text).join(' · '),'ticket-why'):null;
     const item=rowCard(()=>openTicket(r.id),[text('span','#'+r.id,'ticket-id'),text('strong',r.title),text('span',r.s.next,'ticket-next'),why].filter(Boolean),[levelPill(rank),pill(r.s.label,r.s.tone),progress(r.s)].filter(Boolean));if(rank)item.classList.add('level-'+rank.level);return item}
    const affected=r.links.filter(l=>l.would_close_on_confirm).length;
    return rowCard(()=>openTask(r.id),[text('span','#'+r.id+' · '+KIND[r.kind],'ticket-id'),text('strong',r.title),text('span',r.links.length?'Prepojené tickety: '+r.links.length+(affected?' · po potvrdení sa uzavrie: '+affected:''):'Nepripojené k žiadnemu ticketu','ticket-next')],[pill(TASK[r.status],taskTone(r.status)),r.confirmation?text('small','Oprava potvrdená'):null]);
   }));
  };
  const find=input(isTickets?'Hľadať ticket':'Hľadať task');find.type='search';find.setAttribute('aria-label',find.placeholder);find.value=search;find.oninput=()=>{search=find.value;paint()};
  const order=select([...(isTickets&&triage?[['priority','Podľa závažnosti']]:[]),['newest','Najnovšie'],['oldest','Najstaršie'],['updated','Naposledy upravené'],['title','Podľa názvu']],sort==='priority'&&!(isTickets&&triage)?'newest':sort);order.onchange=()=>{sort=order.value;paint()};
  const bar=el('div','ticket-toolbar',chips(definitions,rows.map(key),filters[kindOfList],id=>{filters[kindOfList]=id;list()}),el('div','ticket-list-controls',field('Hľadať',find),field('Zoradiť',order)));
  const stats=isTickets?[[rows.filter(r=>r.s.group==='todo').length,'Vyžadujú zásah','todo'],[rows.filter(r=>r.s.group==='waiting').length,'Čakajú na opravu','waiting'],[rows.filter(r=>r.s.group==='done').length,'Vyriešené','done']]:[[rows.filter(r=>ACTIVE.includes(r.status)).length,'Aktívne tasky','open'],[rows.filter(r=>r.status==='DONE').length,'Hotové','done'],[rows.filter(r=>r.status==='FAILED'||r.status==='CANCELLED').length,'Neúspešné a zrušené','failed']];
  const overview=el('section','ticket-overview',...stats.map(([count,label,id])=>{const b=button(undefined,()=>{filters[kindOfList]=id;list()},'ticket-stat');b.append(text('strong',String(count)),text('span',label));return b}));overview.setAttribute('aria-label','Prehľad');
  const shared=(triage?.clusters||[]).map(group=>window.DrClusters.card(group,{headers:()=>({'X-User':'samko','X-Role':role,'X-Project':'demo'}),canConfirm:writer(),openTicket,reload:openTask}));
  const start=writer()?button(creating?'Zavrieť formulár':isTickets?'+ Nový ticket':'+ Nový task',()=>{creating=!creating;list()},creating?'secondary':'primary'):note('Ako pozorovateľ môžete údaje iba čítať.');
  paint();
  return [el('div','ticket-intro',text('p',isTickets?'Nahlásené problémy. Otvorte ticket pre jeho stav a ďalší postup.':'Práce, ktoré riešia tickety. Jedna oprava môže vyriešiť viac ticketov naraz.'),start),overview,creating&&writer()?(isTickets?newTicketForm():newTaskForm()):null,...shared,bar,items,isTickets?(triage?note('Závažnosť počítajú pravidlá z popisu, veku, porúch v okolí a ručného zadania. Váhy sú návrh na ukážku.'):note('Závažnosť sa nepodarilo načítať.')):null];
 });
}

function newTicketForm(){
 const title=input('napr. Výpadok internetu, Kvetná 5/9'),description=area('Čo sa deje, koho sa to týka, odkedy'),repair=input('napr. Vymeniť chybný zdroj v rozvádzači');
 const required=check('Ticket sa uzavrie po potvrdení tejto opravy',boss()?'Oprava bude povinná.':'Povinnú opravu môže určiť iba supervízor.',boss(),!boss());
 const send=submit('Vytvoriť ticket'),made={},severity=select(SEVERITIES,'');
 const form=el('form','ticket-card ticket-form',text('h3','Nový ticket'),field('Aký je problém? (povinné)',title),field('Popis (voliteľný)',description),field('Závažnosť',severity),field('Aká oprava ho má vyriešiť? (voliteľné)',repair,'Môžete ju doplniť aj neskôr.'),required.view,el('div','ticket-row',send));
 form.dataset.draft='new-ticket';
 form.onsubmit=e=>{e.preventDefault();if(!title.value.trim()){say('Napíšte, aký je problém.');title.focus();return}
  act(send,async()=>{
   // "made" survives a failed step, so a retry does not create duplicates.
   made.ticket=made.ticket||await api('POST','/api/tickets',{title:title.value.trim(),description:withSeverity(description.value,severity.value)});
   if(repair.value.trim()){made.task=made.task||await api('POST','/api/tasks',{kind:'REPAIR',title:repair.value.trim()});await linkOnce({ticket_id:made.ticket.id,task_id:made.task.id,role:required.box.checked&&boss()?'REQUIRED_REPAIR':'RELATED'})}
   creating=false;current={type:'ticket',id:made.ticket.id};open('ticket-detail');window.DrRoute?.set('ticket/'+made.ticket.id);
  },'Ticket je vytvorený.');
 };
 return form;
}
function newTaskForm(){
 const title=input('napr. Preveriť napájanie v rozvádzači'),kind=kindSelect(),send=submit('Vytvoriť task');
 const form=el('form','ticket-card ticket-form',text('h3','Nový task'),field('Čo treba urobiť? (povinné)',title),field('Typ',kind,'Iba potvrdená oprava vie uzavrieť ticket.'),el('div','ticket-row',send));
 form.dataset.draft='new-task';
 form.onsubmit=e=>{e.preventDefault();if(!title.value.trim()){say('Napíšte, čo treba urobiť.');title.focus();return}act(send,async()=>{await api('POST','/api/tasks',{kind:kind.value,title:title.value.trim()});creating=false},'Task je vytvorený. Pripojte ho k ticketu v jeho detaile.')};
 return form;
}

// Confirmation form with the server's impact preview. `task` is a task detail from the server.
function confirmForm(task,cancel){
 // One key per task version: a double click or a retry repeats the same request, a new confirmation gets a new key.
 const slot=task.id+':'+task.version;keys[slot]=keys[slot]||uid();
 const words=area('napr. Napájanie je stabilné, pripojenie sa obnovilo a drží 15 minút');words.value=drafts[slot]||'';words.oninput=()=>{drafts[slot]=words.value};
 const name=id=>{const found=task.links.find(l=>l.ticket.id===id);return '#'+id+(found?' '+found.ticket.title:'')};
 const impact=el('div','ticket-impact',text('strong','Čo sa stane po potvrdení'));
 const p=task.preview,open_=p.skipped.filter(s=>s.reason_code!=='TERMINAL_STATE');
 p.would_close.forEach(id=>impact.append(el('p','',pill('Uzavrie sa','ok'),text('span',name(id)))));
 open_.forEach(s=>impact.append(el('p','',pill('Zostane otvorený','warn'),text('span',name(s.ticket_id)+' · '+(REASON[s.reason_code]||s.reason)))));
 if(p.reason_code)impact.append(note(REASON[p.reason_code]||p.reason));
 const send=submit(p.would_close.length?'Potvrdiť a uzavrieť '+plural(p.would_close.length,'ticket','tickety','ticketov'):'Potvrdiť úspešnú opravu');
 const form=el('form','ticket-form ticket-confirm',field('Ako bola oprava overená (povinné)',words,'Tento text ostane pri tickete ako jeho riešenie.'),impact,el('div','ticket-row',send,cancel?button('Zrušiť',cancel,'plain'):null));
 form.dataset.draft='confirm-'+task.id;
 form.onsubmit=e=>{e.preventDefault();if(!words.value.trim()){say('Napíšte, ako bola oprava overená.');words.focus();return}
  act(send,async()=>{const result=await api('POST',`/api/tasks/${task.id}/confirm`,{expected_version:task.version,verification_note:words.value.trim()},{'Idempotency-Key':keys[slot]});delete drafts[slot];confirming=null;notice={result,name}});
 };
 return form;
}
// The real outcome from the server, shown after a confirmation.
function outcome(){
 if(!notice)return null;
 const {result,name}=notice,box=el('div','ticket-card ticket-result',text('h3','Oprava je potvrdená'));
 box.append(text('p',result.closed.length?'Uzavreté: '+result.closed.map(name).join(', '):'Žiadny ticket sa neuzavrel.'));
 result.skipped.filter(s=>s.reason_code!=='TERMINAL_STATE').forEach(s=>box.append(text('p','Zostal otvorený '+name(s.ticket_id)+' · '+(REASON[s.reason_code]||s.reason))));
 return box;
}
function versioned(taskId,path,body){return async()=>{const fresh=await api('GET','/api/tasks/'+taskId);await api('POST',`/api/tasks/${taskId}/${path}`,{...body,expected_version:fresh.version})}}
function taskButton(label,fn,success,cls='plain'){const b=button(label,()=>act(b,fn,success,true),cls);return b}
// A destructive action asks once more, in place.
function twice(label,question,fn,success){let armed=false;const b=button(label,()=>{if(!armed){armed=true;b.textContent=question;setTimeout(()=>{armed=false;b.textContent=label},4000);return}act(b,fn,success,true)},'plain');return b}
function taskActions(task){
 if(!writer())return [];
 const status=value=>versioned(task.id,'status',{status:value});
 if(ACTIVE.includes(task.status))return [
  task.status==='OPEN'?taskButton('Začať riešiť',status('IN_PROGRESS'),'Task sa rieši.'):null,
  task.kind==='DIAGNOSTIC'?taskButton('Dokončiť diagnostiku',status('DONE'),'Diagnostika je dokončená. Ticket sa ňou neuzatvára.','secondary'):null,
  taskButton('Nevyšlo to',status('FAILED'),'Task je označený ako neúspešný.'),
  twice('Zrušiť task','Naozaj zrušiť?',status('CANCELLED'),'Task je zrušený.')].filter(Boolean);
 return boss()?[taskButton('Otvoriť task znova',versioned(task.id,'reopen',{}),'Task sa opäť rieši.')]:[];
}

function history(entries,taskNames){
 const name=id=>taskNames[id]?'„'+taskNames[id]+'“':'#'+id;
 const sentence=a=>{
  const d=a.data||{};
  if(a.action==='LINKED')return 'Pripojený task '+name(d.task_id)+(a.to_state==='REQUIRED_REPAIR'?' ako povinná oprava':'');
  if(a.action==='UNLINKED')return 'Odpojený task '+name(d.task_id);
  if(a.action==='LINK_ROLE_CHANGED')return name(d.task_id)+(a.to_state==='REQUIRED_REPAIR'?' je odteraz povinná oprava':' už nie je povinná oprava');
  if(a.action==='TICKET_CLOSED')return a.origin==='SYSTEM'?'Systém ticket uzavrel po potvrdení opravy':'Ticket zavretý ručne';
  if(a.action==='TICKET_REOPENED')return 'Ticket znovu otvorený, automatické uzatváranie vypnuté';
  if(a.action==='AUTO_CLOSE_ENABLED')return 'Automatické uzatváranie znovu povolené';
  if(a.action==='REPAIR_CONFIRMED')return 'Oprava potvrdená';
  if(a.action==='TASK_REOPENED')return 'Task znovu otvorený';
  return 'Zmena stavu';
 };
 const items=el('ol','ticket-timeline');
 [...entries].reverse().forEach(a=>items.append(el('li',a.origin==='SYSTEM'?'system':'',text('strong',sentence(a)),a.reason?text('span','„'+a.reason+'“'):null,text('small',when(a.created_at)+' · '+(a.origin==='SYSTEM'?'automaticky po potvrdení od '+a.actor:a.actor)))));
 return el('details','ticket-card ticket-history',text('summary','História'),entries.length?items:note('Zatiaľ bez zmien.'));
}

// Editable fields are sent with the version that was displayed to the user.
function editTicket(t){
 const title=input(),description=area();title.value=t.title;
 const markers=t.description.match(tags)||[];
 description.value=t.description.replace(tags,'');
 const send=submit('Uložiť zmeny');
 const form=el('form','ticket-form',field('Názov',title),field('Popis',description,markers.length?'Priradené miesto a ručná závažnosť zostanú zachované.':null),el('div','ticket-row',send));form.dataset.draft='edit-ticket-'+t.id;
 form.onsubmit=e=>{e.preventDefault();if(!title.value.trim()){title.focus();say('Zadajte názov ticketu.');return}act(send,()=>api('PATCH','/api/tickets/'+t.id,{title:title.value.trim(),description:description.value+markers.join(''),expected_version:t.version}),'Ticket je upravený.')};
 const box=el('details','ticket-card ticket-edit',text('summary','Upraviť ticket'),form);
 const options=TERMINAL.includes(t.status)?(t.status==='ARCHIVED'?[]:['ARCHIVED']):['OPEN','IN_PROGRESS','PENDING_APPROVAL','CANCELLED','ARCHIVED'].filter(x=>x!==t.status);
 if(options.length&&(t.status!=='PENDING_APPROVAL'||boss())){
  const status=select([[t.status,TICKET[t.status]],...options.map(x=>[x,TICKET[x]])],t.status),save=submit('Zmeniť stav','secondary');
  const statusForm=el('form','ticket-form',field('Stav ticketu',status,'Uzavretie vyžaduje samostatnú akciu s dôvodom.'),save);
  statusForm.onsubmit=e=>{e.preventDefault();if(status.value===t.status)return;act(save,()=>api('PATCH','/api/tickets/'+t.id,{status:status.value,expected_version:t.version}),'Stav ticketu je zmenený.')};box.append(statusForm);
 }
 return box;
}
function editTask(t){
 const title=input(),kind=select([['REPAIR','Oprava'],['DIAGNOSTIC','Diagnostika']],t.kind),outcome=area();title.value=t.title;outcome.value=t.outcome||'';
 const send=submit('Uložiť zmeny'),form=el('form','ticket-form',field('Názov',title),field('Typ',kind,'Zmena typu zruší platné potvrdenie. Povinnú opravu nemožno zmeniť na diagnostiku.'),field('Výsledok',outcome),send);form.dataset.draft='edit-task-'+t.id;
 form.onsubmit=e=>{e.preventDefault();if(!title.value.trim()){title.focus();say('Zadajte názov tasku.');return}const changes={title:title.value.trim(),outcome:outcome.value,expected_version:t.version};if(kind.value!==t.kind)changes.kind=kind.value;act(send,()=>api('PATCH','/api/tasks/'+t.id,changes),'Task je upravený.')};
 return el('details','ticket-card ticket-edit',text('summary','Upraviť task'),form);
}

function showTicket(id){return draw('ticket-detail',async()=>{
 const [t,tasks,audit]=await Promise.all([api('GET','/api/tickets/'+id),api('GET','/api/tasks'),api('GET','/api/audit?entity=ticket&id='+id)]);
 const s=situation(t),terminal=TERMINAL.includes(t.status);
 const names=Object.fromEntries(tasks.map(x=>[x.id,x.title]));
 const form=confirming&&t.links.some(l=>l.task.id===confirming)?await api('GET','/api/tasks/'+confirming):null;

 const header=el('div','ticket-header',el('div','',text('span','Ticket #'+t.id,'ticket-id'),text('h2',t.title),t.description?.replace(tags,'').trim()?text('p',t.description.replace(tags,'').trim(),'ticket-description'):null),pill(s.label,s.tone));
 const stage=t.status==='CLOSED'?4:s.required&&s.done===s.required?3:s.required?2:1;
 const steps=el('ol','ticket-steps',...['Nahlásený','Oprava určená','Oprava potvrdená','Uzavretý'].map((label,i)=>{const li=node('li',label,i<stage?'done':i===stage?'now':'');if(i===stage)li.setAttribute('aria-current','step');return li}));
 const metadata=el('div','ticket-meta',text('span','Automatické uzatváranie: '+(t.auto_close_enabled?'zapnuté':'vypnuté')),t.updated_at?text('span','Aktualizované: '+when(t.updated_at)):null);

 // One card that answers "why is this still open and what do I do now", or "how was it solved".
 let summary=null;
 if(t.status==='CLOSED'){
  summary=el('section','ticket-card ticket-solved',text('h3','Riešenie'),text('p',t.close_reason||'Bez popisu.','ticket-solution'),note((t.close_origin==='AUTO'?'Uzavretý automaticky':'Zavretý ručne')+' · '+when(t.closed_at)),t.closed_by_task_id?link('task',t.closed_by_task_id,'Uzavrela ho oprava: '+(names[t.closed_by_task_id]||'#'+t.closed_by_task_id)+' →'):null);
 }else if(!terminal){
  summary=el('section','ticket-card ticket-next-step',text('h3','Prečo je ticket otvorený'),text('p',s.next),progress(s));
  if(!t.auto_close_enabled&&boss()){const b=button('Znovu povoliť automatické uzatváranie',()=>act(b,()=>api('POST',`/api/tickets/${t.id}/auto-close`,{expected_version:t.version}),'Automatické uzatváranie je povolené.'),'primary');summary.append(el('div','ticket-row',b),note('Započítajú sa až opravy potvrdené po tomto kroku. Samotné povolenie ticket neuzavrie.'))}
  if(!boss())summary.append(note('Povinné opravy určuje a potvrdzuje supervízor. Vaša rola: '+ROLE_NAME[role]+'.'));
 }

 const work=el('section','ticket-work',text('h3','Čo sa na tickete robí'));
 if(!t.links.length)work.append(el('div','ticket-card empty',text('p','Zatiaľ žiadna práca.'),writer()&&!terminal?note('Pridajte nižšie opravu alebo diagnostiku.'):null));
 t.links.forEach(l=>{
  const task=l.task,required=l.role==='REQUIRED_REPAIR',pair={ticket_id:t.id,task_id:task.id};
  const confirmed=required?l.satisfied:Boolean(l.confirmation);
  const card=el('article','ticket-card ticket-task',el('div','ticket-header',el('div','',text('span',KIND[task.kind]+(required?' · povinná':''),'ticket-id'),link('task',task.id,task.title,'ticket-title-link')),confirmed?pill('Potvrdená','ok'):pill(TASK[task.status],taskTone(task.status))));
  if(l.confirmation)card.append(note('Overenie: „'+l.confirmation.verification_note+'“ · '+when(l.confirmation.confirmed_at)));
  if(required&&!l.satisfied&&l.confirmation)card.append(note('Staršie potvrdenie sa pre tento ticket nepočíta.'));
  if(task.kind==='REPAIR'&&!terminal){
   const box=check('Povinná oprava','Bez jej potvrdenia sa ticket neuzavrie.',required,!boss());
   box.box.onchange=()=>act(box.box,()=>api('PATCH','/api/links',{...pair,role:box.box.checked?'REQUIRED_REPAIR':'RELATED'}),box.box.checked?'Oprava je povinná.':'Oprava už nie je povinná.',true);
   card.append(box.view);
  }
  if(form&&form.id===task.id&&form.preview.confirmable)card.append(confirmForm(form,()=>{confirming=null;refresh()}));
  else{
   const actions=el('div','ticket-row');
   if(boss()&&task.kind==='REPAIR'&&!terminal&&['OPEN','IN_PROGRESS','DONE'].includes(task.status)&&!(required&&l.satisfied))actions.append(button('Potvrdiť, že oprava pomohla',()=>{confirming=task.id;notice=null;refresh()},required?'primary':'secondary'));
   const extra=[];
   if(!terminal)extra.push(...taskActions(task));
   if(writer()&&(!required||boss()))extra.push(twice('Odpojiť','Naozaj odpojiť?',()=>api('DELETE','/api/links',pair),'Task je odpojený od ticketu.'));
   if(extra.length)actions.append(el('details','ticket-more',text('summary','Viac'),el('div','ticket-more-actions',...extra)));
   if(actions.childElementCount)card.append(actions);
  }
  work.append(card);
 });

 if(writer()&&!terminal){
  const title=input('napr. Vymeniť chybný zdroj v rozvádzači'),kind=kindSelect(),add=submit('Pridať','secondary'),made={};
  const required=check('Hneď nastaviť ako povinnú opravu',boss()?'':'Môže iba supervízor.',boss()&&!s.required,!boss());
  kind.onchange=()=>{required.view.hidden=kind.value!=='REPAIR'};
  const create=el('form','ticket-form',field('Nová práca',title),el('div','ticket-row',field('Typ',kind),required.view),el('div','ticket-row',add));
  create.dataset.draft='new-work-'+t.id;
  create.onsubmit=e=>{e.preventDefault();if(!title.value.trim()){say('Napíšte, čo treba urobiť.');title.focus();return}act(add,async()=>{made.task=made.task||await api('POST','/api/tasks',{kind:kind.value,title:title.value.trim()});await linkOnce({ticket_id:t.id,task_id:made.task.id,role:kind.value==='REPAIR'&&required.box.checked&&boss()?'REQUIRED_REPAIR':'RELATED'})},'Práca je pridaná.')};
  const box=el('details','ticket-card ticket-add',text('summary','+ Pridať prácu'),create);
  box.open=!t.links.length;
  const free=tasks.filter(x=>!t.links.some(l=>l.task.id===x.id)&&x.status!=='CANCELLED');
  if(free.length){
   const pick=select(free.map(x=>[x.id,KIND[x.kind]+': '+x.title+' (#'+x.id+')'])),attach=button('Pripojiť',()=>act(attach,()=>linkOnce({ticket_id:t.id,task_id:Number(pick.value),role:'RELATED'}),'Existujúci task je pripojený. Ak má ticket uzavrieť, označte ho ako povinný.'));
   box.append(el('div','ticket-form ticket-existing',field('Alebo pripojte existujúcu prácu',pick,'Jedna spoločná oprava môže vyriešiť viac ticketov.'),el('div','ticket-row',attach)));
  }
  work.append(box);
 }

 let manage=null;
 if(boss()&&!['CANCELLED','ARCHIVED'].includes(t.status)){
  const closed=t.status==='CLOSED',reason=area(closed?'napr. Zákazník stále hlási výpadok':'napr. Duplicitné hlásenie');
  const send=submit(closed?'Znovu otvoriť':'Zavrieť ručne','secondary');
  const manageForm=el('form','ticket-form',field('Dôvod (povinný)',reason,closed?'Po znovuotvorení sa ticket už sám neuzavrie, kým to nepovolíte.':'Použite, keď ticket netreba riešiť potvrdenou opravou.'),el('div','ticket-row',send));
  manageForm.dataset.draft='manage-ticket-'+t.id;
  manageForm.onsubmit=e=>{e.preventDefault();if(!reason.value.trim()){say('Zadajte dôvod.');reason.focus();return}act(send,async()=>{await api('POST',`/api/tickets/${t.id}/${closed?'reopen':'close'}`,{reason:reason.value.trim(),expected_version:t.version});notice=null},closed?'Ticket je znovu otvorený.':'Ticket je zavretý.')};
  manage=el('details','ticket-card',text('summary',closed?'Problém pretrváva? Znovu otvoriť':'Zavrieť bez opravy'),manageForm);
 }
 const edit=writer()?editTicket(t):null;
 // The chosen place is stored in the description, so no database change is needed.
 const assign=(control,p)=>act(control,()=>api('PATCH','/api/tickets/'+t.id,{description:['Miesto: '+[p.name,p.district?'okres '+p.district:'',p.region?p.region+' kraj':''].filter(Boolean).join(', ')+' (miesto '+p.id+')',t.description].filter(Boolean).join('\n'),expected_version:t.version}),'Miesto je priradené.');
 const external=window.DrPlaces?.ticketEvidence(t,writer()&&!terminal,assign);
 // These controls only navigate to existing workflows; they do not change ticket state.
 if(summary&&!terminal){
  const actions=el('div','ticket-row ticket-next-actions');
  if(writer() && !((t.status==='PENDING_APPROVAL'||!t.auto_close_enabled)&&!boss())){
   const needsDecision=(t.status==='PENDING_APPROVAL' || !t.auto_close_enabled) && boss();
   if(needsDecision && manage){const go=button('Prejsť na rozhodnutie',()=>{manage.open=true;manage.scrollIntoView({behavior:'smooth',block:'start'})},'secondary');actions.append(go)}
   else {const go=button(s.required?'Prejsť na opravy':'Pridať opravu',()=>{const add=work.querySelector('.ticket-add');if(!s.required&&add)add.open=true;work.scrollIntoView({behavior:'smooth',block:'start'});if(!s.required)add?.querySelector('input')?.focus({preventScroll:true})},'primary');actions.append(go)}
  }
  const location=(t.description||'').match(/\(miesto (\d+)\)/);
  if(location&&window.DrPlaces?.openById){actions.append(button('Zobraziť lokalitu',async()=>{try{await window.DrPlaces.openById(Number(location[1]))}catch(e){say('Lokalitu sa nepodarilo načítať.')}},'secondary'));if(window.DrRouteScreen){actions.append(button('Trasa na mape',async()=>{try{const response=await fetch('/api/places/detail?id='+Number(location[1]));if(!response.ok)throw Error();const place=await response.json();window.DrRouteScreen.openPlace(place)}catch(e){say('Trasu sa nepodarilo otvoriť.')}},'secondary'))}}
  else if(!location&&writer()&&external){actions.append(button('Priradiť lokalitu',()=>{external.scrollIntoView({behavior:'smooth',block:'start'});external.querySelector('input[type=search]')?.focus({preventScroll:true})},'secondary'))}
  if(actions.childElementCount)summary.append(actions);
 }

 const rank=terminal?null:(await api('GET','/api/triage').catch(()=>null))?.ranked.find(r=>r.id===t.id);
 let priorityBox=null;
 if(rank){
  const why=el('ul','ticket-reasons',...rank.reasons.map(r=>el('li','',text('span',r.text),text('strong','+'+r.points))));
  priorityBox=el('section','ticket-card',el('div','ticket-header',text('h3','Závažnosť'),levelPill(rank)),text('p','Skóre: '+rank.score,'ticket-note'),rank.reasons.length?why:note('Žiadne pravidlo zvyšujúce závažnosť sa neuplatnilo.'));
  if(writer()){const manual=select(SEVERITIES,rank.manual?String(rank.manual):'');manual.onchange=()=>act(manual,()=>api('PATCH','/api/tickets/'+t.id,{description:withSeverity(t.description,manual.value),expected_version:t.version}),'Závažnosť je uložená.',true);priorityBox.append(field('Zadať ručne',manual,'Ručné zadanie je spodná hranica, pravidlá ju môžu zvýšiť.'))}
 }
 return [outcome(),el('div','ticket-layout',el('div','ticket-main',header,steps,metadata,summary,window.DrWorksheet?.create(t),window.DrFieldwork?.create(t),work,external),el('aside','ticket-side',priorityBox,edit,manage,history(audit,names)))];
})}

function showTask(id){return draw('task-detail',async()=>{
 const [t,audit,tickets]=await Promise.all([api('GET','/api/tasks/'+id),api('GET','/api/audit?entity=task&id='+id),api('GET','/api/tickets')]);
 const header=el('div','ticket-header',el('div','',text('span',KIND[t.kind]+' #'+t.id,'ticket-id'),text('h2',t.title)),pill(TASK[t.status],taskTone(t.status)));
 const main=el('div','ticket-main',header);
 if(t.outcome)main.append(el('section','ticket-card',text('h3','Výsledok'),text('p',t.outcome,'ticket-description')));
 if(t.confirmation)main.append(el('section','ticket-card ticket-solved',text('h3','Potvrdená oprava'),text('p',t.confirmation.verification_note,'ticket-solution'),note(t.confirmation.confirmed_by+' · '+when(t.confirmation.confirmed_at))));
 // A finished repair is offered again only when some ticket is still open (for example after reopening).
 const useful=t.status!=='DONE'||t.preview.would_close.length||t.preview.skipped.some(x=>x.reason_code!=='TERMINAL_STATE');
 if(t.preview.confirmable&&useful)main.append(boss()?el('section','ticket-card',text('h3','Potvrdiť úspešnú opravu'),confirmForm(t)):el('section','ticket-card',note('Potvrdiť opravu môže iba supervízor.')));
 const linked=el('section','ticket-work',text('h3','Tickety, ktorých sa týka'));
 if(!t.links.length)linked.append(el('div','ticket-card empty',text('p','Task zatiaľ nie je pripojený k žiadnemu ticketu.')));
 t.links.forEach(l=>linked.append(rowCard(()=>openTicket(l.ticket.id),[text('span','#'+l.ticket.id+(l.role==='REQUIRED_REPAIR'?' · povinná oprava':' · súvisiaci'),'ticket-id'),text('strong',l.ticket.title)],[pill(TICKET[l.ticket.status],l.ticket.status==='CLOSED'?'ok':'neutral'),l.would_close_on_confirm?pill('Uzavrie sa po potvrdení','brand'):l.can_help_close?text('small','Čaká aj na ďalšiu opravu'):null])));
 const free=tickets.filter(x=>!TERMINAL.includes(x.status)&&!t.links.some(l=>l.ticket.id===x.id));
 if(writer()&&free.length){
  const pick=select(free.map(x=>[x.id,'#'+x.id+' '+x.title])),attach=button('Pripojiť k ticketu',()=>act(attach,()=>linkOnce({ticket_id:Number(pick.value),task_id:t.id,role:'RELATED'}),'Task je pripojený.'));
  linked.append(el('div','ticket-card ticket-form',field('Ďalší ticket',pick),el('div','ticket-row',attach)));
 }
 main.append(linked);
 const actions=taskActions(t),primaryAction=!t.preview.confirmable?actions.shift():null;
 if(primaryAction)main.append(el('div','ticket-row',primaryAction));
 return [outcome(),el('div','ticket-layout',main,el('aside','ticket-side',writer()?editTask(t):null,actions.length?el('details','ticket-card ticket-more',text('summary','Viac'),el('div','ticket-more-actions',...actions)):null,history(audit,{[t.id]:t.title})))];
})}

// From a finished investigation: a ticket plus a linked repair task. The supervisor decides whether it is required.
let resultRetry=null; // survives a re-render after a failed step, so a retry does not create duplicates
function resultButton(root,data,report){
 if(!data.action)return;
 const message=node('p',undefined,'ticket-message error');message.setAttribute('role','alert');
 if(!writer()){
  root.append(el('div','ticket-row',note('Vytvoriť ticket a opravu môže operátor alebo supervízor. Vaša rola: '+ROLE_NAME[role]+'.')));
  return;
 }
 const key=(location.hash||'')+'|'+data.title+'|'+data.action+'|'+incidentMarker(data);
 if(!resultRetry||resultRetry.key!==key)resultRetry={key,made:{}};
 const made=resultRetry.made;
 const b=button(made.ticket?'Pokračovať vo vytváraní opravy':'Vytvoriť ticket a opravu',async()=>{
  if(!writer()){message.textContent=ERRORS[403];return}
  b.disabled=true;message.textContent='';
  try{
   made.ticket=made.ticket||await api('POST','/api/tickets',{title:data.title,description:(report.verdict_name||'')+incidentMarker(data)});
   made.task=made.task||await api('POST','/api/tasks',{kind:'REPAIR',title:data.action});
   // same rule as the other forms: the repair is mandatory when the role may require it
   await linkOnce({ticket_id:made.ticket.id,task_id:made.task.id,role:boss()?'REQUIRED_REPAIR':'RELATED'});
   const id=made.ticket.id;resultRetry=null;openTicket(id);
  }catch(e){message.textContent=e.message;if(made.ticket)b.textContent='Pokračovať vo vytváraní opravy'}
  b.disabled=false;
 },'primary');
 root.append(el('div','ticket-row',b),message);
}

const roleSelect=$('ticket-role');roleSelect.value=role;
roleSelect.onchange=()=>{role=roleSelect.value;confirming=null;creating=false;if(!$('result-screen').hidden){window.renderResult?.();return}if(visible())refresh()};
$('nav-tickets').onclick=()=>{tab='tickets';search='';creating=false;openList()};
['tickets','tasks'].forEach(name=>$('tab-'+name).onclick=()=>{tab=name;search='';creating=false;list()});
$('ticket-back').onclick=()=>{tab='tickets';openList()};
$('task-back').onclick=()=>{tab='tasks';openList()};
window.DrTickets={resultButton,openTicket,openTask,openList};
})();
