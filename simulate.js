'use strict';
// Blind trial for the jury: pick a fault, let the engine diagnose it, then reveal what was really simulated.
(()=>{
const el=(tag,cls,...children)=>{const e=node(tag,undefined,cls);e.append(...children.filter(Boolean));return e};
const text=(tag,value,cls)=>node(tag,value,cls);
const CONDITIONS=[['all','Bežné podmienky'],['noisy','Veľa rušivých a nesúvisiacich záznamov'],['missing','Kľúčový zdroj dát je vypnutý'],['unknown','Systém skutočnú príčinu nepozná (vymazaná zo znalostí)']];
const OUTCOME={correct:['Zhoda: systém potvrdil správnu príčinu.','ok'],leading:['Systém nič nepotvrdil, správna príčina však viedla.','brand'],abstained:['Systém príčinu nepotvrdil. Nesprávny záver nevydal.','warn'],wrong:['Nezhoda: systém potvrdil nesprávnu príčinu.','warn']};
let options=null,tally={correct:0,leading:0,abstained:0,wrong:0},counted=new Set(),sequence=0;
const select=(label,values)=>{const s=node('select');s.setAttribute('aria-label',label);values.forEach(([v,l])=>{const o=node('option',l);o.value=v;s.append(o)});return s};
const field=(label,control)=>el('label','ticket-field',text('span',label),control);
async function get(url){const response=await fetch(url);if(!response.ok)throw Error(response.status);return response.json()}
const score=()=>{const total=Object.values(tally).reduce((a,b)=>a+b,0);return total?'Odhalené skúšky v tomto okne: '+total+' · správne potvrdené '+tally.correct+' · nepotvrdené '+(tally.leading+tally.abstained)+' · nesprávne potvrdené '+tally.wrong:''};

function showResult(root,run){
 const counter=text('p',score(),'ticket-note');
 const steps=el('ol','simulate-steps',...run.steps.map(s=>el('li','',text('strong',s.sources.join(', ')),text('span','Vedie: '+s.leader+' ('+s.score+' %)'),...s.findings.map(f=>text('small',f)))));
 const truth=el('div','simulate-truth'),reveal=node('button','Odhaliť skutočnú príčinu','primary');
 reveal.onclick=async()=>{
  reveal.disabled=true;
  try{
   const answer=await get('/api/simulate/reveal?token='+encodeURIComponent(run.token));
   if(!counted.has(run.token)){counted.add(run.token);tally[answer.outcome]++}
   let check='';
   if(window.crypto?.subtle){const bytes=new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(answer.truth_id+'|'+answer.salt)));check=[...bytes].map(b=>b.toString(16).padStart(2,'0')).join('')===run.seal?'Pečať sedí: príčina bola daná pred diagnózou a nezmenila sa.':'Pečať nesedí.'}
   const [message,tone]=OUTCOME[answer.outcome];
   truth.replaceChildren(...[text('h3','Skutočná simulovaná príčina'),text('p',answer.truth,'ticket-solution'),text('span',message,'pill pill-'+tone),answer.removed_from_knowledge?text('p','Túto príčinu sme systému pred skúškou vymazali zo znalostí.','ticket-note'):null,check?text('p',check,'ticket-note'):null].filter(Boolean));
   if(answer.lead&&answer.lead!=='none'){
    const verdict=answer.fooled?'Systém sa nechal nachytať: vedenie sa zmenilo na cieľ zavádzajúcej stopy.'
     :answer.changed?'Stopa zmenila poradie, ale systém nepotvrdil jej cieľ.'
     :'Systém sa nenechal nachytať: vedenie zostalo rovnaké.';
    truth.append(text('h3','Zavádzajúca stopa (simulácia)'),
     text('p','Do dát sme pridali: '+answer.lead_name+'.','ticket-note'),
     text('p','Pred pridaním stopy viedol '+answer.baseline_verdict+', po pridaní '+answer.lead_verdict+'.','ticket-note'),
     text('p',verdict,answer.fooled?'pill pill-warn':'ticket-note'));
   }
   const repairBox=el('div','simulate-repair');
   const repairTitle=text('h3','Overenie po simulovanej oprave');
   const repairNote=text('p','Vygenerujeme dáta po simulovanej oprave. Nejde o skutočnú opravu ani o meranie zo siete.','ticket-note');
   const repairOutput=el('div','');
   const buttons=['correct','incorrect'].map(kind=>{
    const b=node('button',kind==='correct'?'Simulovať správnu opravu':'Simulovať nesprávnu opravu','');
    b.type='button';
    b.onclick=async()=>{
     buttons.forEach(x=>x.disabled=true);
     repairOutput.replaceChildren(text('p','Generujem dáta po simulovanej oprave…','ticket-note'));
     try{
      const result=await get('/api/simulate/repair?'+new URLSearchParams({token:run.token,kind}));
      const s=result.symptoms;
      const lines=[
       text('p',result.repair_label+' · '+result.repair_time+' · '+result.target,'ticket-solution'),
       text('p','Pred opravou: '+(s.before_per_day!==undefined?s.before_per_day+' '+s.unit+' ('+s.before_count+' ohlásení)':s.before_share+' % '+s.unit+' ('+s.before_count+')'),'ticket-note'),
       text('p','Po oprave: '+(s.after_per_day!==undefined?s.after_per_day+' '+s.unit+' ('+s.after_count+' ohlásení)':s.after_share+' % '+s.unit+' ('+s.after_count+')'),'ticket-note'),
      ];
      if(s.before_crc!==undefined)lines.push(text('p','Priemerné chyby CRC na dotknutých linkách: pred '+s.before_crc+', po '+s.after_crc+'.','ticket-note'));
      lines.push(text('p',result.verdict,result.receded?'pill pill-ok':'pill pill-warn'));
      lines.push(text('p',result.note,'ticket-note'));
      repairOutput.replaceChildren(...lines);
     }catch(e){repairOutput.replaceChildren(text('p','Simuláciu opravy sa nepodarilo spustiť.','ticket-message error'))}
     buttons.forEach(x=>x.disabled=false);
    };
    return b;
   });
   repairBox.append(repairTitle,repairNote,el('div','ticket-row',...buttons),repairOutput);
   truth.append(repairBox);
   counter.textContent=score();reveal.hidden=true;
  }catch(e){truth.replaceChildren(text('p','Odhalenie sa nepodarilo. Spustite skúšku znova.','ticket-message error'));reveal.disabled=false}
 };
 root.replaceChildren(
  el('section','ticket-card '+(run.confirmed?'ticket-solved':'ticket-next-step'),text('h3',run.confirmed?'Diagnóza: príčina potvrdená':'Diagnóza: príčinu nepotvrdzujem'),text('p',(run.confirmed?'':'Vedúca hypotéza: ')+run.verdict+' ('+run.score+' %)','ticket-solution'),
   run.action?text('p','Odporúčaný zásah: '+run.action):text('p','Odporúčaný zásah systém neponúka, kým príčinu nepotvrdí.','ticket-note'),
   run.unavailable.length?text('p','Nedostupné zdroje: '+run.unavailable.join(', '),'ticket-note'):null),
  el('section','ticket-card',text('h3','Ďalší podozriví'),...run.suspects.map(s=>text('p',s.name+' · '+s.score+' %')),run.lead&&run.lead!=='none'?text('p','Zavádzajúca stopa v dátach: '+run.lead_name+'.','ticket-note'):null),
  el('section','ticket-card',text('h3','Ako k tomu dospel'),steps),
  el('section','ticket-card',text('p','Číslo náhodných dát: '+run.seed+' · pečať príčiny: '+run.seal.slice(0,16)+'…','ticket-note'),el('div','ticket-row',reveal),truth,counter));
}

async function open(){
 showScreen('simulate-screen');const root=$('simulate-content');
 try{options=options||await get('/api/simulate/options')}catch(e){root.replaceChildren(text('p','Skúška potrebuje bežiaci server.','ticket-message error'));return}
 if(root.childElementCount&&root.querySelector('form'))return;
 const network=select('Typ siete',Object.entries(options).map(([id,v])=>[id,v.name])),cause=select('Skrytá príčina',[]),condition=select('Podmienky',CONDITIONS),lead=select('Zavádzajúca stopa (simulácia)',[]);
 const fill=()=>{cause.replaceChildren(...[['random','Náhodná, nikto ju nevidí'],['hidden',options[network.value].causes.hidden],['obvious',options[network.value].causes.obvious]].map(([v,l])=>{const o=node('option',l);o.value=v;return o}));
  lead.replaceChildren(...Object.entries(options[network.value].leads||{none:'Žiadna'}).map(([v,l])=>{const o=node('option',l);o.value=v;return o}))};
 network.onchange=fill;fill();
 const run=node('button','Spustiť skúšku','primary');run.type='submit';
 const output=el('div','ticket-main');
 const form=el('form','ticket-card ticket-form',field('Typ siete',network),field('Skrytá príčina',cause),field('Podmienky',condition),field('Zavádzajúca stopa',lead),el('div','ticket-row',run));
 form.onsubmit=async e=>{e.preventDefault();run.disabled=true;const n=++sequence;output.replaceChildren(text('p','Generujem nové dáta a vyšetrujem…','ticket-note'));
  try{const result=await get('/api/simulate/start?'+new URLSearchParams({network:network.value,cause:cause.value,condition:condition.value,lead:lead.value}));if(n===sequence)showResult(output,result)}
  catch(err){if(n===sequence)output.replaceChildren(text('p','Skúšku sa nepodarilo spustiť.','ticket-message error'))}
  run.disabled=false};
 root.replaceChildren(text('p','Porota vyberie poruchu. Vzniknú k nej nové náhodné dáta a systém ju diagnostikuje bez toho, aby poznal odpoveď. Ide o simulované dáta zo štyroch typov príčin, nie o dáta zo skutočnej siete.','ticket-note'),form,output);
}
$('simulate-open').onclick=open;
window.DrSimulate={open};
})();
