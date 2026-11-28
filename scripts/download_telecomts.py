"""Download real 5G observability & jamming anomaly data from TelecomTS (MIT licence).

Dataset source: https://huggingface.co/datasets/AliMaatouk/TelecomTS
Paper: TelecomTS: A Multi-Modal Telecom Dataset, arXiv:2510.06063

From the repository root:
    python scripts/download_telecomts.py
    python scripts/download_telecomts.py --out data/external/telecomts
"""
from __future__ import annotations

import argparse
import csv
import json
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable

BASE_URL = "https://huggingface.co/datasets/AliMaatouk/TelecomTS/resolve/main"
USER_AGENT = "children-of-perun-dataset-downloader/1.0"

DEFAULT_FILES: tuple[str, ...] = (
    "README.md",
    "anomalous/jammer/File/processed/chunked.jsonl",
    "anomalous/jammer/YouTube/processed/chunked.jsonl",
    "normal/stationary/Zone_A/congestion/File/processed/chunked.jsonl",
)

EXTENDED_FILES: tuple[str, ...] = (
    "anomalous/jammer/Twitch/processed/chunked.jsonl",
    "anomalous/synthetic/Zone_A/File/processed/chunked.jsonl",
    "anomalous/synthetic/Zone_A/Twitch/processed/chunked.jsonl",
    "anomalous/synthetic/Zone_A/YouTube/processed/chunked.jsonl",
    "anomalous/synthetic/Zone_B/File/processed/chunked.jsonl",
    "anomalous/synthetic/Zone_B/Twitch/processed/chunked.jsonl",
    "anomalous/synthetic/Zone_B/YouTube/processed/chunked.jsonl",
    "anomalous/synthetic/Zone_C/File/processed/chunked.jsonl",
    "anomalous/synthetic/Zone_C/Twitch/processed/chunked.jsonl",
    "anomalous/synthetic/Zone_C/YouTube/processed/chunked.jsonl",
    "normal/stationary/Zone_B/congestion/File/processed/chunked.jsonl",
    "normal/stationary/Zone_C/congestion/File/processed/chunked.jsonl",
    "normal/mobile/File/processed/chunked.jsonl",
)

EXTRA_NORMAL_FILES: tuple[str, ...] = (
    "normal/stationary/Zone_A/no_congestion/File/processed/chunked.jsonl",
)


def download_bytes(url: str, timeout: int = 60) -> bytes:
    """Download raw bytes from an HTTPS URL."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https":
        raise ValueError(f"Only HTTPS URLs are permitted, got: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def build_summary_csv(jsonl_paths: list[Path], out_csv: Path) -> int:
    """Extract a flat tabular ML summary from TelecomTS chunked JSONL files."""
    rows: list[dict[str, object]] = []
    for path in jsonl_paths:
        if not path.exists():
            continue
        with path.open("r", encoding="utf-8") as handle:
            for idx, line in enumerate(handle):
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                anomalies = rec.get("anomalies") or {}
                labels = rec.get("labels") or {}
                stats = rec.get("statistics") or {}
                rsrp = stats.get("RSRP") or {}
                dl_bler = stats.get("DL_BLER") or {}
                rows.append(
                    {
                        "source_file": str(path.as_posix()),
                        "chunk_index": idx,
                        "start_time": rec.get("start_time", ""),
                        "end_time": rec.get("end_time", ""),
                        "sampling_rate_hz": rec.get("sampling_rate", ""),
                        "zone": labels.get("zone", ""),
                        "application": labels.get("application", ""),
                        "mobility": labels.get("mobility", ""),
                        "congestion": labels.get("congestion", ""),
                        "anomaly_present": bool(anomalies.get("exists", False)),
                        "anomaly_type": anomalies.get("type", "") or "None",
                        "affected_kpis": ";".join(
                            str(k) for k in (anomalies.get("affected_kpis") or []) if k
                        ),
                        "rsrp_mean": rsrp.get("mean", ""),
                        "rsrp_variance": rsrp.get("variance", ""),
                        "dl_bler_mean": dl_bler.get("mean", ""),
                        "description": rec.get("description", ""),
                    }
                )

    out_csv.parent.mkdir(parents=True, exist_ok=True)
    if rows:
        with out_csv.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
    return len(rows)


def download_telecomts(
    out_dir: Path,
    include_full_normal: bool = False,
    include_extended: bool = False,
    force: bool = False,
    fetcher: Callable[[str], bytes] = download_bytes,
) -> dict[str, int]:
    """Download TelecomTS files into out_dir and build summary.csv."""
    files = list(DEFAULT_FILES)
    if include_extended:
        files.extend(EXTENDED_FILES)
    if include_full_normal:
        files.extend(EXTRA_NORMAL_FILES)

    downloaded_jsonl: list[Path] = []
    for rel in files:
        dest = out_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if force or not dest.exists():
            url = f"{BASE_URL}/{rel}"
            dest.write_bytes(fetcher(url))
        if dest.suffix == ".jsonl":
            downloaded_jsonl.append(dest)

    summary_rows = build_summary_csv(downloaded_jsonl, out_dir / "summary.csv")
    return {"jsonl_files": len(downloaded_jsonl), "summary_rows": summary_rows}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Download real 5G TelecomTS data (MIT).")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "data" / "external" / "telecomts",
        help="output directory (default: data/external/telecomts)",
    )
    parser.add_argument(
        "--include-full-normal",
        action="store_true",
        help="also download the large (~108 MB) no_congestion normal split",
    )
    parser.add_argument(
        "--extended",
        action="store_true",
        help="also download additional TelecomTS fault classes, zones, and mobile/Twitch traces",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="re-download files even if they already exist locally",
    )
    args = parser.parse_args(argv)
    stats = download_telecomts(
        out_dir=args.out,
        include_full_normal=args.include_full_normal,
        include_extended=args.extended,
        force=args.force,
    )
    print(
        f"TelecomTS ready in {args.out}: "
        f"{stats['jsonl_files']} JSONL files, {stats['summary_rows']} summary rows in summary.csv."
    )


if __name__ == "__main__":
    main()
