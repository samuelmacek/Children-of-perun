"""Evaluate the engine on real RCAEval cases.

python -m drhouse.eval.rcaeval_bench [--prefix re2ob] [--limit N]

Metrics (standard in RCA literature):
  AC@1 / AC@3  - root-cause service ranked 1st / within top 3
  fault@1      - exact (service, fault type) pair ranked 1st
Baselines:
  first_impression - engine after the APM round only (what on-call sees: loudest latency)
  max_z            - service with the single largest metric anomaly (BARO-like heuristic)
"""
from __future__ import annotations

import argparse
import math
import time
from pathlib import Path

import pandas as pd

from ..core.engine import Engine
from ..data.rcaeval import list_cases, load_case, service_ranking

OUT = Path(__file__).resolve().parents[2] / "data" / "rcaeval_results.csv"


def llm_pick(ds, services: list[str]) -> str:
    """LLM baseline: give the model a pre/post-alert summary of every metric and ask for the root-cause service."""
    from ..core import llm

    onset = pd.Timestamp(ds.meta["alert_time"])
    lines = []
    for t in ("apm", "infra"):
        df = ds.tables[t]
        pre, post = df[df.time < onset], df[df.time >= onset]
        for c in df.columns:
            if c == "time":
                continue
            lines.append(f"{c}: before={pre[c].mean():.4g} after={post[c].mean():.4g}")
    prompt = (f"A latency alert fired in a microservice system ({ds.meta['title']}). Mean of every metric before and after the alert:\n"
              + "\n".join(lines) + f"\n\nWhich service is the root cause? Choose one of: {', '.join(services)}.\n"
              "Answer with JSON only: {\"service\": \"<name>\"}")
    try:
        out = llm.chat([{"role": "user", "content": prompt}], max_tokens=1500)
    except Exception:
        return "error"
    import re
    # strict: only the JSON answer counts (a loose "first mention" fallback can score the wrong service)
    import json
    m = re.search(r"\{[^{}]*\}", out)
    try:
        pick = json.loads(m.group(0)).get("service") if m else None
    except json.JSONDecodeError:
        pick = None
    return pick if pick in services else "unparsed"


def evaluate(case: str, use_llm: bool = False) -> dict:
    t0 = time.time()
    ds, kb = load_case(case)
    eng = Engine(ds, kb)
    inv = eng.run()
    truth_s, truth_f = ds.truth["service"], ds.truth["fault"]
    final = [s for s, _ in service_ranking(inv.final.posterior, eng.hyps)]
    first = [s for s, _ in service_ranking(inv.rounds[0].posterior, eng.hyps)]
    zs = []
    for o, m in inv.measured.items():
        z = m.result.details.get("z")
        if z is not None and not math.isnan(z) and o.split("|")[1] != "workload":
            zs.append((abs(z), o.split("|")[0]))
    zs.sort(reverse=True)
    max_z = []
    for _, s in zs:
        if s not in max_z and any(eng.hyps[h].get("service") == s for h in eng.hyps):
            max_z.append(s)
    extra = {}
    if use_llm:
        roots = sorted({h.get("service") for h in eng.hyps.values() if h.get("service")})
        pick = llm_pick(ds, roots)
        # errors / unparseable answers are excluded from LLM accuracy (NaN), not counted as wrong
        extra = {"llm": pick, "llm_ac1": float(pick == truth_s) if pick not in ("error", "unparsed") else float("nan")}
    return {
        **extra,
        "case": case, "truth_service": truth_s, "truth_fault": truth_f,
        "verdict": inv.verdict, "top_service": final[0] if final else None,
        "ac1": final[:1] == [truth_s], "ac3": truth_s in final[:3],
        "fault1": inv.verdict == ds.truth["cause"],
        "first_ac1": first[:1] == [truth_s], "maxz_ac1": max_z[:1] == [truth_s], "maxz_ac3": truth_s in max_z[:3],
        "confidence": round(inv.final.posterior[inv.verdict], 3), "secs": round(time.time() - t0, 2),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prefix", action="append", help="case prefix, e.g. re2ob (repeatable)")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--llm", action="store_true", help="also run the LLM baseline (PERUN)")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()
    cases = [c for c in list_cases() if not a.prefix or any(c.startswith(p) for p in a.prefix)]
    if a.limit:
        cases = cases[: a.limit]
    if not cases:
        raise SystemExit("No RCAEval cases found - run: python scripts/download_rcaeval.py (check --prefix)")
    rows = []
    for c in cases:
        r = evaluate(c, a.llm)
        rows.append(r)
        print(f"{c:40s} -> {r['verdict']:28s} {'OK' if r['ac1'] else '--'} {'F' if r['fault1'] else ' '}", flush=True)
    df = pd.DataFrame(rows)
    df["system"] = df["case"].str[:5]
    df.to_csv(a.out, index=False)
    cols = ["ac1", "ac3", "fault1", "first_ac1", "maxz_ac1", "maxz_ac3"] + (["llm_ac1"] if a.llm else [])
    print("\n", df.groupby("system")[cols].mean().round(3).to_string())
    print("\nby fault:\n", df.groupby("truth_fault")[cols].mean().round(3).to_string())
    print(f"\noverall (n={len(df)}):", df[cols].mean().round(3).to_dict())
    if a.llm:
        print(f"LLM: {int(df['llm_ac1'].isna().sum())} error/unparsed answers excluded from llm_ac1")


if __name__ == "__main__":
    main()
