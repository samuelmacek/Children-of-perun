(function(){
 'use strict';
 const el=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e};
 function notice(root,d){
  const sources=d.sources||[],disabled=sources.filter(s=>!s.enabled),pending=sources.filter(s=>s.enabled&&!s.consulted),missing=d.report.missing_data||[];
  if(!disabled.length&&!pending.length&&!missing.length)return;
  const box=el('section',undefined,'differential-notice');box.append(el('strong',d.report.status==='DIAGNOSED'?'Potvrdené bez týchto zdrojov a údajov':'Obmedzenia dostupných zdrojov a údajov'));
  if(disabled.length)box.append(el('p','Vypnuté zdroje: '+disabled.map(s=>s.title).join(', ')));
  if(pending.length)box.append(el('p','Nepreverené zdroje: '+pending.map(s=>s.title).join(', ')));
  if(missing.length)box.append(el('p','Chýbajúce údaje: '+missing.map(m=>m.title+' — '+m.why).join('; ')));
  root.append(box);
 }
 function weakness(history,id){let best=null;for(let i=1;i<history.length;i++){const prev=history[i-1].scores?.[id],next=history[i].scores?.[id];if(!Number.isFinite(prev)||!Number.isFinite(next))continue;const drop=prev-next;if(drop>=5&&(!best||drop>best.drop))best={drop,prev,next,sources:history[i].sources||[]}}return best?'Po zdroji '+(best.sources.join(', ')||'neuvedený')+': '+best.prev+' % → '+best.next+' %':'—'}
 // Table cells keep only the question and the answer; numbers stay in the expandable row.
 function short(text){const m=String(text).match(/^(.+?\?)\s*(Áno|Nie)\./);return m?m[1]+' '+m[2]:String(text)}
 function findings(cell,items){if(!items.length){cell.append(el('span','—'));return}const list=el('ul');items.slice(0,2).forEach(x=>list.append(el('li',short(x))));cell.append(list)}
 function table(root,d){
  const section=el('section',undefined,'differential');section.append(el('h2','Diferenciálna diagnóza'));
  const all=d.suspects||[],first=d.history?.[0]?.leader?.id,second=d.report.second_cause;
  const suspects=all.filter(s=>s.id!=='unknown').slice(0,4);
  const unknown=all.find(s=>s.id==='unknown');if(unknown)suspects.push(unknown);
  const impression=all.find(s=>s.id===first);if(impression&&!suspects.some(s=>s.id===first))suspects.push(impression);
  if(second&&!suspects.some(s=>s.id===second.id)){const extra=(d.suspects||[]).find(s=>s.id===second.id);if(extra)suspects.push(extra)}
  const table=el('table'),head=el('thead'),hr=el('tr');['Príčina','Skóre modelu','Podporuje','Odporuje','Čo ju oslabilo'].forEach(x=>hr.append(el('th',x)));head.append(hr);table.append(head);const body=el('tbody');
  suspects.forEach((s,i)=>{const row=el('tr',undefined,s.id===all[0]?.id?'differential-leader':undefined),name=el('td'),details=el('details'),summary=el('summary',s.name);details.append(summary);if(s.id===all[0]?.id)details.append(el('p','Vedúca hypotéza'));if(s.id===first)name.append(el('span','Prvý dojem','differential-second'));if(second&&second.id===s.id)details.append(el('p','Možná druhá príčina'));[['Všetky podporné zistenia',s.fits||[]],['Všetky protichodné zistenia',s.does_not_fit||[]]].forEach(([title,items])=>{details.append(el('strong',title));const list=el('ul');if(items.length)items.forEach(x=>list.append(el('li',x)));else list.append(el('li','—'));details.append(list)});name.append(details);row.append(name);const score=el('td',s.score+' %');score.setAttribute('data-label','Skóre modelu');row.append(score);const yes=el('td');yes.setAttribute('data-label','Podporuje');findings(yes,s.fits||[]);row.append(yes);const no=el('td');no.setAttribute('data-label','Odporuje');findings(no,s.does_not_fit||[]);row.append(no);const weak=el('td',s.id===first&&s.does_not_fit?.length?short(s.does_not_fit[0]):weakness(d.history||[],s.id));weak.setAttribute('data-label','Čo ju oslabilo');row.append(weak);if(second&&second.id===s.id)name.append(el('span','Možná druhá príčina','differential-second'));body.append(row)});
  table.append(body);section.append(table,el('p','Skóre vyjadruje poradie modelu, nie kalibrovanú pravdepodobnosť.','differential-footnote'));root.append(section);
 }
 function sensitivity(root,report){const section=el('section',undefined,'differential-sensitivity');section.append(el('h2','Vplyv odobratia skupiny dôkazov'));const sensitivity=report.sensitivity;if(!sensitivity){section.append(el('p','Analýza citlivosti nie je dostupná.'));root.append(section);return}const influential=sensitivity.influential||[],flips=influential.filter(x=>x.flip&&x.new_leader_name),sole=influential.filter(x=>x.effect==='sole_evidence');flips.forEach(x=>section.append(el('p','Keby sme nemali dôkaz „'+(x.observation_texts||[]).join('; ')+'“, na prvom mieste by bola príčina: '+x.new_leader_name+'.')));sole.forEach(x=>section.append(el('p','Záver vychádza z jedinej skupiny súvisiacich dôkazov: '+(x.observation_texts||[]).join('; ')+'. Po jej odobratí nemožno určiť nové poradie z dôkazov.')));if(!flips.length&&!sole.length&&(sensitivity.groups||[]).length)section.append(el('p','Vedúca príčina zostane na prvom mieste aj po odobratí ktorejkoľvek jednej skupiny súvisiacich dôkazov.'));if(!(sensitivity.groups||[]).length)section.append(el('p','Na posúdenie zmeny poradia nie sú k dispozícii skupiny dôkazov.'));root.append(section)}
 window.DrDifferential={notice,table,sensitivity,weakness};
})();
