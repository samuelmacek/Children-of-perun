"""Dr. House Investigation Room. Run with streamlit run drhouse/app/streamlit_app.py."""
from __future__ import annotations

import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import plotly.graph_objects as go
import streamlit as st

from drhouse.app.investigation_view import (available_observations, evidence_for_round,
                                           lead_changes, source_title, untested_observations)
from drhouse.core.engine import Engine
from drhouse.core.report import build_report
from drhouse.data.generator import GENERATORS, SCENARIO_TITLES, make

st.set_page_config(page_title="Dr. House | Investigation Room", layout="wide")
st.markdown("""<style>
.block-container {padding-top: 1.5rem; max-width: 1600px;}
.room-card {background: #19232e; border: 1px solid #344252; border-left: 4px solid #71859b;
 padding: .8rem 1rem; margin: .35rem 0 .8rem; border-radius: 3px; overflow-wrap: anywhere;}
.room-card.first, .room-card.shift {border-left-color: #e45b64;}
.room-card.pending {border-left-color: #e2ad52;}
.room-card.diagnosed {border-left-color: #56ad7b;}
.room-card .label {color: #b7c6d5; font-size: .8rem; font-weight: 700; text-transform: uppercase;}
.room-card .headline {font-size: 1.35rem; font-weight: 700; line-height: 1.25; margin: .25rem 0;}
.room-card p {margin: .25rem 0;}
</style>""", unsafe_allow_html=True)


@st.cache_resource(show_spinner="Preparing investigation...")
def run_case(scenario, mode, noise, seed):
    ds = make(scenario, mode, noise, seed)
    eng = Engine(ds)
    inv = eng.run()
    return ds, eng, inv, build_report(eng, inv)


def card(label, headline, detail="", kind=""):
    st.markdown(f'<div class="room-card {kind}"><div class="label">{escape(str(label))}</div>'
                f'<div class="headline">{escape(str(headline))}</div>'
                f'<p>{escape(str(detail))}</p></div>', unsafe_allow_html=True)


def sources_text(ds, sources):
    return ", ".join(source_title(ds, s) for s in sources) or "None"


def fact(measured, ds):
    answer = "Unresolved" if measured.result.value is None else ("Yes" if measured.result.value else "No")
    st.write(f"**{measured.question}** · {answer}")
    st.write(measured.result.evidence)
    st.caption(f"Source: {sources_text(ds, measured.sources)} · Measurement confidence: {measured.c:.0%}")


with st.sidebar:
    st.title("Dr. House")
    st.caption("Investigation Room · Telco incident analysis")
    scenario = st.selectbox("Incident", list(GENERATORS), format_func=lambda x: SCENARIO_TITLES.get(x, x))
    noise = st.slider("Data noise", 0.0, 1.0, 0.3, 0.1)
    seed = st.number_input("Seed", 0, 999, 1)
    presenter = st.checkbox("Presenter mode", value=False)
    mode = "hidden"
    show_truth = False
    if presenter:
        mode = st.radio("Ground truth", ["hidden", "obvious"], horizontal=True)
        show_truth = st.toggle("Reveal ground truth", value=False)

ds, eng, inv, rep = run_case(scenario, mode, float(noise), int(seed))
last = len(inv.rounds) - 1
round_key = f"room_round:{scenario}:{mode}:{noise}:{seed}"
if round_key not in st.session_state:
    st.session_state[round_key] = 0
st.session_state[round_key] = min(st.session_state[round_key], last)

st.title("Investigation Room")
st.caption(ds.meta.get("title", SCENARIO_TITLES.get(scenario, scenario)))
st.write(ds.meta.get("symptom_summary", ""))
first_col, state_col = st.columns(2)
with first_col:
    card("First impression · round 0", rep["first_impression_name"], "The initial leader, before later tests.", "first")
with state_col:
    if st.session_state[round_key] < last:
        card("Investigation in progress", "Evidence is still arriving", "Move through the rounds to reach the conclusion.", "pending")
    elif rep.get("status") == "DIAGNOSED":
        card("Diagnosed conclusion", rep["verdict_name"], f"Final score {rep['confidence']:.0%}", "diagnosed")
    else:
        card("Undetermined · leading suspect", rep["verdict_name"], f"Final score {rep['confidence']:.0%} · Cause not established", "pending")

nav1, nav2, nav3 = st.columns([1, 1, 4])
with nav1:
    if st.button("← Previous", disabled=st.session_state[round_key] == 0, width="stretch"):
        st.session_state[round_key] -= 1
with nav2:
    if st.button("Next round →", disabled=st.session_state[round_key] == last, type="primary", width="stretch"):
        st.session_state[round_key] += 1
idx = st.session_state[round_key]
rnd = inv.rounds[idx]
with nav3:
    st.progress((idx + 1) / (last + 1), text=f"Round {idx} of {last} · " +
                (f"New source: {source_title(ds, rnd.added_source)}" if rnd.added_source else "Initial sources"))

changes = lead_changes(inv, idx)
for i, old, new, facts in changes:
    first = old == rep["first_impression"]
    label = "First impression overtaken" if first else "Lead changed"
    card(f"{label} · round {i}", f"{eng.hyps[old]['name']} → {eng.hyps[new]['name']}",
         f"After {source_title(ds, inv.rounds[i].added_source) if inv.rounds[i].added_source else 'new evidence'} arrived. New measured facts are shown below.", "shift")
    for m in facts:
        fact(m, ds)

left, right = st.columns([3, 2], gap="large")
with left:
    st.subheader("Competing hypotheses")
    fig = go.Figure()
    palette = ["#82a9d1", "#b9c6d2", "#d3a85d", "#8c9cae", "#bba5c4", "#91a6a4"]
    for n, (h, hyp) in enumerate(eng.hyps.items()):
        is_first = h == rep["first_impression"]
        fig.add_trace(go.Scatter(x=list(range(idx + 1)), y=[r.posterior.get(h, 0) for r in inv.rounds[:idx + 1]],
                                 name=hyp["name"], mode="lines+markers",
                                 line={"color": "#e45b64" if is_first else palette[n % len(palette)],
                                       "width": 3 if is_first else 2, "dash": "dash" if is_first else "solid"}))
    fig.update_layout(height=310, margin=dict(l=10, r=10, t=10, b=10),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font_color="#dce5ed",
                      yaxis=dict(title="Score", range=[0, 1], tickformat=".0%", gridcolor="#344252"),
                      xaxis=dict(title="Round", dtick=1, range=[-0.1, max(last, 1) + 0.1], gridcolor="#344252"),
                      legend=dict(orientation="h", y=-0.3))
    st.plotly_chart(fig, width="stretch")
    st.caption("Scores compare hypotheses; they are not calibrated probabilities. Dashed red = first impression.")
    for h, score in sorted(rnd.posterior.items(), key=lambda item: -item[1]):
        st.write(f"**{eng.hyps[h]['name']}** · score {score:.0%}")
    st.subheader("Evidence arriving in this round")
    if rnd.new_obs:
        for obs in rnd.new_obs:
            if obs in inv.measured:
                fact(inv.measured[obs], ds)
    else:
        st.caption("No new observations in this round.")

with right:
    leader, support, against = evidence_for_round(eng, inv, idx)
    st.subheader(f"Evidence for the leader")
    st.caption(eng.hyps[leader]["name"])
    for heading, items in (("For", support), ("Against", against)):
        st.markdown(f"**{heading}**")
        if not items:
            st.caption("None established so far.")
        for measured, weight in items:
            fact(measured, ds)
            st.caption(f"Evidence weight: {weight:+.2f}")
    st.subheader("Critic's objections")
    st.write(rnd.critique.get("verdict", ""))
    points = rnd.critique.get("points", [])
    if not points:
        st.caption("No objections recorded in this round.")
    for point in points:
        st.write(f"**{point.get('kind', 'objection').title()}** · {point.get('text', '')}")
    st.subheader("Next data source")
    if rnd.next_source:
        gain = rnd.eig.get(rnd.next_source, 0)
        st.write(f"**{source_title(ds, rnd.next_source)}** · expected information gain **{gain:.2f} bits**")
        st.caption("Chosen to reduce uncertainty between the competing hypotheses. This is an expectation before the data arrives.")
        with st.expander("Compare candidate sources"):
            for s, value in sorted(rnd.eig.items(), key=lambda x: -x[1]):
                st.write(f"{source_title(ds, s)} · {value:.2f} bits")
    else:
        st.caption("No further available source to test.")
    st.subheader("Still untested")
    untested = untested_observations(eng, inv, idx)
    if not untested:
        st.caption("All defined observations have results.")
    for _, definition in untested:
        st.write(f"• {definition['question']}")
        st.caption(f"Source: {sources_text(ds, definition['sources'])}")

if idx == last:
    st.divider()
    st.subheader("Conclusion and causal chain")
    if rep.get("status") == "DIAGNOSED":
        st.write(" → ".join(rep.get("chain", [])))
        st.write(f"**Mechanism:** {rep.get('mechanism', '')}")
        st.write(f"**Recommended action:** {rep.get('action', '')}")
    else:
        st.write("The leading suspect is a working hypothesis; the cause remains undetermined.")
        for reason in rep.get("status_reasons", []):
            st.write(f"• {reason}")
        st.markdown("**Data that could resolve the investigation**")
        missing = rep.get("missing_data", [])
        if missing:
            for item in missing:
                st.write(f"• **{item.get('title') or item.get('source', '')}** — {item.get('why', '')}")
        else:
            st.caption("No specific missing source was identified by the engine. Review the critic's objections and untested observations above.")
        with st.expander("Candidate causal chain (unconfirmed)"):
            st.write(" → ".join(rep.get("chain", [])))
    if presenter and show_truth and ds.truth:
        truth_id = ds.truth.get("cause")
        st.info(f"Ground truth: {eng.hyps.get(truth_id, {}).get('name', truth_id)} · {ds.truth.get('explanation', '')}")

st.divider()
st.subheader("Source topology and raw data")
st.caption("Each observation lists the sources used to calculate it. Open a source to inspect its underlying rows; tables are not filtered to only the rows used by a calculation.")
for source_id in rnd.sources:
    source = ds.sources.get(source_id)
    if source is None:
        continue
    related = [m for m in available_observations(inv, idx) if source_id in m.sources]
    with st.expander(f"{source.title} · {len(related)} observations · {len(source.tables)} tables"):
        if source.description:
            st.write(source.description)
        for m in related:
            st.write(f"• {m.question} → {'unresolved' if m.result.value is None else 'yes' if m.result.value else 'no'}")
        for table in source.tables:
            st.markdown(f"**{table}**")
            if table in ds.tables:
                st.dataframe(ds.tables[table], hide_index=True, width="stretch")
            else:
                st.caption("Table unavailable.")
if ds.quality:
    with st.expander("Data quality notes"):
        for note in ds.quality:
            st.write(f"• {note}")
