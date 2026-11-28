"""Download Huawei NetOp TeleLogs 5G RCA dataset (MIT, HF-gated).

Dataset source: https://huggingface.co/datasets/netop/TeleLogs
Paper: "Reasoning Language Models for Root Cause Analysis in 5G Wireless Networks" (arXiv:2507.21974)

Requires accepting the dataset terms on Hugging Face and setting HF_TOKEN
in the environment (never commit tokens to git).
"""
from __future__ import annotations

import argparse
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable

BASE_URL = "https://huggingface.co/datasets/netop/TeleLogs/resolve/main"
USER_AGENT = "children-of-perun-dataset-downloader/1.0"

DEFAULT_FILES: tuple[str, ...] = (
    "README.md",
    "train.json",
    "test.json",
)


def download_bytes(url: str, token: str | None = None, timeout: int = 90) -> bytes:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https":
        raise ValueError(f"Only HTTPS URLs are permitted, got: {url}")
    headers = {"User-Agent": USER_AGENT}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def download_telelogs(
    out_dir: Path,
    token: str | None = None,
    force: bool = False,
    fetcher: Callable[[str, str | None], bytes] = download_bytes,
) -> dict[str, int]:
    tok = token or os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN")
    if not tok:
        raise RuntimeError(
            "netop/TeleLogs is gated on Hugging Face. "
            "Accept terms at https://huggingface.co/datasets/netop/TeleLogs and set HF_TOKEN."
        )
    out_dir.mkdir(parents=True, exist_ok=True)
    downloaded = 0
    total_bytes = 0
    for name in DEFAULT_FILES:
        dest = out_dir / name
        if force or not dest.exists():
            dest.write_bytes(fetcher(f"{BASE_URL}/{name}", tok))
            downloaded += 1
        total_bytes += dest.stat().st_size
    return {"files": len(DEFAULT_FILES), "downloaded": downloaded, "total_bytes": total_bytes}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Download netop/TeleLogs 5G RCA dataset (requires HF_TOKEN).")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "data" / "external" / "telelogs",
    )
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        stats = download_telelogs(args.out, force=args.force)
    except RuntimeError as exc:
        print(f"SKIPPED: {exc}", file=sys.stderr)
        return 2
    print(f"TeleLogs ready in {args.out}: {stats['files']} files ({stats['total_bytes'] / 1e6:.2f} MB).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
