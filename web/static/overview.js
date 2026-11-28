'use strict';
window.DrOverview=(()=>{
 const ns='http://www.w3.org/2000/svg', colors=['#e20074','#8f004a','#f58abd'];
 const html=(tag,t)=>{const e=document.createElement(tag);if(t!==undefined)e.textContent=t;return e};
 const svg=(tag,a={},t)=>{const e=document.createElementNS(ns,tag);Object.entries(a).forEach(([k,v])=>e.setAttribute(k,String(v)));if(t!==undefined)e.textContent=t;return e};
 function spark(rows){const root=svg('svg',{viewBox:'0 0 100 25','aria-hidden':'true',class:'spark'});if(rows.length){const max=Math.max(1,...rows.map(x=>x.count));root.append(svg('polyline',{points:rows.map((x,i)=>`${i*100/Math.max(1,rows.length-1)},${24-x.count/max*22}`).join(' '),fill:'none',stroke:'#e20074','stroke-width':'1.5'}))}return root}

 const cities={Bratislava:[17.1077,48.1486,-24,40],Trnava:[17.587,48.377,0,-34],Žilina:[18.739,49.223,0,-34], 'Banská Bystrica':[19.146,48.736,0,43],Nitra:[18.088,48.306,0,40],Košice:[21.261,48.716,0,42],Prešov:[21.239,48.998,0,-35],Trenčín:[18.044,48.895,-6,-35],Poprad:[20.298,49.059,0,-35]};
 const project=([lon,lat])=>[65+(lon-16.8)*Math.cos(48.75*Math.PI/180)*170,320-(lat-47.65)*170];
 const path=points=>points.map((p,i)=>{const [x,y]=project(p);return `${i?'L':'M'}${x.toFixed(1)} ${y.toFixed(1)}`}).join(' ')+' Z';
 let geography=null, redraw=null;
 fetch('/sk-geo.json').then(r=>{if(!r.ok)throw Error('map');return r.json()}).then(data=>{geography=data;if(redraw)redraw()}).catch(()=>{const map=document.getElementById('slovakia');if(map)map.textContent='Mapu sa nepodarilo načítať.'});
 function drawMap(items,types,choose){
  const map=document.getElementById('slovakia');map.replaceChildren();
  const root=svg('svg',{viewBox:'0 0 820 400',role:'img','aria-label':'Mapa Slovenska: veľkosť kruhov podľa počtu dotknutých položiek'});map.append(root);
  if(!geography){root.append(svg('text',{x:410,y:200,'text-anchor':'middle'},'Načítavam mapu…'));redraw=()=>drawMap(items,types,choose);return} redraw=null;
  const country=geography.countries.find(c=>c.code==='SVK');
  country.rings.forEach(r=>root.append(svg('path',{d:path(r),class:'country-outline'})));
  [['ČESKO',17.15,49.36],['POĽSKO',19.7,49.72],['RAKÚSKO',16.95,48.03],['MAĎARSKO',19.1,47.85],['UKRAJINA',22.65,49.2]].forEach(([name,lon,lat])=>{const [x,y]=project([lon,lat]);root.append(svg('text',{x,y,class:'country-label','text-anchor':'middle'},name))});
  const rivers={Dunaj:[[17.07,48.15],[17.3,48.04],[17.7,47.86],[18.12,47.76],[18.65,47.76]],Váh:[[19.83,49.05],[19.3,49.08],[18.74,49.22],[18.42,49.12],[18.1,48.9],[17.8,48.55],[17.8,48.3],[18.12,47.76]],Hron:[[20.1,48.85],[19.55,48.8],[19.15,48.74],[19.05,48.58],[18.7,48.57],[18.55,48.3],[18.72,47.82]],Hornád:[[20.2,49.02],[20.55,48.94],[20.9,48.8],[21.26,48.72],[21.25,48.5]]};
  Object.values(rivers).forEach(points=>root.append(svg('path',{d:path(points).slice(0,-2),class:'river'})));
  const max=Math.max(1,...items.map(x=>x.affected));
  items.forEach(s=>{const location=cities[s.city];if(!location)return;const [x,y]=project(location),index=types.indexOf(s.symptom),r=9+17*Math.sqrt(s.affected/max),g=svg('g',{class:'pin',tabindex:'0',role:'button','aria-label':`${s.city}: ${s.symptom}, ${s.affected} dotknutých`});
   g.append(svg('circle',{cx:x,cy:y,r,fill:colors[index],class:'bubble'}),svg('text',{x,y:y+4,'text-anchor':'middle',class:'bubble-letter'},String.fromCharCode(65+index)),svg('text',{x:x+location[2],y:y+location[3],'text-anchor':'middle',class:'map-label'},s.city));
   const tip=svg('g',{class:'map-tooltip','aria-hidden':'true',transform:`translate(${Math.min(650,Math.max(5,x-75))} ${Math.max(4,y-100)})`});tip.append(svg('rect',{width:160,height:67,rx:6}),svg('text',{x:10,y:17},s.city+' · '+s.affected),svg('text',{x:10,y:32},s.unit));const peak=Math.max(1,...s.daily.map(d=>d.count));tip.append(svg('polyline',{points:s.daily.map((d,i)=>`${10+i*140/Math.max(1,s.daily.length-1)},${59-d.count/peak*20}`).join(' '),class:'tooltip-line'}));g.append(tip);
   const select=()=>{root.classList.add('zooming');setTimeout(()=>choose(s.id),250)};g.onclick=select;g.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();select()}};root.append(g)
  });
  const legend=svg('g',{class:'map-legend'});types.forEach((t,i)=>{const y=345+i*17;legend.append(svg('circle',{cx:20,cy:y-4,r:7,fill:colors[i]}),svg('text',{x:20,y:y-1,'text-anchor':'middle',class:'legend-letter'},String.fromCharCode(65+i)),svg('text',{x:32,y},t))});root.append(legend)
 }
 function render(items,status,filter,metric,choose){
  const types=[...new Set(items.map(x=>x.symptom))], filtered=items.filter(x=>(filter.type==='all'||x.symptom===filter.type)&&(filter.status==='all'||(status[x.id]||'new')===filter.status));
  const chips=(root,options,current,change)=>{root.replaceChildren();options.forEach(([id,label])=>{const b=html('button',label);b.className=id===current?'active':'';b.setAttribute('aria-pressed',String(id===current));b.onclick=()=>change(id);root.append(b)})};
  const filters=document.getElementById('filters');filters.replaceChildren();const type=html('div'),st=html('div');filters.append(type,st);chips(type,[['all','Všetky problémy'],...types.map(t=>[t,t])],filter.type,v=>{filter.type=v;render(items,status,filter,metric,choose)});chips(st,[['all','Všetky stavy'],['new','Nové'],['proven','Potvrdené'],['unproven','Nepotvrdené']],filter.status,v=>{filter.status=v;render(items,status,filter,metric,choose)});
  document.getElementById('measure').textContent='Veľkosť kruhu: počet unikátnych dotknutých položiek v situácii';
  const totals=document.getElementById('totals');totals.replaceChildren();[['Situácie',filtered.length],...types.filter(t=>filtered.some(x=>x.symptom===t)).map(t=>{const group=filtered.filter(x=>x.symptom===t);return [group[0].unit,group.reduce((n,x)=>n+x.records,0)]})].forEach(([l,n])=>{const p=html('p');p.append(html('strong',String(n)),html('span',l));totals.append(p)});
  drawMap(filtered,types,choose);
  const list=document.getElementById('situations');list.replaceChildren();[...filtered].sort((a,b)=>b.affected-a.affected).forEach(s=>{const b=html('button');b.className='incident';const copy=html('span');copy.append(html('strong',s.city),html('small',s.symptom+' · '+s.records+' '+s.unit+' · '+({new:'Nové',proven:'Potvrdené',unproven:'Nepotvrdené'}[status[s.id]||'new'])));b.append(copy,spark(s.daily),html('strong',String(s.affected)));b.onclick=()=>choose(s.id);list.append(b)});if(!filtered.length)list.append(html('p','Žiadne situácie pre zvolené filtre.'));
  const chart=document.getElementById('overview-chart');chart.replaceChildren();chart.append(html('h2','Výskyty príznakov podľa dní'));const panels=html('div');panels.className='daily-panels';types.forEach((t,j)=>{const group=filtered.filter(x=>x.symptom===t);if(!group.length)return;const dates=[...new Set(group.flatMap(x=>x.daily.map(d=>d.date)))].sort(), vals=dates.map(date=>group.reduce((n,x)=>n+(x.daily.find(d=>d.date===date)?.count||0),0)), peak=Math.max(1,...vals), panel=html('section');panel.append(html('h3',t+' · '+group[0].unit));const graph=svg('svg',{viewBox:'0 0 250 100',role:'img','aria-label':t+': '+group[0].unit+' podľa dní'});vals.forEach((n,i)=>{const h=n/peak*65;graph.append(svg('rect',{x:i*240/Math.max(1,dates.length),y:75-h,width:Math.max(1,240/Math.max(1,dates.length)-1),height:h,fill:colors[j]}))});if(dates.length)graph.append(svg('text',{x:0,y:95},dates[0]),svg('text',{x:245,y:95,'text-anchor':'end'},dates[dates.length-1]),svg('text',{x:0,y:9},String(peak)));panel.append(graph);panels.append(panel)});chart.append(panels);

 }
 return {render,spark};
})();
