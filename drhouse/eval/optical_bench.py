"""Benchmark runner for the optical failure dataset.

Runs the Dr‑House inference engine on every case (both with and without
early‑stop) and stores a CSV with the raw results.  The CSV contains the
following columns:

    case, early_stop, status, top1_correct, raw_margin, flip_margin
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import List, Dict

from ..core.status import investigation_status
from ..core.engine import Engine  # assumed location
from ..data.optical_failure import list_cases, load_case

ROOT = Path(__file__).resolve().parents[2]
RESULT_CSV = ROOT / "data" / "optical_results.csv"


def _run_one(case: str, early_stop: bool) -> Dict[str, any]:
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


def main(out: Path | None = None) -> None:
    out = out or RESULT_CSV
    cases = list_cases()
    if not cases:
        print("No optical cases found – exiting benchmark.")
        return

    results: List[Dict[str, any]] = []
    for case in cases:
        results.append(_run_one(case, early_stop=False))
        results.append(_run_one(case, early_stop=True))

    out.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(results[0].keys())
    with out.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(results)

    def _aggregate(early: bool) -> None:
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

    _aggregate(False)
    _aggregate(True)


if __name__ == "__main__":
    _ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    _ap.add_argument("--out", type=Path, default=RESULT_CSV, help="result CSV path")
    main(_ap.parse_args().out)
