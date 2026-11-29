/* Sample transport route on the shared tile map.

   The topology comes from the server as a clearly labelled sample.  This file
   only draws it: it never decides a cause and never invents coordinates. */
'use strict';
window.DrRouteMap=(()=>{
 const NS='http://www.w3.org/2000/svg';
 const TYPE={'fiber':['optika',''],'radio':['rádio','8 5'],'access':['prístupová linka','2 5']};
 const STATUS={'normal':['normálny úsek','#737373'],'affected':['dotknutý úsek','#e20074'],
               'suspect':['podozrivé, nepotvrdené','#8f004a'],'cause':['miesto príčiny','#8f004a']};
 const KIND={core:'Jadro',aggregation:'Agregácia',exchange:'Ústredňa',dslam:'DSLAM',
             card:'Karta',site:'Vysielač',sector:'Sektor',street:'Ulica',access:'Prístup'};
 const el=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=String(text);if(cls)e.className=cls;return e};
 const svg=(tag,attrs={},text)=>{const e=document.createElementNS(NS,tag);Object.entries(attrs).forEach(([k,v])=>e.setAttribute(k,String(v)));if(text!==undefined)e.textContent=String(text);return e};
 const clickable=(node,fn,label)=>{node.setAttribute('tabindex','0');node.setAttribute('role','button');node.setAttribute('aria-label',label);node.append(svg('title',{},label));node.onclick=fn;node.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();fn()}};return node};

 function legend(root,compact){
  const box=el('div',undefined,'route-legend');
  const line=(label,color,dash,width)=>{const wrap=el('span',undefined,'route-legend-item'),icon=svg('svg',{viewBox:'0 0 46 10','aria-hidden':'true'});icon.append(svg('line',{x1:2,y1:5,x2:44,y2:5,stroke:color,'stroke-width':width||3,'stroke-dasharray':dash||''}));wrap.append(icon,el('span',label));return wrap};
  Object.entries(TYPE).forEach(([,item])=>box.append(line(item[0],'#737373',item[1],3)));
  box.append(line('normálny úsek','#737373','',4),line('dotknutý úsek','#e20074','',4));
  box.append(line('podozrivé, nepotvrdené','#8f004a','6 4',4),line('miesto príčiny','#8f004a','',5));
  const real=el('span',undefined,'route-legend-item'),frame=svg('svg',{viewBox:'0 0 46 16','aria-hidden':'true'});frame.append(svg('rect',{x:16,y:2,width:12,height:12,fill:'none',stroke:'#171717','stroke-width':1.5}));
  real.append(frame,el('span','skutočná poloha stožiara (OpenStreetMap)'));box.append(real);
  root.append(box);
  root.append(el('p','Ukážková trasa, nie skutočná sieť operátora.','route-sample-note'));
  return box;
 }

 function summary(route){
  const box=el('div',undefined,'route-summary');
  if(!route.nodes.length){
   box.append(el('p',route.case==='churn_sms'
    ?'Pre odchody zákazníkov sa trasa spojenia nezobrazuje: dátový model nemá prenosovú topológiu ani súradnice. Analýza zostáva dostupná bez mapy.'
    :'Trasa nie je dostupná, kým nie je preverená evidencia entít.','analytics-empty'));
   return box;
  }
  const impact=route.impact||{};
  const line=el('p','Dotknuté: '+impact.affected+' '+(impact.unit||'prvkov')+
    (impact.lines?' · liniek: '+impact.lines:'')+(impact.cells?' · buniek: '+impact.cells:'')+
    '. Mesto: '+impact.place+'. Počty pochádzajú z dát incidentu; počet obyvateľov ani zákazníkov nedopočítavame.','route-impact');
  box.append(line);
  if(impact.dependent_nodes&&impact.dependent_nodes.length){
   const list=el('ul',undefined,'route-dependent');
   impact.dependent_nodes.slice(0,8).forEach(node=>list.append(el('li',node.name+' ('+KIND[node.kind]+'): '+node.affected+' z '+node.total+' dotknutých')));
   box.append(el('h4','Ďalšie prvky závislé od dotknutého uzla'),list);
  }
  const groups=impact.groups||[];
  if(groups.length)box.append(el('p','Najviac zasiahnuté skupiny: '+groups.map(x=>x.name+' ('+x.count+')').join(', ')+'.','route-impact'));
  if(impact.coverage_note)box.append(el('p',impact.coverage_note,'route-note'));
  (route.notes||[]).forEach(note=>box.append(el('p',note,'route-note')));
  return box;
 }

 function draw(overlay,at,route,opts,mapSize){
  const nodes=new Map(route.nodes.map(node=>[node.id,node]));
  // Illustrative coverage wedges; the server marks them as an estimate.
  (route.sectors||[]).forEach(sector=>{
   const center=nodes.get(sector.node);if(!center)return;
   const [cx,cy]=at(center.lon,center.lat),rdeg=Math.max(.004,(sector.radius_km||1)/111);
   const [ex,ey]=at(center.lon+rdeg,center.lat),r=Math.abs(ex-cx)||Math.abs(ey-cy)||40;
   const a1=(sector.start||0)*Math.PI/180,a2=(sector.end||60)*Math.PI/180;
   const x1=cx+r*Math.cos(a1),y1=cy-r*Math.sin(a1),x2=cx+r*Math.cos(a2),y2=cy-r*Math.sin(a2);
   const path=svg('path',{d:`M${cx} ${cy}L${x1} ${y1}A${r} ${r} 0 0 1 ${x2} ${y2}Z`,
    fill:sector.affected?'#e20074':'#f58abd','fill-opacity':sector.affected?.22:.12,
    stroke:sector.affected?'#e20074':'#a3a3a3','stroke-width':1});
   path.append(svg('title',{},'Sektor '+sector.label+': '+sector.affected+' z '+sector.total+' buniek. Výseč je ukážkový odhad pokrytia, nie meranie signálu.'));
   overlay.append(path);
  });
  (route.segments||[]).forEach(segment=>{
   const a=nodes.get(segment.from),b=nodes.get(segment.to);if(!a||!b)return;
   const [x1,y1]=at(a.lon,a.lat),[x2,y2]=at(b.lon,b.lat);
   const status=STATUS[segment.status]||STATUS.normal,type=TYPE[segment.type]||TYPE.access;
   const line=svg('line',{x1,y1,x2,y2,stroke:status[1],'stroke-width':segment.status==='cause'?6:segment.status==='affected'?4:3,
    'stroke-dasharray':type[1],'stroke-linecap':'round',class:'route-segment'});
   const carries=(segment.carries||[]).map(x=>x.label+': '+x.count).join(' · ');
   clickable(line,()=>opts.onPick?.({kind:'segment',item:segment}),type[0]+': '+segment.from_name+' → '+segment.to_name+' · '+status[0]+(carries?' · '+carries:''));
   overlay.append(line);
   if(segment.status==='cause'||segment.status==='suspect'){
    const label=svg('text',{x:(x1+x2)/2,y:(y1+y2)/2-6,'text-anchor':'middle',class:'route-segment-label'},status[0]);
    overlay.append(label);
   }
  });
  (route.nodes||[]).forEach(node=>{
   const [x,y]=at(node.lon,node.lat),status=STATUS[node.status]||STATUS.normal;
   const big=['core','dslam','site','aggregation'].includes(node.kind);
   const r=node.status==='cause'?9:big?7:5;
   const mark=svg('circle',{cx:x,cy:y,r,fill:node.status==='normal'?'#ffffff':status[1],stroke:status[1],'stroke-width':node.status==='cause'?3:2});
   const label=node.name+(node.total?' · '+node.affected+' z '+node.total:'')+(node.status!=='normal'?' · '+status[0]:'');
   clickable(mark,()=>opts.onPick?.({kind:'node',item:node}),label);
   const group=svg('g',{class:'route-node'+(big||node.status==='cause'?' route-node-primary':'')});
   overlay.append(group);group.append(mark);
   // A square frame marks a position taken from a real mapped mast.
   if(node.position==='osm')group.append(svg('rect',{x:x-r-4,y:y-r-4,width:2*r+8,height:2*r+8,fill:'none',stroke:'#171717','stroke-width':1.5,class:'route-osm-position'}));
   const text=svg('text',{x,y:y-r-5,'text-anchor':'middle',class:'route-node-label'+(big?' big':'')},node.name);
   group.append(text);
   if(node.status==='cause')group.append(svg('circle',{cx:x,cy:y,r:15,fill:'none',stroke:'#8f004a','stroke-width':2,'stroke-dasharray':'3 3'}));
  });
 }

 function render(holder,route,opts={}){
  holder.replaceChildren();
  if(!window.DrMap){holder.append(el('p','Mapové zobrazenie sa nepodarilo načítať.','analytics-empty'));return null}
  if(!route||!route.nodes||!route.nodes.length){holder.append(summary(route||{nodes:[]}));return null}
  const place={lon:route.center.lon,lat:route.center.lat,name:route.title,kind:'obec',population:30000,route:true};
  const frame=el('div',undefined,'route-map-frame'),map=window.DrMap.tileMap(frame,place);
  map.addOverlay((overlay,at)=>draw(overlay,at,route,opts));
  holder.append(frame);
  if(opts.legend!==false)legend(holder,opts.compact);
  if(opts.summary!==false)holder.append(summary(route));
  const lons=route.nodes.map(n=>n.lon),lats=route.nodes.map(n=>n.lat),pad=.012;
  const box=[Math.min(...lons)-pad,Math.min(...lats)-pad,Math.max(...lons)+pad,Math.max(...lats)+pad];
  const fit=()=>{if(frame.clientWidth)map.fit(box)};
  if(typeof requestAnimationFrame==='function')requestAnimationFrame(fit);
  setTimeout(fit,60);
  return map;
 }

 // Country / incident overview markers on the same map component.
 function renderMarkers(holder,items,opts={}){
  holder.replaceChildren();
  if(!window.DrMap)return null;
  const place={overview:true,lon:19.7,lat:48.7,name:'Slovensko',kind:'obec',population:200000};
  const map=window.DrMap.tileMap(holder,place);
  map.addOverlay((overlay,at,w,h)=>{
   items.forEach(item=>{
    const [x,y]=at(item.lon,item.lat);if(x<0||y<0||x>w||y>h)return;
    const selected=item.id===opts.selected,count=item.count||1;
    const r=selected?11:7+Math.min(4,count);
    const circle=svg('circle',{cx:x,cy:y,r,fill:selected?'#8f004a':'#e20074',stroke:'#ffffff','stroke-width':selected?3:2,class:'route-marker'});
    clickable(circle,()=>opts.onPick?.(item),item.city+' · '+item.symptom+(item.count?' · '+item.count+' incidentov':''));
    overlay.append(circle);
    if(selected)overlay.append(svg('text',{x,y:y-r-7,'text-anchor':'middle',class:'route-node-label big'},item.city));
   });
  });
  map.fit([16.7,47.6,22.7,49.7]);
  return map;
 }

 // A single place (city) on the shared map; exact fault point is never invented.
 function renderPlace(holder,item,opts={}){
  holder.replaceChildren();
  if(!window.DrMap||!item)return null;
  const place={lon:item.lon,lat:item.lat,name:item.city,kind:'obec',population:item.population||60000};
  const map=window.DrMap.tileMap(holder,place);
  map.addOverlay((overlay,at,w,h)=>{
   const [x,y]=at(item.lon,item.lat);
   const circle=svg('circle',{cx:x,cy:y,r:9,fill:'#e20074',stroke:'#ffffff','stroke-width':3});
   circle.append(svg('title',{},item.city+' · presné miesto poruchy v dátach nie je'));
   overlay.append(circle,svg('text',{x,y:y-18,'text-anchor':'middle',class:'route-node-label big'},item.city));
  });
  return map;
 }

 return {render,renderMarkers,renderPlace,legend,summary};
})();
