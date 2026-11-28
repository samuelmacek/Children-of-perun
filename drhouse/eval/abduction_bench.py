# drhouse/eval/abduction_bench.py
"""
Benchmark for open-world abduction.

Runs two experiments per scenario / seed:

* **ablation** – the true root cause is removed from the KB (mode "hidden").
  The system must recover it via LLM proposals.

* **control** – the KB is intact (modes "hidden" and "obvious").
  Checks that abduction is only triggered when needed and that a correct
  diagnosis is retained.

Results are written to ``data/abduction_results.csv`` and a short summary is
printed.
"""

from __future__ import annotations

import argparse
import copy
import csv
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

from drhouse.core import abduction, llm
from drhouse.core.engine import find_case
from drhouse.data.generator import GENERATORS, make

# ---------------------------------------------------------------------------


def _ask_same(
    proposed: Dict[str, str], removed: Dict[str, str]
) -> Tuple[bool, str | None]:
    """
    Ask PERUN (via ``llm.chat``) whether two hypotheses describe the same root cause.

    Returns ``(same, error)`` where ``same`` is ``True``/``False`` and ``error``
    is ``None`` on success or the error message on failure.
    """
    prompt = (
        "You are given two root-cause hypotheses for the same technical incident. They are the SAME root cause "
        "if they blame the same triggering event or entity AND the same failing component/effect, even if the "
        "physical mechanism detail or wording differs. They are DIFFERENT if they blame a different trigger or "
        "a different failing component.\n\n"
        f"Proposed hypothesis:\n- name: {proposed.get('name','')}\n- mechanism: {proposed.get('mechanism','')}\n\n"
        f"Removed (true) hypothesis:\n- name: {removed.get('name','')}\n- mechanism: {removed.get('mechanism','')}\n\n"
        "Answer with a JSON object exactly like:\n"
        '{"same": true|false, "why": "..."}\n'
        "Do not add any extra text."
    )
    try:
        raw = llm.chat([{"role": "user", "content": prompt}], temperature=0, max_tokens=2500)
        # extract first JSON object
        m = re.search(r"\{.*\}", raw, re.S)
        if not m:
            raise ValueError("No JSON object found")
        data = json.loads(m.group(0))
        same = bool(data.get("same", False))
        return same, None
    except Exception as exc:  # pragma: no cover – defensive
        return False, str(exc)


def _run_ablation(
    scenario: str, seed: int, noise: float = 0.3
) -> List[Dict[str, Any]]:
    """Run the ablation experiment for a single (scenario, seed)."""
    rows = []
    ds = make(scenario, "hidden", noise, seed)
    truth = ds.truth["cause"]
    case = copy.deepcopy(find_case(ds.case))

    # remove the true hypothesis
    removed = case["hypotheses"].pop(truth, None)

    res = abduction.abduce(ds, case)

    # basic fields
    row: Dict[str, Any] = {
        "kind": "ablation",
        "scenario": scenario,
        "mode": "hidden",
        "seed": seed,
        "truth": truth,
        "triggered": res.get("triggered", False),
        "before_verdict": res.get("before", {}).get("verdict", ""),
        "before_status": res.get("before", {}).get("status", ""),
        "after_verdict": res.get("after", {}).get("verdict", ""),
        "after_status": res.get("after", {}).get("status", ""),
        "adopted": res.get("adopted"),
        "adopted_name": "",
        "same": "",
        "best_same": "",
        "final_correct": "",  # not used for ablation
        "n_proposals": len(res.get("proposals", [])),
        "llm_error": res.get("llm_error", ""),
    }

    # adopted name
    if res.get("adopted"):
        for p in res.get("proposals", []):
            if p["id"] == res["adopted"]:
                row["adopted_name"] = p.get("name", "")
                break

    # evaluate same for adopted proposal
    if res.get("adopted") and removed:
        adopted_prop = next(
            (p for p in res.get("proposals", []) if p["id"] == res["adopted"]), None
        )
        if adopted_prop:
            same, err = _ask_same(
                {"name": adopted_prop.get("name", ""), "mechanism": adopted_prop.get("mechanism", "")},
                {"name": removed.get("name", ""), "mechanism": removed.get("mechanism", "")},
            )
            row["same"] = same
            if err:
                row["llm_error"] = (row["llm_error"] or "") + f"; same_check_error: {err}"
        else:
            row["same"] = False
    else:
        row["same"] = False

    # evaluate best proposal (by posterior)
    best_same = False
    if removed and res.get("proposals"):
        best = max(res["proposals"], key=lambda x: x.get("posterior", 0))
        same, err = _ask_same(
            {"name": best.get("name", ""), "mechanism": best.get("mechanism", "")},
            {"name": removed.get("name", ""), "mechanism": removed.get("mechanism", "")},
        )
        best_same = same
        if err:
            row["llm_error"] = (row["llm_error"] or "") + f"; best_same_error: {err}"
    row["best_same"] = best_same

    rows.append(row)
    return rows


def _run_control(
    scenario: str, seed: int, mode: str, noise: float = 0.3
) -> List[Dict[str, Any]]:
    """Run the control experiment for a single (scenario, seed, mode)."""
    rows = []
    ds = make(scenario, mode, noise, seed)
    truth = ds.truth["cause"]

    res = abduction.abduce(ds)  # no forced case, no removal

    # Determine final correctness
    triggered = res.get("triggered", False)
    after_verdict = res.get("after", {}).get("verdict", "")
    before_verdict = res.get("before", {}).get("verdict", "")
    final_correct = False
    if triggered:
        final_correct = after_verdict == truth
    else:
        final_correct = before_verdict == truth

    row: Dict[str, Any] = {
        "kind": "control",
        "scenario": scenario,
        "mode": mode,
        "seed": seed,
        "truth": truth,
        "triggered": triggered,
        "before_verdict": before_verdict,
        "before_status": res.get("before", {}).get("status", ""),
        "after_verdict": after_verdict,
        "after_status": res.get("after", {}).get("status", ""),
        "adopted": res.get("adopted"),
        "adopted_name": "",
        "same": "",  # not applicable
        "best_same": "",  # not applicable
        "final_correct": final_correct,
        "n_proposals": len(res.get("proposals", [])),
        "llm_error": res.get("llm_error", ""),
    }

    if res.get("adopted"):
        for p in res.get("proposals", []):
            if p["id"] == res["adopted"]:
                row["adopted_name"] = p.get("name", "")
                break

    rows.append(row)
    return rows


def _write_csv(rows: List[Dict[str, Any]], path: Path) -> None:
    """Write rows to CSV, creating parent directories as needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "kind",
        "scenario",
        "mode",
        "seed",
        "truth",
        "triggered",
        "before_verdict",
        "before_status",
        "after_verdict",
        "after_status",
        "adopted",
        "adopted_name",
        "same",
        "best_same",
        "final_correct",
        "n_proposals",
        "llm_error",
    ]
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            r = dict(r)  # do not mutate: the summary needs real booleans ("False" strings are truthy)
            # Ensure booleans are written as True/False strings
            for k in ["triggered", "same", "best_same", "final_correct"]:
                if k in r and isinstance(r[k], bool):
                    r[k] = str(r[k])
            writer.writerow(r)


def _summarise(rows: List[Dict[str, Any]]) -> None:
    """Print benchmark summary."""
    ablation_rows = [r for r in rows if r["kind"] == "ablation"]
    control_rows = [r for r in rows if r["kind"] == "control"]

    # ---- ablation metrics ----
    total_ab = len(ablation_rows)
    if total_ab:
        recovered = sum(1 for r in ablation_rows if r.get("same") is True or r.get("same") == "True")
        honest_abstention = sum(
            1
            for r in ablation_rows
            if not r.get("adopted") and r.get("after_status") != "DIAGNOSED"
        )
        wrong_claim = sum(
            1
            for r in ablation_rows
            if r.get("after_status") == "DIAGNOSED"
            and (not r.get("adopted") or not (r.get("same") is True or r.get("same") == "True"))
        )
        print("\nAblation results:")
        print(f"  Recovered rate          : {recovered/total_ab:.2%}")
        print(f"  Honest abstention rate  : {honest_abstention/total_ab:.2%}")
        print(f"  Wrong-claim rate        : {wrong_claim/total_ab:.2%}")

    # ---- control metrics ----
    total_ctrl = len(control_rows)
    if total_ctrl:
        trigger_rate = sum(1 for r in control_rows if r.get("triggered")) / total_ctrl
        final_correct_rate = sum(1 for r in control_rows if r.get("final_correct")) / total_ctrl
        print("\nControl results:")
        print(f"  Trigger rate            : {trigger_rate:.2%}")
        print(f"  Final correctness rate : {final_correct_rate:.2%}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run abduction benchmark (ablation + control)."
    )
    parser.add_argument(
        "--seeds",
        type=int,
        default=3,
        help="Number of seeds per scenario (default: 3).",
    )
    args = parser.parse_args()

    seeds = args.seeds
    start_seed = 300
    all_rows: List[Dict[str, Any]] = []

    for scenario in GENERATORS.keys():
        for i in range(seeds):
            seed = start_seed + i
            # ----- ablation -----
            print(f"[ablation] scenario={scenario} seed={seed}", flush=True)
            try:
                all_rows.extend(_run_ablation(scenario, seed))
            except Exception as exc:  # pragma: no cover – safety net
                print(f"  error during ablation: {exc}", file=sys.stderr)

            # ----- control (hidden) -----
            print(f"[control] scenario={scenario} seed={seed} mode=hidden", flush=True)
            try:
                all_rows.extend(_run_control(scenario, seed, "hidden"))
            except Exception as exc:  # pragma: no cover
                print(f"  error during control hidden: {exc}", file=sys.stderr)

            # ----- control (obvious) -----
            print(f"[control] scenario={scenario} seed={seed} mode=obvious", flush=True)
            try:
                all_rows.extend(_run_control(scenario, seed, "obvious"))
            except Exception as exc:  # pragma: no cover
                print(f"  error during control obvious: {exc}", file=sys.stderr)

    # write CSV
    out_path = Path("data") / "abduction_results.csv"
    _write_csv(all_rows, out_path)
    print(f"\nResults written to {out_path}")

    # summary
    _summarise(all_rows)


if __name__ == "__main__":
    main()
