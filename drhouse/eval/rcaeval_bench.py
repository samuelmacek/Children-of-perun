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


def evaluate(case: str) -> dict:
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
    return {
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
    a = ap.parse_args()
    cases = [c for c in list_cases() if not a.prefix or any(c.startswith(p) for p in a.prefix)]
    if a.limit:
        cases = cases[: a.limit]
    rows = []
    for c in cases:
        r = evaluate(c)
        rows.append(r)
        print(f"{c:40s} -> {r['verdict']:28s} {'OK' if r['ac1'] else '--'} {'F' if r['fault1'] else ' '}", flush=True)
    df = pd.DataFrame(rows)
    df["system"] = df["case"].str[:5]
    df.to_csv(OUT, index=False)
    cols = ["ac1", "ac3", "fault1", "first_ac1", "maxz_ac1", "maxz_ac3"]
    print("\n", df.groupby("system")[cols].mean().round(3).to_string())
    print("\nby fault:\n", df.groupby("truth_fault")[cols].mean().round(3).to_string())
    print(f"\noverall (n={len(df)}):", df[cols].mean().round(3).to_dict())


if __name__ == "__main__":
    main()
