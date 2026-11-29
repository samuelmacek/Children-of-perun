/* Street maps of single cities. Data: OpenStreetMap contributors (ODbL), simplified, stored locally. */
'use strict';
window.DrCityMap=(()=>{
 const files={'Bratislava':'bratislava','Trnava':'trnava','Žilina':'zilina','Banská Bystrica':'banska_bystrica','Trenčín':'trencin','Nitra':'nitra','Košice':'kosice','Prešov':'presov','Poprad':'poprad'};
 const styles=[['#d4d4d4',1],['#a3a3a3',1.6],['#737373',2.4],['#f58abd',2.5]];
 const cache={};
 const el=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e};
 function draw(holder,data){
  const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');
  const xs=[],ys=[];data.ways.forEach(w=>{if(w[0]===3)return;for(let i=0;i<w[1].length;i+=2){xs.push(w[1][i]);ys.push(w[1][i+1])}});
  xs.sort((a,b)=>a-b);ys.sort((a,b)=>a-b);const q=(a,p)=>a[Math.floor((a.length-1)*p)];
  const home={x:q(xs,.03),y:q(ys,.03),w:q(xs,.97)-q(xs,.03),h:q(ys,.97)-q(ys,.03)};let view={...home};
  const apply=()=>svg.setAttribute('viewBox',`${view.x} ${view.y} ${view.w} ${view.h}`);
  svg.setAttribute('role','img');svg.setAttribute('aria-label','Mapa ulíc: '+data.city);
  data.ways.forEach(([cls,p,name])=>{const path=document.createElementNS(ns,'path');let d='M'+p[0]+' '+p[1];for(let i=2;i<p.length;i+=2)d+='L'+p[i]+' '+p[i+1];
   path.setAttribute('d',d);path.setAttribute('fill','none');path.setAttribute('stroke',styles[cls][0]);path.setAttribute('stroke-width',styles[cls][1]);path.setAttribute('vector-effect','non-scaling-stroke');
   if(name){const t=document.createElementNS(ns,'title');t.textContent=name;path.append(t)}svg.append(path)});
  const zoom=f=>{view={x:view.x+view.w*(1-f)/2,y:view.y+view.h*(1-f)/2,w:view.w*f,h:view.h*f};apply()};
  const tools=el('div',undefined,'city-tools');
  [['+','Priblížiť',()=>zoom(.7)],['−','Oddialiť',()=>zoom(1/.7)],['⟲','Celé mesto',()=>{view={...home};apply()}]].forEach(([text,label,go])=>{const b=el('button',text);b.type='button';b.setAttribute('aria-label',label);b.onclick=e=>{e.stopPropagation();go()};tools.append(b)});
  let from=null;
  svg.onpointerdown=e=>{from=[e.clientX,e.clientY];svg.setPointerCapture(e.pointerId)};
  svg.onpointerup=()=>{from=null};
  svg.onpointermove=e=>{if(!from)return;const r=svg.getBoundingClientRect(),k=Math.max(view.w/r.width,view.h/r.height);view.x-=(e.clientX-from[0])*k;view.y-=(e.clientY-from[1])*k;from=[e.clientX,e.clientY];apply()};
  apply();holder.replaceChildren(tools,svg);
 }
 function render(target,city,items=[]){
  const box=el('figure',undefined,'city-map'),holder=el('div','Načítavam mapu…','city-canvas is-loading');
  box.append(el('strong',city+(items.length>1?` · ${items.length} incidenty`:'')));
  items.forEach(i=>box.append(el('p',`${i.symptom} · od ${i.daily?.[0]?.date||'neuvedené'}`,'city-incident')));
  box.append(holder,el('figcaption','Presné miesto poruchy v dátach nie je. Mapa: © prispievatelia OpenStreetMap'));target.append(box);
  if(!files[city]){holder.classList.remove('is-loading');holder.textContent='Pre toto mesto mapa nie je k dispozícii.';return}
  (cache[city]||=fetch(`/cities/${files[city]}.json`).then(r=>{if(!r.ok)throw Error(r.status);return r.json()}))
   .then(d=>{holder.classList.remove('is-loading');draw(holder,d)}).catch(()=>{holder.classList.remove('is-loading');delete cache[city];holder.textContent='Mapu sa nepodarilo načítať.'});
 }
 return {render};
})();
