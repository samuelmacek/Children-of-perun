"""Cross-source evidence and source-availability comparison."""
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st
from drhouse.core.events import timeline
from drhouse.app.model import experiment, source_name, statement


def timeline_view(ds, eng, inv, sources=None):
    allowed = set(ds.sources if sources is None else sources)
    tables = [t for s in allowed if s in ds.sources for t in ds.sources[s].tables]
    tl = timeline(ds, tables=tables)
    spec = ds.meta.get('signal_plot')
    frame = ds.tables.get(spec['table']) if spec and spec['table'] in tables else None
    has_signal = frame is not None and not frame.empty
    st.subheader('Events and signals')
    if tl.empty and not has_signal:
        st.write('No event timeline or signal series is available for the consulted sources.')
    else:
        rows = 2 if has_signal else 1
        fig = make_subplots(rows=rows, cols=1, shared_xaxes=True, vertical_spacing=.12)
        if not tl.empty:
            fig.add_trace(go.Scatter(x=tl.time, y=tl.source, mode='markers', name='Events', customdata=tl[['kind','entity','detail']], hovertemplate='%{x}<br>%{y}<br>%{customdata[0]} · %{customdata[1]}<br>%{customdata[2]}<extra></extra>', marker=dict(color='#E20074', size=9, opacity=.7)), row=1, col=1)
        if has_signal:
            entity, value, time = spec['entity'], spec['value'], spec['time']
            for affected, label, color in [(True, 'Affected', '#E20074'), (False, 'Other entities', '#666')]:
                sub = frame[frame[entity].astype(str).isin(set(map(str, eng.ctx.affected))) == affected]
                series = sub.groupby(time)[value].mean()
                if not series.empty: fig.add_trace(go.Scatter(x=series.index, y=series.values, mode='lines', name=label, line=dict(color=color, width=3)), row=2, col=1)
            fig.update_yaxes(title_text=value, row=2, col=1)
        if eng.ctx.onset is not None:
            for row in range(1, rows+1):
                suffix = str(row) if row > 1 else ''
                fig.add_shape(type='line', x0=eng.ctx.onset, x1=eng.ctx.onset, y0=0, y1=1, xref='x'+suffix, yref='y'+suffix+' domain', line=dict(color='#333', dash='dash', width=2))
        fig.update_layout(height=560 if has_signal else 360, font=dict(size=17, color='#222'), paper_bgcolor='white', plot_bgcolor='white', margin=dict(l=10,r=10,t=20,b=30), legend=dict(orientation='h'), hovermode='closest')
        fig.update_xaxes(nticks=5, showgrid=True, gridcolor='#eee')
        fig.update_yaxes(showgrid=True, gridcolor='#eee')
        st.plotly_chart(fig, width='stretch')
        st.caption(f"Dashed line: onset {eng.ctx.onset}. Hover for event details; up to 400 events per table." + (f" Signal: {spec['title']}." if has_signal else ''))
        if not tl.empty:
            with st.expander('Event details'):
                st.dataframe(tl, hide_index=True, width='stretch')
    onset = next((m for m in inv.measured.values() if m.result.details.get('series') and set(m.sources) <= allowed), None)
    if onset:
        ser = pd.DataFrame(onset.result.details['series'])
        if {'date','onset','m'} <= set(ser):
            st.subheader('Daily error onset and sunset')
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=ser.date, y=ser.onset/60, name='Error onset', mode='lines+markers', line=dict(color='#E20074', width=3)))
            fig.add_trace(go.Scatter(x=ser.date, y=ser.m/60, name='Sunset', mode='lines', line=dict(color='#555', dash='dot', width=3)))
            fig.update_layout(height=320, font=dict(size=17), yaxis_title='Hour of day', xaxis=dict(nticks=5), paper_bgcolor='white', plot_bgcolor='white')
            st.plotly_chart(fig, width='stretch'); st.caption(onset.result.evidence)


def comparison(ds, eng, inv, rep, identity):
    st.header('What if a source is unavailable?')
    st.caption('The affected-entity baseline stays fixed while available evidence changes.')
    enabled = st.multiselect('Sources available to the engine', list(ds.sources), default=list(ds.sources), format_func=lambda s: source_name(ds,s), key='sources::'+identity)
    _, alt_eng, alt_inv, alt_rep = experiment(ds, eng.case, tuple(enabled))
    for col, title, e, i, r in zip(st.columns(2), ['Full data', 'Selected sources'], [eng,alt_eng], [inv,alt_inv], [rep,alt_rep]):
        with col:
            st.subheader(title); st.write(statement(r))
            for h, score in sorted(i.final.posterior.items(), key=lambda x:-x[1])[:5]: st.write(f"{e.hyps[h]['name']} · score {score:.0%}")
            st.write('Status reasons:')
            for reason in r['status_reasons']: st.write('– '+reason)
            st.write('Missing data:')
            if not r['missing_data']: st.write('None identified.')
            for item in r['missing_data']: st.write(f"– {item.get('title', item.get('source',''))}: {item.get('why','')}")
