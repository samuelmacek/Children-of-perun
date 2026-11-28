'use strict';
window.DrOverview=(()=>{
 const ns='http://www.w3.org/2000/svg', colors=['#e20074','#8f004a','#f58abd'];
 const html=(tag,t)=>{const e=document.createElement(tag);if(t!==undefined)e.textContent=t;return e};
 const svg=(tag,a={},t)=>{const e=document.createElementNS(ns,tag);Object.entries(a).forEach(([k,v])=>e.setAttribute(k,String(v)));if(t!==undefined)e.textContent=t;return e};
 const cities={Bratislava:[17.1077,48.1486],Trnava:[17.587,48.377],Žilina:[18.739,49.223],'Banská Bystrica':[19.146,48.736],Nitra:[18.088,48.306],Košice:[21.261,48.716],Prešov:[21.239,48.998],Trenčín:[18.044,48.895],Poprad:[20.298,49.059]};
 const cityRegion={Bratislava:'Bratislavský',Trnava:'Trnavský',Žilina:'Žilinský','Banská Bystrica':'Banskobystrický',Nitra:'Nitriansky',Košice:'Košický',Prešov:'Prešov',Trenčín:'Trenčiansky',Poprad:'Prešov'};
 const project=([lon,lat])=>[65+(lon-16.8)*Math.cos(48.75*Math.PI/180)*170,320-(lat-47.65)*170];
 const path=points=>points.map((p,i)=>{const [x,y]=project(p);return `${i?'L':'M'}${x.toFixed(1)} ${y.toFixed(1)}`}).join(' ')+' Z';
 let regions=null, redraw=()=>{};fetch('/sk-regions.json').then(r=>r.json()).then(d=>{regions=d.regions;redraw()}).catch(()=>{});
 function spark(rows){const root=svg('svg',{viewBox:'0 0 100 25','aria-hidden':'true',class:'spark'});if(rows.length){const max=Math.max(1,...rows.map(x=>x.count));root.append(svg('polyline',{points:rows.map((x,i)=>`${i*100/Math.max(1,rows.length-1)},${24-x.count/max*22}`).join(' '),fill:'none',stroke:'#e20074','stroke-width':'2'}))}return root}
 function map(target,items,filter,rerender,choose,full){target.replaceChildren();const root=svg('svg',{viewBox:'0 0 820 360',role:'img','aria-label':'Kraje Slovenska podľa počtu incidentov'});target.append(root);if(!regions){root.append(svg('text',{x:300,y:150},'Načítavam mapu…'));return}const counts={};items.forEach(i=>{const r=cityRegion[i.city];counts[r]=(counts[r]||0)+1});const max=Math.max(1,...Object.values(counts));regions.forEach(r=>{const n=counts[r.name]||0,g=svg('g',{class:'region',tabindex:'0',role:'button','aria-label':`${r.name==='Prešov'?'Prešovský':r.name} kraj: ${n} incidentov`});r.rings.forEach(ring=>g.append(svg('path',{d:path(ring),fill:n?(n/max>.66?'#8f004a':n/max>.33?'#e20074':'#f58abd'):'#eeeeee',stroke:'#ffffff','stroke-width':'1.5'})));const pos={Bratislavský:[17.15,48.35],Trnavský:[17.58,48.2],Nitriansky:[18.25,48.08],Trenčiansky:[18.3,48.87],Žilinský:[19.35,49.22],Banskobystrický:[19.65,48.48],Prešov:[21.2,49.13],Košický:[21.15,48.55]}[r.name];if(pos){const [x,y]=project(pos);g.append(svg('text',{x,y,'text-anchor':'middle',class:'region-label'},r.name==='Prešov'?'Prešovský':r.name),svg('text',{x,y:y+18,'text-anchor':'middle',class:'region-label'},String(n)))}const select=()=>{filter.region=r.name;rerender();if(full)document.getElementById('country-back').click()};g.onclick=select;g.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();select()}};root.append(g)});if(!full)items.forEach(i=>{const pos=cities[i.city];if(!pos)return;const [x,y]=project(pos),pin=svg('circle',{cx:x,cy:y,r:5,fill:'#242424',stroke:'#ffffff','stroke-width':2,tabindex:0,role:'button','aria-label':i.city+': '+i.symptom});pin.onclick=e=>{e.stopPropagation();choose(i.id)};pin.onkeydown=e=>{if(e.key==='Enter')choose(i.id)};root.append(pin)})}
 function render(items,status,filter,metric,choose){
 const list=document.getElementById('situations');list.replaceChildren();
 const ordered=[...items].sort((a,b)=>String(b.daily[b.daily.length-1]?.date||'').localeCompare(String(a.daily[a.daily.length-1]?.date||'')));
 const first=ordered[0];document.getElementById('overview-title').textContent=first?`${first.city}: ${first.symptom.toLowerCase()} sa týka ${first.affected} ${first.unit}.`:'Momentálne nemáme žiadne incidenty.';
 ordered.forEach((s,i)=>{const row=html('button');row.className='incident'+(i===0?' primary':'');row.setAttribute('aria-label',`${s.city}: ${s.symptom}, ${s.affected} ${s.unit}. Vyšetriť`);const info=html('span');info.className='incident-info';info.append(html('strong',s.city),html('span',s.symptom),html('span',s.affected+' '+s.unit));row.append(info,html('span','Vyšetriť →'));row.onclick=()=>choose(s.id);list.append(row)});
 redraw=()=>map(document.getElementById('country-map'),items,filter,()=>{},choose,true);redraw();
 }

 return {render,spark};
})();
