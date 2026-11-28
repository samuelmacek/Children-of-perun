"""A focused, session-only incident workflow."""
from html import escape
import time
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from drhouse.app.model import synthetic, run, markdown_report, source_name, statement
from drhouse.app.operations import arrivals, at_time, state, log
from drhouse.data.generator import SCENARIO_TITLES
from drhouse.app.extras import timeline_view, comparison

STYLE = '''<style>
.block-container {max-width:1200px;padding-top:2rem;padding-bottom:5rem}
h1 {font-size:2.8rem;letter-spacing:-.04em} h2 {letter-spacing:-.025em}
p, label, [data-testid="stMarkdownContainer"] {font-size:1.05rem}
.rank {display:grid;grid-template-columns: minmax(180px,1fr) 2fr 55px;gap:1rem;align-items:center;padding:.6rem 0;border-bottom:1px solid #eee}
.track {height:5px;background:#eee}.fill {height:5px;background:#E20074}
</style>'''
SCENARIOS = list(SCENARIO_TITLES)
STEPS = ['Problem', 'First impression', 'Evidence', 'Suspect changes', 'Conclusion / not proven']

def dataset(s):
    active = st.session_state.get('presenter_active', False)
    return synthetic(s, st.session_state.get('variant', 'hidden') if active else 'hidden', float(st.session_state.get('noise', .3)) if active else .3, int(st.session_state.get('seed', 1)) if active else 1)[0]

def rank(eng, posterior):
    for h, score in sorted(posterior.items(), key=lambda x: -x[1]):
        st.markdown(f'<div class="rank"><span>{escape(str(eng.hyps[h]["name"]))}</span><span class="track"><span class="fill" style="display:block;width:{score*100:.1f}%"></span></span><span>{score:.0%}</span></div>', unsafe_allow_html=True)
    st.caption('Scores compare explanations; they are not probabilities.')

def cases():
    st.title('Open incidents')
    st.write('Choose an incident to understand what happened and decide what to check.')
    mode = st.radio('Data', ['Synthetic telco scenarios', 'Real incidents (RCAEval)', 'Telco alarm storms (Huawei)'], horizontal=True)
    if mode != 'Synthetic telco scenarios':
        from drhouse.data import rcaeval, huawei_alarms
        huawei = mode == 'Telco alarm storms (Huawei)'
        cases = huawei_alarms.list_cases() if huawei else rcaeval.list_cases()
        if not cases:
            name, script = ('Huawei', 'huawei') if huawei else ('RCAEval', 'rcaeval')
            st.info(f'Run `python scripts/download_{script}.py` to download {name} cases.')
        else:
            case = st.selectbox('Case', cases)
            if st.button('Open selected incident', type='primary'):
                st.session_state['real_selection'] = (mode, case); st.switch_page('pages/investigation.py')
        with st.expander('Presenter settings'):
            st.session_state['presenter_active'] = st.toggle('Presenter controls', value=st.session_state.get('presenter_active', False), key='presenter')
        return
    for s in SCENARIOS:
        ds = dataset(s); ev = arrivals(ds); _, eng, _, _ = run(ds); incident = state(s)
        st.subheader(ds.meta['title'])
        st.write(f"{incident['status']} · First recorded event: {ev.iloc[0]['when']} · {len(eng.ctx.affected)} affected entities")
        st.caption('Affected count is based on the complete incident data. Severity is not recorded in the dataset.')
        if st.button('Open incident', key='open_'+s, type='primary'):
            st.session_state.pop('real_selection', None)
            st.session_state['selected_incident'] = s
            st.switch_page('pages/investigation.py')
        st.divider()
    with st.expander('Presenter settings'):
        st.session_state['presenter_active'] = st.toggle('Presenter controls', value=st.session_state.get('presenter_active', False), key='presenter')
        if st.session_state['presenter_active']:
            st.radio('Scenario variant', ['hidden', 'obvious'], key='variant', horizontal=True)
            st.slider('Noise level', 0.0, 1.0, .3, .1, key='noise')
            st.number_input('Seed', 0, 999, 1, key='seed')

def map_view(ds, eng, rnd, cutoff):
    st.subheader('Who and where is affected?')
    inv = eng.ctx.inventory
    if inv is None or eng.ctx.inv_key not in inv:
        st.write('No inventory is available for this point in time.'); return
    key = eng.ctx.inv_key
    affected = set(map(str, eng.ctx.affected))
    if ds.scenario == 'churn_sms':
        st.caption('Groups, not geographic positions.')
        aff = inv[inv[key].astype(str).isin(affected)]
        st.dataframe(aff.groupby(['region','bill_cycle']).size().reset_index(name='Affected customers'), hide_index=True, width='stretch')
        return
    group = 'street' if ds.scenario == 'hero_dsl' else 'site'
    if group not in inv: return
    options = ['street', 'card', 'cpe_model'] if group == 'street' else ['site', 'sector']
    layer = st.selectbox('Colour points by', options, format_func=lambda x: {'cpe_model':'modem model'}.get(x,x.title()))
    st.caption('Schematic layout - positions are illustrative, relations come from the data')
    fig = go.Figure()
    palette = ['#E20074','#222222','#8d5d78','#527c88','#c98e33','#8074ad','#888888','#ba6471']
    values = sorted(inv[layer].astype(str).unique())
    groups = sorted(inv[group].astype(str).unique())
    for val in values:
        subset = inv[inv[layer].astype(str) == val]
        xs=[]; ys=[]; labels=[]; sizes=[]; symbols=[]
        for _, row in subset.iterrows():
            members = inv[inv[group].astype(str) == str(row[group])]
            pos = list(members.index).index(row.name)
            xs.append(pos); ys.append(groups.index(str(row[group]))); labels.append(str(row[key]));
            is_affected = str(row[key]) in affected
            sizes.append(11 if is_affected else 5); symbols.append('circle' if is_affected else 'circle-open')
        fig.add_trace(go.Scatter(x=xs,y=ys,mode='markers',name=val,text=labels,hovertemplate='%{text}<extra></extra>',marker=dict(color=palette[values.index(val)%len(palette)],size=sizes,symbol=symbols)))
    if group == 'street' and 'city' in rnd.sources and 'city_works' in ds.tables:
        works=ds.tables['city_works']
        for _, row in works.iterrows():
            if str(row['street']) in groups:
                fig.add_annotation(x=0,y=groups.index(str(row['street'])),text='Works: '+str(row['description']),showarrow=True,ax=100,ay=-25)
    fig.update_layout(height=max(350,len(groups)*70),paper_bgcolor='white',plot_bgcolor='white',margin=dict(l=10,r=10,t=20,b=20),legend_title_text=layer, xaxis=dict(visible=False),yaxis=dict(tickvals=list(range(len(groups))),ticktext=groups,showgrid=True,gridcolor='#ddd',zeroline=False))
    st.plotly_chart(fig, width='stretch')
    st.caption('Filled, larger points are affected; open points are other inventory entries.')
    selected = st.selectbox('Select a '+group, groups)
    selected_rows = inv[inv[group].astype(str) == selected]
    st.write(f"{sum(selected_rows[key].astype(str).isin(affected))} affected of {len(selected_rows)} {('lines' if group == 'street' else 'sectors')} on {selected}.")
    with st.expander('Affected entities and related records'):
        st.dataframe(selected_rows[selected_rows[key].astype(str).isin(affected)], hide_index=True, width='stretch')
        for source in rnd.sources:
            for table in ds.sources[source].tables:
                frame=ds.tables.get(table)
                if frame is None or frame.empty: continue
                if group in frame: related=frame[frame[group].astype(str)==selected]
                elif key in frame: related=frame[frame[key].astype(str).isin(selected_rows[key].astype(str))]
                else: continue
                if not related.empty:
                    st.write(table); st.dataframe(related.head(100), hide_index=True, width='stretch')
    if group == 'street':
        with st.expander('Cabinets and card membership'):
            st.dataframe(selected_rows[['line_id','dslam','card']], hide_index=True, width='stretch')

def investigation():
    if st.session_state.get('real_selection'):
        from drhouse.app.real_views import render
        return render(*st.session_state['real_selection'])
    s = st.session_state.get('selected_incident', SCENARIOS[0]); ds = dataset(s); ev = arrivals(ds); incident = state(s)
    if not incident.get('opened'):  # open on the full picture; replay can rewind
        incident['clock'] = len(ev)-1; incident['opened'] = True
    incident['clock'] = min(incident['clock'],len(ev)-1)
    st.title(ds.meta['title'])
    st.write(f"{incident['status']} · {ds.meta['symptom_summary']}")
    if st.session_state.get('presenter_active') and ds.truth and st.toggle('Reveal ground truth'):
        st.info(ds.truth.get('explanation', str(ds.truth)))
    if st.button('Back to incident queue'):
        st.switch_page('pages/cases.py')
    if incident['status'] == 'New' and st.button('Acknowledge incident', type='primary'):
        incident['status']='Acknowledged'; log(incident, ev.iloc[incident['clock']]['when'], 'Operator', 'Acknowledged incident'); st.rerun()
    if incident['status'] == 'Acknowledged' and st.button('Start investigation', type='primary'):
        incident['status']='Investigating'; log(incident, ev.iloc[incident['clock']]['when'], 'Operator', 'Started investigation'); st.rerun()
    map_slot = st.container()
    st.subheader('Incident replay')
    speed = st.selectbox('Replay speed', [1,5,20], format_func=lambda n: f'{n} events per second', key='speed_'+s)
    @st.fragment(run_every='1s' if incident['playing'] else None)
    def replay():
        a,b,c=st.columns([1,1,4])
        if a.button('Pause' if incident['playing'] else 'Play', key='play_'+s):
            incident['playing']=not incident['playing']; incident['tick']=time.monotonic(); st.rerun()
        if b.button('Go to latest', key='latest_'+s):
            incident['clock']=len(ev)-1; incident['playing']=False; incident['round']=0; st.session_state['clock_widget_'+s]=incident['clock']; st.rerun()
        idx=c.slider('Recorded events',0,len(ev)-1,incident['clock'],key='clock_widget_'+s)
        if idx != incident['clock']:
            incident['clock']=idx; incident['round']=0; st.rerun()
        if incident['playing'] and time.monotonic()-incident.get('tick', 0) >= 1:
            incident['tick']=time.monotonic()
            incident['clock']=min(len(ev)-1,incident['clock']+speed)
            incident['playing']=incident['clock']<len(ev)-1
            st.session_state['clock_widget_'+s]=incident['clock']; st.rerun()
    replay()
    cutoff=ev.iloc[incident['clock']]['when']
    visible=ev.iloc[:incident['clock']+1]
    st.write(f"Recorded time: **{cutoff}** · {len(visible)} complaints / alarms / cancellations recorded")
    with st.expander('Events so far'):
        st.dataframe(visible.tail(100), hide_index=True, width='stretch')
    try:
        sliced, eng, inv, rep = at_time(ds, cutoff, tuple(incident['unavailable']))
    except Exception as exc:
        st.info('There is not enough recorded data at this time to start the analysis. Move the replay forward.')
        return
    incident['round']=min(incident['round'],len(inv.rounds)-1); rnd=inv.rounds[incident['round']]
    st.caption(f"Analysis round {incident['round']} of {len(inv.rounds)-1} · Sources consulted: {', '.join(source_name(sliced,x) for x in rnd.sources)}")
    @st.fragment(run_every='1s' if incident.get('round_playing') else None)
    def round_replay():
        if st.button('Pause evidence rounds' if incident.get('round_playing') else 'Play evidence rounds', disabled=incident['round'] >= len(inv.rounds)-1):
            incident['round_playing'] = not incident.get('round_playing', False); incident['round_tick'] = time.monotonic(); st.rerun()
        if incident.get('round_playing') and time.monotonic()-incident.get('round_tick', 0) >= 1:
            incident['round_tick'] = time.monotonic(); incident['round'] = min(incident['round']+1, len(inv.rounds)-1)
            incident['round_playing'] = incident['round'] < len(inv.rounds)-1
            log(incident, cutoff, 'Engine', 'Advanced evidence round'); st.rerun()
    round_replay()
    with map_slot:
        map_view(sliced,eng,rnd,cutoff)
    cols=st.columns(len(STEPS))
    for i, name in enumerate(STEPS):
        if cols[i].button(name, key='step_'+str(i), type='primary' if st.session_state.get('step',0)==i else 'secondary'):
            st.session_state['step']=i; st.rerun()
    step=st.session_state.get('step',0)
    if step==0:
        st.header('What happened?')
        st.write(f"{len(eng.ctx.affected)} affected entities identified from the data available by {cutoff}.")
    elif step==1:
        st.header('What would I assume?')
        first=inv.rounds[0]; leader=max(first.posterior,key=first.posterior.get)
        st.write(f"First impression: **{eng.hyps[leader]['name']}**")
        rank(eng,first.posterior)
    elif step==2:
        st.header('What does the evidence say?')
        leader = max(rnd.posterior, key=rnd.posterior.get)
        category = st.radio('Show evidence', ['All', 'Supports', 'Contradicts', 'Untested'], horizontal=True)
        for r in inv.rounds[:incident['round']+1]:
            for obs in r.new_obs:
                m=inv.measured.get(obs)
                if m:
                    likelihood = eng.likelihood(leader, m) if m.result.value is not None else None
                    group = 'Untested' if likelihood is None else 'Supports' if likelihood > .62 else 'Contradicts' if likelihood < .38 else 'Other'
                    if category != 'All' and category != group: continue
                    st.write(f"**{m.question}** · {'Not tested' if m.result.value is None else 'Yes' if m.result.value else 'No'}")
                    st.write(m.result.evidence); st.caption(group + ' · Source: '+', '.join(source_name(sliced,x) for x in m.sources))
                    with st.expander('Source records · '+m.question):
                        for source in m.sources:
                            if source in sliced.sources:
                                for table in sliced.sources[source].tables:
                                    if table in sliced.tables:
                                        st.write(table); st.dataframe(sliced.tables[table].head(100), hide_index=True, width='stretch')
        timeline_view(sliced, eng, inv, rnd.sources)
        map_view(sliced,eng,rnd,cutoff)
    elif step==3:
        st.header('How have the suspects changed?')
        rank(eng,rnd.posterior)
        with st.expander('Why not the first impression?'):
            first=max(inv.rounds[0].posterior,key=inv.rounds[0].posterior.get)
            st.write(eng.hyps[first]['name'])
            for r in inv.rounds[:incident['round']+1]:
                for oid in r.new_obs:
                    m=inv.measured.get(oid)
                    if m and m.result.value is not None:
                        st.write(f"{m.question}: expected {'yes' if eng.expects(first,oid)>=.5 else 'no'}; measured {'yes' if m.result.value else 'no'}. {m.result.evidence}")
    else:
        st.header('What do I do now?')
        if incident['round'] < len(inv.rounds)-1:
            st.write('Not proven yet. Continue collecting evidence before deciding on a cause.')
        else:
            st.subheader(statement(rep))
            for reason in rep['status_reasons']: st.write(reason)
            chain = rep['chain']
            if chain:
                st.graphviz_chart('digraph { rankdir=LR; node [shape=box, style="rounded", color="#E20074"]; '+ ' '.join(f'n{i} [label="{str(x).replace(chr(34), chr(39))}"];' for i,x in enumerate(chain)) + ' '.join(f'n{i} -> n{i+1};' for i in range(len(chain)-1))+' }')
                if rep['status'] != 'DIAGNOSED': st.caption('Candidate chain, not proven.')
            if rep['status']=='DIAGNOSED':
                st.write('**What should I check next?** '+rep['action']); st.write('Reason: '+rep['mechanism'])
                if incident['status'] in ['Investigating','Needs data']:
                    incident['status']='Proven'; log(incident,cutoff,'Engine','Cause proven by available evidence')
                if incident['status']=='Proven' and st.button('Issue work order', type='primary'):
                    incident['status']='Work order issued'; log(incident,cutoff,'Operator','Issued work order in incident record'); st.rerun()
                report=markdown_report(sliced,rep)+'\n## Activity log\n'+ '\n'.join(f"- {x['Time']} · {x['Who']} · {x['What']}" for x in incident['log'])+'\n\nData is synthetic.\n'
                st.download_button('Download incident summary / field work order',report,file_name='incident.md')
            else:
                if incident['status'] in ['Investigating','Proven']:
                    incident['status']='Needs data'; log(incident,cutoff,'Engine','Conclusion needs more data')
                st.write('**Data to collect**')
                for m in rep['missing_data']: st.write(f"- {m.get('title',m.get('source',''))}: {m.get('why','')}")
                if not rep['missing_data']: st.write('Review the status reasons and collect evidence that distinguishes the remaining explanations.')
                report=markdown_report(sliced,rep)+'\n## Activity log\n'+ '\n'.join(f"- {x['Time']} · {x['Who']} · {x['What']}" for x in incident['log'])+'\n\nData is synthetic.\n'
                st.download_button('Download incident report', report, file_name='incident.md')
    if incident['status']=='Work order issued':
        feedback=st.text_area('Technician feedback: what was really found?',value=incident['feedback'])
        if st.button('Close incident',disabled=not feedback.strip()):
            incident['feedback']=feedback; incident['status']='Closed'; log(incident,cutoff,'Technician','Closed incident: '+feedback); st.rerun()
    if incident['status']=='Closed': st.write('Technician feedback: '+incident['feedback'])
    if rnd.next_source:
        st.write(f"**What should I check next?** Consult {source_name(sliced,rnd.next_source)}. Reason: it is the engine’s best available test for separating the remaining explanations.")
        if st.button('Consult next source', type='primary'):
            incident['round']+=1; log(incident,cutoff,'Engine','Consulted '+source_name(sliced,rnd.next_source)); st.rerun()
    if incident['round'] < len(inv.rounds)-1 and st.button('Jump to conclusion'):
        incident['round']=len(inv.rounds)-1; log(incident,cutoff,'Engine','Consulted remaining sources'); st.rerun()
    if incident['round']>0 and st.button('Previous evidence round'):
        incident['round']-=1; st.rerun()
    with st.expander('What if a source is unavailable?'):
        comparison(sliced, eng, inv, rep, s)
    with st.expander('Activity log'):
        if incident['log']: st.dataframe(pd.DataFrame(incident['log']),hide_index=True,width='stretch')
        else: st.write('No actions recorded yet.')
    if st.session_state.get('presenter_active'):
        with st.expander('Source availability'):
            unavailable=st.multiselect('Unavailable sources',list(ds.sources),default=incident['unavailable'],format_func=lambda x: source_name(ds,x))
            if st.button('Apply source availability'):
                incident['unavailable']=unavailable; incident['round']=0; incident['status']='Investigating' if incident['status'] in ['Proven','Needs data','Work order issued'] else incident['status']; log(incident,cutoff,'Operator','Source availability changed: '+(', '.join(unavailable) or 'all available')); st.rerun()
            if unavailable:
                _, _, _, full=at_time(ds,cutoff,())
                st.write('With all sources: '+statement(full))
                st.write('If all remaining sources are consulted: '+statement(rep))
                st.caption('Comparison uses the same recorded time and affected-entity baseline.')

def proof():
    from pathlib import Path
    st.title('Proof and limits')
    st.write('The incident data is synthetic. Scores rank available explanations and are not calibrated probabilities. Missing sources, contradictions and causes outside the knowledge base can prevent a diagnosis.')
    root=Path(__file__).resolve().parents[2]
    for title,file in [('Scenario benchmark','benchmark.csv'),('Incident benchmark','rcaeval_results.csv'),('Alarm benchmark','huawei_results.csv')]:
        st.subheader(title)
        path=root/'data'/file
        if path.exists():
            data = pd.read_csv(path)
            if file == 'rcaeval_results.csv':
                cols = ['ac1', 'ac3', 'fault1', 'first_ac1', 'maxz_ac1']
                scores = data.groupby('system')[cols].mean(); scores.loc['Overall'] = data[cols].mean()
                st.dataframe(scores.reset_index().style.format({c:'{:.1%}' for c in cols}), hide_index=True, width='stretch')
                st.caption('AC@1 and AC@3 measure service ranking; Fault@1 requires the exact fault. Baselines use the first impression and largest anomaly.')
            elif file == 'huawei_results.csv':
                cols = ['top1', 'top3', 'loudest', 'random']
                scores = data.groupby('net')[cols].mean(); scores.loc['Overall'] = data[cols].mean()
                st.dataframe(scores.reset_index().style.format({c:'{:.1%}' for c in cols}), hide_index=True, width='stretch')
                st.caption('Loudest is the most frequent alarm baseline.')
            else:
                cols = [c for c in data if c.startswith('ok_')]
                if cols and not st.session_state.get('presenter_active'):
                    st.dataframe(pd.DataFrame([data[cols].mean()]), hide_index=True, width='stretch')
                else: st.dataframe(data, hide_index=True, width='stretch')
        else: st.write('No local results available.')
