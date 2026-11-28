import sys
import importlib
import runpy
import json
import csv
import types
import urllib.request
from pathlib import Path

import pytest


# Ensure the repository root (parent of this test file) is on sys.path
REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


# ---------- download_huawei ----------
def _import_huawei():
    return importlib.import_module("scripts.download_huawei")


def test_download_huawei_clone_and_count(monkeypatch, tmp_path, capsys):
    huawei = _import_huawei()

    # Fake script location so that target resolves inside tmp_path
    fake_script = tmp_path / "proj" / "scripts" / "download_huawei.py"
    fake_script.parent.mkdir(parents=True)
    fake_script.touch()
    monkeypatch.setattr(huawei.Path, "resolve", lambda self: fake_script)

    # Build target path based on the monkeypatched resolve
    target = huawei.Path(__file__).resolve().parents[1] / "data" / "external" / "huawei"
    csv_dir = target / "csl_espk" / "dataset_01"
    csv_dir.mkdir(parents=True)
    csv_file = csv_dir / "rca_prior.csv"
    csv_file.write_text("id,label\n1,yes\n2,\n3,no\n", encoding="utf-8")

    # Force non‑existence to trigger git clone
    monkeypatch.setattr(huawei.Path, "exists", lambda self: False)

    captured_cmd = {}
    monkeypatch.setattr(
        huawei.subprocess,
        "run",
        lambda cmd, check: captured_cmd.update({"cmd": cmd, "check": check}),
    )

    huawei.main()
    assert captured_cmd["check"] is True
    assert captured_cmd["cmd"][0] == "git"
    assert "https://github.com/gcastle-hub/dataset.git" in captured_cmd["cmd"]

    out = capsys.readouterr().out
    # The CSV has three data rows (the second row has an empty label but still counts)
    assert "Found 3 labelled incidents" in out


def test_download_huawei_no_clone(monkeypatch, tmp_path, capsys):
    huawei = _import_huawei()

    fake_script = tmp_path / "proj" / "scripts" / "download_huawei.py"
    fake_script.parent.mkdir(parents=True)
    fake_script.touch()
    monkeypatch.setattr(huawei.Path, "resolve", lambda self: fake_script)

    target = huawei.Path(__file__).resolve().parents[1] / "data" / "external" / "huawei"
    csv_dir = target / "csl_espk" / "dataset_02"
    csv_dir.mkdir(parents=True)
    csv_file = csv_dir / "rca_prior.csv"
    csv_file.write_text("header\nrow1\nrow2\n", encoding="utf-8")

    # Pretend target exists so clone is skipped
    monkeypatch.setattr(huawei.Path, "exists", lambda self: True)
    # Ensure subprocess.run would raise if called
    monkeypatch.setattr(
        huawei.subprocess,
        "run",
        lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("Should not run")),
    )

    huawei.main()
    out = capsys.readouterr().out
    assert "Found 2 labelled incidents" in out


def test_huawei_main_via_runpy(monkeypatch, tmp_path):
    huawei = _import_huawei()

    fake_script = tmp_path / "proj" / "scripts" / "download_huawei.py"
    fake_script.parent.mkdir(parents=True)
    fake_script.touch()
    monkeypatch.setattr(huawei.Path, "resolve", lambda self: fake_script)

    target = huawei.Path(__file__).resolve().parents[1] / "data" / "external" / "huawei"
    csv_dir = target / "csl_espk" / "dataset_01"
    csv_dir.mkdir(parents=True)
    (csv_dir / "rca_prior.csv").write_text("h\nx\n", encoding="utf-8")

    monkeypatch.setattr(huawei.Path, "exists", lambda self: True)
    monkeypatch.setattr(
        huawei.subprocess,
        "run",
        lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("Should not run")),
    )
    sys.argv = ["download_huawei.py"]
    runpy.run_path(huawei.__file__, run_name="__main__")


# ---------- download_rcaeval ----------
def _import_rcaeval():
    pytest.importorskip("huggingface_hub")  # optional: only needed to download RCAEval
    return importlib.import_module("scripts.download_rcaeval")


def _run_rcaeval(argv, tmp_path, monkeypatch, capsys):
    rca = _import_rcaeval()
    # Patch the real huggingface_hub functions BEFORE runpy re‑imports the module
    import huggingface_hub

    monkeypatch.setattr(huggingface_hub, "hf_hub_download", lambda *a, **kw: None)
    monkeypatch.setattr(huggingface_hub, "snapshot_download", lambda *a, **kw: None)

    # Create dummy case directories for counting
    (tmp_path / "re1ob_foo").mkdir()
    (tmp_path / "re2ss_bar").mkdir()
    # Dummy file for size calculation
    (tmp_path / "file.bin").write_bytes(b"0" * 2048)

    sys.argv = ["download_rcaeval.py"] + argv
    runpy.run_path(rca.__file__, run_name="__main__")
    return capsys.readouterr()


def test_download_rcaeval_with_traces(monkeypatch, tmp_path, capsys):
    out = _run_rcaeval(
        ["--out", str(tmp_path), "--suites", "re1ob", "re2ss", "--traces"],
        tmp_path,
        monkeypatch,
        capsys,
    )
    # Both suites should appear (re1ob present, re2ss requested)
    assert "re1ob:" in out.out
    assert "re2ss:" in out.out
    assert "Total size:" in out.out


def test_download_rcaeval_without_traces(monkeypatch, tmp_path, capsys):
    out = _run_rcaeval(
        ["--out", str(tmp_path), "--suites", "re2ss"],
        tmp_path,
        monkeypatch,
        capsys,
    )
    # Both suites appear because the script prints any suite that has a folder,
    # even if not explicitly requested.
    assert "re2ss:" in out.out
    assert "re1ob:" in out.out
    assert "Total size:" in out.out


def test_rcaeval_main_via_runpy(monkeypatch, tmp_path):
    rca = _import_rcaeval()
    import huggingface_hub

    monkeypatch.setattr(huggingface_hub, "hf_hub_download", lambda *a, **kw: None)
    monkeypatch.setattr(huggingface_hub, "snapshot_download", lambda *a, **kw: None)

    (tmp_path / "re1ob_foo").mkdir()
    (tmp_path / "re2ss_bar").mkdir()
    (tmp_path / "dummy.dat").write_bytes(b"x" * 1024)

    sys.argv = ["download_rcaeval.py", "--out", str(tmp_path), "--suites", "re1ob", "re2ss"]
    runpy.run_path(rca.__file__, run_name="__main__")


# ---------- download_optical_failure ----------
def _import_optical():
    return importlib.import_module("scripts.download_optical_failure")


def test_download_optical_failure_download_bytes(monkeypatch):
    opt = _import_optical()

    class DummyResp:
        def __init__(self, data):
            self._data = data

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            pass

        def read(self):
            return self._data

    dummy = b"hello world"
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=60: DummyResp(dummy),
    )
    assert opt.download_bytes("https://example.com/file") == dummy
    with pytest.raises(ValueError):
        opt.download_bytes("http://example.com/file")


def test_count_failures(tmp_path):
    opt = _import_optical()
    csv_path = tmp_path / "test.csv"
    csv_path.write_text("Failure,Other\n1,foo\n0,bar\n1,baz\n", encoding="utf-8")
    total, failures = opt.count_failures(csv_path)
    assert total == 3
    assert failures == 2


def test_download_optical_failure_flow(monkeypatch, tmp_path, capsys):
    opt = _import_optical()

    def fake_fetcher(url):
        if url.endswith(".csv"):
            return b"Failure\n1\n0\n1\n"
        return b"readme"

    summary = opt.download_optical_failure(out_dir=tmp_path, force=True, fetcher=fake_fetcher)
    assert set(summary.keys()) == {"HardFailure_dataset.csv", "SoftFailure_dataset.csv"}
    for counts in summary.values():
        assert counts == (3, 2)

    # Run the script entry‑point; monkeypatch urllib to keep it lightweight
    class DummyResp:
        def __init__(self, data):
            self._data = data

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            pass

        def read(self):
            return self._data

    def fake_urlopen(req, timeout=60):
        # Return tiny CSV content for both CSV files, README for others
        if req.full_url.endswith(".csv"):
            return DummyResp(b"Failure\n1\n0\n")
        return DummyResp(b"readme")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    sys.argv = ["download_optical_failure.py", "--out", str(tmp_path), "--force"]
    runpy.run_path(opt.__file__, run_name="__main__")
    out = capsys.readouterr().out
    assert "HardFailure_dataset.csv: 2 rows (1 failure rows)" in out
    assert "Optical Failure dataset ready" in out


def test_optical_main_via_runpy(monkeypatch, tmp_path, capsys):
    opt = _import_optical()

    class DummyResp:
        def __init__(self, data):
            self._data = data

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            pass

        def read(self):
            return self._data

    def fake_urlopen(req, timeout=60):
        if req.full_url.endswith(".csv"):
            return DummyResp(b"Failure\n1\n0\n")
        return DummyResp(b"readme")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    sys.argv = ["download_optical_failure.py", "--out", str(tmp_path), "--force"]
    runpy.run_path(opt.__file__, run_name="__main__")
    out = capsys.readouterr().out
    assert "HardFailure_dataset.csv: 2 rows (1 failure rows)" in out
    assert "SoftFailure_dataset.csv: 2 rows (1 failure rows)" in out


# ---------- download_telecomts ----------
def _import_telecom():
    return importlib.import_module("scripts.download_telecomts")


def test_download_telecomts_download_bytes(monkeypatch):
    tel = _import_telecom()

    class DummyResp:
        def __init__(self, data):
            self._data = data

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            pass

        def read(self):
            return self._data

    dummy = b'{"a":1}'
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=60: DummyResp(dummy),
    )
    assert tel.download_bytes("https://host/file") == dummy
    with pytest.raises(ValueError):
        tel.download_bytes("ftp://host/file")


def test_build_summary_csv(tmp_path):
    tel = _import_telecom()
    jsonl_path = tmp_path / "sample.jsonl"
    lines = [
        json.dumps(
            {
                "anomalies": {"exists": True, "type": "jammer", "affected_kpis": ["RSRP"]},
                "labels": {"zone": "Z1", "application": "app"},
                "statistics": {"RSRP": {"mean": 10}, "DL_BLER": {"mean": 0.1}},
                "start_time": "t0",
                "end_time": "t1",
                "sampling_rate": 100,
                "description": "desc",
            }
        ),
        "",  # empty line ignored
        json.dumps({"labels": {}, "statistics": {}}),
    ]
    jsonl_path.write_text("\n".join(lines), encoding="utf-8")
    out_csv = tmp_path / "summary.csv"
    rows = tel.build_summary_csv([jsonl_path], out_csv)
    assert rows == 2
    with out_csv.open(newline="", encoding='utf-8') as f:
        reader = csv.DictReader(f)
        header = reader.fieldnames
        assert "source_file" in header
        assert "anomaly_present" in header
        rows_list = list(reader)
        assert rows_list[0]["zone"] == "Z1"
        assert rows_list[0]["anomaly_type"] == "jammer"
        assert rows_list[0]["affected_kpis"] == "RSRP"


def test_build_summary_csv_skip_missing(tmp_path):
    """Exercise the branch where a provided JSONL path does not exist."""
    tel = _import_telecom()
    missing_path = tmp_path / "does_not_exist.jsonl"
    out_csv = tmp_path / "out.csv"
    # Should return 0 rows; file may be absent or empty
    rows = tel.build_summary_csv([missing_path], out_csv)
    assert rows == 0
    # If the file was created, it must be empty; otherwise, its absence is also acceptable.
    if out_csv.exists():
        assert out_csv.read_text(encoding='utf-8') == ""


def test_download_telecomts_flow(monkeypatch, tmp_path, capsys):
    tel = _import_telecom()

    def fake_fetcher(url):
        return b'{"labels": {"zone":"Z"}, "statistics": {"RSRP": {"mean":1}}}\n'

    stats = tel.download_telecomts(
        out_dir=tmp_path,
        include_full_normal=True,
        force=True,
        fetcher=fake_fetcher,
    )
    # There are 3 JSONL files in DEFAULT_FILES and 1 in EXTRA_NORMAL_FILES
    expected_jsonl = 4
    assert stats["jsonl_files"] == expected_jsonl
    assert stats["summary_rows"] == expected_jsonl

    sys.argv = [
        "download_telecomts.py",
        "--out",
        str(tmp_path),
        "--include-full-normal",
        "--force",
    ]

    class DummyResp:
        def __init__(self, data):
            self._data = data

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            pass

        def read(self):
            return self._data

    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=60: DummyResp(b'{"labels":{}, "statistics":{}}\n'),
    )
    runpy.run_path(tel.__file__, run_name="__main__")
    out = capsys.readouterr().out
    assert "TelecomTS ready in" in out
    assert f"{expected_jsonl} JSONL files" in out


def test_download_telecomts_without_full_normal(monkeypatch, tmp_path, capsys):
    tel = _import_telecom()

    def fake_fetcher(url):
        return b'{"labels": {"zone":"Z"}, "statistics": {"RSRP": {"mean":1}}}\n'

    stats = tel.download_telecomts(
        out_dir=tmp_path,
        include_full_normal=False,
        force=True,
        fetcher=fake_fetcher,
    )
    # Only the three JSONL files from DEFAULT_FILES
    expected_jsonl = 3
    assert stats["jsonl_files"] == expected_jsonl
    assert stats["summary_rows"] == expected_jsonl

    sys.argv = [
        "download_telecomts.py",
        "--out",
        str(tmp_path),
        "--force",
    ]

    class DummyResp:
        def __init__(self, data):
            self._data = data

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            pass

        def read(self):
            return self._data

    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=60: DummyResp(b'{"labels":{}, "statistics":{}}\n'),
    )
    runpy.run_path(tel.__file__, run_name="__main__")
    out = capsys.readouterr().out
    assert "TelecomTS ready in" in out
    assert f"{expected_jsonl} JSONL files" in out


def test_telecom_main_via_runpy(monkeypatch, tmp_path, capsys):
    tel = _import_telecom()

    class DummyResp:
        def __init__(self, data):
            self._data = data

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            pass

        def read(self):
            return self._data

    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=60: DummyResp(b'{"labels":{}, "statistics":{}}\n'),
    )
    sys.argv = [
        "download_telecomts.py",
        "--out",
        str(tmp_path),
        "--include-full-normal",
        "--force",
    ]
    runpy.run_path(tel.__file__, run_name="__main__")
    out = capsys.readouterr().out
    assert "TelecomTS ready in" in out
    expected_jsonl = len(tel.DEFAULT_FILES) + len(tel.EXTRA_NORMAL_FILES) - 1  # minus README.md
    assert f"{expected_jsonl} JSONL files" in out
