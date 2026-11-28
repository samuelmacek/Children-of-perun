"""Download real Cisco router streaming telemetry datasets (CDLA-Permissive-1.0).

Dataset source: https://github.com/cisco-ie/telemetry
Papers: ACM SIGCOMM Big-DAMA'18, IEEE INFOCOM'18

Downloads BGP Clear (folders 2, 3) and Port Flap (folder 4) telemetry archives
along with their ground-truth case files and header definitions.
"""
from __future__ import annotations

import argparse
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable

BASE_URL = "https://raw.githubusercontent.com/cisco-ie/telemetry/master"
USER_AGENT = "children-of-perun-dataset-downloader/1.0"

DEFAULT_FILES: tuple[str, ...] = (
    "LICENSE.CDLA",
    "2/bgpclear_ground_truth.txt",
    "2/bgpclear.csv.zip",
    "3/bgpclear_casedata.txt",
    "3/bgpclear_header.txt",
    "3/bgpclear08042017.csv.gz",
    "4/portflap_casedata.txt",
    "4/portflap_header.txt",
    "4/portflaptypes.csv.gz",
)


def download_bytes(url: str, timeout: int = 120) -> bytes:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https":
        raise ValueError(f"Only HTTPS URLs are permitted, got: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def download_cisco_telemetry(
    out_dir: Path,
    force: bool = False,
    fetcher: Callable[[str], bytes] = download_bytes,
) -> dict[str, int]:
    downloaded = 0
    total_bytes = 0
    for rel in DEFAULT_FILES:
        dest = out_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if force or not dest.exists():
            data = fetcher(f"{BASE_URL}/{rel}")
            dest.write_bytes(data)
            downloaded += 1
        total_bytes += dest.stat().st_size
    return {"files": len(DEFAULT_FILES), "downloaded": downloaded, "total_bytes": total_bytes}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Download Cisco IE streaming telemetry datasets.")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "data" / "external" / "cisco_telemetry",
    )
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    stats = download_cisco_telemetry(args.out, force=args.force)
    print(
        f"Cisco telemetry ready in {args.out}: "
        f"{stats['files']} files ({stats['total_bytes'] / 1e6:.2f} MB)."
    )


if __name__ == "__main__":
    main()
