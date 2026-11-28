"""Command line: python -m drhouse.cli <scenario|data_dir> [--mode hidden|obvious] [--noise 0.3] [--seed 0]"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .core.engine import Engine
from .core.loaders import load_dataset
from .core.report import build_report, render_text
from .data.generator import GENERATORS, make


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Dr. House root-cause engine")
    ap.add_argument("target", help=f"scenario ({', '.join(GENERATORS)}) or a dataset directory")
    ap.add_argument("--mode", default="hidden", choices=["hidden", "obvious"])
    ap.add_argument("--noise", type=float, default=0.3)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args(argv)
    if Path(a.target).is_dir():
        ds = load_dataset(a.target, with_truth=True)
    else:
        ds = make(a.target, a.mode, a.noise, a.seed)
    eng = Engine(ds)
    inv = eng.run()
    rep = build_report(eng, inv)
    sys.stdout.reconfigure(encoding="utf-8")
    print(render_text(rep, inv, eng))
    if ds.truth:
        ok = ds.truth["cause"] == rep["verdict"]
        print(f"\nGROUND TRUTH: {ds.truth['cause']} -> {'CORRECT' if ok else 'WRONG'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
