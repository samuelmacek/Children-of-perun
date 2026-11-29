'use strict';
// The demo catalog contains scenarios, not an archive of real resolved incidents.
window.DrSimilarCases = {
  render(root, items, statuses, currentId, openCase) {
    const make=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e};
    const current=items.find(item=>item.id===currentId);
    const section=make('section',undefined,'similar-cases');
    section.append(make('h2','Podobné situácie'));
    if(!current){section.append(make('p','Porovnanie situácií nie je dostupné.'));root.append(section);return}
    const matches=items.filter(item=>item.id!==currentId&&item.type===current.type&&item.symptom===current.symptom);
    section.append(make('p','Ukážkové scenáre s rovnakým typom a príznakom. Podobnosť neznamená rovnakú príčinu.'));
    if(!matches.length)section.append(make('p','Iný scenár s rovnakým príznakom nie je k dispozícii.'));
    const list=make('ul',undefined,'similar-cases-list');
    const stateLabel={proven:'Vyšetrené v tomto prehliadači · potvrdené',unproven:'Vyšetrené v tomto prehliadači · nepotvrdené',investigating:'Rozpracované v tomto prehliadači'};
    matches.forEach(item=>{
      const row=make('li'),button=make('button',item.city+' · '+item.symptom,'similar-case-link');button.type='button';button.onclick=()=>openCase(item.id);
      row.append(button,make('span',stateLabel[statuses[item.id]]||'Zatiaľ nevyšetrené v tomto prehliadači','similar-case-status'));list.append(row);
    });
    if(matches.length)section.append(list);
    root.append(section);
  }
};
