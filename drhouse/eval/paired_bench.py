#!/usr/bin/env python3
"""
Paired anti‑bias benchmark for Dr. House.

Run with:
    python -m drhouse.eval.paired_bench [--seeds N] [--noise N1,N2] [--llm]

Produces `data/paired_results.csv` and prints a summary table.
"""
from __future__ import annotations

import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Tuple

from drhouse.data.generator import GENERATORS, make
from drhouse.core.engine import Engine
from drhouse.core.status import investigation_status
from drhouse.core.bias import anchoring_report

# optional LLM baseline
try:
    from drhouse.core import llm  # noqa: F401
    _LLM_AVAILABLE = True
except Exception:  # pragma: no cover
    _LLM_AVAILABLE = False


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Paired anti‑bias benchmark")
    p.add_argument(
        "--seeds",
        type=int,
        default=10,
        help="Number of seeds (starting from 400). Default: 10",
    )
    p.add_argument(
        "--noise",
        type=str,
        default="0.3,0.6",
        help="Comma‑separated list of noise levels (floats). Default: 0.3,0.6",
    )
    p.add_argument(
        "--llm",
        action="store_true",
        help="Include naive LLM baseline (requires LLM configuration)",
    )
    return p.parse_args()


def argmax_excluding(d: Dict[str, float], exclude: str) -> str | None:
    best = None
    best_val = -float("inf")
    for k, v in d.items():
        if k == exclude:
            continue
        if v > best_val:
            best_val = v
            best = k
    return best


def second_best_excluding(d: Dict[str, float], exclude: str) -> str | None:
    items = [(k, v) for k, v in d.items() if k != exclude]
    if len(items) < 2:
        return None
    items.sort(key=lambda x: x[1], reverse=True)
    return items[1][0]


def run_world(ds) -> Tuple[Engine, Any, Dict[str, Any], Dict[str, Any]]:
    """Run engine on a dataset and return engine, investigation, status, anchoring."""
    eng = Engine(ds)
    inv = eng.run()
    st = investigation_status(eng, inv)
    a = anchoring_report(eng, inv)
    return eng, inv, st, a


def compute_predictions(
    eng: Engine, inv, llm_flag: bool
) -> Dict[str, Any]:
    """Return predictions for all methods."""
    truth = eng.ds.truth["cause"]  # type: ignore[attr-defined]

    # engine verdict
    engine_pred = inv.verdict

    # prior only
    prior_pred = argmax_excluding(
        {h: d["prior"] for h, d in eng.hyps.items()}, "unknown"
    )

    # first impression
    first_imp = argmax_excluding(inv.rounds[0].posterior, "unknown")

    # contrarian (second best)
    contrarian = second_best_excluding(inv.rounds[0].posterior, "unknown")

    # LLM baseline (optional)
    llm_pred = None
    if llm_flag and _LLM_AVAILABLE:
        try:
            out = llm.naive_baseline(eng.ds, eng)  # type: ignore[attr-defined]
        except Exception:
            out = "error"
        if isinstance(out, str) and out in eng.hyps:  # only valid hypothesis ids count
            llm_pred = out

    return {
        "engine": engine_pred,
        "prior_only": prior_pred,
        "first_impression": first_imp,
        "contrarian": contrarian,
        "llm": llm_pred,
        "truth": truth,
    }


def main() -> None:
    args = parse_args()
    if args.seeds <= 0:
        raise SystemExit("--seeds must be positive")
    seeds = list(range(400, 400 + args.seeds))
    noise_levels = [float(x) for x in args.noise.split(",")]

    # Data structures for aggregation
    # method -> list of (is_trap, correct?, pred_present?, status, anchor_report)
    records: List[Dict[str, Any]] = []

    total_pairs = 0
    for sc_name, gen in GENERATORS.items():
        for seed in seeds:
            for noise in noise_levels:
                # trap (obvious clue hidden) and control (obvious clue obvious)
                ds_trap = make(sc_name, "hidden", noise, seed)
                ds_ctrl = make(sc_name, "obvious", noise, seed)

                for is_trap, ds in [(True, ds_trap), (False, ds_ctrl)]:
                    eng, inv, st, a = run_world(ds)
                    preds = compute_predictions(eng, inv, args.llm)

                    # engine specific fields
                    eng_status = st.get("status", "")
                    eng_claim_ok = eng_status == "DIAGNOSED" and preds["engine"] == preds["truth"]
                    eng_claim_wrong = eng_status == "DIAGNOSED" and preds["engine"] != preds["truth"]

                    rec = {
                        "scenario": sc_name,
                        "seed": seed,
                        "noise": noise,
                        "is_trap": is_trap,
                        "engine_status": eng_status,
                        "engine_claim_ok": eng_claim_ok,
                        "engine_claim_wrong": eng_claim_wrong,
                        "ads": a.get("ads"),
                        "anchor_risk": a.get("anchor_risk"),
                        "evidence_share": a.get("evidence_share"),
                    }

                    for method in ["engine", "prior_only", "first_impression", "contrarian", "llm"]:
                        pred = preds.get(method)
                        present = pred is not None
                        correct = present and pred == preds["truth"]
                        rec.update(
                            {
                                f"{method}_pred": pred,
                                f"{method}_present": present,
                                f"{method}_correct": correct,
                            }
                        )
                    records.append(rec)

                total_pairs += 1
                # simple progress indicator
                if total_pairs % 20 == 0:
                    print(f"Processed {total_pairs} pairs...", flush=True)

    # ---------- Metric aggregation ----------
    methods = ["engine", "prior_only", "first_impression", "contrarian"]
    if args.llm:
        methods.append("llm")

    # per method aggregates
    agg: Dict[str, Dict[str, Any]] = {m: defaultdict(int) for m in methods}
    pair_correct: Dict[str, int] = defaultdict(int)  # method -> count of pairs where both worlds correct
    pair_total = total_pairs

    # Helper to map pair id to per‑method correctness per world
    pair_map: Dict[Tuple[str, int, float], Dict[bool, Dict[str, bool]]] = {}
    for rec in records:
        key = (rec["scenario"], rec["seed"], rec["noise"])
        if key not in pair_map:
            pair_map[key] = {True: {}, False: {}}
        pair_map[key][rec["is_trap"]] = {
            m: (rec[f"{m}_correct"] if rec.get(f"{m}_present") else None) for m in methods if f"{m}_correct" in rec
        }

    for method in methods:
        trap_correct = trap_total = 0
        ctrl_correct = ctrl_total = 0
        trap_present = ctrl_present = 0

        for rec in records:
            if rec["is_trap"]:
                if rec[f"{method}_present"]:
                    trap_present += 1
                    trap_total += 1
                    if rec[f"{method}_correct"]:
                        trap_correct += 1
            else:
                if rec[f"{method}_present"]:
                    ctrl_present += 1
                    ctrl_total += 1
                    if rec[f"{method}_correct"]:
                        ctrl_correct += 1

        trap_acc = trap_correct / trap_total if trap_total else 0.0
        ctrl_acc = ctrl_correct / ctrl_total if ctrl_total else 0.0
        balanced = (trap_acc + ctrl_acc) / 2.0

        # pair both correct
        both = 0
        for pair_id, worlds in pair_map.items():
            trap_ok = worlds[True].get(method, False)
            ctrl_ok = worlds[False].get(method, False)
            if trap_ok is None or ctrl_ok is None:  # missing LLM pick: pair not scored
                continue
            if trap_ok and ctrl_ok:
                both += 1
        scored = sum(1 for w in pair_map.values() if w[True].get(method) is not None and w[False].get(method) is not None)
        pair_both = both / scored if scored else 0.0

        agg[method].update(
            {
                "trap_acc": trap_acc,
                "control_acc": ctrl_acc,
                "balanced": balanced,
                "pair_both": pair_both,
            }
        )

    # Engine‑specific extra metrics
    engine_stats = {}
    eng_diag = eng_correct = eng_total = 0
    ads_sum = 0.0
    anchor_high_trap = anchor_high_ctrl = 0
    trap_worlds = ctrl_worlds = 0

    for rec in records:
        if rec["engine_status"] == "DIAGNOSED":
            eng_total += 1
            if rec["engine_claim_ok"]:
                eng_correct += 1
        # ADS
        if isinstance(rec["ads"], (int, float)):
            ads_sum += rec["ads"]
        # anchor risk high
        if rec["anchor_risk"] == "HIGH":
            if rec["is_trap"]:
                anchor_high_trap += 1
                trap_worlds += 1
            else:
                anchor_high_ctrl += 1
                ctrl_worlds += 1
        else:
            if rec["is_trap"]:
                trap_worlds += 1
            else:
                ctrl_worlds += 1

    claim_precision = eng_correct / eng_total if eng_total else 0.0
    abstention_rate = 1.0 - (eng_total / len(records))
    mean_ads = ads_sum / len(records) if records else 0.0
    anchor_risk_trap = anchor_high_trap / trap_worlds if trap_worlds else 0.0
    anchor_risk_ctrl = anchor_high_ctrl / ctrl_worlds if ctrl_worlds else 0.0

    engine_stats.update(
        {
            "claim_precision": claim_precision,
            "abstention_rate": abstention_rate,
            "mean_ads": mean_ads,
            "anchor_risk_trap": anchor_risk_trap,
            "anchor_risk_control": anchor_risk_ctrl,
        }
    )
    agg["engine"].update(engine_stats)

    # ---------- Write CSV ----------
    out_path = Path("data") / "paired_results.csv"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "method",
        "trap_acc",
        "control_acc",
        "balanced",
        "pair_both",
        "claim_precision",
        "abstention_rate",
        "mean_ads",
        "anchor_risk_trap",
        "anchor_risk_control",
    ]
    with out_path.open("w", newline="", encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for method in methods:
            row = {"method": method}
            row.update(agg[method])
            writer.writerow(row)

    # ---------- Print summary ----------
    def pct(v: float) -> str:
        return f"{v*100:5.1f}%"

    print("\n=== Paired Benchmark Summary ===")
    header = f"{'Method':<15} {'Trap':>7} {'Control':>9} {'Balanced':>9} {'Both':>7}"
    print(header)
    print("-" * len(header))
    for method in methods:
        d = agg[method]
        print(
            f"{method:<15} {pct(d['trap_acc']):>7} {pct(d['control_acc']):>9} {pct(d['balanced']):>9} {pct(d['pair_both']):>7}"
        )
    # engine extra line
    e = agg["engine"]
    print("\nEngine extra:")
    print(
        f"  Claim precision: {pct(e['claim_precision'])}, abstention: {pct(e['abstention_rate'])}, mean ADS: {e['mean_ads']:.3f}"
    )
    print(
        f"  Anchor risk HIGH – trap: {pct(e['anchor_risk_trap'])}, control: {pct(e['anchor_risk_control'])}"
    )

    # one‑line final summary
    summary_parts = [
        f"engine balanced {pct(agg['engine']['balanced'])} (trap {pct(agg['engine']['trap_acc'])}, control {pct(agg['engine']['control_acc'])})"
    ]
    for m in methods:
        if m == "engine":
            continue
        summary_parts.append(f"{m} {pct(agg[m]['balanced'])}")
    print("\nSummary:", "; ".join(summary_parts))


if __name__ == "__main__":
    main()
