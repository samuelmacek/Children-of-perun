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
 const box=el('section','ticket-card conditions-card',el('div','ticket-header',text('h3',title),text('span',label,'pill pill-'+tone)));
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
  control.disabled=true;output.replaceChildren(text('p','Získavam externé dôkazy, môže to trvať niekoľko sekúnd…','ticket-note is-loading'));
  try{const response=await fetch(`/api/incidents/${id}/external-evidence/refresh`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});if(!response.ok)throw Error();show(await response.json())}
  catch(e){output.replaceChildren(text('p','Externé dôkazy sa nepodarilo získať. Vyžadujú bežiaci server a pri živom režime internet.','ticket-message error'))}
  control.disabled=false;
 };
 function show(data){
  output.replaceChildren();
  if(data.mode==='SYNTHETIC')output.append(text('p','SYNTETICKÉ DEMO DÁTA: nejde o skutočné počasie ani skutočné výstrahy.','ticket-message error'));
  const engine=data.engine;let verdict;
  if(!engine||!engine.bound?.length)verdict='Externé dáta záver nezmenili a nevstúpili do výpočtu; zobrazujú sa ako kontext.';
  else if(!engine.changed)verdict='Externé dáta záver nezmenili.';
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
// Official boundaries of municipalities, districts and regions: WMS of UGKK SR (ZBGIS), CC BY 4.0.
const BORDERS='https://zbgisws.skgeodesy.sk/zbgis_administrativne_hranice_wms_featureinfo/service.svc/get';
const borderUrl=(level,x,y)=>{const world=40075016.685578488,side=world/2**level,box=[-world/2+x*side,world/2-(y+1)*side,-world/2+(x+1)*side,world/2-y*side].join(',');
 // The service draws municipalities only from zoom 12 and districts from zoom 9.
 return BORDERS+'?service=WMS&version=1.1.1&request=GetMap&layers='+(level>=12?'0,1,2':level>=9?'1,2':'2')+'&styles=&srs=EPSG:3857&bbox='+box+'&width=256&height=256&format=image/png&transparent=true'};
// Our own layer: places with unresolved tickets, taken from the ticket server.
async function openProblems(){
 const response=await fetch('/api/tickets',{headers:{'X-User':'samko','X-Role':$('ticket-role').value,'X-Project':'demo'}});if(!response.ok)return [];
 const counts=new Map();(await response.json()).forEach(item=>{const found=(item.description||'').match(/\(miesto (\d+)\)/);if(found&&!['CLOSED','CANCELLED','ARCHIVED'].includes(item.status))counts.set(found[1],(counts.get(found[1])||0)+1)});
 return Promise.all([...counts].map(async([id,count])=>({count,place:await getJson('/api/places/detail?id='+id)})));
}
// Loaded once: everything outside this outline is painted white.
let outlineSK=null;
const countryOutline=()=>outlineSK||(outlineSK=getJson('/api/places/country').then(d=>d.rings).catch(()=>{outlineSK=null;return []}));
// Nationwide network layers drawn on a canvas, because there are thousands of items.
const NETWORK=[['powerlines','Elektrické vedenia'],['substations','Trafostanice'],['masts','Komunikačné stožiare a veže']];
const lineStyle=kv=>kv>=400?['#8f004a',2.6]:kv>=220?['#e20074',2.2]:kv>=110?['#555555',1.6]:['#8c8c8c',1];
function paintNetwork(canvas,net,view,w,h){
 const ratio=window.devicePixelRatio||1;if(canvas.width!==Math.round(w*ratio)||canvas.height!==Math.round(h*ratio)){canvas.width=Math.round(w*ratio);canvas.height=Math.round(h*ratio)}
 const pen=canvas.getContext('2d');pen.setTransform(ratio,0,0,ratio,0,0);pen.clearRect(0,0,w,h);
 const [cx,cy]=toPixels(view.lon,view.lat,view.z),at=(lon,lat)=>{const [x,y]=toPixels(lon,lat,view.z);return [x-cx+w/2,y-cy+h/2]};
 if(net.powerlines)net.powerlines.forEach(item=>{if(view.z<9&&!(item.kv>=110))return;const [color,width]=lineStyle(item.kv);pen.strokeStyle=color;pen.lineWidth=width;pen.beginPath();item.line.forEach((p,i)=>{const [x,y]=at(p[0],p[1]);i?pen.lineTo(x,y):pen.moveTo(x,y)});pen.stroke()});
 const dots=(items,draw_)=>items?.forEach(p=>{const [x,y]=at(p.lon,p.lat);if(x>-8&&y>-8&&x<w+8&&y<h+8)draw_(x,y)});
 const size=view.z<9?2.5:view.z<12?4:6;
 pen.fillStyle='#8f004a';dots(net.substations,(x,y)=>pen.fillRect(x-size/1.4,y-size/1.4,size*1.4,size*1.4));
 pen.fillStyle='#242424';pen.strokeStyle='#ffffff';pen.lineWidth=1;dots(net.masts,(x,y)=>{pen.beginPath();pen.moveTo(x,y-size*1.5);pen.lineTo(x+size,y+size*.8);pen.lineTo(x-size,y+size*.8);pen.closePath();pen.fill();pen.stroke()});
}
function tileMap(holder,place){
 const canvas=node('canvas',undefined,'map-network');let net=null;
 let abroad=[];
 const tiles=el('div','map-tiles'),lines=el('div','map-tiles map-borders'),overlay=svg('svg',{class:'map-overlay','aria-hidden':'true'}),warning=text('p','','map-offline');warning.hidden=true;
 let tilesDown=false,bordersDown=false,borderFailed=0;
 const updateWarning=()=>{warning.textContent=tilesDown&&bordersDown?'Mapové dlaždice ani hranice ZBGIS sa nenačítali. Zobrazujeme schematickú mapu bez podkladu a hraníc.':bordersDown?'Hranice ZBGIS sa nenačítali. Administratívne hranice nie sú zobrazené.':tilesDown?'Mapové dlaždice sa nenačítali. Zobrazujeme schematickú mapu bez podkladu.':'';warning.hidden=!tilesDown&&!bordersDown};
 const view={lon:place.lon,lat:place.lat,z:place.population>100000?12:place.population>20000?13:place.kind==='obec'?14:15};
 const home={...view};let ring=[],points=[],gear=null,focus=null,loaded=0,failed=0,moved=false;const cache=new Map();let onView=null,onPick=null,onMast=null,targets=[],hooks=[];
 const stage=el('div','map-stage',tiles,lines,warning);stage.append(overlay);stage.append(canvas);stage.classList.add('own');countryOutline().then(rings=>{abroad=rings;draw()});let problems=[];
 openProblems().then(list=>{problems=list;draw()}).catch(()=>{});stage.tabIndex=0;stage.setAttribute('role','application');stage.setAttribute('aria-label','Mapa: '+place.name+'. Posúva sa ťahaním, približuje tlačidlami plus a mínus.');
 let frame=0;
 // One redraw per frame; the timer covers hidden panes, where animation frames do not run.
 const queue=()=>{if(frame)return;let done=false;const run=()=>{if(done)return;done=true;frame=0;draw()};frame=1;requestAnimationFrame(run);setTimeout(run,50)};
 let pendingFit=null;
 function applyFit(){const box=pendingFit;pendingFit=null;const [x1,y1]=toPixels(box[0],box[3],8),[x2,y2]=toPixels(box[2],box[1],8);view.z=8+Math.log2(Math.min(stage.clientWidth/(x2-x1),stage.clientHeight/(y2-y1)));view.lon=(box[0]+box[2])/2;view.lat=(box[1]+box[3])/2;Object.assign(home,view)}
 function draw(){
  const w=stage.clientWidth,h=stage.clientHeight;if(!w||!h)return;
  if(pendingFit)applyFit();
  const [cx,cy]=toPixels(view.lon,view.lat,view.z),left=cx-w/2,top=cy-h/2,level=Math.round(view.z),side=TILE*2**(view.z-level),count=2**level,wanted=new Set();
  for(let x=Math.floor(left/side);x<=Math.floor((left+w)/side);x++)for(let y=Math.floor(top/side);y<=Math.floor((top+h)/side);y++){
   if(x<0||y<0||x>=count||y>=count)continue;const key=level+'/'+x+'/'+y;wanted.add(key);let img=cache.get(key);
   if(!img){img=node('img');img.alt='';img.draggable=false;img.dataset.tile=key;img.onload=()=>{loaded++;tilesDown=false;updateWarning();img.dataset.ready='1';queue()};img.onerror=()=>{failed++;if(!loaded&&failed>2){tilesDown=true;updateWarning();stage.classList.remove('tiles-loading')}img.remove();cache.delete(key)};img.src='https://tile.openstreetmap.org/'+key+'.png';cache.set(key,img);tiles.append(img);
    const line=node('img');line.alt='';line.draggable=false;line.onload=()=>{borderFailed=0;bordersDown=false;updateWarning()};line.onerror=()=>{borderFailed++;if(borderFailed>2)bordersDown=true;updateWarning();line.remove()};line.src=borderUrl(level,x,y);img.edge=line;lines.append(line)}
  }
  const pending=[...wanted].some(key=>!cache.get(key)?.dataset.ready);
  cache.forEach((img,key)=>{
   if(!wanted.has(key)&&(!pending||!img.dataset.ready||cache.size>90)){img.remove();img.edge.remove();cache.delete(key);return}
   const [l,x,y]=key.split('/').map(Number),size=TILE*2**(view.z-l),move=`translate(${Math.floor(x*size-left)}px,${Math.floor(y*size-top)}px)`;
   for(const part of [img,img.edge]){part.style.transform=move;part.style.width=part.style.height=Math.ceil(size)+'px';part.style.zIndex=wanted.has(key)?'1':'0'}
   img.edge.style.display=wanted.has(key)?'':'none';
  });
  stage.classList.toggle('tiles-loading',pending&&!loaded&&failed<=2);
  paintNetwork(canvas,net||{},view,w,h);
  overlay.replaceChildren();overlay.setAttribute('viewBox',`0 0 ${w} ${h}`);
  const at=(lon,lat)=>{const [x,y]=toPixels(lon,lat,view.z);return [x-left,y-top]};
  if(abroad.length)overlay.append(svg('path',{d:`M-9 -9H${w+9}V${h+9}H-9Z`+abroad.map(line_=>line_.map((p,i)=>{const [x,y]=at(p[0],p[1]);return (i?'L':'M')+x.toFixed(1)+' '+y.toFixed(1)}).join('')+'Z').join(''),fill:'#ffffff','fill-rule':'evenodd'}),
   ...abroad.map(line_=>svg('path',{d:line_.map((p,i)=>{const [x,y]=at(p[0],p[1]);return (i?'L':'M')+x.toFixed(1)+' '+y.toFixed(1)}).join('')+'Z',class:'map-frontier'})));
  ring.forEach(line=>overlay.append(svg('path',{d:line.map((p,i)=>{const [x,y]=at(p[0],p[1]);return (i?'L':'M')+x.toFixed(1)+' '+y.toFixed(1)}).join('')+'Z',fill:'#e20074','fill-opacity':.06,stroke:'#e20074','stroke-width':2})));
  if(gear){gear.lines.forEach(line=>overlay.append(svg('path',{d:line.map((p,i)=>{const [x,y]=at(p[0],p[1]);return (i?'L':'M')+x.toFixed(1)+' '+y.toFixed(1)}).join(''),fill:'none',class:'infra-line'})));
   gear.points.forEach(p=>{const [x,y]=at(p.lon,p.lat);if(x<-10||y<-10||x>w+10||y>h+10)return;overlay.append(p.kind==='mast'?svg('path',{d:`M${x} ${y-11}L${x+9} ${y+7}H${x-9}Z`,class:'infra-mast'}):svg('rect',{x:x-5,y:y-5,width:10,height:10,class:'infra-power'}))})}
  if(!place.overview)targets=[];
  if(place.route){
   // The route overlay draws every node; a default centre pin would be noise.
  }else if(place.overview){
   // Largest places first; a name is skipped when it would cover one already drawn.
   const used=[];targets=[];
   points.forEach(p=>{const [x,y]=at(p.lon,p.lat);if(x<0||y<0||x>w||y>h)return;const half=p.name.length*3.6+6,box_=[x-half,y-24,x+half,y+6];
    if(used.some(u=>box_[0]<u[2]&&box_[2]>u[0]&&box_[1]<u[3]&&box_[3]>u[1]))return;used.push(box_);targets.push({x,y,place:p});
    overlay.append(svg('circle',{cx:x,cy:y,r:5,fill:'#e20074',stroke:'#ffffff','stroke-width':2}),svg('text',{x,y:y-10,'text-anchor':'middle',class:'map-town'},p.name))});
   if(onView){const unproject=(px,py)=>{const size=TILE*2**view.z;return [(left+px)/size*360-180,Math.atan(Math.sinh(Math.PI*(1-2*(top+py)/size)))*180/Math.PI]},[west,north]=unproject(0,0),[east,south]=unproject(w,h);onView([west,south,east,north],view.z)}
  }else{
   const mark=focus||{lon:place.lon,lat:place.lat,name:place.name};
   points.filter(p=>p.name!==mark.name).forEach(p=>{const [x,y]=at(p.lon,p.lat);if(x>0&&y>0&&x<w&&y<h)overlay.append(svg('circle',{cx:x,cy:y,r:4,fill:'#555555',stroke:'#ffffff','stroke-width':1.5}))});
   const [x,y]=at(mark.lon,mark.lat),label=svg('text',{x,y:y-16,'text-anchor':'middle',class:'map-name'},mark.name);overlay.append(svg('circle',{cx:x,cy:y,r:9,fill:'#e20074',stroke:'#ffffff','stroke-width':3}),label);
  }
  {const [mx,my]=toPixels(view.lon,view.lat,view.z);problems.forEach(item=>{const [px,py]=toPixels(item.place.lon,item.place.lat,view.z),x=px-mx+w/2,y=py-my+h/2;if(x<0||y<0||x>w||y>h)return;
   const own=!place.overview&&item.place.id===place.id,cy=own?y+24:y;targets.unshift({x,y:cy+9,place:item.place});
   overlay.append(svg('circle',{cx:x,cy,r:15,class:'map-problem'}),svg('text',{x,y:cy+5,'text-anchor':'middle',class:'map-problem-count'},String(item.count)))})}
  hooks.forEach(fn=>fn(overlay,at,w,h,view));
 }
 const centre=(x,y,z)=>{const size=TILE*2**z;view.lon=x/size*360-180;view.lat=Math.atan(Math.sinh(Math.PI*(1-2*y/size)))*180/Math.PI;view.z=z};
 const pan=(dx,dy)=>{const [x,y]=toPixels(view.lon,view.lat,view.z);centre(x+dx,y+dy,view.z);moved=true;queue()};
 // Zoom keeps the point under the cursor in place.
 const zoom=(step,at)=>{const z=Math.min(18,Math.max(6,view.z+step));if(z===view.z)return;
  if(at){const dx=at[0]-stage.clientWidth/2,dy=at[1]-stage.clientHeight/2,[x,y]=toPixels(view.lon,view.lat,view.z),k=2**(z-view.z);centre((x+dx)*k-dx,(y+dy)*k-dy,z)}else view.z=z;
  moved=true;queue()};
 const local=e=>{const r=stage.getBoundingClientRect();return [e.clientX-r.left,e.clientY-r.top]};
 stage.addEventListener('wheel',e=>{e.preventDefault();zoom(Math.max(-.6,Math.min(.6,-e.deltaY*(e.deltaMode===1?.12:.004))),local(e))},{passive:false});
 let pressed=null;
 const fingers=new Map();let pinch=0;
 stage.onpointerdown=e=>{fingers.set(e.pointerId,[e.clientX,e.clientY]);stage.setPointerCapture(e.pointerId);pinch=0;pressed=fingers.size===1?[e.clientX,e.clientY]:null};
 stage.onpointercancel=e=>{fingers.delete(e.pointerId);pinch=0;pressed=null};
 stage.onpointerup=e=>{fingers.delete(e.pointerId);pinch=0;
  // A tap (not a drag) near a marker opens that place.
  if(!pressed||Math.hypot(e.clientX-pressed[0],e.clientY-pressed[1])>6)return;const [x,y]=local(e);
  if(onMast&&net?.masts?.length){const [cx,cy]=toPixels(view.lon,view.lat,view.z);let nearest=null,dist=16;net.masts.forEach(p=>{const [px,py]=toPixels(p.lon,p.lat,view.z),d=Math.hypot(px-cx+stage.clientWidth/2-x,py-cy+stage.clientHeight/2-y);if(d<dist){nearest=p;dist=d}});if(nearest){onMast(nearest);return}}
  if(!onPick)return;
  const near=targets.map(t_=>[Math.hypot(t_.x-x,t_.y-9-y),t_]).sort((a,b)=>a[0]-b[0])[0];if(near&&near[0]<26){onPick(near[1].place);return}
  if(view.z<11)return;
  const size=TILE*2**view.z,[cx,cy]=toPixels(view.lon,view.lat,view.z),px=cx-stage.clientWidth/2+x,py=cy-stage.clientHeight/2+y,lon=px/size*360-180,lat=Math.atan(Math.sinh(Math.PI*(1-2*py/size)))*180/Math.PI,k=Math.cos(lat*Math.PI/180);
  getJson('/api/places/view?box='+[lon-.06,lat-.04,lon+.06,lat+.04].map(v=>v.toFixed(4)).join(',')+'&all=1').then(list=>{const best=list.map(p=>[Math.hypot((p.lon-lon)*k,p.lat-lat),p]).sort((a,b)=>a[0]-b[0])[0];if(best)onPick(best[1])}).catch(()=>{})};
 stage.onpointermove=e=>{const from=fingers.get(e.pointerId);if(!from)return;fingers.set(e.pointerId,[e.clientX,e.clientY]);
  if(fingers.size===1){pan(from[0]-e.clientX,from[1]-e.clientY);return}
  const [a,b]=[...fingers.values()],gap=Math.hypot(a[0]-b[0],a[1]-b[1]);if(!pinch)pinch=gap;else if(gap/pinch>1.35){zoom(1);pinch=gap}else if(gap/pinch<.74){zoom(-1);pinch=gap}};
 stage.ondblclick=e=>zoom(1,local(e));
 stage.onkeydown=e=>{const step={ArrowLeft:[-80,0],ArrowRight:[80,0],ArrowUp:[0,-80],ArrowDown:[0,80]}[e.key];if(step){e.preventDefault();pan(...step)}else if(e.key==='+')zoom(1);else if(e.key==='-')zoom(-1)};
 const tools=el('div','city-tools');[['+','Priblížiť',()=>zoom(1)],['−','Oddialiť',()=>zoom(-1)],['⟲',place.overview?'Celé Slovensko':'Celé miesto',()=>{Object.assign(view,home);focus=null;draw()}]].forEach(([label,aria,go])=>{const b=button(label,go,'');b.setAttribute('aria-label',aria);tools.append(b)});
 const credit=el('p','map-credit');const osm=node('a','© prispievatelia OpenStreetMap');osm.href='https://www.openstreetmap.org/copyright';osm.target='_blank';osm.rel='noopener';credit.append(osm);
 const borders=el('a');borders.textContent='Hranice © ÚGKK SR, ZBGIS (CC BY 4.0)';borders.href='https://www.geoportal.sk';borders.target='_blank';borders.rel='noopener';credit.append(text('span',' · '),borders);
 const toggle=button('▦',()=>{lines.hidden=!lines.hidden;toggle.setAttribute('aria-pressed',String(!lines.hidden))},'');toggle.setAttribute('aria-label','Hranice obcí, okresov a krajov');toggle.setAttribute('aria-pressed','true');toggle.title='Hranice';tools.append(toggle);
 const style_=button('◐',()=>{const own=stage.classList.toggle('own');style_.setAttribute('aria-pressed',String(own))},'');style_.setAttribute('aria-label','Naša mapa: potlačený podklad');style_.setAttribute('aria-pressed','true');style_.title='Naša mapa / podrobná mapa';tools.append(style_);
 const legend=el('p','map-legend',el('span','map-legend-dot'),text('span','Číslo označuje otvorené tickety v obci.'));
 holder.replaceChildren(tools,stage,credit,legend);
 new ResizeObserver(draw).observe(stage);draw();
 return {
  outline(lines){ring=lines;const all=lines.flat();if(all.length&&!moved&&!focus){const lons=all.map(p=>p[0]),lats=all.map(p=>p[1]),box=[Math.min(...lons),Math.min(...lats),Math.max(...lons),Math.max(...lats)];
    // Fit the outline, but never zoom so far out that a village becomes a dot.
    for(let z=16;z>=10;z--){const [x1,y1]=toPixels(box[0],box[3],z),[x2,y2]=toPixels(box[2],box[1],z);if(x2-x1<=stage.clientWidth*.92&&y2-y1<=stage.clientHeight*.92||z===10){Object.assign(view,{lon:(box[0]+box[2])/2,lat:(box[1]+box[3])/2,z:Math.max(z,place.kind==='obec'?11:13)});Object.assign(home,view);break}}}draw()},
  localities(list){points=list;draw()},
  network(layers){net=layers;draw()},
  watchMasts(handler){onMast=handler},
  // Fit a lon/lat box to the current size of the map.
  // A map that is not laid out yet has no size; the box is applied on first draw.
  fit(box){pendingFit=box;draw()},
  watch(view_,pick){onView=view_;onPick=pick;draw()},
  infrastructure(data){gear=data;draw()},
  focus(part){focus=part;if(part){view.lon=part.lon;view.lat=part.lat;view.z=Math.max(view.z,15)}else Object.assign(view,home);draw()},
  addOverlay(fn){hooks.push(fn);draw()},
  clearOverlays(){hooks=[];draw()},
  refresh(){draw()}
 };
}
window.DrMap={tileMap};

// Optional layer: public map data about masts and power equipment. It never changes a diagnosis.
function infraBox(place,map){
 const box=el('section','ticket-card',text('h3','Stožiare a napájanie v okolí')),out=el('div','external-output');let data=null,shown=false;
 const summary=()=>{const count=kind=>data.points.filter(p=>p.kind===kind).length,nearest=kind=>data.points.find(p=>p.kind===kind),line=(label,kind)=>{const n=nearest(kind);return el('p','',el('span','infra-key '+kind),text('span',label+': '+count(kind)+(n?' · najbližšie '+(n.distance_m/1000).toLocaleString('sk-SK',{maximumFractionDigits:1})+' km':'')))};
  out.replaceChildren(line('Komunikačné stožiare a veže','mast'),line('Trafostanice a transformátory','substation'),el('p','',el('span','infra-key line'),text('span','Úseky elektrických vedení: '+data.lines.length)),
   text('p','Okruh '+data.radius_m/1000+' km od stredu miesta. '+(data.points.length||data.lines.length?'':'Neznamená to, že tu nič nie je. ')+'Verejné mapové údaje © prispievatelia OpenStreetMap: sú neúplné, nehovoria o stave zariadenia ani o tom, čo koho napája, a do diagnózy nevstupujú.','ticket-note'))};
 const toggle=button('Zobraziť na mape',async()=>{
  if(shown){shown=false;map.infrastructure(null);out.replaceChildren();toggle.textContent='Zobraziť na mape';return}
  toggle.disabled=true;
  if(!data){out.replaceChildren(text('p','Sťahujem údaje z OpenStreetMap. Prvýkrát to trvá aj pol minúty, mapu môžete medzitým používať.','ticket-note is-loading'));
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
  search.oninput=()=>{clearTimeout(timer);const query=search.value.trim();list.replaceChildren();if(query.length<2)return;list.replaceChildren(text('p','Hľadám miesto…','ticket-note is-loading'));timer=setTimeout(async()=>{
   try{const places_=await getJson('/api/places?q='+encodeURIComponent(query));if(search.value.trim()!==query)return;list.replaceChildren(...(places_.length?places_.slice(0,6).map(p=>{const b=button(p.name+' · '+(p.district?'okres '+p.district:p.region),()=>assign(b,p),'chip');return b}):[text('p','Miesto sa nenašlo. Skúste iný názov.','ticket-note')]))}catch(e){if(search.value.trim()===query)list.replaceChildren(text('p','Vyhľadávanie teraz nefunguje. Skúste to znova.','ticket-note'))}},180)};
  section.append(text('p','Najprv priraďte miesto. Potom k tomu miestu a času zistíte počasie, slnko a výstrahy SHMÚ.','ticket-note'),search,list);return section;
 }
 const identifier=found[1],saved=gathered.get(ticket.id),start=node('input');start.type='datetime-local';start.value=saved?.start||localInput(ticket.created_at||Date.now());start.max=localInput(Date.now());start.setAttribute('aria-label','Začiatok poruchy');
 const out=el('div','external-output');
 const show=entry=>{const at=new Date(entry.start);out.replaceChildren(text('p','Pre poruchu od '+when(at)+' (24 hodín pred začiatkom). Údaje sa k ticketu neukladajú a ticket nemenia ani neuzatvárajú.','ticket-note'),el('div','external-grid',...sourceCards(entry.results,at)))};
 const get_=button('Získať externé dôkazy',async()=>{
  if(!start.value){out.replaceChildren(text('p','Zadajte začiatok poruchy.','ticket-message error'));return}
  get_.disabled=true;out.replaceChildren(text('p','Získavam externé dôkazy, môže to trvať niekoľko sekúnd…','ticket-note is-loading'));const asked=start.value;
  try{const results=await getJson('/api/places/weather?id='+identifier+'&start='+encodeURIComponent(asked));const entry={start:asked,results};gathered.set(ticket.id,entry);show(entry)}
  catch(e){out.replaceChildren(text('p',e.message==='400'?'Začiatok poruchy musí byť v minulosti.':'Externé dôkazy sa nepodarilo získať.','ticket-message error'))}
  get_.disabled=false;
 },'secondary');
 const onMap=button('Otvoriť miesto na mape',async()=>{try{const place=await getJson('/api/places/detail?id='+identifier);openScreen();openPlace(place)}catch(e){out.replaceChildren(text('p','Miesto sa nepodarilo otvoriť.','ticket-message error'))}},'plain');
 const field_=el('label','ticket-field',text('span','Začiatok poruchy'),start,text('small','Predvyplnený je čas zapísania ticketu. Ak porucha začala skôr, upravte ho.'));
 const nearby=el('div','ticket-nearby'),nearbyOutput=el('div','external-output');let infraLoaded=false;
 const showNearby=button('Zobraziť infraštruktúru v okolí',async()=>{
  if(infraLoaded){nearbyOutput.replaceChildren();infraLoaded=false;showNearby.textContent='Zobraziť infraštruktúru v okolí';return}
  showNearby.disabled=true;nearbyOutput.replaceChildren(text('p','Načítavam mapové údaje…','ticket-note is-loading'));
  try{const data=await getJson('/api/places/infrastructure?id='+identifier);const points=data.points||[],lines=data.lines||[];
   const summary=(label,kind)=>{const found=points.filter(p=>p.kind===kind),nearest=found[0];return text('p',label+': '+found.length+(nearest?' · najbližšie '+(nearest.distance_m/1000).toLocaleString('sk-SK',{maximumFractionDigits:1})+' km':''))};
   nearbyOutput.replaceChildren(text('h4','Infraštruktúra v okolí'),summary('Komunikačné stožiare a veže','mast'),summary('Trafostanice a transformátory','substation'),text('p','Úseky elektrických vedení: '+lines.length),text('p','Okruh '+data.radius_m/1000+' km od stredu priradeného miesta · mapové údaje získané '+when(data.fetched_at)+'.','ticket-note'),text('p','Zdroj: OpenStreetMap. Údaje môžu byť neúplné; blízkosť neznamená napojenie ani príčinu poruchy. Tieto údaje nevstupujú do diagnózy.','ticket-note'));infraLoaded=true;showNearby.textContent='Skryť infraštruktúru v okolí';
  }catch(e){nearbyOutput.replaceChildren(text('p','Údaje o infraštruktúre sa nepodarilo načítať. Skúste to znova.','ticket-message error'))}finally{showNearby.disabled=false}
 },'secondary');nearby.append(showNearby,nearbyOutput);
 section.append(field_,el('div','ticket-row',get_,onMap),out,nearby);if(saved)show(saved);return section;
}

function ticketBox(place){
 const box=el('section','ticket-card',text('h3','Poruchy na tomto mieste')),listing=el('div','ticket-list',text('p','Načítavam poruchy…','ticket-note is-loading'));
 const headers=()=>({'X-User':'samko','X-Role':$('ticket-role').value,'X-Project':'demo'}),tag='(miesto '+place.id+')';
 const load=async()=>{
  try{const response=await fetch('/api/tickets',{headers:headers()});if(!response.ok)throw Error();const here=(await response.json()).filter(t=>(t.description||'').includes(tag));
   // Show what the reporter wrote, not the technical place line, plus state and age.
   const STATE={OPEN:'otvorený',IN_PROGRESS:'rieši sa',RESOLVED:'vyriešený',CLOSED:'uzavretý',CANCELLED:'zrušený',ARCHIVED:'archivovaný'};
   const age=iso=>{const h=Math.round((Date.now()-new Date(iso))/3600000);return !Number.isFinite(h)?'':h<1?'pred chvíľou':h<24?'pred '+h+' h':'pred '+Math.round(h/24)+' d'};
   const note=t=>(t.description||'').split('\n').filter(line=>!line.startsWith('Miesto:')).join(' ').trim();
   listing.replaceChildren(...(here.length?here.reverse().map(t=>{const b=button(undefined,()=>window.DrTickets.openTicket(t.id),'ticket-card ticket-item');
     b.append(el('span','ticket-item-main',text('strong','#'+t.id+' '+t.title),text('span',[STATE[t.status]||t.status,age(t.created_at),note(t)||'bez popisu od nahlasovateľa'].filter(Boolean).join(' · '),'ticket-next')));return b}):[text('p','Zatiaľ žiadny ticket pre toto miesto.','ticket-note')]))}
  catch(e){listing.replaceChildren(text('p','Tickety potrebujú bežiaci server.','ticket-note'))}
 };
 const where=(selectedPart?selectedPart+', ':'')+place.name;
 const title=node('input');title.value='Výpadok internetu, '+where;title.maxLength=300;title.setAttribute('aria-label','Názov poruchy');
 // Typical symptoms, so a report says what is wrong instead of a generic outage.
 const kind=node('select');kind.setAttribute('aria-label','Druh poruchy');['Výpadok internetu','Pomalý internet večer','Internet vypadáva a znova nabieha','Slabý mobilný signál','Vypadávajú hovory','Bez televízie'].forEach(v=>{const o=node('option',v);o.value=v;kind.append(o)});
 kind.onchange=()=>{title.value=kind.value+', '+where};
 const detail=node('textarea');detail.rows=3;detail.placeholder='Napríklad: od pondelka každý večer okolo 18:00, Kvetná 5 až 12, hlásia štyria zákazníci';detail.setAttribute('aria-label','Podrobnosti poruchy');
 const send=node('button','Zapísať poruchu','primary');send.type='submit';
 const message=node('p',undefined,'ticket-message error');message.setAttribute('role','alert');
 const form=el('form','ticket-form',kind,title,detail,el('div','ticket-row',send),message);
 form.onsubmit=async e=>{e.preventDefault();message.textContent='';if(!title.value.trim()){message.textContent='Napíšte názov poruchy.';return}send.disabled=true;
  const description=['Miesto: '+[where,place.district?'okres '+place.district:'',place.region?place.region+' kraj':''].filter(Boolean).join(', ')+' '+tag,detail.value.trim()].filter(Boolean).join('\n');
  try{const response=await fetch('/api/tickets',{method:'POST',headers:{...headers(),'Content-Type':'application/json'},body:JSON.stringify({title:title.value.trim(),description})});
   if(!response.ok)throw Error(response.status===403?'Na zapísanie poruchy nemáte oprávnenie.':'Poruchu sa nepodarilo zapísať.');
   const made=await response.json();window.DrTickets.openTicket(made.id)}
  catch(error){message.textContent=error.message;send.disabled=false}};
 box.append(listing,form);load();return box;
}

// Special map: which public network infrastructure lies where. The layers never change a diagnosis.
const loadedNetwork={};let networkOn=false;
function networkPanel(map,alive){
 const panel=el('div','network-panel'),status=text('p','','ticket-note'),legend=el('div','network-legend'),detail=el('div','network-mast-detail');
 map.watchMasts(mast=>{detail.replaceChildren(text('h3',mast.name||'Komunikačný stožiar alebo veža'),text('p','Súradnice: '+mast.lat.toFixed(5)+', '+mast.lon.toFixed(5)),text('p','Poloha pochádza z OpenStreetMap. Typ technológie, prevádzkový stav a prepojenia nie sú v týchto údajoch dostupné.','ticket-note'))});
 const shown={powerlines:true,substations:false,masts:true};
 const apply=()=>{const layers={};NETWORK.forEach(([id])=>{if(networkOn&&shown[id]&&loadedNetwork[id])layers[id]=loadedNetwork[id].items});if(alive())map.network(layers)};
 const load=async()=>{
  for(const [id,label] of NETWORK){if(!networkOn||!shown[id]||loadedNetwork[id])continue;status.classList.add('is-loading');status.textContent='Sťahujem: '+label+'. Prvýkrát to môže trvať aj dve minúty.';
   try{loadedNetwork[id]=await getJson('/api/places/network?layer='+id)}catch(e){status.classList.remove('is-loading');status.textContent=label+': server s mapovými údajmi teraz neodpovedá. Skúste vrstvu vypnúť a zapnúť.';apply();return}apply();refresh_()}
  refresh_();apply();
 };
 function refresh_(){status.classList.remove('is-loading');status.textContent=NETWORK.filter(([id])=>shown[id]&&loadedNetwork[id]).map(([id,label])=>label+': '+loadedNetwork[id].items.length.toLocaleString('sk-SK')).join(' · ')}
 const boxes=el('div','network-layers',...NETWORK.map(([id,label])=>{const box=node('input');box.type='checkbox';box.checked=shown[id];box.onchange=()=>{shown[id]=box.checked;apply();load()};return el('label','',box,text('span',label))}));
 [['v400','vedenie 400 kV'],['v220','220 kV'],['v110','110 kV'],['vlow','nižšie alebo neuvedené'],['station','trafostanica'],['mast','stožiar']].forEach(([k,label])=>legend.append(el('span','',el('i','key-'+k),text('span',label))));
 const body=el('div','network-body',boxes,legend,status,text('p','Vyberte stožiar na mape pre dostupný detail. Elektrické vedenia nie sú dátové prepojenia. Spoje medzi vysielačmi ani ich stav v dostupných údajoch nie sú. Verejné údaje © prispievatelia OpenStreetMap (ODbL) môžu byť neúplné.','ticket-note'),detail);
 const tab=(label,on)=>{const b=button(label,()=>{networkOn=on;window.DrRoute?.set(on?'network':'places');detail.replaceChildren();sync();apply();load()},'chip');b.dataset.on=String(on);return b};
 const tabs=el('div','ticket-chips',tab('Obce a poruchy',false),tab('Mapa sietí: vysielače a vedenia',true));
 function sync(){tabs.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.on===String(networkOn))));body.hidden=!networkOn}
 panel.append(tabs,body);sync();if(networkOn)load();return panel;
}

// The whole country: drag to move, wheel or buttons to zoom, tap a place to open it.
const SLOVAKIA=[16.83,47.73,22.57,49.62];
function showCountry(){
 window.DrRoute?.set(networkOn?'network':'places');
 const n=++sequence;chosen=null;selectedPart='';$('places-search').value='';$('places-results').replaceChildren();
 const holder=el('div','place-canvas');
 $('places-detail').replaceChildren(el('section','ticket-card place-map country-map-card',holder,text('p','Vyhľadajte obec alebo na ňu kliknite v mape. Mapu môžete posúvať a približovať; pri priblížení sa zobrazia ďalšie obce a hranice. Stožiare a napájanie nájdete v detaile obce. Zoznam obcí: GeoNames (CC BY 4.0).','ticket-note')));
 const map=tileMap(holder,{overview:true,lon:19.7,lat:48.7,name:'Slovensko',kind:'obec',population:200000});
 holder.before(networkPanel(map,()=>n===sequence));
 let timer=null,asked='';
 const refresh_=(box,z)=>{clearTimeout(timer);timer=setTimeout(async()=>{
  const query='box='+box.map(v=>Math.max(-180,Math.min(180,v)).toFixed(3)).join(',')+(z>=12.5?'&all=1':'');if(query===asked||n!==sequence)return;asked=query;
  try{const list=await getJson('/api/places/view?'+query);if(n===sequence)map.localities(list)}catch(e){asked=''}},150)};
 setTimeout(()=>{if(n!==sequence)return;map.fit(SLOVAKIA);map.watch(refresh_,p=>{openPlace(p);window.scrollTo(0,0)})},0);
}

async function openPlace(place,part=''){
 const n=++sequence;chosen=place;selectedPart=part;window.DrRoute?.set('place/'+place.id);
 const root=$('places-detail');$('places-results').replaceChildren();$('places-search').value=place.name;
 const holder=el('div','place-canvas');
 const parts=el('div','ticket-chips',text('p','Načítavam časti a okolie…','ticket-note is-loading')),conditions=el('div','ticket-side',text('p','Zisťujem aktuálne počasie a výstrahy…','ticket-note is-loading')),tickets=el('div','',ticketBox(place));
 root.replaceChildren(el('div','',button('← Celé Slovensko',()=>{networkOn=false;showCountry()},'text-button'),text('h2',(part?part+' · ':'')+place.name),text('p',placeLine(place)+(place.population?' · '+place.population.toLocaleString('sk-SK')+' obyvateľov':''),'ticket-note')),
  el('div','ticket-layout place-layout',el('div','ticket-main',el('section','ticket-card place-map',holder,text('p','Zoznam obcí a častí: GeoNames (CC BY 4.0). Presné miesto poruchy mapa neurčuje.','ticket-note')),el('section','ticket-card',text('h3','Časti a okolie'),parts),tickets),conditions));
 const map=tileMap(holder,place);
 tickets.before(infraBox(place,map));
 getJson('/api/places/weather?id='+place.id).then(results=>{if(n===sequence)conditions.replaceChildren(...sourceCards(results))}).catch(()=>{if(n===sequence)conditions.replaceChildren(el('section','ticket-card',text('p','Počasie a výstrahy sú teraz nedostupné.')))});
 getJson('/api/places/boundary?id='+place.id).then(data=>{if(n===sequence)map.outline(data.boundary)}).catch(()=>{});
 getJson('/api/places/parts?id='+place.id).then(list=>{if(n!==sequence)return;map.localities(list);
  parts.replaceChildren(...(list.length?list.map(p=>{const b=button(p.name,()=>{selectedPart=selectedPart===p.name?'':p.name;map.focus(selectedPart?p:null);tickets.replaceChildren(ticketBox(place));parts.querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',String(x.textContent===selectedPart)))},'chip');b.setAttribute('aria-pressed',String(p.name===selectedPart));return b}):[text('p','V zozname nie sú pre toto miesto uvedené menšie časti.','ticket-note')]));
 }).catch(()=>{if(n===sequence)parts.replaceChildren(text('p','Časti a okolie sa nepodarilo načítať. Skúste miesto otvoriť znova.','ticket-note'))});
}

$('places-search').oninput=()=>{
 clearTimeout(searchTimer);const query=$('places-search').value.trim(),results=$('places-results');results.replaceChildren();
 if(query.length<2){if(!query&&chosen)showCountry();return}
 results.replaceChildren(text('p','Hľadám miesto…','ticket-note is-loading'));
 searchTimer=setTimeout(async()=>{
  try{const found=await getJson('/api/places?q='+encodeURIComponent(query));if($('places-search').value.trim()!==query)return;
   results.replaceChildren(...(found.length?found.map(p=>button(undefined,()=>openPlace(p),'ticket-card ticket-item')).map((b,i)=>{b.append(el('span','ticket-item-main',text('strong',found[i].name),text('span',placeLine(found[i]),'ticket-next')));return b}):[text('p','Také miesto v zozname nie je.','ticket-note')]))}
  catch(e){if($('places-search').value.trim()===query)results.replaceChildren(text('p','Vyhľadávanie potrebuje bežiaci server.','ticket-note'))}
 },180);
};
$('places-form').onsubmit=e=>{e.preventDefault();$('places-results').querySelector('button')?.click()};
const openScreen=()=>{showScreen('places-screen');$('nav-places').setAttribute('aria-current','page')};
$('nav-places').onclick=$('map-search').onclick=()=>{networkOn=false;openScreen();showCountry()};
function openNetwork(){networkOn=true;openScreen();showCountry()}
async function openById(id){const place=await getJson('/api/places/detail?id='+Number(id));openScreen();openPlace(place)}
window.DrPlaces={evidence,ticketEvidence,openById,openNetwork};
})();
