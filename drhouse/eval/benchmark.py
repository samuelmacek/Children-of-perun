"""Benchmark: engine vs. baselines over many generated cases with known ground truth.

python -m drhouse.eval.benchmark [--seeds 4] [--llm]

Cases: every scenario x {hidden, obvious} x noise levels x seeds.
"obvious" cases are controls - a system that always picks the weird answer fails them.
Baselines:
  prior_only       - most common cause for this symptom (what a busy engineer guesses)
  first_impression - engine stopped after the initial data only (no hypothesis testing)
  llm_naive        - optional: LLM asked "what is the root cause?" over a data summary
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import pandas as pd

from ..core.engine import Engine
from ..core.status import investigation_status
from ..data.generator import GENERATORS, make

OUT = Path(__file__).resolve().parents[2] / "data" / "benchmark.csv"


def run(seeds: int = 4, noises=(0.0, 0.3, 0.6, 0.9), use_llm: bool = False, scenarios: list[str] | None = None) -> pd.DataFrame:
    rows = []
    llm = None
    if use_llm:
        from ..core import llm as llm_mod

        llm = llm_mod
    for sc in scenarios or list(GENERATORS):
        for mode in ("hidden", "obvious"):
            for noise in noises:
                for seed in range(seeds):
                    t0 = time.time()
                    ds = make(sc, mode, noise, 100 + seed)
                    eng = Engine(ds)
                    inv = eng.run()
                    st = investigation_status(eng, inv)
                    truth = ds.truth["cause"]
                    prior_pick = max(eng.hyps, key=lambda h: eng.hyps[h]["prior"])
                    first = max(inv.rounds[0].posterior, key=inv.rounds[0].posterior.get)
                    row = {
                        "scenario": sc, "mode": mode, "noise": noise, "seed": seed, "truth": truth,
                        "engine": inv.verdict, "status": st["status"],
                        "raw_margin": st.get("raw_margin"), "flip_margin": st.get("flip_margin"),
                        "p_truth": round(inv.final.posterior[truth], 3),
                        "rounds_to_accept": inv.stop_round(), "accepted": any(r.critique["accept"] for r in inv.rounds),
                        "ok_engine": inv.verdict == truth,
                        "ok_diagnosed": st["status"] == "DIAGNOSED" and inv.verdict == truth,
                        "wrong_diagnosed": st["status"] == "DIAGNOSED" and inv.verdict != truth,
                        "undetermined": st["status"] == "UNDETERMINED",
                        "ok_prior_only": prior_pick == truth, "ok_first_impression": first == truth,
                        "secs": round(time.time() - t0, 2),
                    }
                    # incomplete data: the same case with one non-initial source missing
                    extra = sorted(set(ds.sources) - set(eng.case.get("initial_sources", [])))
                    lost = extra[seed % len(extra)]
                    ds2 = make(sc, mode, noise, 100 + seed)
                    ds2.sources.pop(lost)
                    eng2 = Engine(ds2)
                    inv2 = eng2.run()
                    st2 = investigation_status(eng2, inv2)
                    row["dropped_source"] = lost
                    row["status_missing_source"] = st2["status"]
                    row["ok_engine_missing_source"] = inv2.verdict == truth
                    row["ok_diagnosed_missing"] = st2["status"] == "DIAGNOSED" and inv2.verdict == truth
                    row["wrong_diagnosed_missing"] = st2["status"] == "DIAGNOSED" and inv2.verdict != truth
                    if llm is not None:
                        pick = llm.naive_baseline(ds, eng)
                        row["llm_naive"] = pick
                        row["ok_llm_naive"] = pick == truth
                    rows.append(row)
                    print(f"{sc:10s} {mode:7s} noise={noise:.1f} seed={seed} -> {inv.verdict:18s} "
                          f"{'OK ' if row['ok_engine'] else 'XX '} p={row['p_truth']:.2f}", flush=True)
    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=4)
    ap.add_argument("--llm", action="store_true", help="also run the naive-LLM baseline (needs .env with LLM endpoint)")
    ap.add_argument("--scenario", action="append")
    a = ap.parse_args()
    df = run(a.seeds, use_llm=a.llm, scenarios=a.scenario)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT, index=False)
    ok = [c for c in df.columns if c.startswith("ok_")]
    print("\n=== top-1 accuracy ===")
    print(df.groupby("mode")[ok].mean().round(3).to_string())
    print("\nby noise:")
    print(df.groupby("noise")[ok].mean().round(3).to_string())
    print("\nby scenario:")
    print(df.groupby(["scenario", "mode"])[ok].mean().round(3).to_string())
    print(f"\noverall: {df[ok].mean().round(3).to_dict()}  (n={len(df)})  -> {OUT}")


if __name__ == "__main__":
    main()
