'use strict';
// Cards suggesting a shared cause for faults from one area (drafted by PERUN, rewritten after review).
(()=>{
const made=new Map(); // survives a failed step, so a retry does not create a second task
const when=value=>new Date(value).toLocaleString('sk-SK',{day:'numeric',month:'numeric',hour:'2-digit',minute:'2-digit'});
function card(group,{headers,canConfirm,openTicket,reload}){
 const box=node('section',undefined,'ticket-card cluster-card');
 const spread=group.spread_km?'v okruhu '+String(group.spread_km).replace('.',',')+' km':'na rovnakom mieste';
 box.append(node('h3','Viac porúch v okolí: '+group.place.name),node('p','Počet otvorených porúch: '+group.count+' · okres '+group.place.district+' · '+spread+' · od '+when(group.first)+' do '+when(group.last)),node('p','Prečo spolu: otvorené tickety majú priradené blízke lokality a boli vytvorené v podobnom čase. Poloha vychádza z priradeného miesta, nie nutne z presnej adresy.','ticket-note'),node('p','Spoločná príčina je iba hypotéza a potrebuje overenie.','ticket-note'));
 const chips=node('div',undefined,'ticket-row');
 group.ticket_ids.forEach((id,i)=>{const b=node('button','#'+id+' '+group.titles[i],'chip');b.onclick=()=>openTicket(id);chips.append(b)});box.append(chips);
 if(group.shared_task_id){
  const missing=group.unlinked_ids||[],open=node('button','Otvoriť spoločnú úlohu #'+group.shared_task_id,'secondary'),row=node('div',undefined,'ticket-row'),message=node('p',undefined,'ticket-message error');
  message.setAttribute('role','alert');open.onclick=()=>reload(group.shared_task_id);row.append(open);
  if(canConfirm&&missing.length){
   const attach=node('button','Pripojiť zvyšné poruchy ('+missing.length+')','secondary');
   attach.onclick=async()=>{attach.disabled=true;message.textContent='';
    try{for(const id of missing){const response=await fetch('/api/links',{method:'POST',headers:{...headers(),'Content-Type':'application/json'},body:JSON.stringify({ticket_id:id,task_id:group.shared_task_id,role:'RELATED'})});if(!response.ok&&response.status!==409)throw Error('Poruchu sa nepodarilo pripojiť. Skúste to znova.')}await reload(group.shared_task_id)}
    catch(error){message.textContent=error.message;attach.disabled=false}};
   row.append(attach);
  }
  box.append(node('p','Spoločná diagnostická úloha už existuje.','ticket-note'),row,message);return box;
 }
 if(!canConfirm)return box;
 const key=group.ticket_ids.join(','),input=node('input'),create=node('button','Vytvoriť spoločnú úlohu','secondary'),message=node('p',undefined,'ticket-message error'),row=node('div',undefined,'ticket-row');
 input.setAttribute('aria-label','Názov spoločnej úlohy');input.value='Preveriť spoločnú príčinu: '+group.place.name;message.setAttribute('role','alert');
 const call=async(url,body,allowed)=>{const response=await fetch(url,{method:'POST',headers:{...headers(),'Content-Type':'application/json'},body:JSON.stringify(body)});if(!response.ok&&response.status!==allowed)throw Error(response.status===403?'Na túto akciu nemáte oprávnenie.':'Úlohu sa nepodarilo vytvoriť alebo pripojiť. Skúste to znova.');return response};
 create.onclick=async()=>{
  if(!input.value.trim()){message.textContent='Napíšte názov úlohy.';return}
  create.disabled=true;message.textContent='';
  try{
   if(!made.has(key))made.set(key,(await (await call('/api/tasks',{kind:'DIAGNOSTIC',title:input.value.trim()})).json()).id);
   for(const id of group.ticket_ids)await call('/api/links',{ticket_id:id,task_id:made.get(key),role:'RELATED'},409);
   const task=made.get(key);made.delete(key);await reload(task);
  }catch(error){message.textContent=error.message;create.disabled=false}
 };
 row.append(input,create);box.append(row,message);return box;
}
window.DrClusters={card};
})();
