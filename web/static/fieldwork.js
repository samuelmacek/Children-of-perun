'use strict';
(()=>{
 const el=(tag,value,cls)=>{const n=document.createElement(tag);if(value!==undefined)n.textContent=value;if(cls)n.className=cls;return n};
 const date=value=>new Intl.DateTimeFormat('sk-SK',{timeZone:'Europe/Bratislava',day:'numeric',month:'numeric',hour:'2-digit',minute:'2-digit',timeZoneName:'short'}).format(new Date(value));
 function create(ticket){
  const match=(ticket.description||'').match(/\(miesto (\d+)\)/);if(!match)return null;
  const box=el('details',undefined,'ticket-card fieldwork');box.append(el('summary','Kedy poslať technika'));
  const controls=el('div',undefined,'fieldwork-controls'),label=el('label','Druh práce '),select=el('select');
  [['height','Práca vo výške (stožiar, stĺp)'],['ground','Práca na zemi alebo v rozvádzači']].forEach(([value,name])=>{const option=el('option',name);option.value=value;select.append(option)});
  label.append(select);controls.append(label);const content=el('div',undefined,'fieldwork-content');content.setAttribute('aria-live','polite');box.append(controls,content);
  let seq=0;
  async function load(){
   const id=++seq;content.replaceChildren(el('p','Načítava sa predpoveď…'));
   try{
    const response=await fetch('/api/fieldwork?'+new URLSearchParams({place:match[1],work:select.value}));const data=await response.json();if(!response.ok)throw Error(data.error||'Predpoveď sa nepodarilo načítať.');if(id!==seq)return;
    const sentence=data.window?'Najbližšie vhodné okno pre technika: '+date(data.window.start)+' až '+date(data.window.end)+'.':'V najbližších 48 hodinách sa nenašlo vhodné dvojhodinové okno alebo chýbajú údaje na jeho posúdenie.';
    const limits=data.limits;content.replaceChildren(el('p',sentence,'fieldwork-verdict'),el('p','Miesto: '+data.place),el('p','Orientačné prahy ukážky, nie bezpečnostný predpis: nárazy vetra pri práci vo výške od '+limits.gust_height+' km/h, na zemi od '+limits.gust_ground+' km/h; zrážky od '+limits.precipitation+' mm/h, sneženie od '+limits.snowfall+' cm/h; riziko námrazy pri zrážkach a teplote najviac '+limits.icing_temperature+' °C. Rozhodnutie robí zodpovedná osoba.'));
    const context=data.context;const parts=[];if(context.precipitation_7d_mm!==undefined)parts.push('Úhrn zrážok za posledných 168 ukončených hodín: '+context.precipitation_7d_mm+' mm');if(context.soil_moisture!==undefined)parts.push('Modelová vlhkosť pôdy v hĺbke 27 až 81 cm: '+context.soil_moisture+' m³/m³'+(context.soil_change_7d!==undefined?' (zmena za 7 dní: '+(context.soil_change_7d>0?'+':'')+context.soil_change_7d+' m³/m³)':''));
    if(parts.length){content.append(el('h4','Kontext pre poruchy vedení'));parts.forEach(p=>content.append(el('p',p)));content.append(el('p','Ide iba o kontext, ktorý nevstupuje do diagnostiky a neurčuje príčinu poruchy.'))}
    const hourly=el('details');hourly.append(el('summary','Hodinová predpoveď'));const list=el('ul',undefined,'fieldwork-hours');data.hours.forEach(row=>{const v=row.values,details=[];if(v.temperature_2m!==undefined)details.push(v.temperature_2m+' °C');if(v.wind_gusts_10m!==undefined)details.push('nárazy '+v.wind_gusts_10m+' km/h');if(v.precipitation!==undefined)details.push('zrážky '+v.precipitation+' mm');if(v.snowfall!==undefined)details.push('sneh '+v.snowfall+' cm');list.append(el('li',date(row.time)+' – '+date(row.end)+' · '+(row.reasons.length?row.reasons.join(', '):'Vhodné')+(details.length?' · '+details.join(', '):'')))});hourly.append(list);content.append(hourly,el('p','Údaje získané: '+date(data.retrieved_at)+(data.cached?' (z vyrovnávacej pamäte; čas pôvodného získania nie je dostupný)':'')+' · Open-Meteo, CC BY 4.0 · modelové hodnoty','ticket-note'));
   }catch(e){if(id===seq)content.replaceChildren(el('p',e.message||'Predpoveď sa nepodarilo načítať.'))}
  }
  box.addEventListener('toggle',()=>{if(box.open&&!content.childElementCount)load()});select.addEventListener('change',()=>{if(box.open)load()});return box;
 }
 window.DrFieldwork={create};
})();
