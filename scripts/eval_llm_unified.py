"""Engine vs. LLM baselines on the same blinded real-data cases (unified test split).

Every case comes from data/unified_telco_rca.jsonl (real open datasets). Labels are stripped
before anything sees the case; the engine, PERUN and an external judge (Claude) get the same
`llm.data_dump(ds)` input and the same candidate list. Only afterwards are answers scored.

    python scripts/eval_llm_unified.py sample --cap 10 --judge-cap 3   # writes sample + blind judge file
    python scripts/eval_llm_unified.py engine                           # engine verdicts on the sample
    python scripts/eval_llm_unified.py perun                            # PERUN naive baseline (perun.env)
    python scripts/eval_llm_unified.py score [--judge answers.json]     # scoring table
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd

from drhouse.core import llm
from drhouse.core.engine import Engine
from drhouse.core.status import investigation_status
from drhouse.data import unified, unified_kb

OUT = Path(__file__).resolve().parents[1] / "data" / "eval_1129"
FIT = ("train", "val")
SPLIT = "test"


def _models():
    return {d: unified_kb.fit(d, FIT) for d in unified_kb.DOMAINS}


def _case(rec, model):
    ds, kb = unified_kb.load_record(unified.strip_labels(rec), model)
    return ds, kb, Engine(ds, kb)


def cmd_sample(a):
    rng = random.Random(a.seed)
    groups = defaultdict(list)
    for d in unified_kb.DOMAINS:
        for r in unified_kb.records(d, SPLIT):
            groups[(d, r["ground_truth"]["fault_category"])].append(r["incident_id"])
    sample, judge = [], []
    for key in sorted(groups):
        ids = sorted(groups[key])
        rng.shuffle(ids)
        sample += ids[: a.cap]
        judge += ids[: a.judge_cap]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "sample_ids.json").write_text(json.dumps({"sample": sample, "judge": judge, "seed": a.seed,
                                                     "cap": a.cap, "judge_cap": a.judge_cap}, indent=1))
    models = _models()
    recs = {r["incident_id"]: r for d in unified_kb.DOMAINS for r in unified_kb.records(d, SPLIT)}
    rng.shuffle(judge)  # order must not reveal the label grouping
    with open(OUT / "judge_blind.md", "w", encoding="utf-8") as f:
        f.write("# Blind cases (labels removed). Answer each with one candidate id.\n")
        for i, cid in enumerate(judge):
            rec = recs[cid]
            ds, kb, eng = _case(rec, models[rec["domain"]])
            cands = "\n".join(f"- {h}: {d['name']}" for h, d in eng.hyps.items())
            f.write(f"\n\n=== CASE {i:03d} id={cid} domain={rec['domain']} ===\n"
                    f"{llm.data_dump(ds, rows_per_table=a.rows)[:a.max_chars]}\nCandidates:\n{cands}\n")
    print(f"sample={len(sample)} judge={len(judge)} -> {OUT}")


def _sample():
    s = json.loads((OUT / "sample_ids.json").read_text())
    models = _models()
    recs = {r["incident_id"]: r for d in unified_kb.DOMAINS for r in unified_kb.records(d, SPLIT)}
    return s, models, recs


def cmd_engine(a):
    s, models, recs = _sample()
    rows = []
    for cid in s["sample"]:
        rec = recs[cid]
        ds, kb, eng = _case(rec, models[rec["domain"]])
        inv = eng.run()
        st = investigation_status(eng, inv)["status"]
        rows.append({"incident_id": cid, "domain": rec["domain"], "verdict": inv.verdict, "status": st,
                     "first": max(inv.rounds[0].posterior, key=inv.rounds[0].posterior.get)})
    pd.DataFrame(rows).to_csv(OUT / "engine_sample.csv", index=False)
    print(f"engine rows={len(rows)}")


def cmd_perun(a):
    if not llm.available():
        raise SystemExit("PERUN not configured")
    s, models, recs = _sample()
    path = OUT / "perun_sample.csv"
    done = set(pd.read_csv(path)["incident_id"]) if path.exists() else set()
    for cid in s["sample"]:
        if cid in done:
            continue
        rec = recs[cid]
        ds, kb, eng = _case(rec, models[rec["domain"]])
        t = time.time()
        ans = llm.naive_baseline(ds, eng)
        row = pd.DataFrame([{"incident_id": cid, "domain": rec["domain"], "perun": ans,
                             "model": llm.model(), "sec": round(time.time() - t, 1)}])
        row.to_csv(path, mode="a", header=not path.exists(), index=False)
        print(cid, ans, flush=True)


def _metrics(df, col, status_col=None):
    out = {}
    for dom, g in list(df.groupby("domain")) + [("ALL (micro)", df)]:
        ok = g[col] == g["truth"]
        m = {"n": len(g), "top1": ok.mean()}
        if status_col:
            diag = g[status_col].isin(["DIAGNOSED", "MULTIPLE"])
            m.update(diag_ok=(diag & ok).mean(), diag_wrong=(diag & ~ok).mean(),
                     undet=(g[status_col] == "UNDETERMINED").mean())
        else:
            m.update(errors=g[col].isin(["error", "unparsed"]).mean())
        out[dom] = m
    t = pd.DataFrame(out).T
    doms = [d for d in t.index if not d.startswith("ALL")]
    t.loc["ALL (macro)"] = t.loc[doms].mean()
    t.loc["ALL (macro)", "n"] = t.loc["ALL (micro)", "n"]
    return t


def cmd_score(a):
    s, models, recs = _sample()
    truth = pd.DataFrame([{"incident_id": c, "truth": recs[c]["ground_truth"]["fault_category"]} for c in s["sample"]])
    eng = pd.read_csv(OUT / "engine_sample.csv").merge(truth)
    res = {"engine": _metrics(eng, "verdict", "status"), "first_impression": _metrics(eng, "first")}
    p = OUT / "perun_sample.csv"
    if p.exists():
        per = pd.read_csv(p).merge(truth)
        res["perun"] = _metrics(per, "perun")
        both = eng.merge(per[["incident_id", "perun"]])
        res["engine_on_perun_cases"] = _metrics(both, "verdict", "status")
    if a.judge:
        ans = json.loads(Path(a.judge).read_text(encoding="utf-8"))
        j = pd.DataFrame([{"incident_id": k, "claude": v} for k, v in ans.items()]).merge(truth)
        j["domain"] = j["incident_id"].map(lambda c: recs[c]["domain"])
        res["claude"] = _metrics(j, "claude")
        res["engine_on_claude_cases"] = _metrics(eng[eng["incident_id"].isin(j["incident_id"])], "verdict", "status")
        if p.exists():
            res["perun_on_claude_cases"] = _metrics(per[per["incident_id"].isin(j["incident_id"])], "perun")
    with open(OUT / "llm_comparison.md", "w", encoding="utf-8") as f:
        for k, t in res.items():
            txt = t.astype(float).round(3).to_string()
            f.write(f"## {k}\n```\n{txt}\n```\n\n")
            print(f"== {k}\n{txt}\n")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("sample")
    sp.add_argument("--cap", type=int, default=10)
    sp.add_argument("--judge-cap", type=int, default=3)
    sp.add_argument("--rows", type=int, default=6)
    sp.add_argument("--max-chars", type=int, default=4000)
    sp.add_argument("--seed", type=int, default=1129)
    sub.add_parser("engine")
    sub.add_parser("perun")
    sc = sub.add_parser("score")
    sc.add_argument("--judge")
    a = ap.parse_args()
    {"sample": cmd_sample, "engine": cmd_engine, "perun": cmd_perun, "score": cmd_score}[a.cmd](a)


if __name__ == "__main__":
    main()
