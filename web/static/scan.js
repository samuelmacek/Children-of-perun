/* Animation shown while an investigation is running. Lists only sources already being checked. */
'use strict';
window.DrScan=(()=>{
 const ns='http://www.w3.org/2000/svg';
 const el=(tag,cls,text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e};
 const svg=(tag,attrs)=>{const e=document.createElementNS(ns,tag);Object.entries(attrs).forEach(([k,v])=>e.setAttribute(k,v));return e};
 let box,bar,list,running=false;
 function build(){
  const anchor=document.getElementById('progress');if(!anchor)return false;
  box=el('div','scan');box.hidden=true;
  const net=svg('svg',{viewBox:'0 0 200 120','aria-hidden':'true',class:'scan-net'});
  const points=[[24,28],[62,98],[96,14],[148,102],[176,34],[22,82]];
  points.forEach(([x,y],i)=>{net.append(svg('line',{x1:x,y1:y,x2:100,y2:60,class:'scan-link',style:`animation-delay:${-i*.27}s`}))});
  points.forEach(([x,y],i)=>net.append(svg('circle',{cx:x,cy:y,r:5,class:'scan-node',style:`animation-delay:${i*.23}s`})));
  net.append(svg('circle',{cx:100,cy:60,r:11,class:'scan-ring'}),svg('circle',{cx:100,cy:60,r:11,class:'scan-core'}));
  const side=el('div','scan-side'),track=el('div','scan-track');bar=el('i');track.append(bar);list=el('ul','scan-list');side.append(track,list);
  box.append(net,side);anchor.after(box);return true;
 }
 function update(data,step){
  if(!box&&!build())return;
  box.hidden=!running||!data||step<0||step>=data.max_step;
  if(box.hidden)return;
  bar.style.width=Math.round((step+1)/(data.max_step+1)*100)+'%';
  const seen=[];data.history.slice(0,step+1).forEach(h=>h.sources.forEach(s=>{if(!seen.includes(s))seen.push(s)}));
  const current=data.history[Math.min(step,data.history.length-1)]?.sources||[];
  const fresh=current.filter(s=>!data.history.slice(0,step).some(h=>h.sources.includes(s)));
  list.replaceChildren(...seen.map(s=>{const now=fresh.includes(s),li=el('li',now?'now':'done');li.append(el('span','scan-dot'),el('span','',s),el('small','',now?'preverujem':'preverené'));return li}));
 }
 return {set(on,data,step){running=on;update(data,step)},update};
})();
