"""drhouse/eval/eig_efficiency.py

Measure whether choosing the next data source by expected information gain (EIG)
reaches the true root cause with fewer data sources than other orderings.
"""

from __future__ import annotations

import argparse
import csv
import os
import random
import statistics
import sys
import types
from pathlib import Path
from typing import Iterable, List, Tuple

import numpy as np

from drhouse.core.engine import Engine, Investigation
from drhouse.data.generator import GENERATORS, make

# ----------------------------------------------------------------------
# Helper functions for metrics
# ----------------------------------------------------------------------


def rounds_to_truth(inv: Investigation, truth: str) -> int:
    """Return smallest round index where leader == truth and stays true."""
    rounds = inv.rounds
    for i, r in enumerate(rounds):
        leader = max(r.posterior, key=r.posterior.get)
        if leader != truth:
            continue
        # verify it stays the leader
        if all(max(rr.posterior, key=rr.posterior.get) == truth for rr in rounds[i:]):
            return i
    return len(rounds)  # failure


def sources_to_truth(inv: Investigation, truth: str, n_total: int) -> int:
    """Number of sources available in the round that first guarantees truth."""
    r = rounds_to_truth(inv, truth)
    if r == len(inv.rounds):
        return n_total + 1
    return len(inv.rounds[r].sources)


def solved(inv: Investigation, truth: str) -> bool:
    return inv.verdict == truth


# ----------------------------------------------------------------------
# Strategy patching
# ----------------------------------------------------------------------


def patch_engine(engine: Engine, strategy: str, rng: random.Random | None = None) -> None:
    """Monkey‑patch Engine.expected_info_gain according to strategy."""
    if strategy == "eig":
        return  # default, no patch

    if strategy == "random":
        assert rng is not None

        def _rand_eig(self, *_, **__) -> float:  # type: ignore[override]
            return rng.random()

        engine.expected_info_gain = types.MethodType(_rand_eig, engine)
        return

    if strategy == "fixed":
        order = list(engine.ds.sources.keys())
        idx = {s: i for i, s in enumerate(order)}

        def _fixed_eig(self, current, measured, new_obs, source) -> float:  # type: ignore[override]
            return -idx.get(source, len(order))

        engine.expected_info_gain = types.MethodType(_fixed_eig, engine)
        return

    raise ValueError(f"Unknown strategy {strategy!r}")


# ----------------------------------------------------------------------
# Core evaluation loop
# ----------------------------------------------------------------------


def evaluate_one(
    scenario: str,
    mode: str,
    seed: int,
    strategy: str,
    repeat_idx: int | None = None,
) -> Tuple[int, int, bool, int]:
    """Run a single investigation and return metrics."""
    ds = make(scenario, mode, noise=0.3, seed=seed)
    truth = ds.truth["cause"]
    n_sources_total = len(ds.sources)

    eng = Engine(ds)

    # set up RNG for random strategy (seeded per case+repeat)
    rng = None
    if strategy == "random":
        base = seed
        if repeat_idx is not None:
            base += repeat_idx + 1_000_000  # ensure different streams per repeat
        rng = random.Random(base)

    patch_engine(eng, strategy, rng)

    inv = eng.run()

    r2t = rounds_to_truth(inv, truth)
    s2t = sources_to_truth(inv, truth, n_sources_total)
    sol = solved(inv, truth)

    return r2t, s2t, sol, n_sources_total


def run_all(seeds: List[int]) -> List[dict]:
    rows: List[dict] = []
    for scenario in GENERATORS.keys():
        for mode in ("hidden", "obvious"):
            for seed in seeds:
                # EIG
                r2t, s2t, sol, n_src = evaluate_one(scenario, mode, seed, "eig")
                rows.append(
                    {
                        "scenario": scenario,
                        "mode": mode,
                        "seed": seed,
                        "strategy": "eig",
                        "rounds_to_truth": r2t,
                        "sources_to_truth": s2t,
                        "solved": int(sol),
                        "n_sources_total": n_src,
                    }
                )
                # Fixed
                r2t, s2t, sol, n_src = evaluate_one(scenario, mode, seed, "fixed")
                rows.append(
                    {
                        "scenario": scenario,
                        "mode": mode,
                        "seed": seed,
                        "strategy": "fixed",
                        "rounds_to_truth": r2t,
                        "sources_to_truth": s2t,
                        "solved": int(sol),
                        "n_sources_total": n_src,
                    }
                )
                # Random (5 repeats)
                for rep in range(5):
                    r2t, s2t, sol, n_src = evaluate_one(
                        scenario, mode, seed, "random", repeat_idx=rep
                    )
                    rows.append(
                        {
                            "scenario": scenario,
                            "mode": mode,
                            "seed": seed,
                            "strategy": "random",
                            "rounds_to_truth": r2t,
                            "sources_to_truth": s2t,
                            "solved": int(sol),
                            "n_sources_total": n_src,
                        }
                    )
    return rows


# ----------------------------------------------------------------------
# Reporting utilities
# ----------------------------------------------------------------------


def aggregate(rows: List[dict]) -> dict:
    """Compute aggregates needed for printing."""
    # group by strategy (overall)
    agg = {}
    for strat in ("eig", "fixed", "random"):
        strat_rows = [r for r in rows if r["strategy"] == strat]
        if not strat_rows:
            continue
        mean_src = statistics.mean(r["sources_to_truth"] for r in strat_rows)
        solved_rate = sum(r["solved"] for r in strat_rows) / len(strat_rows)
        agg[strat] = {"mean_sources": mean_src, "solved_rate": solved_rate}
    # hidden only
    hidden_rows = [r for r in rows if r["mode"] == "hidden"]
    hidden_agg = {}
    for strat in ("eig", "fixed", "random"):
        strat_rows = [r for r in hidden_rows if r["strategy"] == strat]
        if not strat_rows:
            continue
        hidden_agg[strat] = {
            "mean_sources": statistics.mean(r["sources_to_truth"] for r in strat_rows),
            "solved_rate": sum(r["solved"] for r in strat_rows) / len(strat_rows),
        }
    # eig vs random comparison
    # count (case, repeat) where eig < random
    eig_map = {}
    for r in rows:
        if r["strategy"] == "eig":
            key = (r["scenario"], r["mode"], r["seed"])
            eig_map[key] = r["sources_to_truth"]
    total_random = 0
    better = 0
    for r in rows:
        if r["strategy"] == "random":
            key = (r["scenario"], r["mode"], r["seed"])
            eig_val = eig_map.get(key)
            if eig_val is not None:
                total_random += 1
                if eig_val < r["sources_to_truth"]:
                    better += 1
    eig_vs_random_pct = (better / total_random * 100) if total_random else 0.0

    return {"overall": agg, "hidden": hidden_agg, "eig_vs_random_pct": eig_vs_random_pct}


def print_report(agg: dict) -> None:
    def fmt(v):
        return f"{v:.3f}" if isinstance(v, float) else str(v)

    print("\n=== EIG Efficiency Report ===\n")
    print("Overall:")
    for strat, data in agg["overall"].items():
        print(
            f"  {strat:6}: mean sources = {fmt(data['mean_sources'])}, solved = {fmt(data['solved_rate']*100)}%"
        )
    print("\nHidden mode only:")
    for strat, data in agg["hidden"].items():
        print(
            f"  {strat:6}: mean sources = {fmt(data['mean_sources'])}, solved = {fmt(data['solved_rate']*100)}%"
        )
    print(
        f"\n% of (case, repeat) where eig needs fewer sources than random: {agg['eig_vs_random_pct']:.2f}%\n"
    )


# ----------------------------------------------------------------------
# Main entry point
# ----------------------------------------------------------------------


def main(argv: List[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Evaluate EIG efficiency")
    parser.add_argument(
        "--seeds",
        type=int,
        default=10,
        help="Number of seeds to evaluate (starting from 300).",
    )
    args = parser.parse_args(argv)

    seeds = list(range(300, 300 + args.seeds))

    rows = run_all(seeds)

    out_path = Path("data") / "eig_efficiency.csv"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "scenario",
                "mode",
                "seed",
                "strategy",
                "rounds_to_truth",
                "sources_to_truth",
                "solved",
                "n_sources_total",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    agg = aggregate(rows)
    print_report(agg)


if __name__ == "__main__":
    main()
