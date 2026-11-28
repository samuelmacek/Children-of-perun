"""Case loading, isolated source experiments and report export."""
from dataclasses import replace
import streamlit as st
from drhouse.core.engine import Engine
from drhouse.core.report import build_report
from drhouse.data.generator import make
from drhouse.data.rcaeval import load_case
from drhouse.data import huawei_alarms

@st.cache_resource(show_spinner="Preparing investigation...")
def synthetic(scenario, variant, noise, seed):
    return run(make(scenario, variant, noise, seed))

@st.cache_resource(show_spinner="Preparing investigation...")
def real_case(case, huawei):
    ds, kb = huawei_alarms.load_case(case) if huawei else load_case(case)
    return run(ds, kb)

def run(ds, kb=None):
    eng = Engine(ds, kb)
    inv = eng.run()
    return ds, eng, inv, build_report(eng, inv)

@st.cache_resource(show_spinner="Re-running with selected sources...")
def experiment(ds, case, enabled):
    # Context describes the incident itself; observations from disabled sources
    # are unavailable to the engine. Keep the original data for context only.
    subset = replace(ds, sources={s: ds.sources[s] for s in enabled})
    return run(subset, case)

def current():
    selection = st.session_state.get("case_selection", {})
    mode = selection.get("data_mode", "Synthetic telco scenarios")
    if mode == "Synthetic telco scenarios":
        scenario = selection.get("scenario", "hero_dsl")
        variant = selection.get("variant", "hidden") if selection.get("presenter", False) else "hidden"
        noise = float(selection.get("noise", 0.3))
        seed = int(selection.get("seed", 1))
        identity = f"synthetic:{scenario}:{variant}:{noise}:{seed}"
        return identity, synthetic(scenario, variant, noise, seed)
    from drhouse.data.rcaeval import list_cases
    huawei = mode == "Telco alarm storms (Huawei)"
    cases = huawei_alarms.list_cases() if huawei else list_cases()
    if not cases:
        st.info("No cases are available locally for this dataset.")
        st.stop()
    case = selection.get("real_case_" + mode, cases[0])
    if case not in cases:
        case = cases[0]
    return f"{mode}:{case}", real_case(case, huawei)

def source_name(ds, s):
    return ds.sources[s].title if s in ds.sources else str(s)

def statement(rep):
    if rep["status"] == "DIAGNOSED":
        return f"The cause is {rep['verdict_name']}."
    second = rep.get('second_cause')
    if rep['status'] == 'MULTIPLE':
        return f"Not proven yet. Suspected causes: {rep['verdict_name']} and {second['name']}."
    leading = f"Not proven yet. Leading suspect: {rep['verdict_name']}."
    return leading + (f" Possible second cause: {second['name']}." if second else "")

def markdown_report(ds, rep):
    score_label = "Leading suspect score" if rep['status'] == 'MULTIPLE' else "Score"
    lines = [f"# {ds.meta.get('title', ds.scenario)}", "", statement(rep),
             f"Status: {rep['status']}  ", f"{score_label}: {rep['confidence']:.1%}", "", "## Status reasons"]
    lines += [f"- {x}" for x in rep['status_reasons']] or ["- None reported."]
    lines += ["", "## Evidence chain", " → ".join(rep['chain']) + (" (unconfirmed)" if rep['status'] != 'DIAGNOSED' else "")]
    if rep['status'] == 'DIAGNOSED':
        lines += [f"Mechanism: {rep['mechanism']}", f"Recommended action: {rep['action']}"]
    for label, entries in [("Supporting evidence", rep['support']), ("Contradicting evidence", rep['against'])]:
        lines += ["", f"## {label}"]
        lines += [f"- {x['question']}: {x['answer']} — {x['evidence']} (sources: {', '.join(x['sources'])})" for x in entries] or ["- None reported."]
    second = rep.get('second_cause')
    if second:
        lines += ["", f"## Evidence for {second['name']}"]
        lines += [f"- {x['question']} — {x['evidence']} (sources: {', '.join(x['sources'])})" for x in second['second_evidence']]
    lines += ["", "## Rejected explanations"]
    for r in rep['rejected']:
        if second and r['id'] == second['id']:
            continue
        lines.append(f"- {r['name']}: score {r['posterior']:.1%}")
        lines += [f"  - Expected {k['expected']} for {k['question']}; measured {k['answer']}: {k['evidence']}" for k in r['killers']]
    lines += ["", "## Missing data"]
    lines += [f"- {x.get('title', x.get('source', ''))}: {x.get('why', '')}" for x in rep['missing_data']] or ["- None identified."]
    return "\n".join(lines) + "\n"
