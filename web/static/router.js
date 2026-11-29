'use strict';
(()=>{
let initial='';try{initial=decodeURIComponent(location.hash.slice(1))}catch(e){}
const WITH_SITUATION={investigation:'investigation','result-screen':'result',tools:'tools','data-screen':'data',analytics:'analytics','history-screen':'history','route-screen':'route'};
const PLAIN={start:'start','country-view':'country',proof:'proof','places-screen':'places','simulate-screen':'simulate'};
const DETAILS={'Časová os prípadu':'incident-timeline','Zdroje':'sources-button','Hypotézy a dôkazy':'details','Záznamy':'records','Môj záver':'conclusion-open','Postrehy AI':'analyst-open','Správa':'report','Mapa lokality':'map-expand'};
let restoring=Boolean(initial)&&initial!=='detail'&&initial!=='start';
let current=initial;
function set(route){if(restoring)return;current=route&&route!=='start'?route:'';history.replaceState(null,'',location.pathname+location.search+(route&&route!=='start'?'#'+route:''));try{sessionStorage.setItem('nexus-route',route||'start')}catch(e){}}
function caseRoute(name){return name+'/'+state.id+(state.step>=0?'/'+state.step:'')}
const original=showScreen;
showScreen=screen=>{original(screen);if(PLAIN[screen])set(PLAIN[screen]);else if(WITH_SITUATION[screen]&&state.id)set(caseRoute(WITH_SITUATION[screen]))};
const drawn=render;
render=()=>{drawn();if(!$('investigation').hidden&&state.id)set(caseRoute('investigation'))};
const originalDetail=openDetail;
openDetail=title=>{originalDetail(title);if(DETAILS[title]&&state.id)set('detail/'+DETAILS[title]+'/'+state.id+'/'+state.step)};
window.DrRoute={set};
// A manual edit of the address (or browser back/forward) opens the screen in place.
// The page is never reloaded here: a reload flashed the overview before returning.
function readHash(){try{return decodeURIComponent(location.hash.slice(1))}catch(e){return ''}}
window.addEventListener('hashchange',()=>{
 const route=readHash();
 // closing a detail restores its own screen (popstate) before this event arrives
 if(restoring||route==='detail'||(route==='start'?'':route)===current)return;
 restoring=true;restore(route||'start');
});
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function restore(target){
 const [name,argument,extra,stepArg]=target.split('/');
 try{
  for(let i=0;i<100&&!(overview.items.length&&state.data);i++)await wait(100);
  if(name==='tickets'||name==='tasks')await window.DrTickets.openList(name);
  else if(name==='ticket'&&argument)await window.DrTickets.openTicket(Number(argument));
  else if(name==='task'&&argument)await window.DrTickets.openTask(Number(argument));
  else if(name==='start'){showScreen('start');renderOverview()}
  else if(name==='places')$('nav-places').click();
  else if(name==='network'&&window.DrPlaces.openNetwork)window.DrPlaces.openNetwork();
  else if(name==='place'&&argument)await window.DrPlaces.openById(argument);
  else if(name==='simulate'){showScreen('start');renderOverview()}
  else if(name==='proof')showScreen('proof');
  else if(name==='country')showScreen('country-view');
  else {
   const isDetail=name==='detail'&&Object.values(DETAILS).includes(argument);
   const caseId=isDetail?extra:argument, requestedStep=isDetail?stepArg:extra;
   if((isDetail||Object.values(WITH_SITUATION).includes(name))&&overview.items.some(item=>item.id===caseId)){
    const step=name==='result'?999:requestedStep!==undefined?Math.max(-1,Number(requestedStep)||0):-1;
    // the same case and step is already loaded: switch screens without fetching or redrawing
    const loaded=state.id===caseId&&state.data&&(step===state.step||(step===999&&state.step>=state.data.max_step));
    if(!loaded){
     state.id=caseId;state.data=null;state.disabled=null;state.selected=null;state.mode=null;state.step=step;
     showScreen('investigation');await load();
    }else if(name==='investigation'||isDetail)showScreen('investigation');
    if(isDetail){if(state.step<0&&['details','records','report','analyst-open'].includes(argument))state.step=0;if(argument==='incident-timeline')openIncidentTimeline();else $(argument).click()}
    else if(name==='result')showScreen('result-screen');
    else if(name==='tools')openTools();
    else if(name==='data')openData();
    else if(name==='analytics')showScreen('analytics');
    else if(name==='route')window.DrRouteScreen?.open(caseId);
    else if(name==='history')$('history-open').click();
   }
  }
 }catch(error){console.error(error)}
 finally{restoring=false;set(target);window.__restoreDone?.()}
}
if(restoring)restore(initial);else window.__restoreDone?.();
})();
