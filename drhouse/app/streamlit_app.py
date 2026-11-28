"""Dr. House - Streamlit UI.  Run:  streamlit run drhouse/app/streamlit_app.py"""
from __future__ import annotations

import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from drhouse.core.engine import Engine
from drhouse.core.events import timeline
from drhouse.core.report import build_report, evidence_matrix
from drhouse.data import huawei_alarms
from drhouse.data.generator import GENERATORS, SCENARIO_TITLES, make
from drhouse.data.rcaeval import list_cases, load_case, service_ranking

st.set_page_config(page_title="Dr. House - root cause engine", page_icon="🩺", layout="wide")

OBVIOUS_COLOR = "#414141"
HIDDEN_COLOR = "#E20074"
OTHER_COLOR = "#767676"
INVESTIGATION_TAB = "Investigation"
VERDICT_TAB = "Conclusion & evidence"
TAB_KEY = "case_tab"

st.markdown("""<style>
.block-container {padding-top: 2rem; max-width: 1400px;}
.story-focus {border-left: 4px solid #E20074; padding: .2rem 0 .2rem 1rem; margin: 1rem 0; overflow-wrap: anywhere;}
.story-focus.pending {border-left-color: #946000;}
.story-focus.diagnosed {border-left-color: #167344;}
.story-focus .label {font-size: .8rem; font-weight: 700; text-transform: uppercase; letter-spacing: .06em; color: #494949;}
.story-focus .headline {font-size: 1.6rem; font-weight: 700; line-height: 1.2; color: #171717; margin: .25rem 0;}
.stepper {display: flex; gap: 0; margin: 1.2rem 0; overflow-x: auto;}
.step {flex: 1; min-width: 4.5rem; border-top: 3px solid #d5d5d5; padding: .45rem .5rem 0 0; color: #555; font-size: .85rem;}
.step.active {border-color: #E20074; color: #171717; font-weight: 700;}
.step.done {border-color: #767676;}
</style>""", unsafe_allow_html=True)


def focus(label, headline, detail="", kind=""):
    st.markdown(f'<div class="story-focus {kind}"><div class="label">{escape(str(label))}</div>'
                f'<div class="headline">{escape(str(headline))}</div>'
                f'<div>{escape(str(detail))}</div></div>', unsafe_allow_html=True)


def source_title(ds, source):
    return ds.sources[source].title if source in ds.sources else str(source or "Initial sources")


def fact(measured):
    answer = "Unverified" if measured.result.value is None else ("Yes" if measured.result.value else "No")
    st.write(f"**{measured.question}** · {answer}")
    st.write(measured.result.evidence)
    st.caption(f"Source: {', '.join(source_title(ds, s) for s in measured.sources)} · Measurement confidence: {measured.c:.0%}")


@st.cache_resource(show_spinner="Collecting the case file...")
def run_case(scenario: str, mode: str, noise: float, seed: int):
    ds = make(scenario, mode, noise, seed)
    eng = Engine(ds)
    inv = eng.run()
    rep = build_report(eng, inv)
    return ds, eng, inv, rep


@st.cache_resource(show_spinner="Collecting the case file...")
def run_real_case(case: str, huawei: bool):
    ds, kb = huawei_alarms.load_case(case) if huawei else load_case(case)
    eng = Engine(ds, kb)
    inv = eng.run()
    rep = build_report(eng, inv)
    return ds, eng, inv, rep


def real_case_label(case: str) -> str:
    system, service, fault, repetition = case.split("_", 3)
    name = {"ob": "Online Boutique", "ss": "Sock Shop", "tt": "Train Ticket"}.get(system[-2:], system)
    return f"{name} ({system.upper()}) · {service} · {fault} · Run {repetition}"


def huawei_case_label(case: str) -> str:
    network, incident = case.split("_")
    return f"Network {network[3:]} · incident {incident[3:]}"


# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.title("Dr. House")
    st.caption("Investigation Room · Incident analysis")
    data_mode = st.radio("Data", ["Synthetic telco scenarios", "Real incidents (RCAEval)",
                                  "Telco alarm storms (Huawei)"])
    real = data_mode != "Synthetic telco scenarios"
    huawei = data_mode == "Telco alarm storms (Huawei)"
    presenter = st.checkbox("Presenter mode", value=False)
    show_truth = False
    if real:
        dataset = "huawei" if huawei else "rcaeval"
        cases = huawei_alarms.list_cases() if huawei else list_cases()
        if not cases:
            name = "Huawei" if huawei else "RCAEval"
            st.info(f"Run `python scripts/download_{dataset}.py` to download {name} cases.")
            st.stop()
        case = st.selectbox("Case", cases, format_func=huawei_case_label if huawei else real_case_label)
        key = f"round::{dataset}:{case}"
    else:
        scenario = st.selectbox("Case", list(GENERATORS), format_func=lambda s: SCENARIO_TITLES.get(s, s))
        mode = "hidden"
        if presenter:
            mode = st.radio("Scenario variant (ground truth)", ["hidden", "obvious"], horizontal=True)
        noise = st.slider("Noise level", 0.0, 1.0, 0.3, 0.1, help="Unrelated tickets, missing data, duplicates, red-herring alarms.")
        seed = st.number_input("Seed", 0, 999, 1)
        key = f"round::{scenario}:{mode}:{noise}:{seed}"
    if presenter:
        show_truth = st.toggle("Reveal ground truth", key=f"{key}:truth")

ds, eng, inv, rep = run_real_case(case, huawei) if real else run_case(scenario, mode, float(noise), int(seed))
last_round = len(inv.rounds) - 1
r_idx = min(st.session_state.get(key, 0), last_round)
rnd = inv.rounds[r_idx]
revealed = r_idx == last_round
service_ranks = service_ranking(rnd.posterior, eng.hyps)[:5] if real and not huawei else []


def go_to_round(index: int, open_verdict: bool = False) -> None:
    st.session_state[key] = max(0, min(index, last_round))
    if open_verdict:
        st.session_state[TAB_KEY] = VERDICT_TAB


st.title("Investigation Room")
st.caption(ds.meta.get("title", ds.scenario))
st.subheader("The symptom")
st.write(ds.meta.get("symptom_summary", ""))
st.markdown(f"**First impression** · {rep['first_impression_name']}")
if revealed:
    if rep["status"] == "DIAGNOSED":
        focus("Diagnosed conclusion", rep["verdict_name"], f"Final score {rep['confidence']:.0%}", "diagnosed")
    else:
        focus("Undetermined · leading suspect", rep["verdict_name"], f"Final score {rep['confidence']:.0%} · Cause not established", "pending")
else:
    st.caption("Investigation in progress · follow the evidence to the conclusion.")

nav1, nav2, nav3 = st.columns([1, 1, 2])
with nav1:
    st.button("← Previous", disabled=r_idx == 0, on_click=go_to_round, args=(r_idx - 1,), width="stretch")
with nav2:
    st.button("Next round →", type="primary", disabled=r_idx == last_round, on_click=go_to_round, args=(r_idx + 1,), width="stretch")
with nav3:
    st.button("Jump to conclusion", disabled=revealed, on_click=go_to_round, args=(last_round, True))
steps = "".join(f'<div class="step {"active" if i == r_idx else "done" if i < r_idx else ""}">'
                f'{"● " if i == r_idx else ""}{"Start" if i == 0 else f"Round {i}"}</div>'
                for i in range(last_round + 1))
st.markdown(f'<div class="stepper" aria-label="Investigation rounds">{steps}</div>', unsafe_allow_html=True)
st.caption(f"Round {r_idx} of {last_round} · " + (f"New source: {source_title(ds, rnd.added_source)}" if rnd.added_source else "Initial sources"))

tab_inv, tab_verdict, tab_data, tab_bench = st.tabs(
    [INVESTIGATION_TAB, VERDICT_TAB, "Data & noise", "Benchmark"], key=TAB_KEY, on_change="rerun",
)

# ------------------------------------------------------------------ investigation
with tab_inv:
    changes = []
    for i in range(1, r_idx + 1):
        old = max(inv.rounds[i - 1].posterior, key=inv.rounds[i - 1].posterior.get)
        new = max(inv.rounds[i].posterior, key=inv.rounds[i].posterior.get)
        if old != new:
            changes.append((i, old, new))
    for i, old, new in changes:
        label = "First impression overtaken" if old == rep["first_impression"] else "Lead changed"
        focus(f"{label} · round {i}", f"{eng.hyps[old]['name']} → {eng.hyps[new]['name']}",
              f"After {source_title(ds, inv.rounds[i].added_source)} arrived.")
        with st.expander(f"Evidence arriving when the lead changed · round {i}"):
            for obs in inv.rounds[i].new_obs:
                if obs in inv.measured:
                    fact(inv.measured[obs])

    st.subheader("Evidence arriving in this round")
    if rnd.new_obs:
        for obs in rnd.new_obs:
            if obs in inv.measured:
                fact(inv.measured[obs])
    else:
        st.caption("No new observations in this round.")
    leader = max(rnd.posterior, key=rnd.posterior.get)
    st.subheader("How the leads compare")
    st.write(f"**Current leader: {eng.hyps[leader]['name']}** · score {rnd.posterior[leader]:.0%}")
    fig = go.Figure()
    for h, hyp in eng.hyps.items():
        is_first = h == rep["first_impression"]
        is_leader = h == leader and not is_first
        fig.add_trace(go.Scatter(x=list(range(r_idx + 1)), y=[r.posterior.get(h, 0) for r in inv.rounds[:r_idx + 1]],
                                 name=hyp["name"], mode="lines+markers",
                                 line=dict(color=OBVIOUS_COLOR if is_first else HIDDEN_COLOR if is_leader else OTHER_COLOR,
                                           width=3 if is_first or is_leader else 1.5, dash="dash" if is_first else "solid")))
    fig.update_layout(height=320, margin=dict(l=10, r=10, t=10, b=10),
                      paper_bgcolor="white", plot_bgcolor="white", font_color="#222222",
                      yaxis=dict(title="Score", range=[0, 1], tickformat=".0%", gridcolor="#e5e5e5"),
                      xaxis=dict(title="Round", dtick=1, range=[-0.1, max(last_round, 1) + 0.1], gridcolor="#eeeeee"),
                      legend=dict(orientation="h", y=-0.3))
    st.plotly_chart(fig, width="stretch")
    st.caption("Scores compare hypotheses; they are not calibrated probabilities. Dark dashed line: first impression. Magenta: current leader when different.")
    if huawei:
        st.subheader("Alarm ranking")
        storm = ds.tables["storm"]
        loudest = storm.loc[storm["loud_rank"] == 1, "alarm"].iat[0]
        st.caption("The loudest alarm is marked; a check marks the ground truth when revealed.")
        alarm_ranks = [(alarm, score) for alarm, score in
                       sorted(rnd.posterior.items(), key=lambda item: -item[1]) if alarm != "unknown"][:5]
        for alarm, score in alarm_ranks:
            badges = " · loudest" if alarm == loudest else ""
            if show_truth and alarm == ds.truth.get("cause"):
                badges += " · ground truth"
            st.write(f"{alarm}{badges} · score {score:.1%}")
    with st.expander("All hypothesis scores"):
        for h, score in sorted(rnd.posterior.items(), key=lambda item: -item[1]):
            st.write(f"{eng.hyps[h]['name']} · score {score:.0%}")
        if service_ranks:
            st.write("**Service ranking**")
            for service, score in service_ranks:
                st.write(f"{service} · score {score:.1%}")
    st.subheader("The critic")
    st.write(rnd.critique.get("verdict", ""))
    with st.expander("All critic points"):
        for point in rnd.critique.get("points", []):
            st.write(f"**{point.get('kind', 'objection').title()}** · {point.get('text', '')}")
    if rnd.next_source:
        st.write(f"**Next test:** {source_title(ds, rnd.next_source)} · expected information gain {rnd.eig.get(rnd.next_source, 0):.2f} bits")
        with st.expander("Compare candidate sources"):
            for source, gain in sorted(rnd.eig.items(), key=lambda item: -item[1]):
                st.write(f"{source_title(ds, source)} · {gain:.2f} bits")

# ------------------------------------------------------------------ verdict
def render_llm_panel() -> None:
    """Optional PERUN LLM: rephrases established facts / brainstorms - never changes the verdict."""
    from drhouse.core import llm

    if not llm.available():
        st.caption("LLM voice-over disabled (no perun.env).")
        return
    lk = f"{key}:llm"
    store = st.session_state.setdefault(lk, {})
    with st.container():
        st.markdown(f"**🤖 LLM layer** · model `{llm.model()}` on PERUN · uses only facts the engine established")
        c1, c2, c3 = st.columns([2, 2, 1])
        lang = c3.selectbox("Language", ["English", "Slovak"], label_visibility="collapsed", key=f"{lk}:lang")
        if c1.button("🎙️ Dr. House voice-over"):
            with st.spinner("House is clearing his throat..."):
                store["narrative"] = llm.house_narrative(rep, lang)
        if c2.button("💡 What else could it be?"):
            with st.spinner("Brainstorming..."):
                store["brainstorm"] = llm.brainstorm(rep, ds.meta.get("title", ""), [d["name"] for d in eng.hyps.values()])
        if store.get("narrative"):
            st.markdown(store["narrative"])
        if store.get("brainstorm"):
            st.markdown("**Other ideas to check (not scored):**")
            st.markdown(store["brainstorm"])


def render_verdict() -> None:
    diagnosed = rep["status"] == "DIAGNOSED"
    if diagnosed:
        st.subheader("Conclusion and causal chain")
        st.write(" → ".join(rep["chain"]))
        st.write(f"**Mechanism:** {rep['mechanism']}")
        st.write(f"**Recommended action:** {rep['action']}")
    else:
        st.subheader("Why the cause is undetermined")
        st.write("The leading suspect is a working hypothesis; the cause has not been established.")
        for reason in rep["status_reasons"]:
            st.write(f"• {reason}")
        st.markdown("**Missing data**")
        if rep["missing_data"]:
            for item in rep["missing_data"]:
                st.write(f"• **{item.get('title') or item.get('source', '')}** — {item.get('why', '')}")
        else:
            st.write("No specific missing source was identified. Review the critic's objections and untested observations.")
        with st.expander("Candidate causal chain · unconfirmed"):
            st.write(" → ".join(rep["chain"]))
    if presenter and show_truth and ds.truth:
        if real:
            st.info(f"Ground truth: {ds.truth.get('explanation', '')}")
        else:
            truth_id = ds.truth.get("cause")
            result = "correct" if truth_id == rep["verdict"] else "wrong"
            st.info(f"Ground truth: {eng.hyps.get(truth_id, {}).get('name', truth_id)} · {result} · {ds.truth.get('explanation', '')}")
    with st.expander("Why the other explanations scored lower"):
        for rj in rep["rejected"]:
            st.write(f"**{rj['name']}** · peak score {rj['peak']:.0%} → final score {rj['posterior']:.1%}")
            for k in rj["killers"]:
                st.write(f"Expected {k['expected']} for {k['question']}; observed {k['answer']}: {k['evidence']}")
    with st.expander("Supporting and opposing evidence"):
        for heading, items in (("For the leader", rep["support"]), ("Against the leader", rep["against"])):
            st.markdown(f"**{heading}**")
            if not items:
                st.caption("None established.")
            for item in items:
                st.write(f"{item['question']} → {item['answer']} · {item['evidence']} (evidence weight {item['llr']:+.2f})")
    with st.expander("Evidence matrix"):
        hypotheses = list(eng.hyps)
        rows = evidence_matrix(eng, inv)
        if real:
            posterior = inv.final.posterior
            hypotheses = sorted(posterior, key=posterior.get, reverse=True)[:8]
            rows = [row for row in rows if row["answer"] in {"YES", "NO"}]
        mx = pd.DataFrame(rows, columns=["question", "answer", *hypotheses])
        mx = mx.replace({"✅": "Supports", "❌": "Contradicts", "·": "Neutral", "∅": "Untested"})
        st.dataframe(mx, width="stretch", hide_index=True,
                     column_config={h: eng.hyps[h]["name"] for h in hypotheses})
        st.caption("Each cell describes the evidence for that hypothesis.")
    with st.expander("Optional LLM voice-over"):
        render_llm_panel()


with tab_verdict:
    if revealed:
        render_verdict()
    else:
        st.info("Finish the investigation or select Jump to conclusion to reveal the evidence chain.")


# ------------------------------------------------------------------ data
with tab_data:
    if huawei:
        alarms = ds.tables["storm"].merge(ds.tables["history"], on="alarm", how="left")
        alarms = alarms.merge(ds.tables["knowledge"], on="alarm", how="left")
        st.subheader("Alarm storm")
        st.dataframe(alarms.sort_values("count", ascending=False), hide_index=True, width="stretch")
    st.subheader("Sources")
    st.dataframe(pd.DataFrame([{"source": s.title, "tables": ", ".join(s.tables), "reliability": s.reliability,
                                "timezone": s.tz, "notes": s.description} for s in ds.sources.values()]),
                 hide_index=True, width="stretch")
    st.subheader("Data cleaning & noise handling")
    for q in ds.quality:
        st.markdown(f"- {q}")
    st.markdown(f"- {len(eng.ctx.windows)} complaint windows derived from symptoms; "
                f"{len(eng.ctx.affected)} affected entities after filtering one-off noise; onset {eng.ctx.onset}.")

    tl = timeline(ds)
    if not tl.empty:
        st.subheader("Unified timeline")
        figt = go.Figure(go.Scatter(x=tl["time"], y=tl["source"] + " / " + tl["kind"], mode="markers",
                                    text=tl["entity"] + " " + tl["detail"], hoverinfo="x+text", marker=dict(size=7, opacity=0.6)))
        if eng.ctx.onset is not None:
            figt.add_vline(x=eng.ctx.onset, line_dash="dash", line_color=OBVIOUS_COLOR)
        figt.update_layout(height=380, margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(figt, width="stretch")

    signal = ds.meta.get("signal_plot")
    df = ds.tables.get(signal["table"]) if signal else None
    if df is not None and not df.empty:
        st.subheader(signal["title"])
        key_col, val, tcol = signal["entity"], signal["value"], signal["time"]
        aff = df[df[key_col].astype(str).isin(eng.ctx.affected)].groupby(tcol)[val].mean()
        ctrl = df[~df[key_col].astype(str).isin(eng.ctx.affected)].groupby(tcol)[val].mean()
        figs = go.Figure()
        figs.add_trace(go.Scatter(x=aff.index, y=aff.values, name="affected", line=dict(color=OBVIOUS_COLOR, width=1)))
        figs.add_trace(go.Scatter(x=ctrl.index, y=ctrl.values, name="control (unaffected)", line=dict(color=OTHER_COLOR, width=1)))
        figs.update_layout(height=300, margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(figs, width="stretch")

    onset_obs = next((m for m in inv.measured.values() if m.result.details.get("series")), None)
    if onset_obs:
        ser = pd.DataFrame(onset_obs.result.details["series"])
        st.subheader("Daily onset vs. reference time")
        figo = go.Figure()
        figo.add_trace(go.Scatter(x=ser["date"], y=ser["onset"] / 60, name="symptom onset", mode="markers+lines"))
        figo.add_trace(go.Scatter(x=ser["date"], y=ser["m"] / 60, name="reference (e.g. sunset)", mode="lines", line=dict(dash="dot")))
        figo.update_layout(height=280, yaxis_title="hour of day", margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(figo, width="stretch")
        st.caption(onset_obs.result.evidence)

    if real and not huawei:
        apm = ds.tables.get("apm")
        plots = []
        if apm is not None:
            frontend = next((col for col in sorted(apm.columns) if col.startswith("frontend")
                             and "external" not in col and col.endswith("_latency-90")), None)
            if frontend:
                plots.append(("Frontend p90 latency", apm, frontend))
        if service_ranks:
            candidate = service_ranks[0][0]
            metrics = []
            for obs_id, measured in inv.measured.items():
                obs = eng.obs_defs[obs_id]
                if not obs_id.startswith(f"{candidate}|") or obs["primitive"] != "metric_shift":
                    continue
                z = measured.result.details.get("z")
                if pd.notna(z):
                    metrics.append((abs(z), obs["params"]))
            if metrics:
                _, top = max(metrics, key=lambda metric: metric[0])
                plots.append((f"{candidate} top metric", ds.tables.get(top["table"]), top["col"]))
        for title, frame, column in plots:
            if frame is None or frame.empty or not {"time", column} <= set(frame.columns):
                continue
            st.subheader(title)
            fig = go.Figure(go.Scatter(x=frame["time"], y=frame[column], mode="lines", name=column))
            if eng.ctx.onset is not None:
                fig.add_vline(x=eng.ctx.onset, line_dash="dash", line_color=OBVIOUS_COLOR)
            fig.update_layout(height=300, yaxis_title=column, margin=dict(l=10, r=10, t=10, b=10))
            st.plotly_chart(fig, width="stretch")

    with st.expander("Raw tables"):
        t = st.selectbox("Table", list(ds.tables))
        st.dataframe(ds.tables[t].head(500), width="stretch")


# ------------------------------------------------------------------ benchmark
with tab_bench:
    st.write("Accuracy over many generated cases (hidden and control cases, several noise levels).")
    bench_file = ROOT / "data" / "benchmark.csv"
    if bench_file.exists():
        res = pd.read_csv(bench_file)
        summ = res.groupby(["mode", "noise"])[[c for c in res.columns if c.startswith("ok_")]].mean().reset_index()
        st.dataframe(summ.style.format({c: "{:.0%}" for c in summ.columns if c.startswith("ok_")}),
                     hide_index=True, width="stretch")
        tot = res[[c for c in res.columns if c.startswith("ok_")]].mean()
        st.bar_chart(tot.rename(lambda c: c.replace("ok_", "")))
    else:
        st.info("Run `python -m drhouse.eval.benchmark` to produce data/benchmark.csv")

    rcaeval_file = ROOT / "data" / "rcaeval_results.csv"
    if rcaeval_file.exists():
        st.subheader("Real incidents (RCAEval)")
        results = pd.read_csv(rcaeval_file)
        columns = ["ac1", "ac3", "fault1", "first_ac1", "maxz_ac1"]
        scores = results.groupby("system")[columns].mean()
        scores.loc["Overall"] = results[columns].mean()
        st.dataframe(scores.reset_index().style.format({col: "{:.1%}" for col in columns}),
                     hide_index=True, width="stretch",
                     column_config={"ac1": "AC@1", "ac3": "AC@3", "fault1": "Fault@1"})
        st.caption("AC@1 is the share of cases with the root-cause service ranked first, AC@3 counts "
                   "top-three placements, Fault@1 requires the exact service and fault ranked first, "
                   "`first_ac1` uses only the first-impression APM data, and `maxz_ac1` uses the "
                   "largest single anomaly heuristic.")

    st.subheader("Telco alarm storms (Huawei)")
    huawei_file = ROOT / "data" / "huawei_results.csv"
    if huawei_file.exists():
        results = pd.read_csv(huawei_file)
        columns = ["top1", "top3", "loudest", "random"]
        scores = results.groupby("net")[columns].mean()
        scores.loc["Overall"] = results[columns].mean()
        st.dataframe(scores.reset_index().style.format({col: "{:.1%}" for col in columns}),
                     hide_index=True, width="stretch")
        st.caption("loudest = blaming the most frequent alarm (what a NOC operator does)")
    else:
        st.info("Run `python -m drhouse.eval.huawei_bench` to produce data/huawei_results.csv")
