"""Tests for TelecomTS 5G and Optical Failure dataset download scripts."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from scripts.download_optical_failure import (
    count_failures,
    download_bytes as optical_download_bytes,
    download_optical_failure,
)
from scripts.download_telecomts import (
    build_summary_csv,
    download_bytes as telecomts_download_bytes,
    download_telecomts,
)


def test_download_bytes_rejects_non_https() -> None:
    with pytest.raises(ValueError, match="Only HTTPS"):
        telecomts_download_bytes("http://example.com/file.jsonl")
    with pytest.raises(ValueError, match="Only HTTPS"):
        optical_download_bytes("http://example.com/file.csv")


def test_download_telecomts_writes_files_and_summary(tmp_path: Path) -> None:
    sample_jam = json.dumps(
        {
            "start_time": "2025-01-01 00:05:33.000",
            "end_time": "2025-01-01 00:05:45.700",
            "sampling_rate": 10,
            "description": "Jamming observed on RSRP.",
            "anomalies": {"exists": True, "type": "Jamming", "affected_kpis": ["RSRP", "DL_BLER"]},
            "statistics": {"RSRP": {"mean": -73.2, "variance": 0.25}, "DL_BLER": {"mean": 0.4}},
            "labels": {"zone": "A", "application": "File", "mobility": "No", "congestion": "No"},
        }
    )
    sample_norm = json.dumps(
        {
            "start_time": "2025-01-02 00:00:00.000",
            "end_time": "2025-01-02 00:00:12.700",
            "sampling_rate": 10,
            "description": "Normal operation.",
            "anomalies": {"exists": False, "type": "", "affected_kpis": []},
            "statistics": {"RSRP": {"mean": -95.0, "variance": 0.1}, "DL_BLER": {"mean": 0.0}},
            "labels": {"zone": "A", "application": "File", "mobility": "No", "congestion": "Yes"},
        }
    )

    def fake_fetch(url: str) -> bytes:
        if url.endswith("README.md"):
            return b"# TelecomTS\n"
        if "jammer" in url:
            return (sample_jam + "\n").encode("utf-8")
        return (sample_norm + "\n").encode("utf-8")

    stats = download_telecomts(out_dir=tmp_path, fetcher=fake_fetch)
    assert stats == {"jsonl_files": 3, "summary_rows": 3}

    summary = tmp_path / "summary.csv"
    assert summary.exists()
    with summary.open("r", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 3
    assert sum(1 for r in rows if r["anomaly_present"] == "True") == 2
    assert sum(1 for r in rows if r["anomaly_type"] == "Jamming") == 2

    assert build_summary_csv([tmp_path / "missing.jsonl"], tmp_path / "empty.csv") == 0


def test_download_optical_failure_counts_rows(tmp_path: Path) -> None:
    sample_csv = (
        "Timestamp,Type,ID,BER,OSNR,InputPower,OutputPower,Failure\n"
        "1623394635,Infrastructure,Ampli1,,,-23,0.7,\n"
        "1623394640,Devices,SPO1/18/11,2.31E-08,38.6,,,1\n"
    ).encode("utf-8")

    def fake_fetch(url: str) -> bytes:
        if url.endswith("README.md"):
            return b"# Optical Failure Dataset\n"
        return sample_csv

    summary = download_optical_failure(out_dir=tmp_path, fetcher=fake_fetch)
    assert summary["HardFailure_dataset.csv"] == (2, 1)
    assert summary["SoftFailure_dataset.csv"] == (2, 1)
    assert count_failures(tmp_path / "HardFailure_dataset.csv") == (2, 1)


def test_cli_entrypoints_run_with_existing_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    import scripts.download_optical_failure as opt_mod
    import scripts.download_telecomts as ts_mod

    monkeypatch.setattr(ts_mod, "download_telecomts", lambda **kwargs: {"jsonl_files": 3, "summary_rows": 10})
    ts_mod.main(["--out", str(tmp_path / "ts")])
    assert "10 summary rows" in capsys.readouterr().out

    monkeypatch.setattr(opt_mod, "download_optical_failure", lambda **kwargs: {"HardFailure_dataset.csv": (10, 2)})
    opt_mod.main(["--out", str(tmp_path / "opt")])
    assert "HardFailure_dataset.csv: 10 rows (2 failure rows)" in capsys.readouterr().out

