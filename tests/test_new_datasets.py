"""Hermetic tests for newly integrated real open telco/network datasets."""
from __future__ import annotations

import csv
import json
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from drhouse.core.engine import Engine
from drhouse.core.status import investigation_status
from drhouse.data import cisco_telemetry, optical_soft, sleeping_cell
from scripts import (
    download_cisco_telemetry,
    download_optical_soft,
    download_sleeping_cell,
    download_telco_5g_faults,
    download_telelogs,
)


def test_download_cisco_telemetry_hermetic(tmp_path: Path) -> None:
    calls: list[str] = []

    def fake_fetch(url: str) -> bytes:
        calls.append(url)
        return b"mock"

    stats = download_cisco_telemetry.download_cisco_telemetry(tmp_path, fetcher=fake_fetch)
    assert stats["files"] == len(download_cisco_telemetry.DEFAULT_FILES)
    assert stats["downloaded"] == len(download_cisco_telemetry.DEFAULT_FILES)
    assert len(calls) == len(download_cisco_telemetry.DEFAULT_FILES)
    # Second call without force skips network
    stats2 = download_cisco_telemetry.download_cisco_telemetry(tmp_path, fetcher=fake_fetch)
    assert stats2["downloaded"] == 0


def test_download_sleeping_cell_and_5g_faults_hermetic(tmp_path: Path) -> None:
    sc = download_sleeping_cell.download_sleeping_cell(tmp_path / "sc", fetcher=lambda u: b"a,b\n1,2\n")
    assert sc["files"] == len(download_sleeping_cell.DEFAULT_FILES)
    f5g = download_telco_5g_faults.download_telco_5g_faults(tmp_path / "f5g", fetcher=lambda u: b"Error,Cause,Action\nE,C,A\n")
    assert f5g["files"] == len(download_telco_5g_faults.DEFAULT_FILES)


def test_download_telelogs_requires_token(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.delenv("HUGGING_FACE_HUB_TOKEN", raising=False)
    with pytest.raises(RuntimeError, match="HF_TOKEN"):
        download_telelogs.download_telelogs(tmp_path)

    stats = download_telelogs.download_telelogs(tmp_path, token="dummy", fetcher=lambda u, t: b"[]")
    assert stats["files"] == len(download_telelogs.DEFAULT_FILES)


def test_optical_soft_xlsx_extractor_pure_stdlib(tmp_path: Path) -> None:
    # Build a minimal valid XLSX in tmp_path
    xlsx = tmp_path / "mini.xlsx"
    with zipfile.ZipFile(xlsx, "w") as zf:
        zf.writestr(
            "xl/workbook.xml",
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="Data" sheetId="1" r:id="rId1"/></sheets></workbook>',
        )
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>',
        )
        zf.writestr(
            "xl/sharedStrings.xml",
            '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<si><t>OSNR</t></si><si><t>Failure_Type</t></si></sst>',
        )
        zf.writestr(
            "xl/worksheets/sheet1.xml",
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
            '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
            '<row r="2"><c r="A2"><v>19.5</v></c><c r="B2"><v>2</v></c></row>'
            '</sheetData></worksheet>',
        )
    csvs = download_optical_soft.extract_xlsx_to_csvs(xlsx, tmp_path)
    assert len(csvs) == 1
    with csvs[0].open("r", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    assert rows == [["OSNR", "Failure_Type"], ["19.5", "2"]]


def test_cisco_telemetry_adapter_engine_integration(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    summary = tmp_path / "events_summary.jsonl"
    recs = [
        {
            "id": "cisco_d2_ev00",
            "node": "leaf1",
            "event": "clearBGP",
            "subtype": "single",
            "start": 1498754414,
            "end": 1498754597,
            "is_fault": True,
            "source_file": "external/cisco_telemetry/2/bgpclear.csv.zip",
            "row_count": 500,
            "producers": ["leaf1", "spine1"],
            "metrics": {
                "bgp_neighbor_drop": 4.0,
                "active_routes_drop": 40.0,
                "deleted_routes_max": 10.0,
                "carrier_transitions_delta": 0.0,
                "input_drops_delta": 50.0,
                "output_drops_delta": 120.0,
            },
        },
        {
            "id": "cisco_d4_ev00",
            "node": "spine2",
            "event": "portFlap",
            "subtype": "transceiver_pull_local",
            "start": 1504286100,
            "end": 1504286340,
            "is_fault": True,
            "source_file": "external/cisco_telemetry/4/portflaptypes.csv.gz",
            "row_count": 500,
            "producers": ["spine2", "leaf3"],
            "metrics": {
                "bgp_neighbor_drop": 2.0,
                "active_routes_drop": 15.0,
                "deleted_routes_max": 4.0,
                "carrier_transitions_delta": 6.0,
                "input_drops_delta": 80.0,
                "output_drops_delta": 200.0,
            },
        },
    ]
    with summary.open("w", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r) + "\n")

    monkeypatch.setattr(cisco_telemetry, "DATA_DIR", tmp_path)
    monkeypatch.setattr(cisco_telemetry, "SUMMARY_FILE", summary)
    cisco_telemetry._load_summary.cache_clear()

    cases = cisco_telemetry.list_cases()
    assert cases == ["cisco_d2_ev00", "cisco_d4_ev00"]

    ds_bgp, kb_bgp = cisco_telemetry.load_case("cisco_d2_ev00")
    inv_bgp = Engine(ds_bgp, kb_bgp).run()
    st_bgp = investigation_status(Engine(ds_bgp, kb_bgp), inv_bgp)
    assert inv_bgp.verdict == "bgp_session_clear"
    assert st_bgp["status"] in ("DIAGNOSED", "UNDETERMINED")

    ds_pf, kb_pf = cisco_telemetry.load_case("cisco_d4_ev00")
    inv_pf = Engine(ds_pf, kb_pf).run()
    assert inv_pf.verdict == "port_flap_or_transceiver"
    cisco_telemetry._load_summary.cache_clear()


def test_optical_soft_and_sleeping_cell_live_if_present() -> None:
    if (optical_soft.DATA_DIR / "data.csv").is_file():
        cases = optical_soft.list_cases()
        assert len(cases) >= 95
        ds, kb = optical_soft.load_case(cases[0])
        inv = Engine(ds, kb).run()
        assert inv.verdict in kb["hypotheses"]

    if (sleeping_cell.DATA_DIR / "cell_1_KPI_Data.csv").is_file():
        cases = sleeping_cell.list_cases()
        assert len(cases) >= 100
        ds, kb = sleeping_cell.load_case(cases[0])
        inv = Engine(ds, kb).run()
        assert inv.verdict in kb["hypotheses"]
