"""Download 4G/5G Mobile Network Faults dataset (Apache-2.0).

Dataset source: https://huggingface.co/datasets/greenwich157/telco-5G-data-faults
"""
from __future__ import annotations

import argparse
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable

BASE_URL = "https://huggingface.co/datasets/greenwich157/telco-5G-data-faults/resolve/main"
USER_AGENT = "children-of-perun-dataset-downloader/1.0"

DEFAULT_FILES: tuple[str, ...] = (
    "README.md",
    "faults.csv",
    "train.jsonl",
    "valid.jsonl",
    "test.jsonl",
)


def download_bytes(url: str, timeout: int = 60) -> bytes:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https":
        raise ValueError(f"Only HTTPS URLs are permitted, got: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def download_telco_5g_faults(
    out_dir: Path,
    force: bool = False,
    fetcher: Callable[[str], bytes] = download_bytes,
) -> dict[str, int]:
    out_dir.mkdir(parents=True, exist_ok=True)
    downloaded = 0
    total_bytes = 0
    for name in DEFAULT_FILES:
        dest = out_dir / name
        if force or not dest.exists():
            dest.write_bytes(fetcher(f"{BASE_URL}/{name}"))
            downloaded += 1
        total_bytes += dest.stat().st_size
    return {"files": len(DEFAULT_FILES), "downloaded": downloaded, "total_bytes": total_bytes}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Download 4G/5G Telco Faults dataset (Apache-2.0).")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "data" / "external" / "telco_5g_faults",
    )
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    stats = download_telco_5g_faults(args.out, force=args.force)
    print(
        f"Telco 5G Faults ready in {args.out}: "
        f"{stats['files']} files ({stats['total_bytes'] / 1e3:.1f} KB)."
    )


if __name__ == "__main__":
    main()
