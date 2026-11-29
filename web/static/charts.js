/* SVG chart helpers adapted from the perun_charts draft. All input is the
   current, source-gated API response; no data is fetched by this module. */
'use strict';
window.DrCharts=(()=>{
 const NS='http://www.w3.org/2000/svg', accent='#e20074', grey='#777';
 function el(tag,attrs={},text){const n=document.createElementNS(NS,tag);Object.entries(attrs).forEach(([k,v])=>n.setAttribute(k,String(v)));if(text!==undefined)n.textContent=text;return n}
 function html(tag,text){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n}
 function chart(root,title,takeaway,height){const section=html('section');section.className='chart';section.append(html('h2',title),html('p',takeaway));const svg=el('svg',{viewBox:`0 0 900 ${height}`,role:'img','aria-label':title});section.append(svg);root.append(section);return svg}
 function text(svg,x,y,value,attrs={}){svg.append(el('text',{x,y,...attrs},String(value)))}
 function line(svg,x1,y1,x2,y2,color=grey){svg.append(el('line',{x1,y1,x2,y2,stroke:color,'stroke-width':2}))}
 function fmt(n){return new Intl.NumberFormat('sk-SK',{maximumFractionDigits:1}).format(n)}
 function render(root,head,d){root.replaceChildren();head.replaceChildren();if(!d){root.append(html('p','Údaje sa nepodarilo načítať.'));return}
 const affected=new Set(d.records.map(r=>r.entity)), inv=d.inventory, total=d.daily.reduce((a,b)=>a+b.count,0);
 const metrics=[[d.unit,d.records.length],['Dotknuté položky',affected.size]];if(d.history.length)metrics.unshift(['Stopy',d.history.length]);
 if(inv.length)metrics.push(['Podiel v evidencii',fmt(inv.filter(x=>affected.has(x[d.inventory_key])).length/inv.length*100)+' %']);
 metrics.forEach(([label,value])=>{const p=html('p');p.append(html('strong',String(value)),html('span',label));head.append(p)});
 // Compare only complete daily series already returned by the consulted source.
 // The onset date is excluded because a daily mean can mix pre- and post-onset hours.
 const onset=String(d.report?.onset||'').slice(0,10), onsetMs=Date.parse(onset+'T00:00:00Z');
 const series=(d.chart_series||[]).filter(s=>['crc','uplink'].includes(s.id));
 if(Number.isFinite(onsetMs)&&series.length){
  const section=html('section');section.className='chart';section.append(html('h2','Pred začiatkom problému a po ňom'));
  section.append(html('p',`Porovnanie siedmich celých dní pred a po dátume ${onset}. Deň začiatku vynechávame; ide o priemer denných priemerov, nie dôkaz príčiny.`));
  let shown=0;
  series.forEach(s=>{
   const groups=[...new Set(s.rows.map(r=>r.group))];
   groups.forEach(group=>{
    const rows=s.rows.filter(r=>r.group===group&&Number.isFinite(r.value));
    const before=rows.filter(r=>{const delta=(Date.parse(r.date+'T00:00:00Z')-onsetMs)/86400000;return delta>=-7&&delta<0});
    const after=rows.filter(r=>{const delta=(Date.parse(r.date+'T00:00:00Z')-onsetMs)/86400000;return delta>0&&delta<=7});
    if(new Set(before.map(r=>r.date)).size!==7||new Set(after.map(r=>r.date)).size!==7)return;
    const mean=a=>a.reduce((sum,r)=>sum+r.value,0)/a.length, a=mean(before),b=mean(after);
    const label=s.id==='crc'?'CRC chyby na meranie':'Vyťaženie uplinku (%)';
    const row=html('p');row.append(html('strong',label+' · '+group),html('br'),html('span',`Pred: ${fmt(a)} · Po: ${fmt(b)} · Rozdiel: ${b-a>0?'+':''}${fmt(b-a)}${s.id==='uplink'?' p. b.':''}`));section.append(row);shown++;
   });
  });
  if(!shown)section.append(html('p','Na porovnanie chýbajú úplné údaje za obe obdobia.'));
  root.append(section);
 }
 // Small multiples give each long hypothesis its own label and avoid colliding line ends.
 const hist=d.history, suspects=d.suspects, leader=suspects[0];
 if(hist.length&&leader){const h=60+suspects.length*61, svg=chart(root,'Skóre hypotéz počas vyšetrovania',`Aktuálne vedie ${leader.name} so skóre ${leader.score} %.`,h);
 suspects.forEach((s,i)=>{const y=28+i*61;text(svg,0,y,s.name);const vals=hist.map(r=>r.scores[s.id]);const coords=vals.map((v,j)=>[350+(hist.length===1?0:j*450/(hist.length-1)),y+45-v*.17]);line(svg,350,y+46,800,y+46,'#eee');if(coords.length>1)svg.append(el('polyline',{points:coords.map(p=>p.join(',')).join(' '),fill:'none',stroke:i===0?accent:grey,'stroke-width':2}));coords.forEach(([x,yy])=>svg.append(el('circle',{cx:x,cy:yy,r:3,fill:i===0?accent:grey})));text(svg,815,y+38,s.score+' %')});text(svg,350,h-3,'Prvá stopa');text(svg,800,h-3,'Aktuálna stopa',{'text-anchor':'end'})}
 if(d.daily.length){const max=Math.max(...d.daily.map(x=>x.count)), peak=d.daily.find(x=>x.count===max), svg=chart(root,d.unit+' po dňoch',`Maximum: ${max} ${DrOverview.unit(max,DrOverview.symptomKey(d.unit))} · ${peak.date}; spolu ${total} ${DrOverview.unit(total,DrOverview.symptomKey(d.unit))}.`,220), n=d.daily.length, w=780/n;
 d.daily.forEach((row,i)=>{const x=55+i*w, height=130*row.count/max;svg.append(el('rect',{x,y:160-height,width:Math.max(1,w-2),height,fill:accent}));if(n<=15||i===0||i===n-1||i%Math.ceil(n/6)===0)text(svg,x,184,Number(row.date.slice(8,10))+'. '+Number(row.date.slice(5,7))+'.',{'font-size':13})});text(svg,10,32,max);text(svg,18,164,'0');line(svg,50,160,840,160,'#ddd');const onset=d.report.onset&&d.report.onset.slice(0,10);const idx=d.daily.findIndex(x=>x.date===onset);if(idx>=0){const x=55+(idx+.5)*w;svg.append(el('line',{x1:x,y1:20,x2:x,y2:160,stroke:'#333','stroke-dasharray':'4 4'}));text(svg,55,207,'Začiatok: '+onset)}
 const dates=[...new Set(d.events.map(e=>e.date))];dates.forEach(date=>{const i=d.daily.findIndex(row=>row.date===date);if(i>=0)svg.append(el('circle',{cx:55+(i+.5)*w,cy:13,r:4,fill:'#333'}))});if(dates.length){const section=svg.parentNode;section.append(html('p','● Dostupné udalosti (bod nad dňom, ak je v grafe): '+d.events.map(e=>`${e.date} · ${e.kind} (${e.source})`).join('; ')+'.'))}}
 const sun=d.sunset_series;if(sun.length){const diffs=sun.map(x=>x.onset-x.sunset).sort((a,b)=>a-b), median=diffs.length%2?diffs[(diffs.length-1)/2]:(diffs[diffs.length/2-1]+diffs[diffs.length/2])/2;const svg=chart(root,'Začiatok chýb DSL a západ slnka',`Medián rozdielu začiatku chýb a západu slnka je ${fmt(median)} minút za ${sun.length} dní.`,250);const vals=sun.flatMap(x=>[x.onset,x.sunset]),lo=Math.min(...vals)-30,hi=Math.max(...vals)+30, y=v=>190-(v-lo)*150/(hi-lo), x=i=>60+(sun.length===1?0:i*720/(sun.length-1));[['onset',accent],['sunset',grey]].forEach(([key,color])=>{const pts=sun.map((p,i)=>`${x(i)},${y(p[key])}`);if(pts.length>1)svg.append(el('polyline',{points:pts.join(' '),fill:'none',stroke:color,'stroke-width':2}));sun.forEach((p,i)=>svg.append(el('circle',{cx:x(i),cy:y(p[key]),r:2.5,fill:color}))) });const time=m=>`${String(Math.floor(m/60)).padStart(2,'0')}:${String(Math.round(m%60)).padStart(2,'0')}`;text(svg,0,45,time(hi));text(svg,0,194,time(lo));text(svg,60,220,sun[0].date.slice(0,10));text(svg,780,220,sun[sun.length-1].date.slice(0,10),{'text-anchor':'end'});text(svg,60,244,'● Začiatok chýb',{fill:accent});text(svg,260,244,'● Západ slnka',{fill:grey})}
 const attr=({hero_dsl:'street',cell_gps:'site',churn_sms:'segment'})[d.case];if(inv.length&&d.records.length){const groups=new Map();inv.forEach(row=>{const k=row[attr];if(!k)return;const g=groups.get(k)||{total:0,affected:0};g.total++;if(affected.has(row[d.inventory_key]))g.affected++;groups.set(k,g)});const rows=[...groups].sort((a,b)=>b[1].affected/b[1].total-a[1].affected/a[1].total);if(rows.length){const top=rows[0],svg=chart(root,'Podiel dotknutých podľa skupiny',`Najvyšší podiel má ${top[0]}: ${top[1].affected} z ${top[1].total} (${fmt(top[1].affected/top[1].total*100)} %).`,rows.length*38+20);rows.forEach(([name,g],i)=>{const y=i*38+23;text(svg,0,y,name);line(svg,240,y-5,700,y-5,'#eee');line(svg,240,y-5,240+460*g.affected/g.total,y-5,accent);text(svg,720,y,`${g.affected} / ${g.total} · ${fmt(g.affected/g.total*100)} %`)})}}
 if(suspects.length){const sums=suspects.reduce((a,s)=>a+s.fits.length+s.does_not_fit.length,0);const svg=chart(root,'Dôkazy pri hypotézach',`Pri ${suspects.length} hypotézach je spolu ${sums} vyhodnotených vzťahov; ostatné sú neznáme.`,suspects.length*58+10);suspects.forEach((s,i)=>{const y=22+i*58;text(svg,0,y,s.name);text(svg,0,y+23,`Sedí: ${s.fits.length}   ·   Nesedí: ${s.does_not_fit.length}   ·   Nevieme: ${s.unknown.length}`);let x=480;const all=s.fits.length+s.does_not_fit.length+s.unknown.length||1;[[s.fits.length,accent],[s.does_not_fit.length,'#777'],[s.unknown.length,'#ddd']].forEach(([n,c])=>{const w=370*n/all;svg.append(el('rect',{x,y:y+10,width:w,height:14,fill:c}));x+=w})})}
 }
 return {render};
})();
