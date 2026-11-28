"""Download experimental Optical Network Soft Failure dataset and extract CSVs (pure stdlib).

Dataset source:
https://github.com/larebzarkhan/Experimental-dataset-for-ML_based-failure-identification-of-Optical-Networks
"""
from __future__ import annotations

import argparse
import csv
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Callable

XLSX_URL = (
    "https://raw.githubusercontent.com/larebzarkhan/"
    "Experimental-dataset-for-ML_based-failure-identification-of-Optical-Networks/"
    "main/Experimental%20testbed%20data%20for%20soft%20failure%20identification.xlsx"
)
XLSX_NAME = "optical_soft_failure_testbed.xlsx"
USER_AGENT = "children-of-perun-dataset-downloader/1.0"

_NS = {"main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def download_bytes(url: str, timeout: int = 90) -> bytes:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https":
        raise ValueError(f"Only HTTPS URLs are permitted, got: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _col_index(cell_ref: str) -> int:
    m = re.match(r"([A-Z]+)", cell_ref)
    if not m:
        return 0
    idx = 0
    for ch in m.group(1):
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1


def extract_xlsx_to_csvs(xlsx_path: Path, out_dir: Path) -> list[Path]:
    """Pure-stdlib XLSX reader that writes each worksheet to a CSV file."""
    written: list[Path] = []
    with zipfile.ZipFile(xlsx_path, "r") as zf:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root.findall("main:si", _NS):
                texts = [t.text or "" for t in si.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")]
                shared.append("".join(texts))

        wb = ET.fromstring(zf.read("xl/workbook.xml"))
        rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        rid_to_target = {
            rel.attrib["Id"]: rel.attrib["Target"]
            for rel in rels
            if "Id" in rel.attrib and "Target" in rel.attrib
        }

        for sheet in wb.findall(".//main:sheet", _NS):
            name = sheet.attrib.get("name", "sheet")
            rid = sheet.attrib.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id", "")
            target = rid_to_target.get(rid, "")
            if not target:
                continue
            member = target if target.startswith("xl/") else f"xl/{target.lstrip('/')}"
            if member not in zf.namelist():
                continue

            sroot = ET.fromstring(zf.read(member))
            rows: list[list[str]] = []
            max_cols = 0
            for row_el in sroot.findall(".//main:sheetData/main:row", _NS):
                cells: dict[int, str] = {}
                for c in row_el.findall("main:c", _NS):
                    ref = c.attrib.get("r", "")
                    ci = _col_index(ref) if ref else len(cells)
                    ctype = c.attrib.get("t", "")
                    val = ""
                    if ctype == "inlineStr":
                        val = "".join(
                            t.text or ""
                            for t in c.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")
                        )
                    else:
                        v_el = c.find("main:v", _NS)
                        if v_el is not None and v_el.text is not None:
                            if ctype == "s":
                                idx = int(v_el.text)
                                val = shared[idx] if 0 <= idx < len(shared) else v_el.text
                            else:
                                val = v_el.text
                    cells[ci] = val
                if cells:
                    width = max(cells.keys()) + 1
                    max_cols = max(max_cols, width)
                    rows.append([cells.get(i, "") for i in range(width)])

            safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip()).strip("_").lower() or "sheet"
            csv_path = out_dir / f"{safe_name}.csv"
            with csv_path.open("w", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                for r in rows:
                    w.writerow(r + [""] * (max_cols - len(r)))
            written.append(csv_path)
    return written


def download_optical_soft(
    out_dir: Path,
    force: bool = False,
    fetcher: Callable[[str], bytes] = download_bytes,
) -> dict[str, int]:
    out_dir.mkdir(parents=True, exist_ok=True)
    xlsx_path = out_dir / XLSX_NAME
    if force or not xlsx_path.exists():
        xlsx_path.write_bytes(fetcher(XLSX_URL))
    csvs = extract_xlsx_to_csvs(xlsx_path, out_dir)
    return {"xlsx_bytes": xlsx_path.stat().st_size, "csv_sheets": len(csvs)}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Download Optical Soft Failure testbed dataset.")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "data" / "external" / "optical_soft",
    )
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    stats = download_optical_soft(args.out, force=args.force)
    print(
        f"Optical Soft Failure ready in {args.out}: "
        f"{stats['xlsx_bytes'] / 1e6:.2f} MB, extracted {stats['csv_sheets']} CSV sheets."
    )


if __name__ == "__main__":
    main()
