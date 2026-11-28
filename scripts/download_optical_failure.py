"""Download the real Optical Network Failure dataset (ARNO testbed, Ericsson SPO 1400).

Dataset source: https://github.com/Network-And-Services/optical-failure-dataset
Paper: A. Sgambelluri et al., "Reliable and scalable Kafka-based framework for optical
network telemetry", JOCN 2021 (InRete Lab, TeCIP Institute, Scuola Superiore Sant'Anna).

From the repository root:
    python scripts/download_optical_failure.py
    python scripts/download_optical_failure.py --out data/external/optical_failure
"""
from __future__ import annotations

import argparse
import csv
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable

BASE_URL = "https://raw.githubusercontent.com/Network-And-Services/optical-failure-dataset/main"
USER_AGENT = "children-of-perun-dataset-downloader/1.0"
FILES: tuple[str, ...] = (
    "README.md",
    "HardFailure_dataset.csv",
    "SoftFailure_dataset.csv",
)


def download_bytes(url: str, timeout: int = 60) -> bytes:
    """Download raw bytes from an HTTPS URL."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https":
        raise ValueError(f"Only HTTPS URLs are permitted, got: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def count_failures(csv_path: Path) -> tuple[int, int]:
    """Return (total_rows, failure_rows) for an optical failure CSV file."""
    total = 0
    failures = 0
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            total += 1
            if str(row.get("Failure", "")).strip() == "1":
                failures += 1
    return total, failures


def download_optical_failure(
    out_dir: Path,
    force: bool = False,
    fetcher: Callable[[str], bytes] = download_bytes,
) -> dict[str, tuple[int, int]]:
    """Download Optical Failure CSVs into out_dir and return row/failure counts."""
    out_dir.mkdir(parents=True, exist_ok=True)
    summary: dict[str, tuple[int, int]] = {}
    for fname in FILES:
        dest = out_dir / fname
        if force or not dest.exists():
            dest.write_bytes(fetcher(f"{BASE_URL}/{fname}"))
        if dest.suffix == ".csv":
            summary[fname] = count_failures(dest)
    return summary


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Download real Optical Failure dataset.")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "data" / "external" / "optical_failure",
        help="output directory (default: data/external/optical_failure)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="re-download files even if they already exist locally",
    )
    args = parser.parse_args(argv)
    summary = download_optical_failure(out_dir=args.out, force=args.force)
    for fname, (total, failures) in summary.items():
        print(f"  {fname}: {total:,} rows ({failures:,} failure rows)")
    print(f"Optical Failure dataset ready in {args.out}.")


if __name__ == "__main__":
    main()
