(function(){
    // Insert styles once
    if (!document.getElementById('di-styles')) {
        var style = document.createElement('style');
        style.id = 'di-styles';
        style.textContent = "\
.di-container{line-height:1.45;margin:14px 0 22px;padding:0 0 14px;border-bottom:1px solid #e5e5e5;}\
.di-header{font-weight:700;font-size:18px;margin:4px 0 8px;}\
.di-section{margin:6px 0;}\
.di-risk-high{background:#8f004a;color:#fff;padding:2px 4px;border-radius:2px;display:inline-block;margin:4px 0;}\
.di-risk-medium{background:#f58abd;color:#000;padding:2px 4px;border-radius:2px;display:inline-block;margin:4px 0;}\
.di-risk-low{background:#ddd;color:#000;padding:2px 4px;border-radius:2px;display:inline-block;margin:4px 0;}\
\
.di-button{background:#E20074;color:#fff;border:none;padding:6px 12px;border-radius:3px;cursor:pointer;font-size:0.9rem;}\
.di-button:disabled{opacity:0.6;cursor:not-allowed;}\
.di-note{font-size:0.85rem;color:#555;margin:2px 0;}\
.di-list{list-style:none;padding-left:0;margin:4px 0;}\
.di-list li{margin:4px 0;}\
.di-choice{margin:14px 0;}\
.di-bar{display:grid;grid-template-columns:minmax(0,1.2fr) minmax(60px,1fr) 52px;gap:10px;align-items:center;font-size:13px;padding:3px 0;}\
.di-track{height:8px;background:#eee;border-radius:4px;overflow:hidden;}\
.di-track i{display:block;height:100%;background:#f58abd;}\
.di-chosen{font-weight:700;}\
.di-chosen .di-track i{background:#E20074;}\
.di-tag{display:inline-block;font-size:11px;font-weight:700;padding:1px 6px;margin-right:8px;border-radius:3px;}\
.di-ok{background:#fce4f0;color:#8f004a;}\
.di-no{background:#eee;color:#555;}\
.di-warning{border-left:3px solid #E20074;padding-left:8px;}\
";
        document.head.appendChild(style);
    }

    function safeText(text){ return text===null||text===undefined?'—':text; }

    function createEl(tag,cls,text){
        var el=document.createElement(tag);
        if(cls) el.className=cls;
        if(text!==undefined) el.textContent=text;
        return el;
    }

    function anchorRiskBadge(risk){
        var map={
            HIGH:{cls:'di-risk-high',txt:'Vysoké riziko kotvy'},
            MEDIUM:{cls:'di-risk-medium',txt:'Stredné riziko kotvy'},
            LOW:{cls:'di-risk-low',txt:'Nízke riziko kotvy'}
        };
        var obj=map[risk]||map.LOW;
        var span=createEl('span',obj.cls,obj.txt);
        return span;
    }

    function anchoring(target,a){
        if(!a||!target) return;
        var cont=createEl('div','di-container');

        cont.appendChild(createEl('div','di-header','Prvý dojem → Záver'));

        // Headline lines
        if(a.headline){
            if(a.headline.first_impression) cont.appendChild(createEl('div','di-section',a.headline.first_impression));
            if(a.headline.final_verdict) cont.appendChild(createEl('div','di-section',a.headline.final_verdict));
            if(a.headline.why) cont.appendChild(createEl('div','di-section',a.headline.why));
            if(a.headline.bias_warning){
                var warn=createEl('div','di-note di-warning',a.headline.bias_warning);
                cont.appendChild(warn);
            }
        }

        // Risk badge
        if(a.anchor_risk){
            cont.appendChild(anchorRiskBadge(a.anchor_risk));
        }

        // Evidence share
        if(typeof a.evidence_share==='number'){
            var perc=(a.evidence_share*100).toFixed(0);
            cont.appendChild(createEl('div','di-note','Záver stojí z '+perc+' % na dôkazoch'));
        }

        // why_changed (max 3)
        if(Array.isArray(a.why_changed)){
            a.why_changed.slice(0,3).forEach(function(item){
                var sec=createEl('div','di-section');
                // the evidence sentence already contains the question and the answer
                sec.appendChild(createEl('div','di-note',item.evidence||item.question||'—'));
                cont.appendChild(sec);
            });
        }

        // Details for ledger
        if(Array.isArray(a.ledger)){
            var sorted=a.ledger.slice().sort(function(x,y){
                var mx=Math.max(x.prior||0,y.prior||0);
                var my=Math.max(y.prior||0,y.prior||0);
                var maxX=Math.max(x.prior||0,x.posterior||0);
                var maxY=Math.max(y.prior||0,y.posterior||0);
                return maxY-maxX;
            });
            var details=createEl('details');
            var summary=createEl('summary','di-note','Ako sa menili pravdepodobnosti');
            details.appendChild(summary);
            var list=createEl('ul','di-list');
            sorted.slice(0,3).forEach(function(h){
                var li=createEl('li');
                var prior=safeText(h.prior!=null?h.prior.toFixed(1).replace('.',',')+' %':'—');
                var mul=safeText(h.evidence_multiplier!=null?('×'+h.evidence_multiplier.toFixed(2).replace('.',',')):'—');
                var post=safeText(h.posterior!=null?h.posterior.toFixed(1).replace('.',',')+' %':'—');
                li.textContent=h.name+': '+prior+' → '+mul+' → '+post;
                list.appendChild(li);
            });
            details.appendChild(list);
            cont.appendChild(details);
        }

        target.appendChild(cont);
    }

    // Why the engine chose the next source: bars of expected information gain per candidate.
    function choice(target,options){
        if(!target||!options||!options.length) return;
        var cont=createEl('div','di-choice');
        cont.appendChild(createEl('strong','','Prečo ďalší zdroj'));
        cont.appendChild(createEl('div','di-note','Očakávaný informačný prínos pred otvorením zdroja (v bitoch). Vyšší znamená, že viac pomôže rozhodnúť medzi hypotézami.'));
        var max=Math.max.apply(null,options.map(function(o){return o.gain;}))||1;
        options.forEach(function(o){
            var row=createEl('div','di-bar'+(o.chosen?' di-chosen':''));
            var track=createEl('span','di-track'),fill=createEl('i');
            fill.style.width=Math.max(2,Math.round(o.gain/max*100))+'%';
            track.appendChild(fill);
            row.append(createEl('span','',o.title+(o.chosen?' (vybraný)':'')),track,createEl('span','',o.gain.toFixed(3).replace('.',',')));
            cont.appendChild(row);
        });
        target.appendChild(cont);
    }

    function abduction(target,situationId,remove){
        if(!target) return;
        var cont=createEl('div','di-container');

        if(remove){
            cont.appendChild(createEl('div','di-header','Ukážka: čo ak príčinu nepoznáme?'));
            cont.appendChild(createEl('div','di-note','Z kópie znalostnej bázy sa vymaže vedúca príčina. PERUN navrhne nové hypotézy a otestujú sa na dátach. Skutočný výsledok vyššie sa nemení.'));
        }
        var btn=createEl('button','di-button','Objednať nový test');
        cont.appendChild(btn);
        var msgArea=createEl('div','di-section');
        cont.appendChild(msgArea);
        var resultArea=createEl('div');
        cont.appendChild(resultArea);
        target.appendChild(cont);

        btn.addEventListener('click',function(){
            btn.disabled=true;
            btn.textContent='Čakám na návrhy od PERUNa (10 až 30 s)…';
            msgArea.textContent='';
            resultArea.textContent='';

            fetch('/api/abduce?situation='+encodeURIComponent(situationId)+(remove?'&remove='+encodeURIComponent(remove):''))
            .then(r=>{if(!r.ok)throw new Error('HTTP '+r.status);return r.json();})
            .then(data=>{
                if(data.llm_error){
                    msgArea.textContent='Jazykový model nie je dostupný, nové návrhy sa nezískali.';
                    btn.disabled=false;
                    btn.textContent='Objednať nový test';
                    return;
                }
                if(data.triggered===false){
                    msgArea.textContent='Nový test nie je potrebný.';
                    btn.disabled=false;
                    btn.textContent='Objednať nový test';
                    return;
                }

                // Proposals
                if(Array.isArray(data.proposals) && data.proposals.length){
                    data.proposals.forEach(function(p){
                        var pDiv=createEl('div','di-section');
                        var title=p.name+' – '+(p.posterior!=null?(p.posterior*100).toFixed(1)+' %':'—');
                        pDiv.appendChild(createEl('strong','',title));
                        pDiv.appendChild(createEl('div','di-note','Potvrdené predpovede: '+(p.confirmed_by||[]).length+' · vyvrátené: '+(p.refuted_by||[]).length));
                        var more=createEl('details');
                        more.appendChild(createEl('summary','di-note','Zobraziť dôkazy'));

                        var ul=createEl('ul','di-list');
                        (p.confirmed_by||[]).forEach(function(it){
                            var li=createEl('li'); li.appendChild(createEl('span','di-tag di-ok','Potvrdené')); li.appendChild(document.createTextNode(typeof it==='string'?it:(it.evidence||it.question||'—'))); ul.appendChild(li);
                        });
                        (p.refuted_by||[]).forEach(function(it){
                            var li=createEl('li'); li.appendChild(createEl('span','di-tag di-no','Vyvrátené')); li.appendChild(document.createTextNode(typeof it==='string'?it:(it.evidence||it.question||'—'))); ul.appendChild(li);
                        });
                        more.appendChild(ul);
                        pDiv.appendChild(more);
                        resultArea.appendChild(pDiv);
                    });
                }

                // Adopted result
                if(data.adopted){
                    var after=data.after||{};
                    var verdict=after.verdict_name||'—';
                    var status=after.status==='DIAGNOSED'?'potvrdené':'nepotvrdené';
                    var conf=(after.confidence!=null)?(after.confidence*100).toFixed(1)+' %':'—';
                    msgArea.appendChild(createEl('div','di-note','Nová hypotéza prežila test dát: '+verdict));
                    msgArea.appendChild(createEl('div','di-note','Stav: '+status+' (istota '+conf+')'));
                }else{
                    msgArea.appendChild(createEl('div','di-note','Žiadny návrh neprežil test dát, záver ostáva nepotvrdený.'));
                }

                // Footer note
                if(data.proposals && data.proposals.length) resultArea.appendChild(createEl('div','di-note','Návrh dal jazykový model, rozhodli dáta. Uložená odpoveď zo skutočného behu.'));

                btn.disabled=false;
                btn.textContent='Objednať nový test';
            })
            .catch(function(){
                msgArea.textContent='Nastala chyba pri načítaní návrhov.';
                btn.disabled=false;
                btn.textContent='Objednať nový test';
            });
        });
    }

    window.DrInsight={anchoring:anchoring,abduction:abduction,choice:choice};
})();
