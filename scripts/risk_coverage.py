"""Risk-coverage summary for committed benchmark results (outside drhouse/core).

Reads the result CSVs in data/ and prints, per benchmark, n with a Wilson 95 % CI
for every rate, so no number goes to the jury without n and an interval.

For each file it reports, where the columns exist:
  * Top-1 accuracy (``top1_correct`` / ``top1`` / ``ac1``),
  * coverage = share of ``status == DIAGNOSED``, selective accuracy and the
    wrong-claim rate (``diag_wrong`` over all cases),
  * a risk-coverage curve ranked by a score (``raw_margin`` or ``confidence``)
    and its AURC (area under the risk-coverage curve, lower is better),
  * Brier score and ECE only for a column already in [0, 1] (``confidence``).
    Log-odds margins are a ranking score, not a probability, so they get no Brier/ECE.

Huawei results carry no posterior yet, so they get Top-1 only (no curve).

Usage:
    python scripts/risk_coverage.py                       # all known CSVs, markdown table
    python scripts/risk_coverage.py data/optical_results.csv --curve-out out/curves.csv
    python scripts/risk_coverage.py --html out/risk_coverage.html   # needs plotly
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_FILES = [
    "data/huawei_results.csv",
    "data/optical_results.csv",
    "data/optical_soft_results.csv",
    "data/cisco_results.csv",
    "data/telecomts_results.csv",
    "data/rcaeval_results.csv",
    "data/rcaeval_heldout_re2tt.csv",
]
CORRECT_COLUMNS = ("top1_correct", "top1", "ac1")
SCORE_COLUMNS = ("raw_margin", "confidence")
PROBABILITY_COLUMNS = ("confidence",)


def wilson(k: int, n: int, z: float = 1.96) -> Tuple[float, float]:
    """Wilson score interval for k successes out of n."""
    if n == 0:
        return (math.nan, math.nan)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def _bool(series: pd.Series) -> pd.Series:
    if series.dtype == bool:
        return series
    return series.astype(str).str.strip().str.lower().isin(("true", "1", "yes"))


def risk_coverage(correct: Sequence[bool], score: Sequence[float]) -> Tuple[np.ndarray, np.ndarray, float]:
    """Coverage and risk when keeping the top-k cases by score; returns (coverage, risk, AURC)."""
    c = np.asarray(correct, dtype=float)
    s = np.asarray(score, dtype=float)
    keep = ~np.isnan(s)
    c, s = c[keep], s[keep]
    if len(c) == 0:
        return np.array([]), np.array([]), math.nan
    order = np.argsort(-s, kind="mergesort")
    errors = np.cumsum(1 - c[order])
    k = np.arange(1, len(c) + 1)
    risk = errors / k
    coverage = k / len(c)
    return coverage, risk, float(risk.mean())


def brier(correct: Sequence[bool], prob: Sequence[float]) -> float:
    c = np.asarray(correct, dtype=float)
    p = np.asarray(prob, dtype=float)
    keep = ~np.isnan(p)
    return float(np.mean((p[keep] - c[keep]) ** 2)) if keep.any() else math.nan


def ece(correct: Sequence[bool], prob: Sequence[float], bins: int = 10) -> float:
    """Expected calibration error with equal-width bins."""
    c = np.asarray(correct, dtype=float)
    p = np.asarray(prob, dtype=float)
    keep = ~np.isnan(p)
    c, p = c[keep], p[keep]
    if len(c) == 0:
        return math.nan
    idx = np.minimum((p * bins).astype(int), bins - 1)
    total = 0.0
    for b in range(bins):
        mask = idx == b
        if mask.any():
            total += mask.sum() / len(c) * abs(c[mask].mean() - p[mask].mean())
    return float(total)


def _rate(k: int, n: int) -> str:
    if n == 0:
        return "-"
    lo, hi = wilson(k, n)
    return f"{100 * k / n:.1f} % [{100 * lo:.1f}-{100 * hi:.1f}] ({k}/{n})"


def summarize(path: Path, early_stop: str = "false") -> Tuple[Dict[str, object], Optional[pd.DataFrame]]:
    df = pd.read_csv(path)
    if "early_stop" in df.columns and early_stop != "all":
        df = df[_bool(df["early_stop"]) == (early_stop == "true")]
    row: Dict[str, object] = {"file": path.name, "n": len(df)}
    correct_col = next((c for c in CORRECT_COLUMNS if c in df.columns), None)
    curve = None
    if correct_col is None:
        return row, None
    correct = _bool(df[correct_col])
    row["top1"] = _rate(int(correct.sum()), len(df))
    if "status" in df.columns:
        diagnosed = df["status"].astype(str).eq("DIAGNOSED")
        row["coverage"] = _rate(int(diagnosed.sum()), len(df))
        row["selective_acc"] = _rate(int((correct & diagnosed).sum()), int(diagnosed.sum()))
        wrong = _bool(df["diag_wrong"]) if "diag_wrong" in df.columns else (diagnosed & ~correct)
        row["wrong_claims"] = _rate(int(wrong.sum()), len(df))
    score_col = next((c for c in SCORE_COLUMNS if c in df.columns), None)
    if score_col is not None:
        score = pd.to_numeric(df[score_col], errors="coerce")
        coverage, risk, aurc = risk_coverage(correct, score)
        row["score"] = score_col
        row["aurc"] = f"{aurc:.3f}"
        # AURC of a random ranking equals the overall error rate; report it as the reference.
        row["aurc_random"] = f"{1 - correct.mean():.3f}"
        curve = pd.DataFrame({"file": path.name, "coverage": coverage, "risk": risk})
        if score_col in PROBABILITY_COLUMNS:
            row["brier"] = f"{brier(correct, score):.3f}"
            row["ece"] = f"{ece(correct, score):.3f}"
    return row, curve


COLUMNS = ["file", "n", "top1", "coverage", "selective_acc", "wrong_claims", "score", "aurc", "aurc_random", "brier", "ece"]


def to_markdown(rows: List[Dict[str, object]]) -> str:
    lines = ["| " + " | ".join(COLUMNS) + " |", "|" + "---|" * len(COLUMNS)]
    for r in rows:
        lines.append("| " + " | ".join(str(r.get(c, "-")) for c in COLUMNS) + " |")
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="*", help="result CSVs (default: known files in data/)")
    parser.add_argument("--early-stop", choices=("false", "true", "all"), default="false",
                        help="which rows to keep when the CSV has an early_stop column (default: false)")
    parser.add_argument("--curve-out", type=Path, help="write the risk-coverage curves as CSV")
    parser.add_argument("--html", type=Path, help="write a plotly chart of the curves")
    args = parser.parse_args(argv)

    files = [Path(f) for f in args.files] or [ROOT / f for f in DEFAULT_FILES]
    rows, curves = [], []
    for f in files:
        if not f.exists():
            print(f"skip (missing): {f}")
            continue
        row, curve = summarize(f, args.early_stop)
        rows.append(row)
        if curve is not None:
            curves.append(curve)
    print(to_markdown(rows))
    print("\nRates: point estimate [Wilson 95 % CI] (k/n). AURC: lower is better; aurc_random = error rate.")

    if curves and args.curve_out:
        args.curve_out.parent.mkdir(parents=True, exist_ok=True)
        pd.concat(curves).to_csv(args.curve_out, index=False)
        print(f"curves -> {args.curve_out}")
    if curves and args.html:
        import plotly.express as px

        fig = px.line(pd.concat(curves), x="coverage", y="risk", color="file",
                      title="Risk-coverage (ranked by score; lower is better)")
        args.html.parent.mkdir(parents=True, exist_ok=True)
        fig.write_html(args.html)
        print(f"chart -> {args.html}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
