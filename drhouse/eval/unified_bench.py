"""Split-aware benchmark of the Dr. House engine on the unified telco RCA dataset v2.2.

The case definition per domain is learned on the TRAIN split
(``drhouse.data.unified_kb.fit``); the engine then investigates every record of
the evaluated split without labels; only afterwards is the verdict compared with
``ground_truth.fault_category``.

    python -m drhouse.eval.unified_bench --split val
    python -m drhouse.eval.unified_bench --split test --fit-splits train val

Baselines (same records): majority class of the fit splits, prior-only and the
first impression (argmax of the posterior after the initial source only).
"""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import pandas as pd

from ..core.engine import Engine
from ..core.status import investigation_status
from ..data import unified, unified_kb

OUT_DIR = Path(__file__).resolve().parents[2] / "data" / "out"


def run(split: str, fit_splits: tuple[str, ...], domains: tuple[str, ...], early_stop: bool = False) -> pd.DataFrame:
    rows = []
    for dom in domains:
        model = unified_kb.fit(dom, fit_splits)
        majority = Counter(r["ground_truth"]["fault_category"] for s in fit_splits
                           for r in unified_kb.records(dom, s)).most_common(1)[0][0]
        prior_only = max(model.priors, key=model.priors.get)
        for rec in unified_kb.records(dom, split):
            truth = rec["ground_truth"]["fault_category"]
            blind = unified.strip_labels(rec)
            ds, kb = unified_kb.load_record(blind, model)
            try:
                eng = Engine(ds, kb, early_stop=early_stop)
                inv = eng.run()
                st = investigation_status(eng, inv)["status"]
                verdict, first, nround = inv.verdict, max(inv.rounds[0].posterior, key=inv.rounds[0].posterior.get), len(inv.rounds)
            except Exception as exc:  # recorded, never counted as correct
                st, verdict, first, nround = "ERROR", None, None, 0
                print(f"ERROR {rec['incident_id']}: {type(exc).__name__}: {exc}")
            rows.append({"domain": dom, "incident_id": rec["incident_id"], "truth": truth, "verdict": verdict,
                         "status": st, "first": first, "prior_only": prior_only, "majority": majority,
                         "rounds": nround, "is_normal": not rec["ground_truth"]["is_fault"]})
    return pd.DataFrame(rows)


def summarize(df: pd.DataFrame) -> pd.DataFrame:
    def agg(g: pd.DataFrame) -> pd.Series:
        ok = g["verdict"] == g["truth"]
        diag = g["status"].isin(["DIAGNOSED", "MULTIPLE"])
        d_ok, d_wrong = float((diag & ok).mean()), float((diag & ~ok).mean())
        normal = g[g["is_normal"]]
        fa = float(((normal["verdict"] != normal["truth"]) & normal["status"].isin(["DIAGNOSED", "MULTIPLE"])).mean()) if len(normal) else float("nan")
        return pd.Series({
            "n": len(g), "top1": float(ok.mean()), "diag_ok": d_ok, "diag_wrong": d_wrong,
            "undet": float((g["status"] == "UNDETERMINED").mean()),
            "sel_prec": d_ok / (d_ok + d_wrong) if d_ok + d_wrong else float("nan"),
            "first_imp": float((g["first"] == g["truth"]).mean()),
            "prior_only": float((g["prior_only"] == g["truth"]).mean()),
            "majority": float((g["majority"] == g["truth"]).mean()),
            "false_alarm": fa, "rounds": float(g["rounds"].mean()),
        })
    per = df.groupby("domain").apply(agg, include_groups=False)
    per.loc["ALL (macro)"] = per.mean()
    per.loc["ALL (macro)", "n"] = len(df)
    return per


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--split", default="val", choices=["val", "test", "train"])
    ap.add_argument("--fit-splits", nargs="+", default=["train"])
    ap.add_argument("--domain", nargs="+", default=list(unified_kb.DOMAINS))
    ap.add_argument("--early-stop", action="store_true")
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args(argv)
    if a.split in a.fit_splits:
        raise SystemExit("evaluated split must not be among --fit-splits")
    df = run(a.split, tuple(a.fit_splits), tuple(a.domain), a.early_stop)
    out = a.out or OUT_DIR / f"unified_bench_{a.split}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    print(summarize(df).round(3).to_string())
    print(f"rows -> {out}")


if __name__ == "__main__":
    main()
