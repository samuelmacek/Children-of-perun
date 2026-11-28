"""Evaluate on Huawei telco alarm storms (gCastle CSL datasets, MIT).

python -m drhouse.eval.huawei_bench

Metrics: top-1 / top-3 root-cause alarm accuracy.
Baselines (no labels used anywhere):
  loudest          - most frequent alarm type of the storm (what a NOC operator blames)
  first_impression - engine after the NOC console only
  random           - expected accuracy of a uniform guess (1 / storm size)
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from ..core.engine import Engine
from ..data.huawei_alarms import list_cases, load_case

OUT = Path(__file__).resolve().parents[2] / "data" / "huawei_results.csv"


def main() -> None:
    rows = []
    for c in list_cases():
        ds, kb = load_case(c)
        eng = Engine(ds, kb)
        inv = eng.run()
        truth = ds.truth["cause"]
        rank = [h for h, _ in sorted(inv.final.posterior.items(), key=lambda x: -x[1]) if h != "unknown"]
        first = max(inv.rounds[0].posterior, key=inv.rounds[0].posterior.get)
        storm = ds.tables["storm"]
        loudest = storm.sort_values("loud_rank").alarm.iloc[0]
        rows.append({"case": c, "net": c.split("_")[0], "truth": truth, "verdict": inv.verdict, "top1": rank[:1] == [truth],
                     "top3": truth in rank[:3], "first_impression": first == truth, "loudest": loudest == truth,
                     "random": 1 / len(storm), "storm_size": len(storm)})
    df = pd.DataFrame(rows)
    df.to_csv(OUT, index=False)
    cols = ["top1", "top3", "first_impression", "loudest", "random"]
    print(df.groupby("net")[cols].mean().round(3).to_string())
    print(f"\noverall (n={len(df)}):", df[cols].mean().round(3).to_dict())


if __name__ == "__main__":
    main()
