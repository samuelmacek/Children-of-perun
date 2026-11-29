/* Route screen: one incident's sample transport path, its impact and possible links.

   The route is illustrative and labelled; the cause is highlighted only after
   the engine reaches DIAGNOSED, otherwise it stays "podozrivé, nepotvrdené". */
'use strict';
window.DrRouteScreen=(()=>{
 const el=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=String(text);if(cls)e.className=cls;return e};
 const button=(text,fn,cls='secondary')=>{const b=el('button',text,cls);b.type='button';b.onclick=fn;return b};
 let origin='analytics',current=null;

 function routeQuery(identifier){
  const q=new URLSearchParams({situation:identifier,step:Math.max(0,state.step)});
  if(state.disabled!==null){q.set('configured','1');state.disabled.forEach(x=>q.append('disabled',x))}
  return q.toString();
 }
 async function load(identifier){
  try{const response=await fetch('/api/route?'+routeQuery(identifier));if(!response.ok)throw Error();return await response.json()}
  catch(e){return null}
 }

 function open(identifier){
  const previous=['start','investigation','result-screen','tools','data-screen','analytics','history-screen','proof','country-view','chart-data-screen','places-screen','simulate-screen','tickets-screen','ticket-detail','task-detail'].find(id=>!$(id).hidden);
  if(previous)origin=previous;
  current=identifier;
  showScreen('route-screen');
  $('route-content').replaceChildren(el('p','Načítavam ukážkovú trasu…','analytics-note is-loading'));
  load(identifier).then(route=>{
   if(current!==identifier)return;
   draw(route);
  });
 }

 function openPlace(place){
  const item=(overview.items||[]).find(x=>x.city===place.name);
  if(item&&!item.type?.includes('zakaznici'))return open(item.id);
  // No demo incident for this place: point to the shared place map instead.
  const previous=['tickets-screen','ticket-detail','places-screen'].find(id=>!$(id).hidden)||'places-screen';
  origin=previous;
  showScreen('route-screen');
  const root=$('route-content');root.replaceChildren();
  root.append(el('h2','Trasa spojenia pre '+place.name),
   el('p','K tomuto miestu nie je priradený ukážkový incident, preto nemáme z čoho vyznačiť dotknuté úseky. Trasu preto nezobrazujeme, aby sme si nevymýšľali príčinu.','analytics-empty'));
  root.append(button('Otvoriť mapu miesta',()=>window.DrPlaces?.openById(place.id),'primary'));
 }

 function segmentDetail(segment){
  openDetail('Úsek trasy');
  const root=$('detail-content');
  root.append(el('p','Ukážková trasa, nie skutočná sieť operátora.'));
  root.append(el('h2',segment.from_name+' → '+segment.to_name));
  root.append(el('p','Typ: '+({fiber:'optika',radio:'rádio',access:'prístupová linka'}[segment.type]||segment.type)+' · stav: '+({normal:'normálny',affected:'dotknutý',suspect:'podozrivé, nepotvrdené',cause:'miesto príčiny'}[segment.status]||segment.status)));
  root.append(el('h3','Čo týmto úsekom prechádza'));
  if(segment.carries&&segment.carries.length)segment.carries.forEach(item=>root.append(el('p',item.label+': '+item.count)));
  else root.append(el('p','Pre tento úsek nie sú v dátach počty závislých prvkov.'));
 }

 function nodeDetail(node){
  openDetail(node.name);
  const root=$('detail-content');
  root.append(el('p','Ukážková trasa, nie skutočná sieť operátora.'));
  root.append(el('p','Typ prvku: '+({core:'jadro',aggregation:'agregačný uzol',dslam:'ústredňa a DSLAM',card:'linková karta',site:'vysielač',sector:'sektor',street:'ulica',access:'prístupová sieť'}[node.kind]||node.kind)+' · stav: '+({normal:'normálny',affected:'dotknutý',suspect:'podozrivé, nepotvrdené',cause:'miesto príčiny'}[node.status]||node.status)));
  if(node.total)root.append(el('p','Dotknuté: '+node.affected+' z '+node.total+'.'));
  if(node.note)root.append(el('p',node.note,'analytics-note'));
  const attr={card:'card',street:'street',site:'site',sector:'sector',dslam:'dslam'}[node.kind];
  const value=node.kind==='sector'?(node.id.split(':').slice(2).join(':')||node.name.replace(/^Sektor /,'')):node.name;
  const openRecords=(attr&&state.data?.symptom_table)
   ?button('Záznamy a alarmy v Analýze',()=>openData({table:state.data.symptom_table,scope:'symptoms',group_column:attr,group_value:value}))
   :button('Záznamy a alarmy v Analýze',()=>{showScreen('analytics');window.scrollTo(0,0)});
  root.append(openRecords);
 }

 function draw(route){
  const root=$('route-content');root.replaceChildren();
  if(!route){root.append(el('p','Trasu sa nepodarilo načítať.','analytics-empty'));return}
  $('route-context').textContent=(route.title?route.title+' · ':'')+'ukážková trasa, nie skutočná sieť operátora';
  const banner=el('p','Ukážková trasa, nie skutočná sieť operátora. Topológia, polohy, výseče pokrytia aj počty závislých prvkov sú ilustračné. Skutočné stožiare a elektrické vedenia z OpenStreetMap sú len podklad, nie trasa operátora.','route-banner');
  root.append(el('h2',route.title),banner);
  const cause=route.cause;
  root.append(el('h2',cause?(route.cause_confirmed?'Miesto príčiny: '+cause.name:'Podozrivé miesto, nepotvrdené: '+cause.name):'Príčina nie je určená'));
  if(cause)root.append(el('p',cause.note||'','analytics-note'));
  if(!route.nodes.length){
   root.append(window.DrRouteMap?.summary?window.DrRouteMap.summary(route):el('p','Trasa nie je dostupná.','analytics-empty'));
   root.append(button('Otvoriť Analýzu',()=>showScreen('analytics'),'primary'));
   return;
  }
  const map=el('div',undefined,'route-map');root.append(map);
  window.DrRouteMap?.render(map,route,{onPick:pick});

  const connections=el('details',undefined,'analytics-details route-connections');
  connections.append(el('summary','Úseky trasy ('+route.segments.length+')'));
  route.segments.forEach(segment=>{
   const status={normal:'normálny',affected:'dotknutý',suspect:'podozrivé, nepotvrdené',cause:'miesto príčiny'}[segment.status]||segment.status;
   connections.append(button(segment.from_name+' → '+segment.to_name+' · '+({fiber:'optika',radio:'rádio',access:'prístupová linka'}[segment.type]||segment.type)+' · '+status,()=>segmentDetail(segment),'analytics-event'));
  });
  root.append(connections);

  const impact=el('section',undefined,'analytics-section');impact.append(el('h2','Dopad po trase'));
  impact.append(window.DrRouteMap?.summary?window.DrRouteMap.summary(route):el('p','Dopad nie je dostupný.','analytics-empty'));
  const area=el('section',undefined,'analytics-section');area.append(el('h2','Zasiahnuté územie (ukážkový odhad)'));
  const groups=route.impact.groups||[];
  if(groups.length){
   const noun=route.case==='cell_gps'?'sektory a bunky':'ulice a linky';
   area.append(el('p','Najviac zasiahnuté '+noun+' podľa dát incidentu: '+groups.map(x=>x.name+' ('+x.count+')').join(', ')+'.','route-impact'));
   const list=el('ul',undefined,'route-dependent');
   groups.forEach(x=>list.append(el('li',x.name+': '+x.count+' dotknutých')));
   area.append(list);
  }else area.append(el('p','V dátach incidentu nie sú názvy ulíc ani sektorov, preto územie nevypisujeme.','analytics-note'));
  const sectors=(route.sectors||[]).filter(x=>x.affected);
  if(sectors.length){area.append(el('p','Zasiahnuté sektory: '+sectors.map(x=>x.label+' ('+x.affected+' z '+x.total+' buniek)').join(', ')+'. Tvar a dosah pokrytia je ukážkový odhad, nie meranie signálu.','analytics-note'))}
  area.append(el('p',route.case==='cell_gps'
   ?'Výseče sú ukážkový odhad pokrytia, nie meranie signálu. Počet obyvateľov ani zákazníkov z dát neodvodzujeme.'
   :'Rozsah DSLAM obvodu a ulíc je ukážkový odhad, nie presná geografia. Počet obyvateľov ani zákazníkov z dát neodvodzujeme.','analytics-note'));
  root.append(impact,area);

  const related=el('section',undefined,'analytics-section');related.append(el('h2','Možné súvislosti'));
  related.append(el('p','Súvislosť je vždy len možná a nepotvrdená. Blízkosť v čase ani spoločný uzol na ukážkovej trase nemení skóre ani stav diagnózy.','analytics-note'));
  if(!(route.related||[]).length)related.append(el('p','Žiadna iná ukážková porucha nespĺňa dôvod na možnú súvislosť.','analytics-note'));
  (route.related||[]).forEach(item=>{
   const card=el('div',undefined,'route-related-card');
   card.append(el('h3',item.title),el('p','Sila dôvodu: '+(item.strength==='strong'?'silnejší':'slabší')+' · '+item.note,'analytics-note'));
   item.reasons.forEach(reason=>card.append(el('p',reason)));
   if(item.hours_apart!==null&&item.hours_apart!==undefined)card.append(el('p','Začiatky od seba: '+item.hours_apart+' h. Blízkosť v čase sama o sebe nie je spoločná príčina.','analytics-note'));
   const row=el('div',undefined,'ticket-row');
   row.append(button('Otvoriť trasu',()=>open(item.id)),button('Tickety a zhluky',()=>{showScreen('tickets-screen');window.DrTickets?.openList?.('tickets')},'secondary'));
   card.append(row);related.append(card);
  });
  root.append(related);

  const links=el('div',undefined,'ticket-row route-links');
  links.append(button('Otvoriť incident',()=>{state.id=route.situation;state.data=null;state.step=-1;choose(route.situation)},'primary'),
               button('Otvoriť Analýzu',()=>showScreen('analytics')));
  root.append(links);
 }

 function pick(selection){
  if(!selection)return;
  if(selection.kind==='segment')segmentDetail(selection.item);
  else if(selection.kind==='node')nodeDetail(selection.item);
 }

 function back(){showScreen(origin)}
 $('route-back').onclick=()=>back();
 return {open,openPlace,back};
})();
