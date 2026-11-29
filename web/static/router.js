'use strict';
(()=>{
let initial='';try{initial=decodeURIComponent(location.hash.slice(1))}catch(e){}
const WITH_SITUATION={investigation:'investigation','result-screen':'result',tools:'tools','data-screen':'data',analytics:'analytics','history-screen':'history','route-screen':'route'};
const PLAIN={start:'start','country-view':'country',proof:'proof','places-screen':'places','simulate-screen':'simulate'};
const DETAILS={'Časová os prípadu':'incident-timeline','Zdroje':'sources-button','Hypotézy a dôkazy':'details','Záznamy':'records','Môj záver':'conclusion-open','Postrehy AI':'analyst-open','Správa':'report','Mapa lokality':'map-expand'};
let restoring=Boolean(initial)&&initial!=='detail'&&initial!=='start';
function set(route){if(restoring)return;history.replaceState(null,'',location.pathname+location.search+(route&&route!=='start'?'#'+route:''));try{sessionStorage.setItem('nexus-route',route||'start')}catch(e){}}
function caseRoute(name){return name+'/'+state.id+(state.step>=0?'/'+state.step:'')}
const original=showScreen;
showScreen=screen=>{original(screen);if(PLAIN[screen])set(PLAIN[screen]);else if(WITH_SITUATION[screen]&&state.id)set(caseRoute(WITH_SITUATION[screen]))};
const drawn=render;
render=()=>{drawn();if(!$('investigation').hidden&&state.id)set(caseRoute('investigation'))};
const originalDetail=openDetail;
openDetail=title=>{originalDetail(title);if(DETAILS[title]&&state.id)set('detail/'+DETAILS[title]+'/'+state.id+'/'+state.step)};
window.DrRoute={set};
// A manual edit of the address (or browser back/forward) reloads once, so the
// existing restore logic opens the right screen. replaceState never fires this.
window.addEventListener('hashchange',()=>location.reload());
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function restore(){
 const [name,argument,extra,stepArg]=initial.split('/');
 try{
  for(let i=0;i<100&&!(overview.items.length&&state.data);i++)await wait(100);
  if(name==='tickets'||name==='tasks')await window.DrTickets.openList(name);
  else if(name==='ticket'&&argument)await window.DrTickets.openTicket(Number(argument));
  else if(name==='task'&&argument)await window.DrTickets.openTask(Number(argument));
  else if(name==='places')$('nav-places').click();
  else if(name==='network'&&window.DrPlaces.openNetwork)window.DrPlaces.openNetwork();
  else if(name==='place'&&argument)await window.DrPlaces.openById(argument);
  else if(name==='simulate')await window.DrSimulate.open();
  else if(name==='proof')showScreen('proof');
  else if(name==='country')showScreen('country-view');
  else {
   const isDetail=name==='detail'&&Object.values(DETAILS).includes(argument);
   const caseId=isDetail?extra:argument, requestedStep=isDetail?stepArg:extra;
   if((isDetail||Object.values(WITH_SITUATION).includes(name))&&overview.items.some(item=>item.id===caseId)){
    state.id=caseId;state.data=null;state.disabled=null;state.selected=null;state.mode=null;
    state.step=name==='result'?999:requestedStep!==undefined?Math.max(-1,Number(requestedStep)||0):-1;
    showScreen('investigation');await load();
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
 finally{restoring=false;set(initial);window.__restoreDone?.()}
}
if(restoring)restore();else window.__restoreDone?.();
})();
