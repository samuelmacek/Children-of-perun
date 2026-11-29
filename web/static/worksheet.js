'use strict';
// Read-only technician worksheet, reconstructed from the saved investigation settings.
(()=>{
 function settings(description){
  const match=(description||'').match(/\(nexus ([0-9a-f]+)\)/);
  if(!match)return null;
  try{
   const raw=match[1];
   if(raw.length%2)return null;
   const value=JSON.parse(raw.match(/../g).map(byte=>String.fromCharCode(parseInt(byte,16))).join(''));
   if(!Array.isArray(value)||value.length!==3||typeof value[0]!=='string'||!/^[a-zA-Z0-9_-]+$/.test(value[0])||!Number.isInteger(value[1])||value[1]<0||!Array.isArray(value[2])||!value[2].every(s=>typeof s==='string'&&/^[a-zA-Z0-9_-]+$/.test(s)))return null;
   return value;
  }catch(e){return null}
 }
 function element(tag,value,cls){const e=document.createElement(tag);if(value!==undefined)e.textContent=value;if(cls)e.className=cls;return e}
 function create(ticket){
  const saved=settings(ticket.description);if(!saved)return null;
  const box=element('details',undefined,'ticket-card worksheet');
  box.append(element('summary','Podklad pre technika'));
  const content=element('div',undefined,'worksheet-content'), status=element('p','Načítava sa podklad…','ticket-note');
  content.append(status);box.append(content);
  const query=new URLSearchParams({situation:saved[0],step:String(saved[1]),configured:'1'});
  saved[2].forEach(s=>query.append('disabled',s));
  const get=async path=>{const response=await fetch(path+'?'+query);if(!response.ok)throw Error();return response.json()};
  Promise.allSettled([get('/api/investigate'),get('/api/route')]).then(results=>{
   content.replaceChildren();
   const investigation=results[0].status==='fulfilled'?results[0].value:null;
   const route=results[1].status==='fulfilled'?results[1].value:null;
   const report=investigation?.report;
   const ticketLine='Ticket #'+ticket.id+' · '+ticket.title;
   content.append(element('p',ticketLine));
   const lines=['Podklad pre technika',ticketLine];
   const add=(heading,items)=>{
    const values=items.filter(x=>typeof x==='string'&&x.trim());if(!values.length)return;
    content.append(element('h4',heading));lines.push('',heading);
    values.forEach(value=>{content.append(element('p',value));lines.push(value)});
   };
   add('Incident',[investigation?.title||saved[0]]);
   add('Príčina',[report?(report.status==='DIAGNOSED'?'Príčina podložená modelom, overiť v teréne: ':'Príčina nie je potvrdená. Vedúca hypotéza: ')+(report.verdict_name||'neuvedená'):'Výsledok vyšetrovania sa nepodarilo načítať.']);
   const support=Array.isArray(report?.support)?report.support:[];
   add('Najsilnejšie dôkazy',support.slice().sort ( (a,b)=>(Number(b.llr)||0)-(Number(a.llr)||0)).slice(0,3).map(x=>x.text+(x.why_supports?' '+x.why_supports:'')));
   if(route){
    const place=route.cause;
    add('Miesto na trase',[(route.cause_confirmed&&place?'Potvrdené v modeli: ': 'Miesto na trase nie je potvrdené. ')+(place?(place.name||'Miesto neuvedené')+(place.note?' · '+place.note:''):(route.cause_confirmed?'Miesto nie je dostupné.':'')), 'Trasa je ukážková, nejde o skutočnú sieť operátora.']);
   }else add('Miesto na trase',['Trasu sa nepodarilo načítať. Miesto nie je potvrdené.','Trasa je ukážková, nejde o skutočnú sieť operátora.']);
   add('Čo urobiť alebo skontrolovať',[investigation?.action,report?.next_action]);
   add('Overenie po oprave',['Po zásahu znovu skontrolujte merania uvedené v dôkazoch a či prestali sťažnosti.','Ticket sa uzavrie po potvrdení povinnej opravy.']);
   const actions=element('div',undefined,'ticket-row worksheet-actions');
   const copy=element('button','Kopírovať text','secondary'),print=element('button','Tlačiť podklad','secondary'),message=element('p',undefined,'ticket-note');
   copy.type=print.type='button';message.setAttribute('role','status');
   copy.onclick=async()=>{try{await navigator.clipboard.writeText(lines.join('\n'));message.textContent='Text je skopírovaný.'}catch(e){message.textContent='Text sa nepodarilo skopírovať.'}};
   print.onclick=()=>window.print();actions.append(copy,print);content.append(actions,message);
  });
  return box;
 }
 window.DrWorksheet={create};
})();
