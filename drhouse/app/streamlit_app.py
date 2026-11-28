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

OBVIOUS_COLOR = "#e5484d"
HIDDEN_COLOR = "#30a46c"
OTHER_COLOR = "#8b8d98"
INVESTIGATION_TAB = "🔎 Investigation"
VERDICT_TAB = "🧾 Verdict & evidence chain"
TAB_KEY = "case_tab"

st.markdown("""
<style>
    .case-result, .house-bubble, .fact, .evidence-steps li {
        --line: #344457;
        background: #182431;
        color: #edf3f8;
        border: 1px solid var(--line);
        border-radius: .6rem;
        padding: 1rem;
        overflow-wrap: anywhere;
    }
    .case-result { min-height: 7.5rem; border-left: .3rem solid var(--accent); }
    .case-result.first { --accent: #ff9a9a; background: #381f27; }
    .case-result.final { --accent: #91e2b3; background: #173329; }
    .case-result span { display: block; color: var(--accent); font-size: .85rem; }
    .case-result strong { display: block; margin-top: .25rem; font-size: clamp(1.2rem, 2vw, 1.7rem); line-height: 1.22; }
    .case-result small { display: block; margin-top: .45rem; color: #c5d2df; }
    .house-chat { display: flex; align-items: start; gap: .7rem; }
    .house-avatar { flex: none; background: #223447; border-radius: 50%; padding: .45rem .55rem; }
    .house-bubble { flex: 1; min-width: 0; position: relative; }
    .house-bubble::before {
        content: ""; position: absolute; top: .85rem; left: -.33rem;
        width: .6rem; height: .6rem; transform: rotate(45deg);
        background: inherit; border-left: 1px solid var(--line); border-bottom: 1px solid var(--line);
    }
    .house-bubble p { margin: .35rem 0 0; }
    .house-bubble ul { list-style: none; margin: 0; padding: 0; }
    .house-bubble li { border-top: 1px solid var(--line); margin-top: .75rem; padding-top: .65rem; }
    .chip { display: inline-block; padding: .1rem .5rem; border-radius: 1rem;
            font-size: .76rem; font-weight: 700; color: #edf3f8; background: #3a4859; }
    .chip.bias { color: #ffdfa7; background: #513817; }
    .chip.contradiction, .chip.no { color: #ffc1c1; background: #562c35; }
    .chip.rival { color: #e3d5ff; background: #433365; }
    .chip.untested { color: #bde6ff; background: #23455a; }
    .chip.yes, .chip.accepted { color: #a8ebc7; background: #214d3a; }
    .fact-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 15rem), 1fr)); gap: .75rem; }
    .fact-head { display: flex; align-items: start; justify-content: space-between; gap: .7rem; }
    .fact p { margin: .5rem 0; color: #c5d2df; }
    .fact small { color: #c5d2df; }
    .fact progress { display: block; width: 100%; height: .45rem; margin-top: .25rem; accent-color: #8ecdf1; }
    .evidence-steps { display: flex; gap: 1.5rem; list-style: none; margin: 0; padding: 0; }
    .evidence-steps li { flex: 1; min-width: 0; position: relative; font-weight: 600; }
    .evidence-steps li + li::before { content: "→"; position: absolute; left: -1.25rem; top: 50%;
                                      transform: translateY(-50%); color: #6e8ca5; }
    @media (max-width: 950px) {
        .evidence-steps { flex-direction: column; }
        .evidence-steps li + li::before { content: "↓"; left: 1rem; top: -1.5rem; transform: none; }
    }
</style>
""", unsafe_allow_html=True)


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
    st.title("🩺 Dr. House")
    st.caption("Finds the hidden root cause when the first explanation looks obvious.")
    data_mode = st.radio("Data", ["Synthetic telco scenarios", "Real incidents (RCAEval)",
                                 "Telco alarm storms (Huawei)"])
    real = data_mode != "Synthetic telco scenarios"
    huawei = data_mode == "Telco alarm storms (Huawei)"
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
        mode = st.radio("Ground truth (for demo)", ["hidden", "obvious"], horizontal=True,
                        help="hidden = the real cause is non-obvious; obvious = control case where the first impression is right.")
        noise = st.slider("Noise level", 0.0, 1.0, 0.3, 0.1, help="Unrelated tickets, missing data, duplicates, red-herring alarms.")
        seed = st.number_input("Seed", 0, 999, 1)
        key = f"round::{scenario}:{mode}:{noise}:{seed}"
    show_truth = st.toggle("Reveal ground truth", key=f"{key}:truth")

ds, eng, inv, rep = run_real_case(case, huawei) if real else run_case(scenario, mode, float(noise), int(seed))
last_round = len(inv.rounds) - 1
reveal_key = f"{key}:revealed"
r_idx = min(st.session_state.get(key, 0), last_round)
revealed = r_idx == last_round or st.session_state.get(reveal_key, False)
rnd = inv.rounds[r_idx]
ranking = sorted(rnd.posterior.items(), key=lambda x: -x[1])
service_ranks = service_ranking(rnd.posterior, eng.hyps)[:5] if real and not huawei else []


def go_to_round(index: int, open_verdict: bool = False) -> None:
    st.session_state[key] = index
    if index == last_round:
        st.session_state[reveal_key] = True
    if open_verdict:
        st.session_state[TAB_KEY] = VERDICT_TAB


st.title(ds.meta.get("title", ds.scenario))
st.write(ds.meta.get("symptom_summary", ""))
first_card, verdict_card = st.columns(2, vertical_alignment="top" if revealed else "center")
with first_card:
    st.markdown(
        f'<div class="case-result first"><span>First impression</span>'
        f'<strong>{escape(rep["first_impression_name"])}</strong></div>',
        unsafe_allow_html=True,
    )
with verdict_card:
    if revealed:
        outcome = "First impression overturned" if rep["overturned"] else "First impression confirmed"
        st.markdown(
            f'<div class="case-result final"><span>Dr. House verdict</span>'
            f'<strong>{escape(rep["verdict_name"])}</strong>'
            f'<small>{rep["confidence"]:.0%} posterior confidence · {outcome}</small></div>',
            unsafe_allow_html=True,
        )
    else:
        st.button("Jump to verdict", on_click=go_to_round, args=(last_round, True))

if huawei:
    st.caption("Alarm ranking")
    storm = ds.tables["storm"]
    loudest = storm.loc[storm["loud_rank"] == 1, "alarm"].iat[0]
    alarm_ranks = [(alarm, p) for alarm, p in ranking if alarm != "unknown"][:5]
    for col, (alarm, probability) in zip(st.columns(len(alarm_ranks)), alarm_ranks):
        badges = " 📢" if alarm == loudest else ""
        if show_truth and alarm == ds.truth["cause"]:
            badges += " ✅"
        col.progress(probability, text=f"{alarm}{badges} · {probability:.1%}")
elif service_ranks:
    st.caption("Service ranking")
    for col, (service, probability) in zip(st.columns(len(service_ranks)), service_ranks):
        col.progress(probability, text=f"{service} · {probability:.1%}")
if real and show_truth:
    st.info(ds.truth["explanation"])

tab_inv, tab_verdict, tab_data, tab_bench = st.tabs(
    [INVESTIGATION_TAB, VERDICT_TAB, "📚 Data & noise", "📊 Benchmark"],
    key=TAB_KEY, on_change="rerun",
)


def hyp_color(h: str) -> str:
    if eng.hyps[h].get("obvious"):
        return OBVIOUS_COLOR
    return HIDDEN_COLOR if revealed and h == rep["verdict"] else OTHER_COLOR


# ------------------------------------------------------------------ investigation
with tab_inv:
    with st.container(horizontal=True):
        st.button("◀ Previous", disabled=r_idx == 0, on_click=go_to_round, args=(r_idx - 1,))
        st.button("Next test ▶", type="primary", disabled=r_idx == last_round,
                  on_click=go_to_round, args=(r_idx + 1,))
    sources = ", ".join(ds.sources[s].title for s in rnd.sources)
    st.progress((r_idx + 1) / (last_round + 1), text=f"Round {r_idx} of {last_round} · Data used: {sources}")

    st.subheader("Facts established this round" if r_idx else "Facts from the initial data")
    facts = []
    for o in rnd.new_obs:
        m = inv.measured[o]
        answer = "Untested" if m.result.value is None else ("YES" if m.result.value else "NO")
        facts.append(
            f'<article class="fact"><div class="fact-head"><strong>{escape(m.question)}</strong>'
            f'<span class="chip {answer.lower()}">{answer}</span></div>'
            f'<p>{escape(m.result.evidence)}</p><small>Confidence {m.c:.0%}</small>'
            f'<progress max="1" value="{m.c}" aria-label="Confidence"></progress></article>'
        )
    if facts:
        st.markdown(f'<div class="fact-grid">{"".join(facts)}</div>', unsafe_allow_html=True)
    else:
        st.caption("This round added no observations.")

    left, right = st.columns([3, 2])
    with left:
        st.subheader("Differential diagnosis")
        played_rounds = inv.rounds[:r_idx + 1]
        traj = pd.DataFrame([r.posterior for r in played_rounds])
        fig = go.Figure()
        for h in eng.hyps:
            fig.add_trace(go.Scatter(
                x=list(range(len(traj))), y=traj[h], mode="lines+markers", name=eng.hyps[h]["name"],
                line=dict(color=hyp_color(h), width=3 if h == rep["first_impression"] or
                          (revealed and h == rep["verdict"]) else 1.5,
                          dash="dash" if eng.hyps[h].get("obvious") else "solid"),
            ))
        fig.update_layout(height=340, margin=dict(l=10, r=10, t=10, b=10), yaxis=dict(range=[0, 1], tickformat=".0%", title="posterior"),
                          xaxis=dict(tickmode="array", tickvals=list(range(len(played_rounds))),
                                     ticktext=["Start"] + [ds.sources[r.added_source].title.split(" (")[0] for r in played_rounds[1:]],
                                     range=[-0.2, last_round + 0.2]),
                          legend=dict(orientation="h", y=-0.25))
        st.plotly_chart(fig, width="stretch")
        st.caption("Dashed red lines mark the obvious explanations.")

        for h, p in ranking:
            tag = " · obvious" if eng.hyps[h].get("obvious") else ""
            st.progress(p, text=f"{eng.hyps[h]['name']}{tag} - {p:.0%}")

    with right:
        crit = rnd.critique
        status = '<span class="chip accepted">Accepts the lead</span>' if crit["accept"] else ""
        points = "".join(
            f'<li><span class="chip {escape(p["kind"])}">{escape(p["kind"].title())}</span>'
            f'<p>{escape(p["text"])}</p></li>' for p in crit["points"]
        )
        st.markdown(
            '<div class="house-chat"><span class="house-avatar" aria-hidden="true">🩺</span>'
            f'<div class="house-bubble"><strong>Dr. House</strong> {status}'
            f'<p>{escape(crit["verdict"])}</p><ul>{points}</ul></div></div>',
            unsafe_allow_html=True,
        )
        if rnd.next_source:
            st.info(f"**Next test:** {ds.sources[rnd.next_source].title} "
                    f"(expected information gain {rnd.eig[rnd.next_source]:.2f} bits)")
            with st.expander("Why this data next? (information gain of every source)"):
                st.bar_chart(pd.Series({ds.sources[s].title: v for s, v in rnd.eig.items()}, name="bits"))

# ------------------------------------------------------------------ verdict
def render_llm_panel() -> None:
    """Optional PERUN LLM: rephrases established facts / brainstorms - never changes the verdict."""
    from drhouse.core import llm

    if not llm.available():
        st.caption("LLM voice-over disabled (no perun.env).")
        return
    lk = f"{key}:llm"
    store = st.session_state.setdefault(lk, {})
    with st.container(border=True):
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
    st.subheader("Why not the obvious explanation?")
    if not rep["overturned"]:
        st.success(f"Testing confirmed **{rep['first_impression_name']}** as the strongest explanation.")
    for rj in sorted(rep["rejected"], key=lambda r: r["id"] != rep["first_impression"]):
        is_first = rj["id"] == rep["first_impression"]
        if not is_first and not rj["killers"] and rj["posterior"] > 0.05:
            continue
        tag = " (first impression)" if is_first else " (obvious)" if rj["obvious"] else ""
        with st.expander(f"{rj['name']}{tag} · Peak {rj['peak']:.0%} → {rj['posterior']:.1%}",
                         expanded=is_first or rj["obvious"]):
            if not rj["killers"]:
                st.write("The combined evidence gave this explanation a lower posterior than the verdict.")
            for k in rj["killers"]:
                st.markdown(f"- expected **{k['expected']}** for *{k['question']}*, data says **{k['answer']}**: {k['evidence']}")

    st.subheader("Evidence chain")
    if rep["chain"]:
        steps = "".join(f"<li>{escape(step)}</li>" for step in rep["chain"])
        st.markdown(f'<ol class="evidence-steps" role="list">{steps}</ol>', unsafe_allow_html=True)
    st.markdown(f"**Mechanism:** {rep['mechanism']}")
    st.markdown(f"**Recommended action:** {rep['action']}")
    if not real and show_truth and ds.truth:
        ok = ds.truth["cause"] == rep["verdict"]
        (st.success if ok else st.error)(f"Ground truth: **{eng.hyps[ds.truth['cause']]['name']}** - {'correct' if ok else 'wrong'}. "
                                         f"{ds.truth.get('explanation', '')}")

    render_llm_panel()

    if rep["support"]:
        st.markdown("**Evidence supporting the verdict**")
        for s in rep["support"]:
            st.markdown(f"✅ **{s['question']}** → {s['answer']}  \n{s['evidence']}  \n*Weight of evidence {s['llr']:+.2f}*")
    if rep["against"]:
        st.markdown("**Evidence against the verdict**")
        for s in rep["against"]:
            st.markdown(f"⚠️ {s['question']} → {s['answer']} - {s['evidence']} *({s['llr']:+.2f})*")

    st.subheader("Evidence matrix")
    hypotheses = list(eng.hyps)
    rows = evidence_matrix(eng, inv)
    if real:
        posterior = inv.final.posterior
        hypotheses = sorted(posterior, key=posterior.get, reverse=True)[:8]
        rows = [row for row in rows if row["answer"] in {"YES", "NO"}]
    mx = pd.DataFrame(rows, columns=["question", "answer", *hypotheses])
    cell_styles = {
        "✅": "background-color: #214d3a; color: #d2f8e3",
        "❌": "background-color: #562c35; color: #ffd7d7",
        "·": "background-color: #394654; color: #e7edf3",
    }
    styled = mx.style.map(lambda value: cell_styles.get(value, ""), subset=hypotheses)
    st.dataframe(styled, width="stretch", hide_index=True,
                 column_config={h: eng.hyps[h]["name"] for h in hypotheses})
    st.caption("✅ Supports, ❌ Contradicts, · Neutral" + ("" if real else ", ∅ Untested"))


with tab_verdict:
    if revealed:
        render_verdict()
    else:
        st.info("Finish the investigation or select Jump to verdict to reveal the evidence chain.")


# ------------------------------------------------------------------ data
def render_data() -> None:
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

    if real:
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


with tab_data:
    if huawei:
        tables = ds.tables
        alarms = tables["storm"].merge(tables["history"], on="alarm", how="left")
        alarms = alarms.merge(tables["knowledge"], on="alarm", how="left")
        st.dataframe(alarms.sort_values("count", ascending=False), hide_index=True, width="stretch")
    else:
        render_data()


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
