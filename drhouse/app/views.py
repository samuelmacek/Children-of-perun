"""The five focused views of an investigation."""
from html import escape
import time
from pathlib import Path
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st
from drhouse.app.model import current, experiment, markdown_report, source_name, statement
from drhouse.core.events import timeline
from drhouse.core.report import evidence_matrix
from drhouse.data.generator import GENERATORS, SCENARIO_TITLES
from drhouse.data.rcaeval import list_cases, service_ranking
from drhouse.data import huawei_alarms

ROOT = Path(__file__).resolve().parents[2]
STYLE = """<style>
.block-container {max-width: 1180px; padding-top: 2.5rem; padding-bottom: 5rem;}
h1 {letter-spacing: -.045em; font-weight: 700;}
h2, h3 {letter-spacing: -.025em;}
.stepper {display:flex; gap:4px; overflow-x:auto; margin:1.5rem 0;}
.step {flex:1; min-width:65px; border-top:2px solid #dedede; padding-top:.55rem; font-size:.8rem; color:#666;}
.step.active {border-color:#E20074; color:#171717; font-weight:700;}
.step.done {border-color:#9b9b9b;}
.rank {display:grid; grid-template-columns:minmax(150px, 1fr) 2fr 55px; align-items:center; gap:18px; padding:.65rem 0; border-bottom:1px solid #eee;}
.track {height:4px; background:#eee;} .fill {height:4px; background:#E20074;}
.status-pending {color:#855800;} .status-proven {color:#167344;}
</style>"""

def heading(title, subtitle=None):
    st.title(title)
    if subtitle: st.write(subtitle)

def label(case):
    return case.replace('_', ' · ')

def cases():
    for name, value in st.session_state.get('case_selection', {}).items():
        if name not in st.session_state: st.session_state[name] = value
    st.session_state.setdefault("noise", 0.3)
    st.session_state.setdefault("seed", 1)
    heading("Find an incident", "Choose a case to investigate. Your place in each investigation is saved as you move between pages.")
    mode = st.radio("Dataset", ["Synthetic telco scenarios", "Real incidents (RCAEval)", "Telco alarm storms (Huawei)"], horizontal=True, key="data_mode")
    if mode == "Synthetic telco scenarios":
        st.radio("Incident", list(GENERATORS), format_func=lambda s: SCENARIO_TITLES.get(s, s), key="scenario")
        with st.expander("Case settings"):
            st.slider("Noise level", 0.0, 1.0, step=0.1, key="noise", help="Unrelated tickets, missing data, duplicates and red-herring alarms.")
            st.number_input("Seed", 0, 999, key="seed")
    else:
        huawei = mode == "Telco alarm storms (Huawei)"
        available = huawei_alarms.list_cases() if huawei else list_cases()
        if available:
            st.selectbox("Incident", available, format_func=label, key="real_case_" + mode)
        else:
            st.info(f"No local cases found. Run `python scripts/download_{'huawei' if huawei else 'rcaeval'}.py` to prepare this dataset.")
    with st.expander("Presenter settings"):
        presenter = st.toggle("Presenter mode", key="presenter")
        if presenter:
            if mode == "Synthetic telco scenarios":
                st.radio("Scenario variant (ground truth)", ["hidden", "obvious"], horizontal=True, key="variant")
            st.toggle("Reveal ground truth", key="show_truth")
    selection_keys = ['data_mode', 'scenario', 'noise', 'seed', 'presenter', 'variant', 'show_truth']
    selection_keys += [k for k in st.session_state if k.startswith('real_case_')]
    previous = st.session_state.get('case_selection', {})
    st.session_state['case_selection'] = {**previous, **{k: st.session_state[k] for k in selection_keys if k in st.session_state}}
    st.write("Continue to **Investigation** in the navigation above.")

def case_context():
    identity, data = current()
    return identity, *data

def rank(eng, posterior, limit=8):
    for h, score in sorted(posterior.items(), key=lambda x: -x[1])[:limit]:
        name = escape(str(eng.hyps[h]['name']))
        st.markdown(f'<div class="rank"><span>{name}</span><span class="track"><span class="fill" style="display:block;width:{max(0, min(100, score*100)):.2f}%"></span></span><span>{score:.0%}</span></div>', unsafe_allow_html=True)

def status(rep):
    cls = "status-proven" if rep['status'] == 'DIAGNOSED' else "status-pending"
    st.markdown(f'<h2 class="{cls}">{escape(statement(rep))}</h2>', unsafe_allow_html=True)
    st.write(f"Score {rep['confidence']:.0%} · {rep['status'].title()}")

def reasons(rep):
    st.write("**Status reasons**")
    for reason in rep['status_reasons']: st.write("- " + reason)
    st.write("**Missing data**")
    if rep['missing_data']:
        for m in rep['missing_data']: st.write(f"- {m.get('title', m.get('source', ''))}: {m.get('why', '')}")
    else: st.write("None identified.")

def investigation():
    identity, ds, eng, inv, rep = case_context()
    heading(ds.meta.get('title', ds.scenario), ds.meta.get('symptom_summary', ''))
    key = "round::" + identity
    last = len(inv.rounds) - 1
    st.session_state[key] = min(st.session_state.get(key, 0), last)
    playing_key = "playing::" + identity
    @st.fragment(run_every="2s" if st.session_state.get(playing_key, False) else None)
    def controls():
        idx = st.session_state[key]
        a, b, c, d = st.columns([1, 1, 1, 1.5])
        if a.button("Previous", disabled=idx == 0, key="previous"):
            st.session_state[key] = max(0, idx - 1); st.rerun()
        if b.button("Next", disabled=idx == last, key="next"):
            st.session_state[key] = min(last, idx + 1); st.rerun()
        if c.button("Pause" if st.session_state.get(playing_key, False) else "Play", disabled=idx == last and not st.session_state.get(playing_key, False), key="play"):
            st.session_state[playing_key] = not st.session_state.get(playing_key, False)
            st.session_state[playing_key + ":tick"] = time.monotonic()
            st.rerun()
        if d.button("Jump to end", disabled=idx == last, key="end"):
            st.session_state[key] = last; st.session_state[playing_key] = False; st.rerun()
        steps = ''.join(f'<div class="step {"active" if i == idx else "done" if i < idx else ""}">{"Start" if i == 0 else f"Round {i}"}</div>' for i in range(last + 1))
        st.markdown(f'<div class="stepper" aria-label="Investigation rounds">{steps}</div>', unsafe_allow_html=True)
        if st.session_state.get(playing_key, False):
            if idx < last and time.monotonic() - st.session_state.get(playing_key + ":tick", 0) >= 2:
                st.session_state[key] = idx + 1
                st.session_state[playing_key + ":tick"] = time.monotonic()
                if idx + 1 == last: st.session_state[playing_key] = False
                st.rerun()
    controls()
    idx = st.session_state[key]; rnd = inv.rounds[idx]
    st.caption(f"Round {idx} of {last} · " + (f"Added: {source_name(ds, rnd.added_source)}" if rnd.added_source else "Initial sources"))
    if idx == last:
        status(rep)
        reasons(rep)
        if rep['status'] == 'DIAGNOSED':
            st.write(" → ".join(rep['chain']))
            st.write(f"**Mechanism:** {rep['mechanism']}")
            st.write(f"**Recommended action:** {rep['action']}")
        else:
            with st.expander("Candidate causal chain · unconfirmed"): st.write(" → ".join(rep['chain']))
        if st.session_state.get('case_selection', {}).get('presenter') and st.session_state.get('case_selection', {}).get('show_truth') and ds.truth:
            st.info(f"Ground truth: {ds.truth.get('explanation', ds.truth.get('cause', ''))}")
        st.download_button("Download incident report", markdown_report(ds, rep), file_name="dr-house-report.md", mime="text/markdown")
    else:
        leader = max(rnd.posterior, key=rnd.posterior.get)
        st.subheader(f"Current leader: {eng.hyps[leader]['name']}")
        st.caption("Investigation in progress. Final status is available at the end.")
    st.subheader("Suspects")
    rank(eng, rnd.posterior)
    st.caption("Scores compare hypotheses; they are not calibrated probabilities.")
    if ds.scenario and 'apm' in ds.tables:
        ranks = service_ranking(rnd.posterior, eng.hyps)[:5]
        if ranks:
            with st.expander("Service ranking"):
                for name, score in ranks: st.write(f"{name} · score {score:.1%}")
    with st.expander("How scores changed"):
        fig = go.Figure()
        for h, hyp in eng.hyps.items():
            if len(eng.hyps) > 12 and h not in sorted(rnd.posterior, key=rnd.posterior.get, reverse=True)[:8]: continue
            fig.add_trace(go.Scatter(x=list(range(idx + 1)), y=[r.posterior.get(h, 0) for r in inv.rounds[:idx + 1]], name=hyp['name'], mode='lines+markers', line=dict(color='#E20074' if h == max(rnd.posterior, key=rnd.posterior.get) else '#999', width=2 if h == max(rnd.posterior, key=rnd.posterior.get) else 1)))
        fig.update_yaxes(title='Score', range=[0, 1], tickformat='.0%')
        fig.update_xaxes(title='Round', dtick=1)
        st.plotly_chart(chart_style(fig, 300), width='stretch')
    if 'storm' in ds.tables:
        storm = ds.tables['storm']
        loud = storm.loc[storm['loud_rank'] == 1, 'alarm']
        if not loud.empty: st.caption(f"Loudest alarm: {loud.iloc[0]}")
    with st.expander("Evidence arriving in this round", expanded=idx < last):
        for obs in rnd.new_obs:
            m = inv.measured.get(obs)
            if m:
                answer = 'Untested' if m.result.value is None else ('Yes' if m.result.value else 'No')
                st.write(f"**{m.question}** · {answer}")
                st.write(m.result.evidence)
                st.caption("Source: " + ', '.join(source_name(ds, s) for s in m.sources))
        if not rnd.new_obs: st.write("No new observations in this round.")
    if rnd.next_source:
        st.write(f"Next test: **{source_name(ds, rnd.next_source)}** · expected information gain {rnd.eig.get(rnd.next_source, 0):.2f} bits")
        with st.expander("Compare candidate sources"):
            for s, gain in sorted(rnd.eig.items(), key=lambda x: -x[1]): st.write(f"{source_name(ds, s)} · {gain:.2f} bits")
    with st.expander("Critic's observations"):
        # The critic's verdict has its own acceptance rule; only show its points.
        for p in rnd.critique.get('points', []): st.write(f"**{p.get('kind', 'objection').title()}** · {p.get('text', '')}")
        if not rnd.critique.get('points'): st.write("No objections recorded in this round.")
    if idx == last:
        final_details(ds, eng, inv, rep)

def final_details(ds, eng, inv, rep):
    with st.expander("Why not the first impression?"):
        obvious = next((r for r in rep['rejected'] if r['id'] == rep['first_impression']), None)
        st.write(f"First impression: **{rep['first_impression_name']}**")
        if obvious and obvious['killers']:
            for k in obvious['killers']: st.write(f"**{k['question']}**  \nExpected {k['expected']}; measured {k['answer']}. {k['evidence']}")
        elif rep['first_impression'] == rep['verdict']:
            st.write("The first impression remains the final leader; compare its measured evidence on the Evidence page.")
        else: st.write("No distinguishing contradiction was identified for this explanation.")
    with st.expander("Other explanations"):
        for r in rep['rejected']:
            st.write(f"**{r['name']}** · peak score {r['peak']:.0%} → final score {r['posterior']:.1%}")
            for k in r['killers']: st.write(f"Expected {k['expected']} for {k['question']}; measured {k['answer']}: {k['evidence']}")

    with st.expander("Optional LLM voice-over"):
        from drhouse.core import llm
        if not llm.available():
            st.caption("LLM voice-over is unavailable without a configured perun.env.")
        elif rep["status"] != "DIAGNOSED":
            st.caption("Voice-over is unavailable while the cause is undetermined.")
        else:
            st.caption("Optional external voice-over; it does not change the engine status.")
            lang = st.selectbox("Language", ["English", "Slovak"])
            if st.button("Generate voice-over"):
                st.session_state['llm_narrative:' + str(id(rep))] = llm.house_narrative(rep, lang)
            if st.button("Explore other ideas"):
                st.session_state['llm_brainstorm:' + str(id(rep))] = llm.brainstorm(rep, ds.meta.get('title', ''), [h['name'] for h in eng.hyps.values()])
            if st.session_state.get('llm_narrative:' + str(id(rep))): st.write(st.session_state['llm_narrative:' + str(id(rep))])
            if st.session_state.get('llm_brainstorm:' + str(id(rep))): st.write(st.session_state['llm_brainstorm:' + str(id(rep))])

def chart_style(fig, height=350):
    fig.update_layout(height=height, paper_bgcolor='white', plot_bgcolor='white', font_color='#252525', margin=dict(l=10, r=10, t=20, b=25), legend=dict(orientation='h', y=-.25), hovermode='closest')
    fig.update_xaxes(showgrid=True, gridcolor='#eeeeee', zeroline=False)
    fig.update_yaxes(showgrid=True, gridcolor='#eeeeee', zeroline=False)
    return fig

def evidence():
    identity, ds, eng, inv, rep = case_context()
    heading("Evidence", "Trace the measurements back to their sources and inspect the underlying data.")
    st.subheader("Events and signals")
    tl = timeline(ds)
    signal = ds.meta.get('signal_plot')
    frame = ds.tables.get(signal['table']) if signal else None
    has_signal = frame is not None and not frame.empty
    if not tl.empty or has_signal:
        fig = make_subplots(rows=2 if has_signal else 1, cols=1, shared_xaxes=True, vertical_spacing=.12, row_heights=[.55, .45] if has_signal else [1])
        if not tl.empty:
            fig.add_trace(go.Scatter(x=tl['time'], y=tl['source'] + ' / ' + tl['kind'], mode='markers', name='Events', text=tl['entity'] + ' · ' + tl['detail'], hovertemplate='%{x}<br>%{y}<br>%{text}<extra></extra>', marker=dict(color='#E20074', size=6, opacity=.65)), row=1, col=1)
        if has_signal:
            ent, val, time = signal['entity'], signal['value'], signal['time']
            for affected, name, color in [(True, 'Affected', '#E20074'), (False, 'Other entities', '#777777')]:
                sub = frame[frame[ent].astype(str).isin(eng.ctx.affected) == affected]
                series = sub.groupby(time)[val].mean()
                fig.add_trace(go.Scatter(x=series.index, y=series.values, mode='lines', name=name, line=dict(color=color, width=1.5)), row=2, col=1)
            fig.update_yaxes(title_text=val, row=2, col=1)
        if eng.ctx.onset is not None:
            # A scatter line avoids Plotly timestamp arithmetic in add_vline.
            for row in range(1, 3 if has_signal else 2):
                fig.add_shape(type='line', x0=eng.ctx.onset, x1=eng.ctx.onset, y0=0, y1=1, xref=f'x{row if row > 1 else ""}', yref=f'y{row if row > 1 else ""} domain', line=dict(color='#555', dash='dash', width=1))
        st.plotly_chart(chart_style(fig, 480 if has_signal else 300), width='stretch')
        st.caption(f"Dashed line: symptom onset {eng.ctx.onset}. Events are limited to 400 rows per table." + (f" Signal: {signal['title']}." if has_signal else ''))
    else: st.write("No event timeline or signal series is available for this case.")
    onset_obs = next((m for m in inv.measured.values() if m.result.details.get('series')), None)
    if onset_obs:
        ser = pd.DataFrame(onset_obs.result.details['series'])
        st.subheader("Daily error onset and sunset")
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=ser['date'], y=ser['onset']/60, name='Error onset', mode='lines+markers', line=dict(color='#E20074')))
        fig.add_trace(go.Scatter(x=ser['date'], y=ser['m']/60, name='Reference time (sunset)', mode='lines', line=dict(color='#555', dash='dot')))
        fig.update_yaxes(title='Hour of day')
        st.plotly_chart(chart_style(fig, 280), width='stretch')
        st.caption(onset_obs.result.evidence)
    st.subheader("Shared attributes of affected entities")
    ctx = eng.ctx
    if ctx.inventory is not None and ctx.inv_key and ctx.affected:
        aff = ctx.inventory[ctx.inventory[ctx.inv_key].astype(str).isin(ctx.affected)]
        st.write(f"{len(aff)} affected entities matched in the inventory. Each line shows how they group by an attribute.")
        for col in aff.columns:
            if col == ctx.inv_key or aff[col].nunique(dropna=True) > 20: continue
            counts = aff[col].value_counts(dropna=False)
            if len(counts):
                st.write(f"**{col}**  →  " + '  ·  '.join(f"{v}: {n}" for v, n in counts.items()))
    else: st.write("This case has no matching affected-entity inventory available.")
    st.subheader("Evidence for the final leader")
    category = st.radio("Filter evidence", ['All', 'Supports', 'Contradicts', 'Untested'], horizontal=True)
    rows = evidence_matrix(eng, inv)
    for row in rows:
        marker = row[rep['verdict']]
        group = {'✅':'Supports', '❌':'Contradicts', '∅':'Untested', '·':'Neutral'}.get(marker, 'Neutral')
        if category != 'All' and category != group: continue
        st.write(f"**{row['question']}** · {group} · {row['answer']}")
        if row.get('evidence'): st.write(row['evidence'])
        st.caption('Sources: ' + ', '.join(source_name(ds, s) for s in row['sources']))
        with st.expander(f"Underlying rows · {row['question']}"):
            found = False
            for source in row['sources']:
                if source not in ds.sources: continue
                for table in ds.sources[source].tables:
                    if table in ds.tables:
                        found = True
                        st.write(f"**{table}** · first 500 rows")
                        st.dataframe(ds.tables[table].head(500), hide_index=True, width='stretch')
            if not found: st.write('No source rows available.')
    with st.expander("Evidence matrix across hypotheses"):
        hypotheses = list(eng.hyps)
        if len(hypotheses) > 8: hypotheses = sorted(inv.final.posterior, key=inv.final.posterior.get, reverse=True)[:8]
        mx = pd.DataFrame(rows, columns=['question', 'answer', *hypotheses]).replace({'✅':'Supports', '❌':'Contradicts', '·':'Neutral', '∅':'Untested'})
        st.dataframe(mx, hide_index=True, width='stretch', column_config={h: eng.hyps[h]['name'] for h in hypotheses})
    with st.expander("Sources and data quality"):
        st.dataframe(pd.DataFrame([{'source': s.title, 'tables': ', '.join(s.tables), 'reliability': s.reliability, 'timezone': s.tz, 'notes': s.description} for s in ds.sources.values()]), hide_index=True, width='stretch')
        for q in ds.quality: st.write('- ' + q)
        st.write(f"{len(ctx.windows)} symptom windows · {len(ctx.affected)} affected entities · onset {ctx.onset}")
    if 'apm' in ds.tables:
        apm = ds.tables['apm']
        frontend = next((c for c in sorted(apm.columns) if c.startswith('frontend') and 'external' not in c and c.endswith('_latency-90')), None)
        plots = [('Frontend p90 latency', apm, frontend)] if frontend else []
        ranks = service_ranking(inv.final.posterior, eng.hyps)
        if ranks:
            candidate = ranks[0][0]
            metrics = []
            for obs_id, measured in inv.measured.items():
                obs = eng.obs_defs[obs_id]
                if obs_id.startswith(f"{candidate}|") and obs['primitive'] == 'metric_shift':
                    z = measured.result.details.get('z')
                    if z is not None and pd.notna(z): metrics.append((abs(z), obs['params']))
            if metrics:
                top = max(metrics, key=lambda item: item[0])[1]
                plots.append((f"{candidate} top metric", ds.tables.get(top['table']), top['col']))
        for title, frame, col in plots:
            if frame is not None and not frame.empty and {'time', col} <= set(frame.columns):
                with st.expander(title):
                    fig = go.Figure(go.Scatter(x=frame['time'], y=frame[col], name=col, mode='lines', line=dict(color='#E20074')))
                    st.plotly_chart(chart_style(fig, 280), width='stretch')
    with st.expander("Raw tables"):
        if ds.tables:
            t = st.selectbox("Table", list(ds.tables))
            st.dataframe(ds.tables[t].head(500), width='stretch', hide_index=True)
    if 'storm' in ds.tables:
        with st.expander('Alarm storm'):
            alarms = ds.tables['storm'].merge(ds.tables['history'], on='alarm', how='left').merge(ds.tables['knowledge'], on='alarm', how='left')
            st.dataframe(alarms.sort_values('count', ascending=False), hide_index=True, width='stretch')

def what_if():
    identity, ds, eng, inv, rep = case_context()
    heading("What if a source is unavailable?", "Remove evidence sources and compare the engine's final ranking and status with the full investigation.")
    st.caption("The incident's symptom window and affected entities remain the fixed baseline; disabled sources cannot contribute observations. This is an evidence-availability experiment, not a new incident.")
    enabled = st.multiselect("Sources available to the engine", list(ds.sources), default=list(ds.sources), format_func=lambda s: source_name(ds, s), key='sources::' + identity)
    _, alt_eng, alt_inv, alt_rep = experiment(ds, eng.case, tuple(enabled))
    left, right = st.columns(2, gap='large')
    for col, title, e, i, r in [(left, 'Full data', eng, inv, rep), (right, 'Selected sources', alt_eng, alt_inv, alt_rep)]:
        with col:
            st.subheader(title)
            status(r)
            rank(e, i.final.posterior, limit=5)
            reasons(r)

def proof():
    heading("Proof and limits", "Benchmark results are calculated from locally available evaluation files.")
    files = [('Synthetic scenarios', 'benchmark.csv'), ('Real incidents · RCAEval', 'rcaeval_results.csv'), ('Telco alarm storms · Huawei', 'huawei_results.csv')]
    for title, filename in files:
        st.subheader(title)
        path = ROOT / 'data' / filename
        if not path.exists():
            st.write('No local benchmark results available.')
            continue
        data = pd.read_csv(path)
        if filename == 'benchmark.csv':
            cols = [c for c in data if c.startswith('ok_')]
            if not st.session_state.get('case_selection', {}).get('presenter', False):
                st.caption('Aggregate across scenario variants and noise levels. Variant breakdown is available in presenter mode.')
                result = pd.DataFrame([data[cols].mean()])
            else: result = data.groupby(['mode', 'noise'])[cols].mean().reset_index()
        elif filename == 'rcaeval_results.csv':
            cols = ['ac1', 'ac3', 'fault1', 'first_ac1', 'maxz_ac1']
            result = data.groupby('system')[cols].mean().reset_index()
            st.caption('AC@1 and AC@3 measure service ranking; fault1 requires the exact service and fault. Baselines use first-impression data and the largest anomaly.')
        else:
            cols = ['top1', 'top3', 'loudest', 'random']
            result = data.groupby('net')[cols].mean().reset_index()
            st.caption('Loudest ranks the most frequent alarm first; random is the comparison baseline.')
        st.dataframe(result.style.format({c:'{:.1%}' for c in cols}), hide_index=True, width='stretch')
    st.subheader('How to interpret this')
    st.write('Scores rank the hypotheses in the knowledge base. They are not calibrated probabilities. Missing sources, untested predictions, contradictions and causes absent from the knowledge base can prevent a diagnosis. Synthetic results do not establish real-world performance.')
