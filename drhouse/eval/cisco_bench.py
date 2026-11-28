"""Benchmark runner for Cisco IE Streaming Telemetry (BGP Clear vs Port Flap)."""
from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Any, Dict, List

from ..core.engine import Engine
from ..core.status import investigation_status
from ..data.cisco_telemetry import list_cases, load_case

ROOT = Path(__file__).resolve().parents[2]
RESULT_CSV = ROOT / "data" / "cisco_results.csv"


def _run_one(case: str, early_stop: bool) -> Dict[str, Any]:
    ds, kb = load_case(case)
    eng = Engine(ds, kb, early_stop=early_stop)
    inv = eng.run()
    st = investigation_status(eng, inv)

    top_hyp = inv.verdict
    truth = ds.truth["cause"]
    first_hyp = max(inv.rounds[0].posterior, key=inv.rounds[0].posterior.get)
    top1_correct = top_hyp == truth
    diag_ok = st["status"] == "DIAGNOSED" and top1_correct
    diag_wrong = st["status"] == "DIAGNOSED" and not top1_correct
    house_contra = bool(inv.final.critique.get("accept")) != (st["status"] == "DIAGNOSED")

    return {
        "case": case,
        "truth": truth,
        "verdict": top_hyp,
        "early_stop": early_stop,
        "status": st["status"],
        "top1_correct": top1_correct,
        "diag_ok": diag_ok,
        "diag_wrong": diag_wrong,
        "first_impression_ok": first_hyp == truth,
        "house_contradiction": house_contra,
        "rounds": len(inv.rounds),
        "raw_margin": st.get("raw_margin"),
        "flip_margin": st.get("flip_margin"),
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Benchmark Dr. House on Cisco IE Telemetry.")
    parser.add_argument("--out", type=Path, default=RESULT_CSV)
    args = parser.parse_args(argv)

    cases = list_cases(include_normal=False)
    if not cases:
        print("No Cisco telemetry cases found – exiting benchmark.")
        return

    results: List[Dict[str, Any]] = []
    for case in cases:
        results.append(_run_one(case, early_stop=False))
        results.append(_run_one(case, early_stop=True))

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        writer.writeheader()
        writer.writerows(results)

    for early in (False, True):
        subset = [r for r in results if r["early_stop"] == early]
        total = len(subset)
        diag_ok = sum(1 for r in subset if r["diag_ok"])
        diag_wrong = sum(1 for r in subset if r["diag_wrong"])
        diagnosed = diag_ok + diag_wrong
        correct = sum(1 for r in subset if r["top1_correct"])
        first_ok = sum(1 for r in subset if r["first_impression_ok"])
        contra = sum(1 for r in subset if r["house_contradiction"])
        avg_r = sum(r["rounds"] for r in subset) / max(1, total)
        prec = diag_ok / diagnosed if diagnosed else 0.0
        print(
            f"{'Early-stop' if early else 'Full      '}: "
            f"n={total}, raw_top1={correct/total:.1%}, diag_ok={diag_ok/total:.1%}, "
            f"diag_wrong={diag_wrong/total:.1%}, undet={(total-diagnosed)/total:.1%}, "
            f"sel_prec={prec:.1%}, first_imp={first_ok/total:.1%}, contra={contra}, avg_rounds={avg_r:.2f}"
        )


if __name__ == "__main__":
    main()
