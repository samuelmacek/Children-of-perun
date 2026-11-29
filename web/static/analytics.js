/* Analytics workspace. Every number is rendered from the source-gated API
   response; a chart is clickable only where a source record exists. */
'use strict';
window.DrAnalytics=(()=>{
 const NS='http://www.w3.org/2000/svg';
 const number=new Intl.NumberFormat('sk-SK',{maximumFractionDigits:1});
 const fmt=n=>n===null||n===undefined?'—':number.format(n);
 const pct=v=>v===null||v===undefined?'—':number.format(Math.round(v*1000)/10)+' %';
 const money=n=>n===null||n===undefined?'—':number.format(n)+' €';

 function h(tag,text,cls){const e=document.createElement(tag);if(text!==undefined)e.textContent=String(text);if(cls)e.className=cls;return e}
 function s(tag,attrs={},text){const e=document.createElementNS(NS,tag);Object.entries(attrs).forEach(([k,v])=>e.setAttribute(k,String(v)));if(text!==undefined)e.textContent=String(text);return e}
 function action(el,fn,label){el.setAttribute('tabindex','0');el.setAttribute('role','button');if(label)el.setAttribute('aria-label',label);el.onclick=fn;el.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();fn()}};return el}
 function button(text,fn,cls){const b=h('button',text,cls);b.type='button';b.onclick=fn;return b}
 function section(root,title,note){const box=h('section',undefined,'analytics-section');box.append(h('h2',title));if(note)box.append(h('p',note,'analytics-note'));root.append(box);return box}
 function empty(box,text){box.append(h('p',text||'Údaje pre túto časť nie sú dostupné.','analytics-empty'))}
 function scrollTable(box){const wrap=h('div',undefined,'table-scroll');box.append(wrap);return wrap}
 function chart(box,title,note,height){
  const sec=h('section',undefined,'analytics-chart');sec.append(h('h2',title),h('p',note,'analytics-note'));
  const svg=s('svg',{viewBox:'0 0 900 '+height,role:'img','aria-label':title});sec.append(svg);box.append(sec);return svg;
 }
 function node(svg,attrs,text){const n=s('text',attrs,text);svg.append(n);return n}
 function bar(svg,x,y,width,height,fill,label,click){
  const r=s('rect',{x,y,width:Math.max(1,width),height,fill});
  if(click){r.setAttribute('tabindex','0');r.setAttribute('role','button');r.setAttribute('aria-label',label);r.append(s('title',{},label));r.onclick=click;r.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();click()}}}
  svg.append(r);return r;
 }
 function dateLabel(value){return value?Number(String(value).slice(8,10))+'. '+Number(String(value).slice(5,7))+'.':''}
 function dateTime(value){const m=String(value||'').match(/^(\d{4})-(\d\d)-(\d\d)[T ](\d\d:\d\d)/);return m?`${+m[3]}. ${+m[2]}. ${m[1]} ${m[4]}`:String(value||'neurčený')}

 function kpis(head,a,d,opts){
  const items=[
   ['Modelový začiatok', a.timing.onset?String(a.timing.onset).slice(0,16).replace('T',' '):'neurčený','výber podľa aktivity a jej pretrvávania'],
   ['Záznamy príznaku', fmt(a.timing.records), a.timing.unit],
   ['Dotknuté entity', fmt(a.timing.entities),'v zdroji príznaku'],
   ['Pokrytie vedúcej príčiny', a.why.coverage.leader?pct(a.why.coverage.leader.coverage):'—','čo vedúca príčina vysvetľuje'],
  ];
  items.forEach(([label,value,note])=>{
   const p=h('p');const strong=h('button',value,'analytics-kpi');strong.type='button';
   strong.onclick=()=>opts.open({title:'Záznamy príznaku',rows:(d.records||[]).slice(0,400).map(r=>({Čas:r.time,Entita:r.entity,Detail:r.detail}))});
   p.append(strong,h('span',label),h('small',note));head.append(p);
  });
 }

 function timing(box,a,d,opts){
  const sec=section(box,'Čo sa stalo a kedy','Počty sú opisné, nie dôkaz príčiny.');
  if(!a.timing.daily.length){empty(sec,'Zdroj príznaku ešte nebol preverený alebo neobsahuje záznamy.');return}
  const onset=a.timing.onset?String(a.timing.onset).slice(0,10):'';
  const daily=a.timing.daily, max=Math.max(...daily.map(x=>x.count));
  const svg=chart(sec,'Príznak po dňoch','Kliknutím na stĺpec otvoríte záznamy daného dňa.',210);
  const width=760/Math.max(1,daily.length), startX=55;
  daily.forEach((row,i)=>{
   const x=startX+i*width, height=110*row.count/max;
   bar(svg,x,150-height,width-2,height,'#e20074',`${row.date}: ${row.count} ${a.timing.unit}`,()=>opts.open({title:'Príznak '+row.date,rows:(d.records||[]).filter(r=>r.date===row.date).map(r=>({Čas:r.time,Entita:r.entity,Detail:r.detail}))}));
   const every=Math.ceil(daily.length/6);if(daily.length<=15||i===daily.length-1||(i%every===0&&daily.length-1-i>=every/2))node(svg,{x,y:174,'font-size':12},dateLabel(row.date));
  });
  node(svg,{x:10,y:24},max);node(svg,{x:18,y:154},'0');svg.append(s('line',{x1:50,y1:150,x2:840,y2:150,stroke:'#dddddd','stroke-width':2}));
  if(onset){const index=daily.findIndex(x=>x.date===onset);if(index>=0){const x=startX+(index+.5)*width;svg.append(s('line',{x1:x,y1:20,x2:x,y2:150,stroke:'#333333','stroke-dasharray':'4 4'}))}}

  }
 function timingDetail(more,a,d,opts){
  if(!a.timing.daily.length){empty(more,'Zdroj príznaku ešte nebol preverený alebo neobsahuje záznamy.');return}
  const hourly=a.timing.hourly;
  if(hourly.length){const hmax=Math.max(...hourly.map(x=>x.count)),hs=chart(more,'Príznak počas dňa','Počet záznamov podľa hodiny; kliknutím otvoríte záznamy danej hodiny.',200),w=760/24;
   hourly.forEach(row=>{const x=55+row.hour*w,height=90*row.count/hmax;bar(hs,x,140-height,w-2,height,'#8f004a',`${row.hour}:00 · ${row.count}`,()=>opts.open({title:'Príznak o '+row.hour+':00',rows:(d.records||[]).filter(r=>r.time.slice(11,13)===String(row.hour).padStart(2,'0')).map(r=>({Čas:r.time,Entita:r.entity,Detail:r.detail}))}))});
   for(let hour=0;hour<24;hour+=3)node(hs,{x:55+hour*w,y:168,'font-size':12},String(hour).padStart(2,'0'));
  }
  const control=a.timing.control;
  if(control.available&&control.rows.length){
   const cs=chart(more,'Dotknuté a nedotknuté v tých istých hodinách',control.metric_label+'. Kontrolnú skupinu tvoria entity bez záznamu príznaku; kliknutím otvoríte zdroj.'+(control.metric==='crc_errors'?' Graf zahŕňa všetky dni a linky s aspoň jedným príznakom. Dôkaz používa okná sťažností a opakovane dotknuté linky.':''),230);
   const values=control.rows.flatMap(x=>[x.affected,x.other]).filter(x=>x!==null);
   const hi=Math.max(...values),lo=Math.min(...values),y=v=>190-(v-lo)*140/((hi-lo)||1),x=index=>60+index*700/(Math.max(1,control.rows.length-1));
   [['affected','#e20074'],['other','#777777']].forEach(([key,color])=>{const pts=control.rows.map((row,i)=>`${x(i)},${y(row[key]||0)}`);if(pts.length>1)cs.append(s('polyline',{points:pts.join(' '),fill:'none',stroke:color,'stroke-width':2}));control.rows.forEach((row,i)=>{if(row[key]===null)return;action(s('circle',{cx:x(i),cy:y(row[key]),r:4,fill:color}),()=>opts.open({table:control.table}),`${row.hour}:00 · ${row[key]}`)})});
   node(cs,{x:55,y:220},'● Dotknuté',{fill:'#e20074'});node(cs,{x:220,y:220},'● Nedotknuté',{fill:'#777777'});
   control.rows.forEach((row,i)=>{if(i%3===0)node(cs,{x:x(i),y:214,'font-size':11},String(row.hour).padStart(2,'0'))});
  }else{empty(more,control.reason||'Porovnanie s kontrolnou skupinou nie je dostupné.')}
 }

 function who(box,a,opts){
  const sec=section(box,'Koho to zasiahlo','Počet a podiel dotknutých v skupine, podiel na všetkých dotknutých a podiel skupiny v populácii. Tabuľka počíta každého s aspoň jedným záznamom. Dôkazy o spoločnom mieste počítajú len opakovane dotknutých, aby jednorazové hlásenia nerobili šum, preto sa podiely líšia. Kliknutím otvoríte evidenciu skupiny.');
  if(!a.who.available){empty(sec,a.who.reason);return}
  a.who.attributes.forEach(attribute=>{
   const part=h('div',undefined,'analytics-part');part.append(h('h3',attribute.label));
   const wrap=scrollTable(part),table=h('table'),head=h('thead'),hr=h('tr');
   ['Hodnota','Dotknutí','V skupine','Podiel na dotknutých','Podiel skupiny','V populácii','Násobok'].forEach(x=>hr.append(h('th',x)));
   head.append(hr);table.append(head);
   const body=h('tbody');
   attribute.rows.slice(0,15).forEach(row=>{
    const tr=h('tr');tr.append(h('td',row.value),h('td',fmt(row.affected)),h('td',fmt(row.group_total)),h('td',pct(row.share_affected)),h('td',pct(row.share_group)),h('td',pct(row.population_share)),h('td',row.lift===null?'—':'x'+fmt(row.lift)));
    const openButton=button('Záznamy',()=>opts.group(attribute.label+' · '+row.value,row.member_ids),'quiet'),last=h('td');last.append(openButton);tr.append(last);
    body.append(tr);
   });
   table.append(body);wrap.append(table);sec.append(part);
  });
 }

 function concurrence(box,a,opts){
  const sec=section(box,'Súbeh udalostí',a.concurrence.note);
  if(!a.concurrence.available){empty(sec,a.concurrence.reason);return}
  const rows=a.concurrence.rows||[], daily=a.concurrence.symptom_daily||[];
  const dates=[...new Set([...daily.map(x=>x.date),...rows.map(x=>x.date)])].sort();
  const lanes=['Príznak',...a.concurrence.categories];
  const extra=lanes.length*34+50, svg=chart(sec,'Časová os príznaku a udalostí','Každá bodka je zdrojový záznam; kliknutím ho otvoríte.',extra);
  const x=index=>70+(dates.length===1?0:index*760/Math.max(1,dates.length-1));
  dates.forEach((date,index)=>{if(dates.length<=16||index%Math.ceil(dates.length/8)===0)node(svg,{x:x(index),y:extra-8,'font-size':11,'text-anchor':'middle'},dateLabel(date))});
  lanes.forEach((lane,index)=>{
   const y=25+index*34;node(svg,{x:0,y:y+4,'font-size':12},lane);
   svg.append(s('line',{x1:70,y1:y,x2:830,y2:y,stroke:'#eeeeee','stroke-width':1}));
   if(lane==='Príznak'){const max=Math.max(1,...daily.map(d=>d.count));daily.forEach(d=>{const i=dates.indexOf(d.date),height=24*d.count/max;bar(svg,x(i)-4,y-height,8,height,'#e20074',`${d.date}: ${d.count}`,()=>opts.open({title:'Príznak '+d.date,rows:[]}))});return}
   rows.filter(r=>r.category===lane).forEach(row=>{const i=dates.indexOf(row.date);action(s('circle',{cx:x(i),cy:y,r:5,fill:lane==='Alarmy'?'#8f004a':'#333333'}),()=>opts.open({table:row.table,search:row.date}),`${row.date} · ${row.kind}`)});
  });
  if(a.concurrence.weather_note)sec.append(h('p',a.concurrence.weather_note,'analytics-note'));
  const list=h('details',undefined,'analytics-details');list.append(h('summary',`Udalosti v súbehu (${rows.length})`));
  rows.slice(0,60).forEach(row=>{const b=button(`${row.date} · ${row.category} · ${row.kind}${row.detail?' · '+row.detail:''}`,()=>opts.open({table:row.table,search:row.date}));b.className='analytics-event';list.append(b)});
  sec.append(list);
 }

 function scoreChart(box,a,opts){
  const history=a.why.scores||[], suspects=a.why.hypotheses||[];
  if(!history.length||!suspects.length){empty(box,'Vývoj skóre chýba: zatiaľ nebol vykonaný žiadny krok vyšetrovania.');return}
  const height=60+suspects.length*46, svg=chart(box,'Vývoj skóre po krokoch','Kliknutím na krok otvoríte jeho dôkazy.',height);
  suspects.forEach((hyp,index)=>{
   const y=26+index*46;node(svg,{x:0,y:y},hyp.name);
   const pts=history.map((step,i)=>{const value=step.scores[hyp.id]||0;return [350+(history.length===1?0:i*460/Math.max(1,history.length-1)),y+30-value*.22]});
   if(pts.length>1)svg.append(s('polyline',{points:pts.join(' '),fill:'none',stroke:index===0?'#e20074':'#777777','stroke-width':2}));
   pts.forEach(([cx,cy],i)=>{action(s('circle',{cx,cy,r:4,fill:index===0?'#e20074':'#777777'}),()=>stepDetail(history[i]),`Krok ${history[i].step}`)});
   node(svg,{x:825,y:y+26},(history[history.length-1].scores[hyp.id]||0)+' %');
  });
  const details=h('details',undefined,'analytics-details');details.append(h('summary','Dôkazy po krokoch'));
  history.forEach(step=>{details.append(h('h4','Krok '+step.step));const items=step.finding_items||[];if(!items.length)details.append(h('p','Žiadny nový dôkaz.','analytics-note'));items.forEach(item=>{details.append(button(item.text,()=>opts.open({table:item.table}),item.text))})});
  box.append(details);
  function stepDetail(step){opts.open({title:'Krok '+step.step,rows:(step.finding_items||[]).map(x=>({Dôkaz:x.text,Zdroj:x.table||''}))})}
 }

 function matrix(box,a,opts){
  const part=h('div',undefined,'analytics-part');part.append(h('h3','Matica hypotéza × meranie'),h('p','áno = meranie hypotézu podporuje, nie = odporuje, — = neutrálne, ? = ešte nezistené. Kliknutím na meranie otvoríte zdroj.','analytics-note'));
  const wrap=scrollTable(part),table=h('table'),head=h('thead'),hr=h('tr');hr.append(h('th','Meranie'));a.why.hypotheses.forEach(hyp=>hr.append(h('th',hyp.name)));head.append(hr);table.append(head);
  const body=h('tbody'),label={'✅':'áno','❌':'nie','·':'—','∅':'?'};
  a.why.matrix.forEach(row=>{const tr=h('tr');const cell=h('td');cell.append(button(row.question,()=>opts.open({table:row.table}),row.question));cell.append(h('small',`${row.answer==='YES'?'áno':row.answer==='NO'?'nie':'nezistené'} · ${row.sources.join(', ')}`,'analytics-note'));tr.append(cell);a.why.hypotheses.forEach(hyp=>tr.append(h('td',label[row.cells[hyp.id]]||'·')));body.append(tr)});
  table.append(body);wrap.append(table);box.append(part);
 }

 function coverage(box,a,opts){
  const leader=a.why.coverage.leader;
  const part=h('div',undefined,'analytics-part');part.append(h('h3','Pokrytie príznakov vedúcou príčinou'));
  if(!leader){empty(part);box.append(part);return}
  part.append(h('p',`${leader.name} vysvetľuje ${pct(leader.coverage)} hodnotených príznakov.`));
  const counts=leader.counts||{};
  part.append(h('p',`Vysvetlené ${fmt(counts.EXPLAINED||0)} · nevysvetlené ${fmt(counts.UNEXPLAINED||0)} · odporujúce ${fmt(counts.CONTRADICTED||0)} · neznáme ${fmt(counts.UNKNOWN||0)}.`,'analytics-note'));
  [['Čo vedúca príčina nevysvetľuje',leader.unexplained],['Čo jej odporuje',leader.contradicted]].forEach(([title,items])=>{part.append(h('h4',title));if(!items.length){part.append(h('p','Žiadne také meranie.','analytics-note'));return}items.forEach(item=>part.append(button(item.label,()=>opts.open({table:item.table}),item.label)))});
  box.append(part);
  const others=h('details',undefined,'analytics-details');others.append(h('summary','Pokrytie ostatných hypotéz'));
  a.why.coverage.hypotheses.filter(x=>x.id!==leader.id).forEach(item=>others.append(h('p',`${item.name}: ${pct(item.coverage)} · nevysvetlené ${fmt((item.counts||{}).UNEXPLAINED||0)} · odporujúce ${fmt((item.counts||{}).CONTRADICTED||0)}.`,'analytics-note')));
  box.append(others);
 }

 function quality(box,a,opts){
  const part=h('div',undefined,'analytics-part');part.append(h('h3','Spoľahlivosť a závislosť dôkazov'));
  const summary=a.why.quality.summary||{};
  part.append(h('p',`Meraní ${fmt(summary.measurements||0)}, označených ako podozrivé ${fmt(summary.flagged||0)}. ${a.why.quality.dependency_note}`,'analytics-note'));
  const flagged=(a.why.quality.measurements||[]).filter(x=>x.flags.length);
  if(!flagged.length)part.append(h('p','Žiadne meranie nebolo označené ako podozrivé.','analytics-note'));
  flagged.forEach(item=>{const b=button(`${item.question}: ${item.flag_text.join('; ')} (váha ${fmt(item.factor)})`,()=>opts.open({table:item.table}),'analytics-flag');part.append(b)});
  box.append(part);
 }

 function sensitivity(box,a,opts){
  const part=h('div',undefined,'analytics-part');part.append(h('h3','Citlivosť záveru'),h('p',a.why.sensitivity.explanation,'analytics-note'));
  (a.why.sensitivity.groups||[]).slice(0,12).forEach(item=>{const text=`${item.label}: ${item.effect}, bez skupiny ${pct(item.leader_without)}${item.flip?' → '+item.new_leader:''}`;part.append(button(text,()=>opts.open({table:item.table}),text))});
  const composite=a.why.composite||{};
  part.append(h('h4','Podozrenie na viac porúch'));
  part.append(h('p',composite.claimable&&composite.best_composite?`Podozrivá dvojica: ${composite.best_composite.causes.join(' a ')}.`:(composite.reason||'Žiadne podozrenie na druhú príčinu.'),'analytics-note'));
  box.append(part);
 }

 function next(box,a,opts){
  const sec=section(box,'Čo by zmenilo záver a čo robiť',a.notes.quality);
  sec.append(h('p',`Fáza: ${a.phase_label}.`));
  const decision=a.next.decision||{}, overturn=decision.overturn||{};
  const scenarios=overturn.scenarios||[];
  if(!scenarios.length)sec.append(h('p','Žiadne meranie by podľa dostupných údajov záver neprevrátilo.','analytics-note'));
  scenarios.slice(0,10).forEach(row=>{const text=`${row.question}: dnes ${row.value===true?'áno':row.value===false?'nie':'nezistené'}${row.flips?' → záver by sa zmenil na '+row.new_leader_name:''}`;sec.append(button(text,()=>opts.open({table:row.table}),text))});
  sec.append(h('h3','Cena ďalšieho dôkazu'));
  const options=(decision.cost||{}).options||[];
  if(!options.length)sec.append(h('p','Všetky dostupné zdroje sú preverené; ďalší zdroj nie je k dispozícii.','analytics-note'));
  else{const wrap=scrollTable(sec),table=h('table'),head=h('thead'),hr=h('tr');['Zdroj','Zisk informácie','Čas','Cena'].forEach(x=>hr.append(h('th',x)));head.append(hr);table.append(head);const body=h('tbody');options.forEach(row=>{const tr=h('tr');const cell=h('td');cell.append(button(row.title,()=>opts.open({table:row.source}),row.title));tr.append(cell,h('td',fmt(row.gain)),h('td',fmt(row.minutes)+' min'),h('td',money(row.eur)));body.append(tr)});table.append(body);wrap.append(table);const best=[];if((decision.cost||{}).best_value_title)best.push('najlepšia hodnota: '+decision.cost.best_value_title);if((decision.cost||{}).best_gain_title)best.push('najväčší zisk: '+decision.cost.best_gain_title);if(best.length)sec.append(h('p',best.join(' · '),'analytics-note'))}
  sec.append(h('h3','Opraviť alebo najprv overiť'));
  const act=decision.action;
  if(!act||!act.available)sec.append(h('p','Odporúčanie chýba: záver nie je dostatočne podložený alebo chýba počet dotknutých.','analytics-note'));
  else{const reason=act.reason==='cheaper'?'oprava vyjde lacnejšie než čakanie na ďalší dôkaz':act.reason==='not_confirmed'?'záver ešte nie je potvrdený':'podľa dostupných údajov';sec.append(h('p',`${act.recommendation==='act'?'Opraviť hneď':'Najprv overiť'} — ${reason}. Skóre vedúcej príčiny ${pct(act.probability)}; hranica rozhodnutia ${pct(act.break_even)}.`));sec.append(h('p',`Ilustračné náklady: oprava ${money(act.fix_eur)} / ${fmt(act.fix_hours)} h, overenie ${money(act.verify_eur)} / ${fmt(act.verify_hours)} h. Pri odklade rastie škoda ${money(act.harm_per_hour)} za hodinu; dotknutých ${fmt(act.affected)}. Ceny sú ukážkové, nie prevádzkové údaje.`,'analytics-note'))}
  const link=h('a','Stiahnuť analytickú správu','primary');link.href=opts.reportUrl;link.setAttribute('download','nexus-analyza.md');sec.append(link);
 }

 function render(head,root,d,opts){
  head.replaceChildren();root.replaceChildren();
  if(!d){empty(root,'Najprv vyberte situáciu v prehľade.');return}
  const a=d.analytics;
  if(!a){empty(root,'Analytické údaje sa nepodarilo načítať.');return}
  const answers=[
   ['Čo sa stalo',a.timing.records?`${fmt(a.timing.records)} ${window.DrOverview?DrOverview.unit(a.timing.records,DrOverview.symptomKey(a.timing.unit)):a.timing.unit}; začiatok ${a.timing.onset?dateTime(a.timing.onset):'neurčený'}.`:'Záznamy príznaku nie sú dostupné.'],
   ['Koho to zasiahlo',a.who.available?`Dotknutých ${fmt(a.who.total_affected)} z ${fmt(a.who.population)} ${({line_id:'liniek',cell_id:'buniek',customer_id:'zákazníkov'})[d.inventory_key]||'položiek'} v evidencii.`:'Údaje o dotknutých nie sú dostupné.'],
   ['Prečo',a.why.leader?`${d.report&&d.report.status==='DIAGNOSED'?'Potvrdená príčina':'Nepotvrdené podozrenie'}: ${a.why.leader.name} (skóre modelu ${a.why.leader.score} %).`:'Príčina zatiaľ nie je určená.'],
   ['Čo ďalej',(d.report&&d.report.status==='DIAGNOSED'&&d.action)||a.next_action||'Ďalší krok nie je dostupný.']
  ];
  answers.forEach(([title,value],i)=>{const card=h('section',undefined,'analytics-answer');card.append(h('h2',title));if(i===0&&a.timing.records)card.append(h('strong',fmt(a.timing.records),'analytics-answer-number'));if(i===1&&a.who.available)card.append(h('strong',fmt(a.who.total_affected),'analytics-answer-number'));card.append(h('p',value));head.append(card)});
  if(opts.incidentId)root.append(button('Zobraziť trasu na mape →',()=>window.DrRouteScreen?.open(opts.incidentId),'analytics-route-link'));
  timing(root,a,d,opts);
  const detail=(title,fill)=>{const box=h('details',undefined,'analytics-details analytics-disclosure');box.append(h('summary',title));root.append(box);fill(box)};
  detail('Koho to zasiahlo',box=>who(box,a,opts));
  detail('Prečo tento záver',box=>{scoreChart(box,a,opts);coverage(box,a,opts)});
  detail('Priebeh v čase',box=>{timingDetail(box,a,d,opts);concurrence(box,a,opts)});
  detail('Pre odborníkov',box=>{
   box.append(h('p','Analýza vychádza iba z preverených zdrojov. Skóre vyjadruje hodnotenie modelu a po ďalšom preverení sa môže zmeniť.','analytics-note'));
   sensitivity(box,a,opts);next(box,a,opts);matrix(box,a,opts);quality(box,a,opts);
   const forecast=h('section',undefined,'prediction');forecast.id='prediction';box.append(forecast);
  });
 }
 return {render};
})();
