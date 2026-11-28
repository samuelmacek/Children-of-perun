'use strict';
// Tickets and tasks. The server decides everything (closing, permissions); this file only shows its answers.
(()=>{
const TICKET={OPEN:'Otvorený',IN_PROGRESS:'Rieši sa',PENDING_APPROVAL:'Čaká na schválenie',CLOSED:'Uzavretý',CANCELLED:'Zrušený',ARCHIVED:'Archivovaný'};
const TASK={OPEN:'Nový',IN_PROGRESS:'Prebieha',DONE:'Hotový',FAILED:'Neúspešný',CANCELLED:'Zrušený'};
const KIND={DIAGNOSTIC:'Diagnostika',REPAIR:'Oprava'};
const ROLE={RELATED:'Súvisiaci',REQUIRED_REPAIR:'Povinná oprava'};
const REASON={TERMINAL_STATE:'Ticket je už uzavretý alebo zrušený.',NEEDS_MANUAL_APPROVAL:'Vyžaduje ručné schválenie.',AUTO_CLOSE_DISABLED:'Automatické uzatváranie je vypnuté.',PENDING_REQUIRED_REPAIR:'Čaká na ďalšiu povinnú opravu.',NO_REQUIRED_LINKS:'Nemá nastavenú povinnú opravu.',AWAITING_CONFIRMATION:'Čaká na potvrdenie povinnej opravy.',TASK_NOT_CONFIRMABLE:'Task sa v tomto stave nedá potvrdiť.'};
const ERRORS={400:'Neplatné údaje.',403:'Na túto akciu nemáte oprávnenie.',404:'Záznam neexistuje alebo k nemu nemáte prístup.',409:'Údaje sa medzitým zmenili. Načítali sme aktuálny stav, skúste to znova.',422:'Táto požiadavka už bola odoslaná s inými údajmi.'};
const OFFLINE='Tickety potrebujú bežiaci server NODUS. Statická verzia ich nevie ukladať.';
const ACTION={LINKED:'Pripojený task',UNLINKED:'Odpojený task',LINK_ROLE_CHANGED:'Zmenená rola väzby',TICKET_CLOSED:'Ticket uzavretý',TICKET_REOPENED:'Ticket znovu otvorený',AUTO_CLOSE_ENABLED:'Povolené automatické uzatváranie',REPAIR_CONFIRMED:'Potvrdená oprava',TASK_REOPENED:'Task znovu otvorený'};

let role='supervisor', tab='tickets', filter='', current=null, ticket=0;
const keys={}, results={};
try{const saved=localStorage.getItem('nodus-role');if(['viewer','operator','supervisor'].includes(saved))role=saved}catch(e){}

async function api(method,url,body,headers){
 let response,data;
 try{response=await fetch(url,{method,headers:{'X-User':'samko','X-Role':role,'X-Project':'demo',...(body?{'Content-Type':'application/json'}:{}),...headers},body:body?JSON.stringify(body):undefined});data=await response.json()}
 catch(e){const error=Error(OFFLINE);error.status=0;throw error}
 if(!response.ok){const error=Error(ERRORS[response.status]||(data.error?.code==='DATABASE_ERROR'?'Databáza ticketov nie je dostupná.':OFFLINE));error.status=response.status;throw error}
 return data;
}
const button=(text,fn,cls='secondary')=>{const b=node('button',text,cls);b.onclick=fn;return b};
const select=(label,options,value)=>{const s=node('select');s.setAttribute('aria-label',label);options.forEach(([id,text])=>{const o=node('option',text);o.value=id;s.append(o)});if(value!==undefined)s.value=value;return s};
const input=label=>{const i=node('input');i.placeholder=label;i.setAttribute('aria-label',label);i.maxLength=500;return i};
const line=(...items)=>{const row=node('div',undefined,'ticket-row');row.append(...items);return row};
const when=value=>value?new Date(value).toLocaleString('sk-SK'):'';
function table(headings,rows){
 const wrap=node('div',undefined,'table-scroll'),t=node('table',undefined,'ticket-table'),head=node('tr');
 headings.forEach(h=>head.append(node('th',h)));t.append(head);
 rows.forEach(cells=>{const tr=node('tr');cells.forEach(c=>{const td=node('td');td.append(c instanceof Node?c:String(c));tr.append(td)});t.append(tr)});
 wrap.append(t);return wrap;
}
const roots={'tickets-screen':'tickets-content','ticket-detail':'ticket-detail-content','task-detail':'task-detail-content'};
function say(text){const screen=Object.keys(roots).find(id=>!$(id).hidden);if(!screen)return;const box=$(roots[screen]).querySelector('.ticket-message');if(box){box.textContent=text;box.scrollIntoView({block:'nearest'})}}
// Draw a screen from fresh server data. A newer request always wins over an older one.
async function draw(screen,build){
 const n=++ticket,root=$(roots[screen]);
 try{const parts=await build();if(n!==ticket)return;const message=node('p',undefined,'ticket-message');message.setAttribute('role','alert');root.replaceChildren(message,...parts)}
 catch(e){if(n!==ticket)return;root.replaceChildren(node('p',e.message,'ticket-message'))}
}
// Run a write, reload the screen, then show what went wrong (if anything).
async function act(control,fn){
 control.disabled=true;let failure='';
 try{await fn()}catch(e){failure=e.message}
 await refresh();control.disabled=false;if(failure)say(failure);
}
function refresh(){if(!current)return list();return current.type==='ticket'?showTicket(current.id):showTask(current.id)}
function open(screen){showScreen(screen);$('nav-tickets').setAttribute('aria-current','page')}
function openList(){current=null;open('tickets-screen');return list()}
function openTicket(id){current={type:'ticket',id};open('ticket-detail');$('ticket-detail-content').replaceChildren();return showTicket(id)}
function openTask(id){current={type:'task',id};open('task-detail');$('task-detail-content').replaceChildren();return showTask(id)}
const link=(type,id,text)=>button(text,()=>type==='ticket'?openTicket(id):openTask(id),'text-button');

function list(){
 ['tickets','tasks'].forEach(name=>$('tab-'+name).setAttribute('aria-pressed',String(tab===name)));
 return draw('tickets-screen',async()=>{
  const isTickets=tab==='tickets',rows=await api('GET',isTickets?'/api/tickets':'/api/tasks'),labels=isTickets?TICKET:TASK;
  const shown=rows.filter(r=>!filter||r.status===filter);
  const title=input(isTickets?'Názov nového ticketu':'Názov nového tasku'),kind=select('Typ tasku',Object.entries(KIND),'REPAIR');
  const create=node('button',isTickets?'Vytvoriť ticket':'Vytvoriť task','primary');create.type='submit';
  const form=node('form',undefined,'ticket-row');form.append(title,...(isTickets?[]:[kind]),create);
  form.onsubmit=e=>{e.preventDefault();if(!title.value.trim()){say('Zadajte názov.');return}act(create,()=>api('POST',isTickets?'/api/tickets':'/api/tasks',isTickets?{title:title.value.trim()}:{kind:kind.value,title:title.value.trim()}))};
  const state_=select('Filter stavu',[['','Všetky stavy'],...Object.entries(labels)],filter);state_.onchange=()=>{filter=state_.value;list()};
  let content;
  if(!shown.length)content=node('p',rows.length?'V tomto stave nič nie je.':isTickets?'Zatiaľ žiadne tickety.':'Zatiaľ žiadne tasky.');
  else if(isTickets){
   const details=await Promise.all(shown.map(r=>api('GET','/api/tickets/'+r.id)));
   content=table(['ID','Názov','Stav','Auto-uzatváranie','Povinné opravy'],details.map(t=>['#'+t.id,link('ticket',t.id,t.title),TICKET[t.status],t.auto_close_enabled?'Zapnuté':'Vypnuté',t.links.filter(l=>l.role==='REQUIRED_REPAIR').length]));
  }else content=table(['ID','Typ','Názov','Stav','Potvrdenie'],shown.map(t=>['#'+t.id,KIND[t.kind],link('task',t.id,t.title),TASK[t.status],t.current_confirmation_id?'Potvrdená':'—']));
  return [form,line(state_),content];
 });
}

async function auditBox(entity,id){
 const entries=await api('GET',`/api/audit?entity=${entity}&id=${id}`),box=node('details');
 box.append(node('summary','Audit ('+entries.length+')'));
 box.append(table(['Čas','Udalosť','Pôvod','Kto','Dôvod'],entries.map(a=>[when(a.created_at||a.at),ACTION[a.action]||a.action,a.origin||'',a.actor||'',a.reason||''])));
 return box;
}

function showTicket(id){return draw('ticket-detail',async()=>{
 const [t,tasks,audit]=await Promise.all([api('GET','/api/tickets/'+id),api('GET','/api/tasks'),auditBox('ticket',id)]);
 const parts=[node('h2','#'+t.id+' '+t.title),node('p','Stav: '+TICKET[t.status]),node('p','Automatické uzatváranie: '+(t.auto_close_enabled?'zapnuté':'vypnuté'))];
 if(t.description)parts.push(node('p',t.description));
 if(!t.auto_close_enabled&&t.status!=='CLOSED')parts.push(node('p','Automatické uzatváranie je vypnuté.','ticket-note'));
 if(t.why_still_open){
  const why=t.why_still_open,box=node('div',undefined,'ticket-box');
  box.append(node('h3','Prečo je ticket otvorený'),node('p',REASON[why.reason_code]||why.reason));
  const missing=t.links.filter(l=>l.role==='REQUIRED_REPAIR'&&!l.satisfied);
  if(missing.length)box.append(node('p','Chýbajúce povinné opravy: '+missing.map(l=>'#'+l.task.id+' '+l.task.title).join(', ')));
  parts.push(box);
 }
 if(t.status==='CLOSED'){
  const box=node('div',undefined,'ticket-box');
  box.append(node('h3','Riešenie'),node('p',t.close_reason||''),node('p',(t.close_origin==='AUTO'?'Automaticky':'Ručne')+' · '+when(t.closed_at)));
  if(t.closed_by_task_id)box.append(link('task',t.closed_by_task_id,'Uzavrel ho task #'+t.closed_by_task_id+' →'));
  parts.push(box);
 }
 parts.push(node('h3','Súvisiace tasky'));
 parts.push(t.links.length?table(['Task','Typ','Rola','Potvrdenie',''],t.links.map(l=>{
  const pair={ticket_id:t.id,task_id:l.task.id};
  const roleSelect=select('Rola tasku #'+l.task.id,Object.entries(ROLE).filter(([key])=>key==='RELATED'||l.task.kind==='REPAIR'),l.role);
  roleSelect.disabled=role!=='supervisor';roleSelect.onchange=()=>act(roleSelect,()=>api('PATCH','/api/links',{...pair,role:roleSelect.value}));
  const unlink=button('Odpojiť',()=>act(unlink,()=>api('DELETE','/api/links',pair)));
  return [link('task',l.task.id,'#'+l.task.id+' '+l.task.title),KIND[l.task.kind],roleSelect,l.role==='REQUIRED_REPAIR'?(l.satisfied?'Potvrdená':'Čaká na potvrdenie'):(l.confirmation?'Potvrdená':'—'),unlink];
 })):node('p','Zatiaľ žiadny task.'));
 const free=tasks.filter(task=>!t.links.some(l=>l.task.id===task.id));
 if(free.length){
  const pick=select('Task na pripojenie',free.map(task=>[task.id,'#'+task.id+' '+KIND[task.kind]+': '+task.title])),as=select('Rola novej väzby',Object.entries(ROLE),'RELATED');
  const add=button('Pripojiť task',()=>act(add,()=>api('POST','/api/links',{ticket_id:t.id,task_id:Number(pick.value),role:as.value})));
  parts.push(line(pick,as,add));
 }
 // A new task created here is linked straight away.
 const newTitle=input('Názov nového tasku'),newKind=select('Typ nového tasku',Object.entries(KIND),'REPAIR');
 const addNew=button('Vytvoriť a pripojiť',()=>{if(!newTitle.value.trim()){say('Zadajte názov tasku.');return}act(addNew,async()=>{const task=await api('POST','/api/tasks',{kind:newKind.value,title:newTitle.value.trim()});await api('POST','/api/links',{ticket_id:t.id,task_id:task.id})})});
 parts.push(line(newTitle,newKind,addNew),node('h3','Akcie'));
 const reasonAction=(label,path)=>{const reason=input('Dôvod (povinný)');const b=button(label,()=>{if(!reason.value.trim()){say('Zadajte dôvod.');return}act(b,()=>api('POST',`/api/tickets/${t.id}/${path}`,{reason:reason.value.trim(),expected_version:t.version}))});return line(reason,b)};
 if(t.status==='CLOSED')parts.push(reasonAction('Znovu otvoriť','reopen'));
 else if(!['CANCELLED','ARCHIVED'].includes(t.status))parts.push(reasonAction('Zavrieť ručne','close'));
 if(!t.auto_close_enabled){
  const enable=button('Znovu povoliť automatické uzatváranie',()=>act(enable,()=>api('POST',`/api/tickets/${t.id}/auto-close`,{expected_version:t.version})));
  parts.push(line(enable),node('p','Započítajú sa až opravy potvrdené po tomto kroku. Samotné povolenie ticket neuzavrie.','ticket-note'));
 }
 parts.push(audit);return parts;
})}

const skippedText=entry=>'#'+entry.ticket_id+': '+(REASON[entry.reason_code]||entry.reason)+(entry.pending_task_ids?.length?' (tasky '+entry.pending_task_ids.map(i=>'#'+i).join(', ')+')':'');
const ids=list_=>list_.length?list_.map(i=>'#'+i).join(', '):'žiadny';

function showTask(id){return draw('task-detail',async()=>{
 const [t,audit]=await Promise.all([api('GET','/api/tasks/'+id),auditBox('task',id)]);
 const parts=[node('h2','#'+t.id+' '+t.title),node('p',KIND[t.kind]+' · Stav: '+TASK[t.status])];
 if(t.confirmation)parts.push(node('p','Potvrdená '+when(t.confirmation.confirmed_at)+' · '+t.confirmation.confirmed_by+': '+t.confirmation.verification_note));
 const result=results[t.id];
 if(result){
  const box=node('div',undefined,'ticket-box');box.setAttribute('role','status');
  box.append(node('h3','Výsledok potvrdenia'),node('p','Uzavreté tickety: '+ids(result.closed)));
  result.skipped.forEach(entry=>box.append(node('p','Zostal otvorený '+skippedText(entry))));
  parts.push(box);
 }
 parts.push(node('h3','Prepojené tickety'));
 parts.push(t.links.length?table(['Ticket','Stav','Rola','Dopad opravy'],t.links.map(l=>[link('ticket',l.ticket.id,'#'+l.ticket.id+' '+l.ticket.title),TICKET[l.ticket.status],ROLE[l.role],l.would_close_on_confirm?node('span','Uzavrie sa po potvrdení','badge'):l.can_help_close?'Môže pomôcť uzavrieť':'—'])):node('p','Task zatiaľ nie je pripojený k žiadnemu ticketu. Pripojíte ho v detaile ticketu.'));
 if(t.preview.confirmable&&(t.status!=='DONE'||t.preview.would_close.length||t.preview.skipped.some(s=>s.reason_code!=='TERMINAL_STATE'))){
  // One key per task version: a double click or a retry repeats the same request, a new confirmation gets a new key.
  const slot=t.id+':'+t.version;keys[slot]=keys[slot]||(crypto.randomUUID?crypto.randomUUID():Date.now()+'-'+Math.random().toString(36).slice(2));
  const note=node('textarea');note.rows=3;note.setAttribute('aria-label','Ako bola oprava overená');note.required=true;
  const p=t.preview,impact=node('div',undefined,'ticket-box');
  impact.append(node('h3','Náhľad dopadu'),node('p','Uzavrie: '+ids(p.would_close)));
  p.skipped.forEach(entry=>impact.append(node('p','Zostane otvorený '+skippedText(entry))));
  if(p.reason_code)impact.append(node('p',REASON[p.reason_code]||p.reason));
  const send=node('button','Potvrdiť úspešnú opravu','primary');send.type='submit';
  const label=node('label','Ako bola oprava overená (povinné)'),form=node('form',undefined,'ticket-form');label.append(note);form.append(node('h3','Potvrdiť úspešnú opravu'),label,impact,send);
  form.onsubmit=e=>{e.preventDefault();if(!note.value.trim()){say('Napíšte, ako bola oprava overená.');return}act(send,async()=>{results[t.id]=await api('POST',`/api/tasks/${t.id}/confirm`,{expected_version:t.version,verification_note:note.value.trim()},{'Idempotency-Key':keys[slot]})})};
  parts.push(form);
 }
 parts.push(node('h3','Akcie'));
 const actions=[];
 const status=(label,value)=>{const b=button(label,()=>act(b,()=>{delete results[t.id];return api('POST',`/api/tasks/${t.id}/status`,{status:value,expected_version:t.version})}));actions.push(b)};
 if(['OPEN','IN_PROGRESS'].includes(t.status)){
  if(t.status==='OPEN')status('Začať riešiť','IN_PROGRESS');
  if(t.kind==='DIAGNOSTIC')status('Dokončiť diagnostiku','DONE');
  status('Označiť ako neúspešný','FAILED');status('Zrušiť task','CANCELLED');
 }else{const b=button('Znovu otvoriť task',()=>act(b,()=>{delete results[t.id];return api('POST',`/api/tasks/${t.id}/reopen`,{expected_version:t.version})}));actions.push(b)}
 parts.push(line(...actions),audit);return parts;
})}

// From a finished investigation: a ticket plus a linked repair task. The supervisor decides whether it is required.
function resultButton(root,data,report){
 if(!data.action)return;
 const message=node('p',undefined,'ticket-message');message.setAttribute('role','alert');
 let made={};
 const b=button('Vytvoriť ticket a opravu',async()=>{
  b.disabled=true;
  try{
   made.ticket=made.ticket||await api('POST','/api/tickets',{title:data.title,description:report.verdict_name});
   made.task=made.task||await api('POST','/api/tasks',{kind:'REPAIR',title:data.action});
   await api('POST','/api/links',{ticket_id:made.ticket.id,task_id:made.task.id});
   const id=made.ticket.id;made={};openTicket(id);
  }catch(e){message.textContent=e.message}
  b.disabled=false;
 });
 root.append(line(b),message);
}

const roleSelect=$('ticket-role');roleSelect.value=role;
roleSelect.onchange=()=>{role=roleSelect.value;try{localStorage.setItem('nodus-role',role)}catch(e){}if(Object.keys(roots).some(id=>!$(id).hidden))refresh()};
$('nav-tickets').onclick=()=>{tab='tickets';filter='';openList()};
['tickets','tasks'].forEach(name=>$('tab-'+name).onclick=()=>{tab=name;filter='';list()});
$('ticket-back').onclick=()=>{tab='tickets';filter='';openList()};
$('task-back').onclick=()=>{tab='tasks';filter='';openList()};
window.DrTickets={resultButton};
})();
