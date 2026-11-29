'use strict';
// Briefing texts are prepared only after an explicit click. Nothing is sent automatically.
(()=>{
const make=(tag,value,cls)=>{const e=document.createElement(tag);if(tag==='button')e.type='button';if(value!==undefined)e.textContent=value;if(cls)e.className=cls;return e};
let busy=false;

function mount(root,caseId,step,disabled){
 if(!root)return;
 const card=make('section',undefined,'ticket-card');
 card.append(make('h3','Texty na odoslanie'));
 card.append(make('p','Texty sa pripravia až po kliknutí. Nič sa neodosiela automaticky.','ticket-note'));

 const prepare=make('button','Pripraviť texty','primary');
 const row=make('div',undefined,'ticket-row');
 row.append(prepare);
 const status=make('p',undefined,'ticket-note');
 const error=make('p',undefined,'ticket-message error');
 error.setAttribute('role','alert');
 const output=make('div');
 card.append(row,status,error,output);
 root.append(card);

 function copyField(labelText,value){
  const field=make('div',undefined,'briefing-field');
  const label=make('label',labelText);
  const area=make('textarea');
  area.value=value;
  area.rows=labelText==='Text pre zákazníka'?4:6;
  area.setAttribute('aria-label',labelText);
  const actions=make('div',undefined,'ticket-row');
  const copy=make('button','Kopírovať','secondary');
  const note=make('p',undefined,'ticket-note');
  note.setAttribute('role','status');
  copy.onclick=async()=>{
   try{
    if(navigator.clipboard&&navigator.clipboard.writeText)await navigator.clipboard.writeText(area.value);
    else if(typeof document.execCommand==='function'){
     const temp=make('textarea');temp.value=area.value;document.body.append(temp);temp.select();document.execCommand('copy');temp.remove();
    }else throw Error();
    note.textContent='Skopírované.';
   }catch(e){note.textContent='Kopírovanie sa nepodarilo. Text označte a skopírujte ručne.'}
  };
  actions.append(copy,note);
  field.append(label,area,actions);
  return field;
 }

 function show(data){
  output.replaceChildren();
  const source=data&&data.source==='perun'?'Text pre dispečera navrhol Perun, SMS zákazníkom je zo šablóny':'Oba texty sú zo šablóny';
  output.append(make('p',source,'ticket-note'));
  output.append(copyField('Text pre dispečera',String(data?.dispatcher||'')));
  output.append(copyField('Text pre zákazníka',String(data?.customer_message||'')));
  output.append(make('p','Pred odoslaním skontrolujte. Appka nič neodosiela.','ticket-note'));
 }

 prepare.onclick=async()=>{
  if(busy)return;
  if(!caseId){error.textContent='Chýba prípad, texty sa nedajú pripraviť.';return}
  busy=true;prepare.disabled=true;error.textContent='';output.replaceChildren();
  status.className='ticket-note is-loading';status.textContent='Pripravujem texty…';
  try{
   const params=new URLSearchParams({situation:String(caseId),step:String(Math.max(0,Number(step)||0))});
   if(disabled!==null&&disabled!==undefined){
    params.set('configured','1');
    const items=Array.isArray(disabled)?disabled:typeof disabled==='string'?[disabled]:[];
    items.forEach(item=>params.append('disabled',String(item)));
   }
   const response=await fetch('/api/briefing?'+params.toString());
   if(!response.ok)throw Error();
   show(await response.json());
   status.textContent='';
  }catch(e){
   status.textContent='';
   error.textContent='Texty sa nepodarilo pripraviť. Skúste to znova.';
   output.replaceChildren();
  }finally{
   status.className='ticket-note';
   busy=false;prepare.disabled=false;
  }
 };
}

window.DrBriefing={mount};
})();
