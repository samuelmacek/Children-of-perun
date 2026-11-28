"""Download real cellular Sleeping Cell KPI dataset (ACM TOSN 2022).

Dataset source: https://github.com/mingzhao2019/Sleeping-Cell-KPI-Data
Paper: Zhao Ming et al., "Sleeping Cell Detection for Resiliency Enhancements
in 5G/B5G Mobile Edge-Cloud Computing Networks", ACM TOSN 2022.
"""
from __future__ import annotations

import argparse
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable

BASE_URL = "https://raw.githubusercontent.com/mingzhao2019/Sleeping-Cell-KPI-Data/master"
USER_AGENT = "children-of-perun-dataset-downloader/1.0"

DEFAULT_FILES: tuple[str, ...] = (
    "README.md",
    "LICENSE",
    "cell_1_KPI_Data.csv",
    "cell_2_KPI_Data.csv",
    "cell_3_KPI_Data.csv",
)


def download_bytes(url: str, timeout: int = 60) -> bytes:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https":
        raise ValueError(f"Only HTTPS URLs are permitted, got: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def download_sleeping_cell(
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
    parser = argparse.ArgumentParser(description="Download Sleeping Cell KPI dataset.")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "data" / "external" / "sleeping_cell",
    )
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    stats = download_sleeping_cell(args.out, force=args.force)
    print(
        f"Sleeping Cell KPI ready in {args.out}: "
        f"{stats['files']} files ({stats['total_bytes'] / 1e3:.1f} KB)."
    )


if __name__ == "__main__":
    main()
