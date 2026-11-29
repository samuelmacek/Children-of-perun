(function(){
    const ACCENT = "#E20074";
    const GRAY = "#737373";
    const BORDER = "#E5E5E5";
    const FONT = "Arial, sans-serif";

    function addStyles(){
        const style = document.createElement("style");
        style.textContent = `
        .rv-container{font-family:${FONT};color:#171717;background:#fff;box-sizing:border-box;}
        .rv-grid{display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));}
        .rv-card{border:1px solid ${BORDER};border-radius:8px;padding:12px;background:#fff;box-shadow:0 1px 3px rgba(0,0,0,0.05);}
        .rv-card-title{font-size:0.9rem;color:${GRAY};margin-bottom:4px;}
        .rv-card-value{font-size:2rem;font-weight:bold;color:${ACCENT};}
        .rv-badge{display:inline-block;padding:2px 6px;border-radius:4px;font-size:0.8rem;color:#fff;margin-left:8px;}
        .rv-badge-yes{background:${ACCENT};}
        .rv-badge-no{background:${GRAY};}
        .rv-details{margin-top:8px;}
        .rv-why{font-size:12px;color:#444444;margin:4px 0 0;line-height:1.45;}
        .rv-plot{width:100%;min-height:320px;margin-top:20px;}
        .rv-container .rv-grid{margin-top:12px;}
        .rv-track{background:#eee;border-radius:4px;margin-bottom:8px;}
        .rv-grid{grid-template-columns:repeat(4,1fr);gap:0;border-bottom:1px solid ${BORDER};}
        .rv-grid .rv-card{border:0;border-radius:0;box-shadow:none;padding:6px 12px 10px 0;}
        .rv-grid .rv-card-title{font-size:12px;}
        .rv-grid .rv-card-value{font-size:24px;}
        .rv-list{margin-top:16px;}
        .rv-list .rv-card{border:0;border-bottom:1px solid ${BORDER};border-radius:0;box-shadow:none;padding:10px 0;display:grid;grid-template-columns:minmax(0,1fr) 150px;column-gap:16px;align-items:center;}
        .rv-list .rv-card>*{grid-column:1;}
        .rv-list .rv-card>.rv-card-title:first-child{color:#171717;font-size:13px;margin:0;}
        .rv-list .rv-card-value{grid-column:2;grid-row:1;text-align:right;font-size:20px;}
        .rv-list .rv-card-value+.rv-card-title{grid-column:2;grid-row:2;text-align:right;font-size:11px;}
        .rv-list .rv-track{max-width:320px;margin-bottom:4px;}
        .rv-list .rv-card-title{font-size:11px;margin:2px 0;}
        .rv-list .rv-details{margin-top:4px;font-size:12px;color:${GRAY};}
        @media(max-width:600px){.rv-grid{grid-template-columns:repeat(2,1fr);}}
        `;
        document.head.appendChild(style);
    }

    function plot(div, traces, layout){
        const ax = a => { const o = Object.assign({automargin:true}, a||{}); if(typeof o.title==="string") o.title={text:o.title}; return o; };
        const lay = Object.assign({paper_bgcolor:"#fff",plot_bgcolor:"#fff",font:{family:FONT},legend:{orientation:"h",y:-0.3},height:320}, layout);
        lay.xaxis = ax(layout.xaxis); lay.yaxis = ax(layout.yaxis);
        if(traces[0] && !traces[0].orientation){ delete lay.xaxis.title; lay.xaxis.tickformat="%d.%m."; lay.hovermode="x unified"; lay.xaxis.hoverformat="%d.%m.%Y"; }
        const titles={"Začiatok chýb":"Začiatok chýb a západ slnka","Vyťaženie":"Vyťaženie prípojky (prah 85)","Počet sťažností":"Sťažnosti po dňoch"};
        if(!lay.title && traces[0] && titles[traces[0].name]) lay.title={text:titles[traces[0].name]};
        if(lay.title) lay.margin=Object.assign({},lay.margin,{t:48});
        delete lay.responsive; delete lay.displayModeBar;
        const draw = () => {
            if(!div.isConnected || !div.clientWidth){ if(div.isConnected) setTimeout(draw,250); return; }
            Plotly.newPlot(div, traces, lay, {responsive:true, displaylogo:false, displayModeBar:"hover"});
        };
        requestAnimationFrame(draw);
    }

    function formatMinutes(min){
        const h = Math.floor(min/60)%24;
        const m = Math.round(min%60);
        return (h<10?"0"+h:h)+":"+(m<10?"0"+m:m);
    }

    function renderNumericCards(root,d){
        const cards = [];
        // leading suspect score
        let lead = d.suspects.reduce((a,b)=>b.score>a.score?b:a);
        cards.push({title:"Skóre vedúceho podozrivého",value:lead?lead.score:"-"});
        // number of evidences supporting (against_rivals false)
        let supportCount = (d.report.support||[]).filter(s=>!s.against_rivals).length;
        cards.push({title:"Počet dôkazov za",value:supportCount});
        // number of excluding (against_rivals true)
        let excludeCount = (d.report.support||[]).filter(s=>s.against_rivals).length;
        cards.push({title:"Počet vylučujúcich znakov",value:excludeCount});
        // missing sources
        let missingCount = (d.report.missing_data||[]).length;
        cards.push({title:"Počet chýbajúcich zdrojov",value:missingCount});

        const grid = document.createElement("div");
        grid.className="rv-grid";
        cards.forEach(c=>{
            const card=document.createElement("div");
            card.className="rv-card";
            const t=document.createElement("div");
            t.className="rv-card-title";
            t.textContent=c.title;
            const v=document.createElement("div");
            v.className="rv-card-value";
            v.textContent=c.value;
            card.appendChild(t);
            card.appendChild(v);
            grid.appendChild(card);
        });
        root.appendChild(grid);
    }

    function renderSuspectsBar(root,d){
        if(!Array.isArray(d.suspects))return;
        const names=d.suspects.map(s=>s.name);
        const scores=d.suspects.map(s=>s.score);
        const div=document.createElement("div");
        div.className="rv-plot";
        root.appendChild(div);
        plot(div,[{type:"bar",orientation:"h",y:names,x:scores,text:scores.map(v=>v+" b."),textposition:"auto",marker:{color:scores.map((v,i)=>v===Math.max(...scores)?ACCENT:"#f58abd")}}],
            {title:{text:"Skóre podozrivých (body zo 100)"},xaxis:{range:[0,100]},yaxis:{autorange:"reversed"},margin:{l:40,r:20,t:40,b:40}});
    }

    function renderEvidenceCards(root,d){
        const supports = d.report.support||[];
        const container=document.createElement("div");
        container.className="rv-list";
        supports.forEach(item=>{
            const card=document.createElement("div");
            card.className="rv-card";

            // extract question (text up to first '.')
            let question=item.text.split('?')[0].trim()+(item.text.includes('?')?'?':'');
            const qEl=document.createElement("div");
            qEl.className="rv-card-title";
            qEl.textContent=question;
            card.appendChild(qEl);

            // Yes/No badge
            const yesNo = /Áno/.test(item.text) ? "Áno" : /Nie/.test(item.text) ? "Nie" : "";
            const badge=document.createElement("span");
            badge.className="rv-badge "+(yesNo==="Áno"?"rv-badge-yes":"rv-badge-no");
            badge.textContent=yesNo;
            qEl.appendChild(badge);

            // key number: picked per observation type, omitted when unclear
            const pick = {line_errors:/dotknutých (x[\d.]+)/, util_high:/v (\d+\/\d+) časových/, onset_sunset:/hodnoty: (\d{1,2}:\d{2})/, card_alarms:/hodnoty: (\d+\/\d+)/}[item.obs] || /(\d+(?:[.,]\d+)?%)/;
            const numMatch = item.text.match(pick);
            if(numMatch){
                const keyEl=document.createElement("div");
                keyEl.className="rv-card-value";
                keyEl.textContent=numMatch[1];
                card.appendChild(keyEl);
                const note={line_errors:"násobok chýb oproti ostatným",util_high:"okien nad prahom vyťaženia",onset_sunset:"prvá nameraná hodnota (celý text nižšie)",card_alarms:"zhôd hlásení karty"}[item.obs];
                if(note){ const n=document.createElement("div"); n.className="rv-card-title"; n.textContent=note; card.appendChild(n); }
            }

            // Comparison bars if pattern exists
            const compMatch=item.text.match(/([\d.,]+)%\s*zo.*v celej populácii\s*([\d.,]+)%/i);
            if(compMatch){
                const val1=parseFloat(compMatch[1].replace(',','.'));
                const val2=parseFloat(compMatch[2].replace(',','.'));
                [["Dotknuté",val1,ACCENT],["Celá populácia",val2,GRAY]].forEach(([label,val,color])=>{
                    const l=document.createElement("div"); l.className="rv-card-title"; l.textContent=label+" "+val+" %";
                    const track=document.createElement("div"); track.className="rv-track";
                    const fill=document.createElement("div"); fill.style.cssText="height:8px;border-radius:4px;background:"+color+";width:"+Math.min(100,val)+"%";
                    track.appendChild(fill); card.append(l,track);
                });
            }

            // A supporting "No" gets an explicit explanation from the expects table.
            if(item.why_supports){
                const why=document.createElement("p");
                why.className="rv-why";
                why.textContent=item.why_supports;
                card.appendChild(why);
            }

            // Full original text in <details>
            const details=document.createElement("details");
            const summary=document.createElement("summary");
            summary.textContent="Zobraziť celý text";
            const txt=document.createElement("div");
            txt.textContent=item.text;
            details.appendChild(summary);
            details.appendChild(txt);
            details.className="rv-details";
            card.appendChild(details);

            container.appendChild(card);
        });
        root.appendChild(container);
    }

    function renderSunsetChart(root,d){
        const series = d.sunset_series;
        if(!Array.isArray(series)||!series.length)return;
        const dates=series.map(s=>s.date);
        const onset=series.map(s=>s.onset);
        const sunset=series.map(s=>s.sunset);
        const all=onset.concat(sunset).filter(v=>v!=null), ticks=[];
        for(let t=Math.floor(Math.min(...all)/60)*60;t<=Math.max(...all)+59;t+=60)ticks.push(t);
        const div=document.createElement("div");
        div.className="rv-plot";
        root.appendChild(div);
        plot(div,[
                {x:dates,y:onset,text:onset.map(v=>v==null?"":formatMinutes(v)),hovertemplate:"%{text}",mode:"lines+markers",name:"Začiatok chýb",line:{color:ACCENT}},
                {x:dates,y:sunset,text:sunset.map(formatMinutes),hovertemplate:"%{text}",mode:"lines+markers",name:"Západ slnka",line:{color:GRAY}}],{
                margin:{l:60,r:20,t:20,b:60},
                yaxis:{title:"Čas", tickmode:"array", tickvals:ticks, ticktext:ticks.map(formatMinutes)},
                xaxis:{title:"Dátum"},
                plot_bgcolor:"#fff",
                paper_bgcolor:"#fff",
                font:{family:FONT},
                legend:{orientation:"h"},});
    }

    function renderGroupedBar(root, seriesObj, title){
        const rows = (seriesObj.rows||[]).slice();
        if(!rows.length)return;
        rows.sort((a,b)=>new Date(a.date)-new Date(b.date));
        const dates = [...new Set(rows.map(r=>r.date))];
        const groups = [...new Set(rows.map(r=>r.group))];
        const data = groups.map(g=>{
            const y = dates.map(d=> {
                const row = rows.find(r=>r.date===d && r.group===g);
                return row?row.value:null;
            });
            return {x:dates, y, name:g, type:"bar", marker:{color:g==="Dotknuté"?ACCENT:"#bbb"}};
        });
        const div=document.createElement("div");
        div.className="rv-plot";
        root.appendChild(div);
        plot(div,data,{
                barmode:"group",
                title:{text:title},
                margin:{l:60,r:20,t:40,b:60},
                yaxis:{title:"Hodnota"},
                xaxis:{title:"Dátum"},
                plot_bgcolor:"#fff",
                paper_bgcolor:"#fff",
                font:{family:FONT},
                legend:{orientation:"h"},});
    }

    function renderUplinkChart(root,d){
        const serie = (d.chart_series||[]).find(s=>s.id==="uplink");
        if(!serie||!serie.rows||!serie.rows.length)return;
        const rows=serie.rows.slice().sort((a,b)=>new Date(a.date)-new Date(b.date));
        const dates=rows.map(r=>r.date);
        const values=rows.map(r=>r.value);
        const threshold=85;
        const div=document.createElement("div");
        div.className="rv-plot";
        root.appendChild(div);
        plot(div,[
                {x:dates,y:values,mode:"lines+markers",name:"Vyťaženie",line:{color:ACCENT}},
                {x:dates,y:Array(values.length).fill(threshold),mode:"lines",name:"Prah 85",line:{dash:"dash",color:GRAY}}],{
                margin:{l:60,r:20,t:20,b:60},
                yaxis:{title:"Vyťaženie (%)"},
                xaxis:{title:"Dátum"},
                plot_bgcolor:"#fff",
                paper_bgcolor:"#fff",
                font:{family:FONT},
                legend:{orientation:"h"},});
    }

    function renderDailyChart(root,d){
        const daily = d.daily;
        if(!Array.isArray(daily)||!daily.length)return;
        const sorted = daily.slice().sort((a,b)=>new Date(a.date)-new Date(b.date));
        const dates=sorted.map(r=>r.date);
        const counts=sorted.map(r=>r.count);
        const div=document.createElement("div");
        div.className="rv-plot";
        root.appendChild(div);
        plot(div,[
                {x:dates,y:counts,type:"bar",marker:{color:ACCENT},name:"Počet sťažností"}],{
                margin:{l:60,r:20,t:20,b:60},
                yaxis:{title:"Počet"},
                xaxis:{title:"Dátum"},
                plot_bgcolor:"#fff",
                paper_bgcolor:"#fff",
                font:{family:FONT},
                legend:{orientation:"h"},});
    }

    function renderResultViz(root,d){
        root.textContent=""; // clear
        addStyles();
        const container=document.createElement("div");
        container.className="rv-container";
        root.appendChild(container);

        // 1. Numeric cards
        renderNumericCards(container,d);

        // 2. Suspects bar chart
        renderSuspectsBar(container,d);

        // 3. Evidence cards
        renderEvidenceCards(container,d);

        // 4. Optional charts
        // Sunsets
        if(Array.isArray(d.sunset_series) && d.sunset_series.length){
            renderSunsetChart(container,d);
        }
        // CRC
        const crcSeries = (d.chart_series||[]).find(s=>s.id==="crc");
        if(crcSeries){
            renderGroupedBar(container,crcSeries,"Chyby CRC – Dotknuté vs Ostatné");
        }
        // Uplink
        if((d.chart_series||[]).some(s=>s.id==="uplink")){
            renderUplinkChart(container,d);
        }
        // Daily complaints
        if(Array.isArray(d.daily) && d.daily.length){
            renderDailyChart(container,d);
        }
    }

    window.renderResultViz = renderResultViz;
})();
