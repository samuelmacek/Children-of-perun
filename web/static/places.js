'use strict';
// Any Slovak municipality or locality: map, current external evidence and tickets for that place.
// Also renders the external-evidence cards used on the investigation result.
(()=>{
const el=(tag,cls,...children)=>{const e=node(tag,undefined,cls);e.append(...children.filter(Boolean));return e};
const text=(tag,value,cls)=>node(tag,value,cls);
const button=(label,fn,cls='secondary')=>{const b=node('button',label,cls);b.onclick=fn;return b};
const STATUS={AVAILABLE:['Dostupné','ok'],NO_RELEVANT_DATA:['Nič relevantné nenájdené','neutral'],PARTIAL:['Neúplné údaje','warn'],UNAVAILABLE:['Zdroj je nedostupný','warn'],OUT_OF_COVERAGE:['Mimo pokrytia','neutral'],INVALID_INPUT:['Chýba poloha alebo čas','warn'],DISABLED:['Vypnuté','neutral']};
const NOTE={UNAVAILABLE:'Neznamená to, že sa nič nestalo.',NO_RELEVANT_DATA:'Nevylučuje to lokálny jav.'};
const MODE={LIVE:'Naživo',CACHED:'Z pamäte',REPLAY:'Záznam',SYNTHETIC:'SYNTETICKÉ DEMO DÁTA'};
const when=value=>value?new Date(value).toLocaleString('sk-SK',{day:'numeric',month:'numeric',hour:'2-digit',minute:'2-digit'}):'';
const clock=value=>value?new Date(value).toLocaleTimeString('sk-SK',{hour:'2-digit',minute:'2-digit',timeZone:'Europe/Bratislava'}):'—';
const METRICS={'weather.temp_min':'Najnižšia teplota','weather.temp_max':'Najvyššia teplota','weather.precip_sum':'Zrážky','weather.snow_sum':'Sneh','weather.wind_gust_max':'Najsilnejší náraz vetra','weather.humidity_max':'Najvyššia vlhkosť','sun.sunrise':'Východ slnka','sun.sunset':'Západ slnka','sun.dusk':'Koniec súmraku','sun.minutes_from_sunset':'Minúty od západu slnka'};

// Line icons drawn here, so the app needs no icon font and no external files.
const CLOUD='M7 18h10a4 4 0 0 0 .6-7.95A6 6 0 0 0 6.2 9.2 4.4 4.4 0 0 0 7 18z';
const ICONS={
 clear:['M12 8a4 4 0 1 0 0 8a4 4 0 1 0 0-8z','M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9L7 7M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1'],
 night:['M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z'],
 cloud:[CLOUD],
 fog:['M7 13h10a3.5 3.5 0 0 0 .5-7A5.5 5.5 0 0 0 6.7 5.4 3.9 3.9 0 0 0 7 13z','M4 17h16M7 21h10'],
 rain:['M7 14h10a4 4 0 0 0 .6-7.95A6 6 0 0 0 6.2 5.2 4.4 4.4 0 0 0 7 14z','M8 17l-1.5 4M13 17l-1.5 4M18 17l-1.5 4'],
 snow:['M7 14h10a4 4 0 0 0 .6-7.95A6 6 0 0 0 6.2 5.2 4.4 4.4 0 0 0 7 14z','M8 18v.01M12 21v.01M16 18v.01M12 17v.01M8 22v.01M16 22v.01'],
 storm:['M7 14h10a4 4 0 0 0 .6-7.95A6 6 0 0 0 6.2 5.2 4.4 4.4 0 0 0 7 14z','M13 15l-3 4h4l-3 4'],
 temperature:['M14 14.8V5a2 2 0 0 0-4 0v9.8a4 4 0 1 0 4 0z','M12 9v8'],
 drop:['M12 3s6 7 6 11.5a6 6 0 0 1-12 0C6 10 12 3 12 3z'],
 wind:['M3 8h11a2.5 2.5 0 1 0-2.4-3.2','M3 12h16a2.5 2.5 0 1 1-2.4 3.2','M3 16h8'],
 flake:['M12 3v18M4.2 7.5l15.6 9M19.8 7.5l-15.6 9'],
 sunrise:['M4 18h16M7 18a5 5 0 0 1 10 0','M12 3v7M9 6l3-3 3 3'],
 sunset:['M4 18h16M7 18a5 5 0 0 1 10 0','M12 3v7M9 7l3 3 3-3'],
 warning:['M12 3L2 20h20z','M12 9v5M12 17v.01']
};
const METRIC_ICON={'weather.temp_min':'temperature','weather.temp_max':'temperature','weather.precip_sum':'drop','weather.snow_sum':'flake','weather.wind_gust_max':'wind','weather.humidity_max':'drop','sun.sunrise':'sunrise','sun.sunset':'sunset','sun.dusk':'night','sun.minutes_from_sunset':'sunset'};
function icon(name,size=18){const root=svg('svg',{viewBox:'0 0 24 24',width:size,height:size,class:'weather-icon','aria-hidden':'true'});(ICONS[name]||ICONS.cloud).forEach(d=>root.append(svg('path',{d,fill:'none',stroke:'currentColor','stroke-width':1.7,'stroke-linecap':'round','stroke-linejoin':'round'})));return root}
// WMO weather codes; the most significant code in the window wins.
function condition(codes){
 const code=Math.max(...codes);
 if(code>=95)return ['storm','Búrka'];if((code>=71&&code<=77)||code===85||code===86)return ['snow','Sneženie'];if(code>=51)return ['rain',code<=57?'Mrholenie':'Dážď'];if(code>=45)return ['fog','Hmla'];if(code===3)return ['cloud','Zamračené'];if(code>=1)return ['cloud','Polooblačno'];return ['clear','Jasno'];
}

function card(title,result){
 const [label,tone]=STATUS[result.status]||[result.status,'neutral'];
 const box=el('section','ticket-card',el('div','ticket-header',text('h3',title),text('span',label,'pill pill-'+tone)));
 box.append(text('p',(MODE[result.mode]||result.mode)+' · získané '+when(result.retrieved_at),result.mode==='SYNTHETIC'?'external-synthetic':'ticket-note'));
 if(NOTE[result.status])box.append(text('p',NOTE[result.status],'ticket-note'));
 const unplaced=result.raw_summary?.ambiguous_context||[];
 if(result.status==='PARTIAL'&&unplaced.length){const areas=[...new Set(unplaced.flatMap(x=>x.areaDesc||[]))].slice(0,4).join(', ');box.append(text('p','Pre toto miesto sa nepriradila žiadna istá výstraha. Niektoré výstrahy nemajú presnú oblasť, preto ich nemožno priradiť'+(areas?' (uvedené: '+areas+')':'')+'.','ticket-note'))}
 return box;
}
function sourceCards(results,at){
 const cards=[];
 [['open_meteo',at?'Počasie pred poruchou':'Počasie (posledné hodiny)','Meteorologické údaje: Open-Meteo, CC BY 4.0. Modelové hodnoty, nie meranie na mieste.'],['shmu_alerts','Výstrahy SHMÚ','Výstrahy: SHMÚ OpenData, CC BY 4.0. Výstraha znamená riziko javu, nie dôkaz, že nastal.'],['astral','Slnko','Astronomické údaje: vypočítané pomocou Astral.']].forEach(([id,title,credit])=>{
  const result=results[id];if(!result)return;
  const box=card(title,result),values=el('dl','external-values');
  const shown=new Set();
  const codes=result.evidence.find(item=>item.kind==='weather.codes');
  if(codes){const list=[].concat(codes.value).map(Number).filter(Number.isFinite);if(list.length){const [name,label]=condition(list);box.append(el('div','external-condition',icon(name,44),el('div','',text('strong',label),text('small','najvýraznejší jav v sledovanom období'))))}}
  // A warning that ended before the data was retrieved must not look current.
  const ended=item=>{const end=Date.parse(item.detail?.expires),now=Date.parse(result.retrieved_at);return result.mode!=='SYNTHETIC'&&!at&&end<now};
  // For a past outage the question is whether the warning was valid at that moment.
  const timing=item=>{if(!at)return ended(item)?' (už skončila)':'';const d=item.detail||{},from=Date.parse(d.onset),to=Date.parse(d.expires),moment=at.getTime();if(!Number.isFinite(from)||!Number.isFinite(to))return ' (platnosť neuvedená)';return moment>=from&&moment<=to?' (platila v čase poruchy)':' (v čase poruchy neplatila)'};
  const dim=item=>at?!timing(item).includes('platila v čase'):ended(item);
  [...result.evidence].sort((a,b)=>dim(a)-dim(b)).forEach(item=>{
   if(item.kind==='warning.active'){const d=item.detail||{},old=dim(item);box.append(el('div','external-warning'+(old?' ended':''),icon('warning',22),el('div','',text('strong',String(item.value)+timing(item)),text('small',[d.areaDesc,d.onset||d.expires?when(d.onset)+' – '+when(d.expires):''].filter(Boolean).join(' · ')))));return}
   if(!METRICS[item.kind]||shown.has(item.kind))return;shown.add(item.kind);
   const value=item.unit==='iso_local'?clock(item.value):String(item.value)+(item.unit&&item.unit!=='min'?' '+item.unit:'');
   values.append(el('dt','',icon(METRIC_ICON[item.kind]),text('span',METRICS[item.kind])),text('dd',value));
  });
  if(values.childElementCount)box.append(values);
  if(result.status!=='AVAILABLE')(result.warnings||[]).slice(0,2).forEach(w=>box.append(text('p',w,'ticket-note external-detail')));
  box.append(text('p',result.mode==='SYNTHETIC'?'Vymyslené údaje na ukážku, nepochádzajú z tohto zdroja.':credit,'ticket-note'));cards.push(box);
 });
 return cards;
}

// ---- External evidence on the investigation result ----
function evidence(root,state_){
 const section=el('section','external-section',text('h2','Externé dôkazy'),text('p','Reálne počasie, slnko a výstrahy pre miesto a čas incidentu. Do výpočtu vstupujú len tam, kde ich znalostná báza používa.','ticket-note'));
 const output=el('div','external-output'),id=state_.id,names=Object.fromEntries((state_.data?.suspects||[]).map(s=>[s.id,s.name]));
 const scenario=node('select');scenario.setAttribute('aria-label','Demo scenár');[['A','Demo A: porucha po západe slnka'],['B','Demo B: dážď a výstraha'],['C','Demo C: zavádzajúce počasie']].forEach(([v,l])=>{const o=node('option',l);o.value=v;scenario.append(o)});
 const run=async(control,body)=>{
  control.disabled=true;output.replaceChildren(text('p','Získavam externé dôkazy, môže to trvať niekoľko sekúnd…','ticket-note'));
  try{const response=await fetch(`/api/incidents/${id}/external-evidence/refresh`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});if(!response.ok)throw Error();show(await response.json())}
  catch(e){output.replaceChildren(text('p','Externé dôkazy sa nepodarilo získať. Vyžadujú bežiaci server a pri živom režime internet.','ticket-message error'))}
  control.disabled=false;
 };
 function show(data){
  output.replaceChildren();
  if(data.mode==='SYNTHETIC')output.append(text('p','SYNTETICKÉ DEMO DÁTA: nejde o skutočné počasie ani skutočné výstrahy.','ticket-message error'));
  const engine=data.engine;let verdict;
  if(!engine||!engine.bound?.length)verdict='Externé dáta sú zobrazené ako kontext; tento typ incidentu ich nevyužíva vo výpočte.';
  else if(!engine.changed)verdict='Externé dáta potvrdili doterajší záver, pravdepodobnosti sa nezmenili.';
  else verdict='Externé dáta zmenili výpočet.';
  const box=el('div','ticket-card ticket-next-step',text('h3','Vplyv na diagnózu'),text('p',verdict));
  if(engine?.changed){(engine.posterior_diff||[]).slice(0,3).forEach(d=>box.append(text('p',(names[d.hypothesis]||d.hypothesis)+': '+Math.round(d.before*100)+' % → '+Math.round(d.after*100)+' %')))}
  if(engine?.report?.dependency_notes?.length)box.append(text('p','Open-Meteo a SHMÚ opisujú tú istú poveternostnú situáciu, nepočítajú sa ako dve nezávislé potvrdenia.','ticket-note'));
  if(data.context?.location_precision==='city_centroid')box.append(text('p','Poloha: stred mesta (nie presná adresa).','ticket-note'));
  output.append(box,el('div','external-grid',...sourceCards(data.results||{})));
 }
 const live=button('Získať externé dôkazy',()=>run(live,{}),'primary'),demo=button('Spustiť demo (offline)',()=>run(demo,{mode:'demo',scenario:scenario.value}));
 section.append(el('div','ticket-row',live,scenario,demo),output);root.append(section);
}

// ---- Map of any place ----
let chosen=null, sequence=0, searchTimer=null, selectedPart='';
const kindName=p=>p.kind==='obec'?(p.population>5000?'mesto / obec':'obec'):p.parent?'mestská alebo miestna časť · '+p.parent:'miestna časť';
const placeLine=p=>[kindName(p),p.district?'okres '+p.district:'',p.region?p.region+' kraj':''].filter(Boolean).join(' · ');
async function getJson(url){const response=await fetch(url);const data=await response.json();if(!response.ok)throw Error(response.status);return data}

// A small slippy map: OpenStreetMap tiles appear immediately, the outline and localities are drawn on top.
const TILE=256;
const toPixels=(lon,lat,z)=>{const size=TILE*2**z,s=Math.sin(lat*Math.PI/180);return [(lon+180)/360*size,(0.5-Math.log((1+s)/(1-s))/(4*Math.PI))*size]};
function tileMap(holder,place){
 const tiles=el('div','map-tiles'),overlay=svg('svg',{class:'map-overlay','aria-hidden':'true'}),warning=text('p','Mapové dlaždice sa nenačítali. Skontrolujte pripojenie na internet.','map-offline');warning.hidden=true;
 const view={lon:place.lon,lat:place.lat,z:place.population>100000?12:place.population>20000?13:place.kind==='obec'?14:15};
 const home={...view};let ring=[],points=[],gear=null,focus=null,loaded=0,failed=0,moved=false;const cache=new Map();
 const stage=el('div','map-stage',tiles,warning);stage.append(overlay);stage.tabIndex=0;stage.setAttribute('role','application');stage.setAttribute('aria-label','Mapa: '+place.name+'. Posúva sa ťahaním, približuje tlačidlami plus a mínus.');
 function draw(){
  const w=stage.clientWidth,h=stage.clientHeight;if(!w)return;
  const [cx,cy]=toPixels(view.lon,view.lat,view.z),left=cx-w/2,top=cy-h/2,count=2**view.z,wanted=new Set();
  for(let x=Math.floor(left/TILE);x<=Math.floor((left+w)/TILE);x++)for(let y=Math.floor(top/TILE);y<=Math.floor((top+h)/TILE);y++){
   if(x<0||y<0||x>=count||y>=count)continue;const key=view.z+'/'+x+'/'+y;wanted.add(key);let img=cache.get(key);
   if(!img){img=node('img');img.alt='';img.draggable=false;img.onload=()=>{loaded++;warning.hidden=true};img.onerror=()=>{failed++;if(!loaded&&failed>2)warning.hidden=false;img.remove();cache.delete(key)};img.src='https://tile.openstreetmap.org/'+key+'.png';cache.set(key,img);tiles.append(img)}
   img.style.transform=`translate(${Math.round(x*TILE-left)}px,${Math.round(y*TILE-top)}px)`;
  }
  cache.forEach((img,key)=>{if(!wanted.has(key)){img.remove();cache.delete(key)}});
  overlay.replaceChildren();overlay.setAttribute('viewBox',`0 0 ${w} ${h}`);
  const at=(lon,lat)=>{const [x,y]=toPixels(lon,lat,view.z);return [x-left,y-top]};
  ring.forEach(line=>overlay.append(svg('path',{d:line.map((p,i)=>{const [x,y]=at(p[0],p[1]);return (i?'L':'M')+x.toFixed(1)+' '+y.toFixed(1)}).join('')+'Z',fill:'#e20074','fill-opacity':.06,stroke:'#e20074','stroke-width':2})));
  if(gear){gear.lines.forEach(line=>overlay.append(svg('path',{d:line.map((p,i)=>{const [x,y]=at(p[0],p[1]);return (i?'L':'M')+x.toFixed(1)+' '+y.toFixed(1)}).join(''),fill:'none',class:'infra-line'})));
   gear.points.forEach(p=>{const [x,y]=at(p.lon,p.lat);if(x<-10||y<-10||x>w+10||y>h+10)return;overlay.append(p.kind==='mast'?svg('path',{d:`M${x} ${y-11}L${x+9} ${y+7}H${x-9}Z`,class:'infra-mast'}):svg('rect',{x:x-5,y:y-5,width:10,height:10,class:'infra-power'}))})}
  const mark=focus||{lon:place.lon,lat:place.lat,name:place.name};
  points.filter(p=>p.name!==mark.name).forEach(p=>{const [x,y]=at(p.lon,p.lat);if(x>0&&y>0&&x<w&&y<h)overlay.append(svg('circle',{cx:x,cy:y,r:4,fill:'#555555',stroke:'#ffffff','stroke-width':1.5}))});
  const [x,y]=at(mark.lon,mark.lat),label=svg('text',{x,y:y-16,'text-anchor':'middle',class:'map-name'},mark.name);overlay.append(svg('circle',{cx:x,cy:y,r:9,fill:'#e20074',stroke:'#ffffff','stroke-width':3}),label);
 }
 const centre=(x,y,z)=>{const size=TILE*2**z;view.lon=x/size*360-180;view.lat=Math.atan(Math.sinh(Math.PI*(1-2*y/size)))*180/Math.PI;view.z=z};
 const pan=(dx,dy)=>{const [x,y]=toPixels(view.lon,view.lat,view.z);centre(x+dx,y+dy,view.z);moved=true;draw()};
 const zoom=step=>{view.z=Math.min(18,Math.max(8,view.z+step));moved=true;draw()};
 const fingers=new Map();let pinch=0;
 stage.onpointerdown=e=>{fingers.set(e.pointerId,[e.clientX,e.clientY]);stage.setPointerCapture(e.pointerId);pinch=0};
 stage.onpointerup=stage.onpointercancel=e=>{fingers.delete(e.pointerId);pinch=0};
 stage.onpointermove=e=>{const from=fingers.get(e.pointerId);if(!from)return;fingers.set(e.pointerId,[e.clientX,e.clientY]);
  if(fingers.size===1){pan(from[0]-e.clientX,from[1]-e.clientY);return}
  const [a,b]=[...fingers.values()],gap=Math.hypot(a[0]-b[0],a[1]-b[1]);if(!pinch)pinch=gap;else if(gap/pinch>1.35){zoom(1);pinch=gap}else if(gap/pinch<.74){zoom(-1);pinch=gap}};
 stage.ondblclick=()=>zoom(1);
 stage.onkeydown=e=>{const step={ArrowLeft:[-80,0],ArrowRight:[80,0],ArrowUp:[0,-80],ArrowDown:[0,80]}[e.key];if(step){e.preventDefault();pan(...step)}else if(e.key==='+')zoom(1);else if(e.key==='-')zoom(-1)};
 const tools=el('div','city-tools');[['+','Priblížiť',()=>zoom(1)],['−','Oddialiť',()=>zoom(-1)],['⟲','Celé miesto',()=>{Object.assign(view,home);focus=null;draw()}]].forEach(([label,aria,go])=>{const b=button(label,go,'');b.setAttribute('aria-label',aria);tools.append(b)});
 const credit=el('p','map-credit');const osm=node('a','© prispievatelia OpenStreetMap');osm.href='https://www.openstreetmap.org/copyright';osm.target='_blank';osm.rel='noopener';credit.append(osm);
 holder.replaceChildren(tools,stage,credit);
 new ResizeObserver(draw).observe(stage);draw();
 return {
  outline(lines){ring=lines;const all=lines.flat();if(all.length&&!moved&&!focus){const lons=all.map(p=>p[0]),lats=all.map(p=>p[1]),box=[Math.min(...lons),Math.min(...lats),Math.max(...lons),Math.max(...lats)];
    // Fit the outline, but never zoom so far out that a village becomes a dot.
    for(let z=16;z>=10;z--){const [x1,y1]=toPixels(box[0],box[3],z),[x2,y2]=toPixels(box[2],box[1],z);if(x2-x1<=stage.clientWidth*.92&&y2-y1<=stage.clientHeight*.92||z===10){Object.assign(view,{lon:(box[0]+box[2])/2,lat:(box[1]+box[3])/2,z:Math.max(z,place.kind==='obec'?11:13)});Object.assign(home,view);break}}}draw()},
  localities(list){points=list;draw()},
  infrastructure(data){gear=data;draw()},
  focus(part){focus=part;if(part){view.lon=part.lon;view.lat=part.lat;view.z=Math.max(view.z,15)}else Object.assign(view,home);draw()}
 };
}

// Optional layer: public map data about masts and power equipment. It never changes a diagnosis.
function infraBox(place,map){
 const box=el('section','ticket-card',text('h3','Stožiare a napájanie v okolí')),out=el('div','external-output');let data=null,shown=false;
 const summary=()=>{const count=kind=>data.points.filter(p=>p.kind===kind).length,nearest=kind=>data.points.find(p=>p.kind===kind),line=(label,kind)=>{const n=nearest(kind);return el('p','',el('span','infra-key '+kind),text('span',label+': '+count(kind)+(n?' · najbližšie '+(n.distance_m/1000).toLocaleString('sk-SK',{maximumFractionDigits:1})+' km':'')))};
  out.replaceChildren(line('Komunikačné stožiare a veže','mast'),line('Trafostanice a transformátory','substation'),el('p','',el('span','infra-key line'),text('span','Úseky elektrických vedení: '+data.lines.length)),
   text('p','Okruh '+data.radius_m/1000+' km od stredu miesta. '+(data.points.length||data.lines.length?'':'Neznamená to, že tu nič nie je. ')+'Verejné mapové údaje © prispievatelia OpenStreetMap: sú neúplné, nehovoria o stave zariadenia ani o tom, čo koho napája, a do diagnózy nevstupujú.','ticket-note'))};
 const toggle=button('Zobraziť na mape',async()=>{
  if(shown){shown=false;map.infrastructure(null);out.replaceChildren();toggle.textContent='Zobraziť na mape';return}
  toggle.disabled=true;
  if(!data){out.replaceChildren(text('p','Sťahujem údaje z OpenStreetMap. Prvýkrát to trvá aj pol minúty, mapu môžete medzitým používať.','ticket-note'));
   try{data=await getJson('/api/places/infrastructure?id='+place.id)}catch(e){out.replaceChildren(text('p','Server s mapovými údajmi teraz neodpovedá. Skúste to o chvíľu znova.','ticket-message error'));toggle.disabled=false;return}}
  shown=true;map.infrastructure(data);summary();toggle.textContent='Skryť z mapy';toggle.disabled=false;
 });
 box.append(el('div','ticket-row',toggle),out);return box;
}

// ---- External evidence on a ticket ----
const gathered=new Map();
const placeTag=/\s*\(miesto (\d+)\)/;
const localInput=value=>{const d=new Date(value);return new Date(d.getTime()-d.getTimezoneOffset()*60000).toISOString().slice(0,16)};
function ticketEvidence(ticket,canWrite,assign){
 const section=el('section','ticket-card external-ticket',text('h3','Externé dôkazy k poruche'));
 const found=(ticket.description||'').match(placeTag);
 if(!found){
  if(!canWrite){section.append(text('p','Ticket nemá priradené miesto.','ticket-note'));return section}
  const search=node('input');search.type='search';search.placeholder='Obec alebo mestská časť';search.setAttribute('aria-label','Miesto poruchy');const list=el('div','ticket-list');let timer;
  search.oninput=()=>{clearTimeout(timer);timer=setTimeout(async()=>{const query=search.value.trim();if(query.length<2){list.replaceChildren();return}
   try{const places_=await getJson('/api/places?q='+encodeURIComponent(query));if(search.value.trim()!==query)return;list.replaceChildren(...places_.slice(0,6).map(p=>{const b=button(p.name+' · '+(p.district?'okres '+p.district:p.region),()=>assign(b,p),'chip');return b}))}catch(e){list.replaceChildren(text('p','Vyhľadávanie teraz nefunguje.','ticket-note'))}},180)};
  section.append(text('p','Najprv priraďte miesto. Potom k tomu miestu a času zistíte počasie, slnko a výstrahy SHMÚ.','ticket-note'),search,list);return section;
 }
 const identifier=found[1],saved=gathered.get(ticket.id),start=node('input');start.type='datetime-local';start.value=saved?.start||localInput(ticket.created_at||Date.now());start.max=localInput(Date.now());start.setAttribute('aria-label','Začiatok poruchy');
 const out=el('div','external-output');
 const show=entry=>{const at=new Date(entry.start);out.replaceChildren(text('p','Pre poruchu od '+when(at)+' (24 hodín pred začiatkom). Údaje sa k ticketu neukladajú a ticket nemenia ani neuzatvárajú.','ticket-note'),el('div','external-grid',...sourceCards(entry.results,at)))};
 const get_=button('Získať externé dôkazy',async()=>{
  if(!start.value){out.replaceChildren(text('p','Zadajte začiatok poruchy.','ticket-message error'));return}
  get_.disabled=true;out.replaceChildren(text('p','Získavam externé dôkazy, môže to trvať niekoľko sekúnd…','ticket-note'));const asked=start.value;
  try{const results=await getJson('/api/places/weather?id='+identifier+'&start='+encodeURIComponent(asked));const entry={start:asked,results};gathered.set(ticket.id,entry);show(entry)}
  catch(e){out.replaceChildren(text('p',e.message==='400'?'Začiatok poruchy musí byť v minulosti.':'Externé dôkazy sa nepodarilo získať.','ticket-message error'))}
  get_.disabled=false;
 },'secondary');
 const onMap=button('Otvoriť miesto na mape',async()=>{try{const place=await getJson('/api/places/detail?id='+identifier);openScreen();openPlace(place)}catch(e){out.replaceChildren(text('p','Miesto sa nepodarilo otvoriť.','ticket-message error'))}},'plain');
 const field_=el('label','ticket-field',text('span','Začiatok poruchy'),start,text('small','Predvyplnený je čas zapísania ticketu. Ak porucha začala skôr, upravte ho.'));
 section.append(field_,el('div','ticket-row',get_,onMap),out);if(saved)show(saved);return section;
}

function ticketBox(place){
 const box=el('section','ticket-card',text('h3','Poruchy na tomto mieste')),listing=el('div','ticket-list');
 const headers=()=>({'X-User':'samko','X-Role':$('ticket-role').value,'X-Project':'demo'}),tag='(miesto '+place.id+')';
 const load=async()=>{
  try{const response=await fetch('/api/tickets',{headers:headers()});if(!response.ok)throw Error();const here=(await response.json()).filter(t=>(t.description||'').includes(tag));
   listing.replaceChildren(...(here.length?here.reverse().map(t=>button('#'+t.id+' '+t.title+(t.status==='CLOSED'?' · uzavretý':''),()=>window.DrTickets.openTicket(t.id),'ticket-card ticket-item')):[text('p','Zatiaľ žiadny ticket pre toto miesto.','ticket-note')]))}
  catch(e){listing.replaceChildren(text('p','Tickety potrebujú bežiaci server.','ticket-note'))}
 };
 const where=(selectedPart?selectedPart+', ':'')+place.name;
 const title=node('input');title.value='Výpadok internetu, '+where;title.maxLength=300;title.setAttribute('aria-label','Názov poruchy');
 const detail=node('textarea');detail.rows=2;detail.placeholder='Ulica, od kedy, koľko zákazníkov';detail.setAttribute('aria-label','Podrobnosti poruchy');
 const send=node('button','Zapísať poruchu','primary');send.type='submit';
 const message=node('p',undefined,'ticket-message error');message.setAttribute('role','alert');
 const form=el('form','ticket-form',title,detail,el('div','ticket-row',send),message);
 form.onsubmit=async e=>{e.preventDefault();message.textContent='';if(!title.value.trim()){message.textContent='Napíšte názov poruchy.';return}send.disabled=true;
  const description=['Miesto: '+[where,place.district?'okres '+place.district:'',place.region?place.region+' kraj':''].filter(Boolean).join(', ')+' '+tag,detail.value.trim()].filter(Boolean).join('\n');
  try{const response=await fetch('/api/tickets',{method:'POST',headers:{...headers(),'Content-Type':'application/json'},body:JSON.stringify({title:title.value.trim(),description})});
   if(!response.ok)throw Error(response.status===403?'Na zapísanie poruchy nemáte oprávnenie.':'Poruchu sa nepodarilo zapísať.');
   const made=await response.json();window.DrTickets.openTicket(made.id)}
  catch(error){message.textContent=error.message;send.disabled=false}};
 box.append(listing,form);load();return box;
}

async function openPlace(place,part=''){
 const n=++sequence;chosen=place;selectedPart=part;
 const root=$('places-detail');$('places-results').replaceChildren();$('places-search').value=place.name;
 const holder=el('div','place-canvas');
 const parts=el('div','ticket-chips'),conditions=el('div','ticket-side',text('p','Zisťujem aktuálne počasie a výstrahy…','ticket-note')),tickets=el('div','',ticketBox(place));
 root.replaceChildren(el('div','',text('h2',(part?part+' · ':'')+place.name),text('p',placeLine(place)+(place.population?' · '+place.population.toLocaleString('sk-SK')+' obyvateľov':''),'ticket-note')),
  el('div','ticket-layout place-layout',el('div','ticket-main',el('section','ticket-card place-map',holder,text('p','Zoznam obcí a častí: GeoNames (CC BY 4.0). Presné miesto poruchy mapa neurčuje.','ticket-note')),el('section','ticket-card',text('h3','Časti a okolie'),parts),tickets),conditions));
 const map=tileMap(holder,place);
 tickets.before(infraBox(place,map));
 getJson('/api/places/weather?id='+place.id).then(results=>{if(n===sequence)conditions.replaceChildren(...sourceCards(results))}).catch(()=>{if(n===sequence)conditions.replaceChildren(el('section','ticket-card',text('p','Počasie a výstrahy sú teraz nedostupné.')))});
 getJson('/api/places/boundary?id='+place.id).then(data=>{if(n===sequence)map.outline(data.boundary)}).catch(()=>{});
 getJson('/api/places/parts?id='+place.id).then(list=>{if(n!==sequence)return;map.localities(list);
  parts.replaceChildren(...(list.length?list.map(p=>{const b=button(p.name,()=>{selectedPart=selectedPart===p.name?'':p.name;map.focus(selectedPart?p:null);tickets.replaceChildren(ticketBox(place));parts.querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',String(x.textContent===selectedPart)))},'chip');b.setAttribute('aria-pressed',String(p.name===selectedPart));return b}):[text('p','V zozname nie sú pre toto miesto uvedené menšie časti.','ticket-note')]));
 }).catch(()=>{});
}

$('places-search').oninput=()=>{
 clearTimeout(searchTimer);const query=$('places-search').value.trim(),results=$('places-results');
 searchTimer=setTimeout(async()=>{
  if(query.length<2){results.replaceChildren();return}
  try{const found=await getJson('/api/places?q='+encodeURIComponent(query));if($('places-search').value.trim()!==query)return;
   results.replaceChildren(...(found.length?found.map(p=>button(undefined,()=>openPlace(p),'ticket-card ticket-item')).map((b,i)=>{b.append(el('span','ticket-item-main',text('strong',found[i].name),text('span',placeLine(found[i]),'ticket-next')));return b}):[text('p','Také miesto v zozname nie je.','ticket-note')]))}
  catch(e){results.replaceChildren(text('p','Vyhľadávanie potrebuje bežiaci server.','ticket-note'))}
 },180);
};
$('places-form').onsubmit=e=>{e.preventDefault();$('places-results').querySelector('button')?.click()};
const openScreen=()=>{showScreen('places-screen');$('nav-places').setAttribute('aria-current','page');$('places-search').focus()};
$('nav-places').onclick=openScreen;$('map-search').onclick=openScreen;
window.DrPlaces={evidence,ticketEvidence};
})();
