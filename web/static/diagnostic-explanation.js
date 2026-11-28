'use strict';
// Uses only the current response: no additional source is read or inferred.
window.DrDiagnosticExplanation = (()=>{
 const el=(tag,text,cls)=>{const x=document.createElement(tag);if(text!==undefined)x.textContent=String(text);if(cls)x.className=cls;return x};
 const list=(section,heading,values,empty)=>{const box=el('section',undefined,'diagnosis-explanation-group');box.append(el('h3',heading));if(!values.length)box.append(el('p',empty));else{const ul=el('ul');values.slice(0,3).forEach(value=>ul.append(el('li',value)));box.append(ul);if(values.length>3){const more=el('button','Ďalšie zistenia v hypotézach a dôkazoch','diagnosis-explanation-more');more.type='button';more.onclick=()=>document.getElementById('details').click();box.append(more)}}section.append(box)};
 function render(root,d){
  if(!d||!Array.isArray(d.suspects)||!d.suspects.length)return;
  const suspects=[...d.suspects].sort((a,b)=>(Number(b.score)||0)-(Number(a.score)||0)),lead=suspects[0],rival=suspects[1],report=d.report||{};
  const value=(s,k)=>Array.isArray(s?.[k])?s[k]:[];
  const leadFits=value(lead,'fits'),rivalConflicts=new Set(value(rival,'does_not_fit'));
  const separates=leadFits.filter(x=>rivalConflicts.has(x));
  const section=el('section',undefined,'diagnosis-explanation');section.append(el('h2','Prečo tento záver'));
  const leadLine=el('p',undefined,'diagnosis-explanation-lead');leadLine.append(el('strong',lead.name),el('span',' · skóre modelu '+lead.score+' %'));section.append(leadLine);
  if(rival)section.append(el('p','Najbližšia alternatíva: '+rival.name+' · skóre modelu '+rival.score+' %.'));
  section.append(el('p','Skóre je hodnotenie modelu z doteraz preverených údajov. Samotné poradie príčinu nepotvrdzuje.','diagnosis-explanation-note'));
  if(rival)list(section,'Čo odlišuje vedúcu hypotézu',separates,'Z dostupných zistení sa nezobrazuje žiadny znak, ktorý súčasne podporuje vedúcu hypotézu a odporuje alternatíve.');
  list(section,'Čo ju podporuje',leadFits,'Zatiaľ nie je dostupné podporujúce zistenie.');
  list(section,'Čo jej odporuje',value(lead,'does_not_fit'),'Zatiaľ nie je dostupné odporujúce zistenie.');
  const missing=(report.missing_data||[]).map(x=>[x.title,x.why].filter(Boolean).join(': '));
  const pending=(d.sources||[]).filter(x=>!x.enabled||!x.consulted).map(x=>x.title+' · '+(!x.enabled?'vypnutý':'zatiaľ nepreverený'));
  const uncertain=[...new Set([...missing,...pending])];
  list(section,'Čo ešte chýba',uncertain,'Ďalší chýbajúci zdroj nie je uvedený.');
  if(report.status&&report.status!=='DIAGNOSED'&&Array.isArray(report.status_reasons)&&report.status_reasons.length){list(section,'Prečo záver zostáva neistý',report.status_reasons,'')}
  root.append(section);
 }
 return {render};
})();
