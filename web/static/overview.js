'use strict';
window.DrOverview=(()=>{
 const ns='http://www.w3.org/2000/svg';
 const html=(tag,t,cls)=>{const e=document.createElement(tag);if(t!==undefined)e.textContent=t;if(cls)e.className=cls;return e};
 const svg=(tag,a={},t)=>{const e=document.createElementNS(ns,tag);Object.entries(a).forEach(([k,v])=>e.setAttribute(k,String(v)));if(t!==undefined)e.textContent=t;return e};
 const forms={line:['linka','linky','liniek'],cell:['bunka','bunky','buniek'],customer:['zákazník','zákazníci','zákazníkov'],complaint:['sťažnosť','sťažnosti','sťažností'],measurement:['hodina-meranie','hodiny-merania','hodín-meraní'],departure:['odchod','odchody','odchodov']};
 const unit=(n,key)=>forms[key][n===1?0:n>=2&&n<=4?1:2];
 const symptomKey=u=>u==='sťažnosti'?'complaint':u==='odchody'?'departure':'measurement';
 const types=[['internet','Internet','complaint'],['mobil','Mobil','measurement']];
 const cityRegion={Bratislava:'Bratislavský',Trnava:'Trnavský',Žilina:'Žilinský','Banská Bystrica':'Banskobystrický',Nitra:'Nitriansky',Košice:'Košický',Prešov:'Prešov',Trenčín:'Trenčiansky',Poprad:'Prešov'};
 const project=([lon,lat])=>[65+(lon-16.8)*Math.cos(48.75*Math.PI/180)*170,320-(lat-47.65)*170];
 const path=points=>points.map((p,i)=>{const [x,y]=project(p);return `${i?'L':'M'}${x.toFixed(1)} ${y.toFixed(1)}`}).join(' ')+' Z';
 let regions=null, outline=null, redraw=()=>{};fetch('/sk-regions.json').then(r=>r.json()).then(d=>{regions=d.regions;redraw()}).catch(()=>{});fetch('/sk-geo.json').then(r=>r.json()).then(d=>{outline=d.countries.find(c=>c.code==='SVK');redraw()}).catch(()=>{});
 function spark(rows){const root=svg('svg',{viewBox:'0 0 100 25','aria-hidden':'true',class:'spark'});if(rows.length){const max=Math.max(1,...rows.map(x=>x.count));root.append(svg('polyline',{points:rows.map((x,i)=>`${i*100/Math.max(1,rows.length-1)},${24-x.count/max*22}`).join(' '),fill:'none',stroke:'#e20074','stroke-width':'2'}))}return root}
 function map(target,items,filter,rerender,full,interactive=true){
 target.replaceChildren();
 const visible=interactive&&filter.region?items.filter(i=>cityRegion[i.city]===filter.region):items;
 if(interactive&&window.DrMap){
  const holder=html('div',undefined,'overview-live-map place-canvas');
  const place={overview:true,lon:19.7,lat:48.7,name:'Slovensko',kind:'obec',population:200000};
  const layers={routes:false,area:false,links:false},routes=new Map(),loading=html('p','','caption');
  let onlyRelated=Boolean(filter.selected),allowed=filter.selected?new Set([filter.selected]):null;
  const shown=()=>onlyRelated&&allowed?visible.filter(i=>allowed.has(i.id)):visible;
  const points=new Map();
  fetch('/api/map-points').then(r=>r.ok?r.json():{}).then(data=>{Object.entries(data).forEach(([id,point])=>points.set(id,point));fitView();map_.refresh()}).catch(()=>{});
  const at0=item=>points.get(item.id)||{lat:item.lat,lon:item.lon};
  const build=()=>{const byCity=new Map();shown().forEach(item=>{const point=at0(item);const row=byCity.get(item.city)||{city:item.city,lat:point.lat,lon:point.lon,count:0,items:[]};row.count++;row.items.push(item);byCity.set(item.city,row)});return byCity};
  const map_=window.DrMap.tileMap(holder,place);
  const fitView=()=>{
   const cities=[...build().values()].filter(x=>x.lat!==undefined);
   if(cities.length){
    const selectedRow=cities.find(row=>filter.selected&&row.items.some(i=>i.id===filter.selected));
    if(selectedRow){const pad=.05;map_.fit([selectedRow.lon-pad,selectedRow.lat-pad,selectedRow.lon+pad,selectedRow.lat+pad])}
    else if(filter.region){const lons=cities.map(x=>x.lon),lats=cities.map(x=>x.lat),pad=.2;map_.fit([Math.min(...lons)-pad,Math.min(...lats)-pad,Math.max(...lons)+pad,Math.max(...lats)+pad])}
    else map_.fit([16.7,47.6,22.7,49.7]);
   }
  };
  const loadSelected=async()=>{
   if(!filter.selected||!onlyRelated)return;
   try{const response=await fetch('/api/route?situation='+filter.selected+'&step=0');if(!response.ok)return;const route=await response.json();routes.set(filter.selected,route);allowed=new Set([filter.selected,...(route.related||[]).map(x=>x.id)]);map_.refresh()}catch(e){}
  };
  const ensure=async()=>{
   if(routes.size)return;
   loading.textContent='Načítavam ukážkové trasy…';
   loading.classList.add('is-loading');
   await Promise.all(visible.flatMap(item=>[item]).map(async item=>{
    try{const response=await fetch('/api/route?situation='+item.id+'&step=0');if(response.ok)routes.set(item.id,await response.json())}catch(e){}
   }));
   if(filter.selected&&onlyRelated){const own=routes.get(filter.selected);if(own)allowed=new Set([filter.selected,...(own.related||[]).map(x=>x.id)])}
   loading.classList.remove('is-loading');
   loading.textContent=routes.size?'':'Ukážkové trasy sa nepodarilo načítať.';
   map_.refresh();
  };
  map_.addOverlay((overlay,at,w,h)=>{
   if(layers.routes)routes.forEach(route=>{if(onlyRelated&&allowed&&!allowed.has(route.situation))return;route.segments.forEach(segment=>{const a=route.nodes.find(n=>n.id===segment.from),b=route.nodes.find(n=>n.id===segment.to);if(!a||!b)return;const [x1,y1]=at(a.lon,a.lat),[x2,y2]=at(b.lon,b.lat);overlay.append(svg('line',{x1,y1,x2,y2,stroke:'#737373','stroke-width':1.5,'stroke-dasharray':segment.type==='radio'?'4 3':'','stroke-opacity':.55}))})});
   if(layers.area)routes.forEach(route=>{if(onlyRelated&&allowed&&!allowed.has(route.situation))return;const [x,y]=at(route.center.lon,route.center.lat),r=8+Math.min(26,Math.sqrt(route.impact.affected||1)*3);overlay.append(svg('circle',{cx:x,cy:y,r,fill:'#e20074','fill-opacity':.16,stroke:'#e20074','stroke-opacity':.5}))});
   if(layers.links)routes.forEach(route=>{if(onlyRelated&&allowed&&!allowed.has(route.situation))return;(route.related||[]).forEach(link=>{const other=routes.get(link.id);if(!other)return;const [x1,y1]=at(route.center.lon,route.center.lat),[x2,y2]=at(other.center.lon,other.center.lat);overlay.append(svg('line',{x1,y1,x2,y2,stroke:'#8f004a','stroke-width':link.strength==='strong'?2:1,'stroke-dasharray':'6 4','stroke-opacity':.7}))})});
   build().forEach(row=>{if(row.lat===undefined||row.lon===undefined)return;const [x,y]=at(row.lon,row.lat);if(x<0||y<0||x>w||y>h)return;
    const selected=filter.selected&&row.items.some(i=>i.id===filter.selected),r=selected?11:7+Math.min(5,row.count);
    const circle=svg('circle',{cx:x,cy:y,r,fill:selected?'#8f004a':'#e20074',stroke:'#ffffff','stroke-width':selected?3:2,tabindex:0,role:'button','aria-label':row.city+' · '+row.count+' incidentov'});
    circle.append(svg('title',{},row.city+' · '+row.count+' incidentov'));
    const go=()=>{if(row.items.length===1){filter.onChoose?.(row.items[0].id);if(full)document.getElementById('country-back').click()}else{filter.region=cityRegion[row.city];rerender();if(full)document.getElementById('country-back').click()}};
    circle.onclick=go;circle.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();go()}};
    overlay.append(circle,svg('text',{x,y:y-r-5,'text-anchor':'middle',class:'map-town'},row.city));});
  });
  const layerBar=html('div',undefined,'map-layers');
  [['routes','Ukážkové trasy'],['area','Zasiahnuté územie (ukážkový odhad)'],['links','Možné súvislosti (nepotvrdené)']].forEach(([key,label])=>{const box=document.createElement('input');box.type='checkbox';box.checked=layers[key];box.onchange=()=>{layers[key]=box.checked;if((layers.routes||layers.area||layers.links)&&!routes.size)ensure();else map_.refresh()};const wrap=html('label');wrap.append(box,html('span',label));layerBar.append(wrap)});
  if(filter.selected){const box=document.createElement('input');box.type='checkbox';box.checked=onlyRelated;box.onchange=()=>{onlyRelated=box.checked;allowed=onlyRelated?new Set([filter.selected]):null;if(onlyRelated)loadSelected();map_.refresh()};const wrap=html('label');wrap.append(box,html('span','Len vybraný incident a súvislosti'));layerBar.append(wrap)}
  target.classList.add('overview-map-column');
  target.append(holder);
  holder.after(layerBar,loading);
  // Coordinates arrive from /api/map-points, so the view is fitted after they load.
  fitView();
  if(onlyRelated&&filter.selected)loadSelected();
  const counts={};items.forEach(i=>{const r=cityRegion[i.city];counts[r]=(counts[r]||0)+1});
  const bar=html('div',undefined,'map-region-filter');
  Object.entries(counts).sort((a,b)=>b[1]-a[1]).forEach(([region,count])=>{const b=html('button',region+' '+count,filter.region===region?'active':'');b.setAttribute('aria-pressed',String(filter.region===region));b.onclick=()=>{filter.region=filter.region===region?null:region;rerender()};bar.append(b)});
  target.append(bar);
  if(full){const picker=html('select');picker.setAttribute('aria-label','Vybrať incident');picker.append(html('option','Všetky incidenty'));picker.children[0].value='';
   items.forEach(item=>{const option=html('option',item.city+' · '+item.symptom);option.value=item.id;picker.append(option)});
   picker.value=filter.selected||'';picker.onchange=()=>{filter.selected=picker.value||null;rerender()};target.append(picker)}
  if(filter.selected&&window.DrRouteScreen){const openRoute=html('button','Trasa incidentu a spoločná úloha','text-button');openRoute.onclick=()=>window.DrRouteScreen.open(filter.selected);target.append(openRoute)}
  target.append(html('p','Rovnaká mapa ako na obrazovke Mapa. Číslo pri obci je počet ukážkových incidentov; poloha je stred obce, nie presné miesto poruchy. Predvolene sa pri vybranom incidente zobrazuje len on a jeho možné súvislosti.','caption'),html('p','© prispievatelia OpenStreetMap. Pri výpadku internetu sa zobrazí schematická náhrada. Mapa siete: stožiare a vedenia z OpenStreetMap sú len podklad.','caption'));
  return;
 }
 const picked=[...new Set(items.filter(i=>!interactive||(filter.region&&cityRegion[i.city]===filter.region)).map(i=>i.city))];if(window.DrCityMap&&(!interactive||filter.region)&&picked.length){picked.forEach(c=>DrCityMap.render(target,c,items.filter(i=>i.city===c)));return}const root=svg('svg',{viewBox:'45 -20 680 350',role:'group','aria-label':interactive?'Kraje Slovenska podľa počtu incidentov, vyberte kraj pre filtrovanie':'Kraj vybranej situácie'});target.append(root);if(!regions)return;const counts={};items.forEach(i=>{const r=cityRegion[i.city];counts[r]=(counts[r]||0)+1});const max=Math.max(1,...Object.values(counts));const positions={Bratislavský:[17.15,48.35],Trnavský:[17.58,48.2],Nitriansky:[18.25,48.08],Trenčiansky:[18.3,48.87],Žilinský:[19.35,49.22],Banskobystrický:[19.65,48.48],Prešov:[21.2,49.13],Košický:[21.15,48.55]};regions.forEach((r,i)=>{const n=counts[r.name]||0,g=svg('g',interactive?{class:'region'+(filter.region===r.name?' selected':''),tabindex:'0',role:'button','aria-label':`${r.name} kraj: ${n} incidentov`}:{class:'region','aria-label':`${r.name} kraj${n?' · vybraná oblasť':''}`});g.append(svg('title',{},interactive?`${r.name} kraj: ${n} incidentov`:`${r.name} kraj${n?' · vybraná oblasť':''}`));r.rings.forEach(ring=>g.append(svg('path',{d:path(ring),fill:['#eeeeee','#FCE4F0','#f58abd','#E20074'][Math.min(n,3)],stroke:'#ffffff','stroke-width':'1.5'})));if(positions[r.name]){const [x,y]=project(positions[r.name]);if(interactive)g.append(svg('text',{x,y,'text-anchor':'middle',class:'region-label'},String(n))); const names={Žilinský:'Žilina',Banskobystrický:'B. Bystrica',Prešov:'Prešov',Košický:'Košice'};if(names[r.name])g.append(svg('text',{x,y:y+16,'text-anchor':'middle',class:'region-name'},names[r.name]))}const select=()=>{filter.region=r.name;rerender();if(full)document.getElementById('country-back').click()};if(interactive){g.onclick=select;g.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();select()}}};root.append(g)});if(outline)outline.rings.forEach(ring=>root.append(svg('path',{d:path(ring),fill:'none',stroke:'#8f004a','stroke-width':'1','pointer-events':'none'})))}
 const formatDate=d=>{const [y,m,day]=d.split('-');return `${day}.${m}.${y}`};
 function chart(items,type,label,key){const panel=html('section',undefined,'panel chart-panel');panel.append(html('h2',label),html('p','Denný vývoj · os Y: '+unit(5,key),'caption'));const days={};items.filter(x=>x.type===type).forEach(x=>x.daily.forEach(d=>days[d.date]=(days[d.date]||0)+d.count));const dates=Object.keys(days).sort(), vals=dates.map(d=>days[d]), max=Math.max(1,...vals), root=svg('svg',{viewBox:'0 0 360 105',role:'img','aria-label':`Denný vývoj: ${label}, ${unit(5,key)}`});root.append(svg('line',{x1:34,y1:75,x2:350,y2:75,stroke:'#cccccc'}),svg('text',{x:2,y:20},String(max)),svg('text',{x:18,y:78},'0'));if(dates.length){root.append(svg('polyline',{points:vals.map((v,i)=>`${34+i*316/Math.max(1,vals.length-1)},${75-v/max*58}`).join(' '),fill:'none',stroke:'#e20074','stroke-width':2}),svg('text',{x:34,y:96},formatDate(dates[0])),svg('text',{x:350,y:96,'text-anchor':'end'},formatDate(dates[dates.length-1])))}panel.append(root);return panel}
 function renderDetailChart(items,filter,choose,openDaily){
 const root=document.getElementById('detailed-chart');root.replaceChildren();if(!items.length)return;
 root.append(html('h2','Kedy sa príznaky objavujú v jednotlivých situáciách?'),html('p','Dátum × situácia · intenzita farby v rámci každého riadku; počet výskytov a jednotka sa zobrazia po výbere. Staršie incidenty v dátach nie sú.'));
 const dates=[...new Set(items.flatMap(x=>x.daily.map(d=>d.date)))].sort(), width=Math.max(900,270+dates.length*20), height=items.length*22+55, graph=svg('svg',{viewBox:`0 0 ${width} ${height}`,role:'group','aria-label':'Výskyty príznakov po dňoch a situáciách'});
 items.forEach((item,i)=>{const y=30+i*22,counts=new Map(item.daily.map(d=>[d.date,d.count])),max=Math.max(1,...counts.values());graph.append(svg('text',{x:0,y:y+13},item.city+' · '+item.unit));dates.forEach((date,j)=>{const n=counts.get(date)||0,cell=svg('rect',{x:270+j*20,y,width:18,height:18,rx:2,fill:n?'#e20074':'#eeeeee','fill-opacity':n?0.2+0.8*n/max:1,tabindex:0,role:'button','aria-label':`${item.city} ${date}: ${n} ${item.unit}`});cell.append(svg('title',{},`${item.city} · ${date} · ${n} ${item.unit}`));const go=()=>{filter.chartId=item.id;if(openDaily)openDaily(item,[{date,count:n}])};cell.onclick=go;cell.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();go()}};graph.append(cell)})});if(dates.length){graph.append(svg('text',{x:270,y:height-3},dates[0]),svg('text',{x:width-5,y:height-3,'text-anchor':'end'},dates[dates.length-1]))}root.append(graph)
 }

 function render(items,status,filter,metric,choose,openDaily){
 renderDetailChart(items,filter,choose,openDaily); const rerender=()=>render(items,status,filter,metric,choose,openDaily), totals=document.getElementById('totals');totals.replaceChildren();const addKpi=(number,label,detail)=>{const p=html('section',undefined,'panel kpi');p.append(html('strong',number),html('span',label));if(detail)p.append(html('small',detail));totals.append(p)};
 const proven=items.filter(x=>status[x.id]==='proven').length,unproven=items.filter(x=>status[x.id]==='unproven').length,investigated=proven+unproven;
 addKpi(String(items.length-investigated),'Otvorené situácie','Ukážkové incidenty');addKpi(String(investigated),'Vyšetrené situácie',`${proven} potvrdených · ${unproven} nepotvrdených`);addKpi(String(new Set(items.map(x=>x.city)).size),'Lokality','V dostupných scenároch');addKpi(String(types.length),'Typy príznakov','Internet · Mobil');
 const tabs=document.getElementById('filters');tabs.replaceChildren();[['all','Všetko'],...types.map(([id,label])=>[id,label])].forEach(([id,label])=>{const b=html('button',`${label} ${id==='all'?items.length:items.filter(x=>x.type===id).length}`,id===(filter.type||'all')?'active':'');b.setAttribute('aria-pressed',String(id===(filter.type||'all')));b.onclick=()=>{filter.type=id;rerender()};tabs.append(b)});
 const search=document.getElementById('search');search.oninput=()=>{filter.search=search.value;rerender()};const list=document.getElementById('situations');list.replaceChildren();const table=html('table',undefined,'incident-table'),head=html('thead'),hr=html('tr');['Problém','Zasiahnuté','Vývoj','Od','Stav',''].forEach(x=>hr.append(html('th',x)));head.append(hr);table.append(head);const body=html('tbody');[...items].sort((a,b)=>String(b.daily.at(-1)?.date||'').localeCompare(String(a.daily.at(-1)?.date||''))||b.records-a.records).filter(x=>(!filter.type||filter.type==='all'||x.type===filter.type)&&(!filter.region||cityRegion[x.city]===filter.region)&&(`${x.city} ${x.symptom}`.toLowerCase().includes((filter.search||'').toLowerCase()))).forEach(s=>{const row=html('tr'),problem=html('td');problem.setAttribute('data-label','Problém');problem.append(html('strong',s.symptom),html('small',s.city));row.append(problem);const cells=[[`${s.affected} ${unit(s.affected,s.affected_unit)}`,'Zasiahnuté'],['','Vývoj'],[s.daily[0]?.date||'—','Od'],[({investigating:'Vyšetruje sa',proven:'Potvrdené',unproven:'Nepotvrdené'})[status[s.id]]||'Otvorený','Stav']];cells.forEach(([text,label],i)=>{const td=html('td',text);td.setAttribute('data-label',label);if(i===1)td.append(spark(s.daily));row.append(td)});const td=html('td'),b=html('button','Vyšetriť','row-action');b.onclick=()=>choose(s.id);td.append(b);row.append(td);body.append(row)});table.append(body);list.append(table);if(!body.children.length)list.append(html('p','Žiadne situácie nezodpovedajú filtru.')); 
 const clear=document.getElementById('clear-region');clear.hidden=!filter.region;clear.textContent=filter.region?'Vybraný kraj: '+filter.region+' · Zrušiť filter':'Zrušiť filter kraja';clear.onclick=()=>{filter.region=null;rerender()};redraw=()=>{map(document.getElementById('slovakia'),items.filter(x=>(!filter.type||filter.type==='all'||x.type===filter.type)&&(`${x.city} ${x.symptom}`.toLowerCase().includes((filter.search||'').toLowerCase()))),filter,rerender,false);map(document.getElementById('country-map'),items.filter(x=>(!filter.type||filter.type==='all'||x.type===filter.type)&&(`${x.city} ${x.symptom}`.toLowerCase().includes((filter.search||'').toLowerCase()))),filter,rerender,true)};redraw();const charts=document.getElementById('overview-chart');charts.replaceChildren();const selected=items.find(x=>x.id===filter.chartId)||items[0];if(selected){const panel=html('section',undefined,'panel chart-panel');panel.append(html('h2','Ako sa porovnávajú aktuálne situácie rovnakého typu?'),html('p','Počet záznamov príznaku · '+selected.unit+'. Iba situácie v tomto datasete; staršia história nie je dostupná.'));items.filter(x=>x.type===selected.type).forEach(x=>{const b=html('button',x.city+' · '+x.records+' '+x.unit);b.onclick=()=>openDaily(x,x.daily);panel.append(b)});charts.append(panel)}
 }
 function localMap(root,items,item){if(!item)return;const box=html('div',undefined,'local-map');root.append(box);map(box,items.filter(x=>x.city===item.city),{},()=>{},false,false)}
 return {render,spark,unit,symptomKey,localMap};
})();
