'use strict';
// Timeline combines only observations returned by the current investigation.
window.DrIncidentTimeline = (() => {
 const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);if(cls)n.className=cls;if(tag==='button')n.type='button';return n};
 const labels={crc:'CRC chyby / meranie',uplink:'Vyťaženie uplinku (%)',sms_log:'SMS záznamy',billing_jobs:'Fakturačné udalosti'};
 const number=n=>new Intl.NumberFormat('sk-SK',{maximumFractionDigits:1}).format(n);
 function render(root,d,open){
  const section=el('section',undefined,'incident-timeline');
  section.append(el('p','Príznaky, udalosti a dostupné denné merania z preverených zdrojov. Udalosti majú iba dátum; poradie počas dňa nie je známe. Súbeh nepreukazuje príčinu.','incident-timeline-note'));
  const days=new Map();const day=date=>{if(!/^\d{4}-\d{2}-\d{2}$/.test(date||''))return null;if(!days.has(date))days.set(date,{date,records:[],events:[],metrics:[]});return days.get(date)};
  (d.records||[]).forEach(r=>day(r.date)?.records.push(r));
  (d.events||[]).forEach(e=>day(e.date)?.events.push(e));
  (d.chart_series||[]).filter(s=>labels[s.id]).forEach(s=>(s.rows||[]).forEach(r=>{if(Number.isFinite(r.value))day(r.date)?.metrics.push({label:labels[s.id],group:r.group,value:r.value,table:s.table})}));
  if(!days.size){section.append(el('p','Pre doteraz preverené zdroje nie sú dostupné časové údaje.'));root.append(section);return}
  const ordered=[...days.values()].sort((a,b)=>b.date.localeCompare(a.date));const frame=el('div',undefined,'incident-timeline-scroll');section.append(frame);let expanded=false;
  const draw=()=>{
   frame.replaceChildren();const table=el('table'),head=el('thead'),tr=el('tr');['Dátum','Príznaky','Udalosti','Denné merania'].forEach(x=>tr.append(el('th',x)));head.append(tr);table.append(head);const body=el('tbody');
   (expanded?ordered:ordered.slice(0,14)).forEach(dy=>{const row=el('tr');row.append(el('td',dy.date));const symptoms=el('td');if(dy.records.length){const b=el('button',number(dy.records.length)+' záznamov','incident-timeline-link');b.onclick=()=>open({title:'Príznaky · '+dy.date,rows:dy.records.map(r=>({'Čas':r.time||r.date,'Entita':r.entity,'Detail':r.detail}))});symptoms.append(b)}else symptoms.append(el('span','—'));row.append(symptoms);
    const events=el('td');if(dy.events.length){const counts=new Map();dy.events.forEach(e=>{const label=[e.kind,e.source].filter(Boolean).join(' · ');counts.set(label,(counts.get(label)||0)+1)});const first=[...counts].slice(0,2);first.forEach(([label,count])=>events.append(el('div',label+(count>1?' · '+count:''))));const b=el('button','Zobraziť '+number(dy.events.length)+' udalostí','incident-timeline-link');b.onclick=()=>open({title:'Udalosti · '+dy.date,rows:dy.events.map(e=>({'Dátum':e.date,'Udalosť':e.kind,'Entita':e.entity,'Detail':e.detail,'Zdroj':e.source}))});events.append(b)}else events.append(el('span','—'));row.append(events);
    const metrics=el('td');if(dy.metrics.length)dy.metrics.forEach(m=>{const b=el('button',m.label+(m.group?' · '+m.group:'')+': '+number(m.value),'incident-timeline-link');b.onclick=()=>open({table:m.table,search:dy.date});metrics.append(b,el('br'))});else metrics.append(el('span','—'));row.append(metrics);body.append(row)});table.append(body);frame.append(table);
   if(ordered.length>14){const more=el('button',expanded?'Zobraziť posledných 14 dní':'Zobraziť všetkých '+ordered.length+' dní','incident-timeline-more');more.onclick=()=>{expanded=!expanded;draw()};frame.append(more)}
  };draw();section.append(el('p','Pomlčka znamená, že v sprístupnených údajoch pre daný deň nie je položka, nie potvrdenú nulovú hodnotu. Udalosti jednotlivých zdrojov môžu byť obmedzené na prvých 500 záznamov.','incident-timeline-note'));root.append(section);
 }
 return {render};
})();
