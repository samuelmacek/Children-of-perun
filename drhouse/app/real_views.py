"""Investigation controls for locally loaded benchmark incidents."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from drhouse.app.model import real_case, source_name, statement, markdown_report
from drhouse.app.extras import timeline_view, comparison
from drhouse.data.rcaeval import service_ranking
from drhouse.core.report import evidence_matrix


def render(mode, case):
    huawei = mode == 'Telco alarm storms (Huawei)'
    ds, eng, inv, rep = real_case(case, huawei)
    key = mode + ':' + case
    state = st.session_state.setdefault('real::'+key, {'round': 0})
    idx = min(state['round'], len(inv.rounds)-1); rnd = inv.rounds[idx]
    st.title(ds.meta.get('title', ds.scenario)); st.write(ds.meta.get('symptom_summary', ''))
    if st.button('Back to incident queue'): st.switch_page('pages/cases.py')
    a,b,c = st.columns(3)
    if a.button('Previous evidence round', disabled=idx == 0): state['round'] -= 1; st.rerun()
    if b.button('Consult next source', disabled=idx == len(inv.rounds)-1, type='primary'): state['round'] += 1; st.rerun()
    if c.button('Jump to conclusion', disabled=idx == len(inv.rounds)-1): state['round'] = len(inv.rounds)-1; st.rerun()
    st.caption(f"Round {idx} of {len(inv.rounds)-1} · Sources consulted: " + ', '.join(source_name(ds,s) for s in rnd.sources))
    st.subheader('Current ranking')
    ranking = sorted(rnd.posterior.items(), key=lambda x:-x[1])
    if huawei:
        storm = ds.tables['storm']; loudest = storm.loc[storm.loud_rank == 1, 'alarm'].iat[0]
        st.write(f'Most frequent alarm: {loudest}')
        for alarm, score in [(h,p) for h,p in ranking if h != 'unknown'][:5]: st.write(f'{alarm} · score {score:.1%}' + (' · most frequent' if alarm == loudest else ''))
    else:
        st.write('Service ranking')
        for service, score in service_ranking(rnd.posterior, eng.hyps)[:5]: st.write(f'{service} · score {score:.1%}')
    for h, score in ranking[:5]: st.write(f"{eng.hyps[h]['name']} · score {score:.1%}")
    if st.session_state.get('presenter_active') and ds.truth:
        if st.toggle('Reveal ground truth', key='truth::'+key): st.info(ds.truth.get('explanation', str(ds.truth)))
    if rnd.next_source: st.write('What should I check next? Consult ' + source_name(ds,rnd.next_source))
    st.subheader('Evidence')
    category = st.radio('Show evidence', ['All', 'Supports', 'Contradicts', 'Untested'], horizontal=True)
    leader = ranking[0][0]
    for r in inv.rounds[:idx+1]:
        for oid in r.new_obs:
            m = inv.measured.get(oid)
            if not m: continue
            likelihood = eng.likelihood(leader,m) if m.result.value is not None else None
            group = 'Untested' if likelihood is None else 'Supports' if likelihood > .62 else 'Contradicts' if likelihood < .38 else 'Other'
            if category != 'All' and category != group: continue
            st.write(f'**{m.question}** · {group}'); st.write(m.result.evidence)
            st.caption('Source: '+', '.join(source_name(ds,s) for s in m.sources))
            with st.expander('Source records · '+m.question):
                for s in m.sources:
                    if s in ds.sources:
                        for table in ds.sources[s].tables:
                            if table in ds.tables: st.write(table); st.dataframe(ds.tables[table].head(100), hide_index=True)
    if idx == len(inv.rounds)-1:
        st.subheader(statement(rep))
        for reason in rep['status_reasons']: st.write(reason)
        with st.expander('Why not the first impression?'):
            for rejected in rep['rejected']:
                if rejected['id'] == rep['first_impression']:
                    for k in rejected['killers']: st.write(f"Expected {k['expected']} for {k['question']}; measured {k['answer']}: {k['evidence']}")
        st.write(' → '.join(rep['chain']))
        if rep['status'] == 'DIAGNOSED': st.write('What should I check next? '+rep['action']); st.write(rep['mechanism'])
        else:
            st.write('Data to collect')
            for m in rep['missing_data']: st.write(f"{m.get('title',m.get('source',''))}: {m.get('why','')}")
        st.download_button('Download incident report', markdown_report(ds,rep), file_name='incident.md')
    if idx == len(inv.rounds)-1:
        with st.expander('Evidence matrix across hypotheses'):
            hypotheses = list(eng.hyps)
            matrix = pd.DataFrame(evidence_matrix(eng, inv), columns=['question', 'answer', *hypotheses])
            st.dataframe(matrix, hide_index=True, width='stretch', column_config={h: eng.hyps[h]['name'] for h in hypotheses})
            st.caption('Supports, contradicts, neutral and untested evidence for each explanation.')
    timeline_view(ds, eng, inv, rnd.sources)
    with st.expander('Sources and data quality'):
        st.dataframe(pd.DataFrame([{'Source':s.title,'Tables':', '.join(s.tables),'Reliability':s.reliability,'Timezone':s.tz,'Notes':s.description} for s in ds.sources.values()]),hide_index=True)
        for q in ds.quality: st.write(q)
    if huawei:
        with st.expander('Alarm storm, history and knowledge'):
            alarms = ds.tables['storm'].merge(ds.tables['history'],on='alarm',how='left').merge(ds.tables['knowledge'],on='alarm',how='left')
            st.dataframe(alarms.sort_values('count',ascending=False),hide_index=True)
    else:
        apm = ds.tables.get('apm'); plots=[]
        if apm is not None:
            frontend = next((c for c in sorted(apm.columns) if c.startswith('frontend') and 'external' not in c and c.endswith('_latency-90')),None)
            if frontend: plots.append(('Frontend p90 latency',apm,frontend))
        ranks = service_ranking(rnd.posterior,eng.hyps)
        metrics=[]
        if ranks:
            for oid,m in inv.measured.items():
                obs=eng.obs_defs[oid]; z=m.result.details.get('z')
                if oid.startswith(ranks[0][0]+'|') and obs['primitive']=='metric_shift' and z is not None and pd.notna(z): metrics.append((abs(z),obs['params']))
        if metrics:
            top=max(metrics,key=lambda x:x[0])[1]; plots.append((ranks[0][0]+' top metric',ds.tables.get(top['table']),top['col']))
        for title,frame,col in plots:
            if frame is not None and {'time',col} <= set(frame):
                with st.expander(title): st.plotly_chart(go.Figure(go.Scatter(x=frame.time,y=frame[col],mode='lines',name=col)),width='stretch')
    with st.expander('Raw tables'):
        table=st.selectbox('Table',list(ds.tables)); st.dataframe(ds.tables[table].head(500),hide_index=True)
    comparison(ds,eng,inv,rep,key)
