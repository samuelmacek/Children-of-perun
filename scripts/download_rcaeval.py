"""Download the RCAEval benchmark by Pham et al. (arXiv:2412.17015, MIT).

Dataset source: https://huggingface.co/datasets/phamquiluan/RCAEval
Paper: https://arxiv.org/abs/2412.17015

From the repository root:
    python scripts/download_rcaeval.py
    python scripts/download_rcaeval.py --suites re1ob re2tt --traces --out data/external/rcaeval
"""

import argparse
from collections import Counter
from pathlib import Path

from huggingface_hub import hf_hub_download, snapshot_download


REPO_ID = "phamquiluan/RCAEval"
SUITES = tuple(f"re{version}{system}" for version in (1, 2, 3) for system in ("ob", "ss", "tt"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Download selected RCAEval case files.")
    parser.add_argument(
        "--suites", nargs="+", choices=SUITES, default=["re2ob", "re2ss"],
        metavar="SUITE", help="case folder prefixes (default: re2ob re2ss)",
    )
    parser.add_argument(
        "--traces", action="store_true", help="also download traces when available (~10 MB per case)",
    )
    parser.add_argument(
        "--out", type=Path, default=Path("data/external/rcaeval"),
        help="output directory (default: %(default)s)",
    )
    args = parser.parse_args()

    hf_hub_download(REPO_ID, "cases.parquet", repo_type="dataset", local_dir=args.out)

    filenames = ["metrics.parquet", "logs.parquet", "inject_time.txt"]
    if args.traces:
        filenames.append("traces.parquet")
    snapshot_download(
        REPO_ID,
        repo_type="dataset",
        local_dir=args.out,
        allow_patterns=[f"{suite}_*/{name}" for suite in args.suites for name in filenames],
    )

    counts = Counter(path.name.split("_", 1)[0] for path in args.out.glob("*_*") if path.is_dir())
    print(f"Case folders in {args.out}:")
    for suite in SUITES:
        if counts[suite] or suite in args.suites:
            print(f"  {suite}: {counts[suite]}")
    total_bytes = sum(path.stat().st_size for path in args.out.rglob("*") if path.is_file())
    print(f"Total size: {total_bytes / 1_000_000:.2f} MB")


if __name__ == "__main__":
    main()
