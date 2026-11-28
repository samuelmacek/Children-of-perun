import sys
from pathlib import Path

# Ensure the repository root (one level up from this file) is on sys.path
# so that the `drhouse` package can be imported even if the test runner's cwd is different.
repo_root = Path(__file__).resolve().parents[1]
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

import json
import hashlib
import copy
import runpy

import pytest

from drhouse.data import unified


def _write_jsonl(path: Path, records):
    """Write a list of dicts as JSON lines."""
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for rec in records:
            json.dump(rec, f)
            f.write("\n")


def _compute_sha256(path: Path) -> str:
    """Return the SHA‑256 hex digest of a file's binary contents."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def test_strip_labels_deepcopy_and_removal():
    original = {"a": 1, "ground_truth": {"label": "x"}, "provenance": ["src"]}
    stripped = unified.strip_labels(original)

    # original unchanged
    assert "ground_truth" in original and "provenance" in original
    # stripped missing fields
    assert "ground_truth" not in stripped and "provenance" not in stripped
    # deep copy: modifying stripped does not affect original
    stripped["a"] = 99
    assert original["a"] == 1
    stripped["new"] = "val"
    assert "new" not in original


def test_iter_unified_basic_include_labels_and_skip_empty(tmp_path):
    records = [
        {"id": 1, "domain": "telco", "split": "train"},
        {},  # empty dict but still a line
        {"id": 2, "domain": "health", "split": "test"},
    ]
    # Insert an empty line between records
    dataset = tmp_path / "data.jsonl"
    with dataset.open("w", encoding="utf-8") as f:
        f.write("\n")  # leading empty line (triggers line 70)
        for rec in records:
            json.dump(rec, f)
            f.write("\n")
        f.write("\n")  # trailing empty line

    # include_labels=True (default)
    result = list(unified.iter_unified(dataset))
    # empty lines are skipped, all three records appear
    assert len(result) == 3

    # include_labels=False strips labels (no such fields here, but function runs)
    result_stripped = list(unified.iter_unified(dataset, include_labels=False))
    # compare before mutating result to ensure they are identical
    assert result_stripped == result

    # ensure deep copy (modifying result does not affect source)
    result[0]["id"] = 999
    assert records[0]["id"] == 1


def test_iter_unified_string_path_and_filters(tmp_path):
    records = [
        {"id": 1, "domain": "telco", "split": "train", "ground_truth": "gt1", "provenance": "p1"},
        {"id": 2, "domain": "telco", "split": "test", "ground_truth": "gt2", "provenance": "p2"},
        {"id": 3, "domain": "health", "split": "train", "ground_truth": "gt3", "provenance": "p3"},
    ]
    dataset = tmp_path / "data.jsonl"
    _write_jsonl(dataset, records)

    # Use string path instead of Path object
    telco = list(unified.iter_unified(str(dataset), domain="telco"))
    assert {r["id"] for r in telco} == {1, 2}

    train = list(unified.iter_unified(str(dataset), split="train"))
    assert {r["id"] for r in train} == {1, 3}

    both = list(unified.iter_unified(str(dataset), domain="telco", split="train"))
    assert len(both) == 1 and both[0]["id"] == 1

    # strip labels
    stripped = list(unified.iter_unified(str(dataset), include_labels=False, domain="telco"))
    for rec in stripped:
        assert "ground_truth" not in rec and "provenance" not in rec
        assert "id" in rec and "domain" in rec


def test_load_unified_returns_list_and_deepcopy(tmp_path):
    records = [{"id": i, "val": i * 2} for i in range(5)]
    dataset = tmp_path / "data.jsonl"
    _write_jsonl(dataset, records)

    loaded = unified.load_unified(dataset)
    assert isinstance(loaded, list)
    assert loaded == records

    # ensure deep copy: mutate loaded and original unchanged
    loaded[0]["val"] = 999
    assert records[0]["val"] == 0


def test_load_manifest_reads_json(tmp_path):
    manifest_content = {"sha256": "deadbeef", "total_records": 42}
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest_content), encoding="utf-8")

    loaded = unified.load_manifest(manifest_path)
    assert loaded == manifest_content


@pytest.mark.parametrize(
    "count_key",
    ["total_records", "record_count"],
)
def test_verify_integrity_success(tmp_path, count_key):
    # create dataset
    records = [{"id": i} for i in range(3)]
    dataset = tmp_path / "data.jsonl"
    _write_jsonl(dataset, records)

    # compute hash and write manifest
    sha = _compute_sha256(dataset)
    manifest = {"sha256": sha, count_key: len(records)}
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    assert unified.verify_integrity(dataset, manifest_path) is True


def test_verify_integrity_missing_manifest_fields(tmp_path):
    dataset = tmp_path / "data.jsonl"
    _write_jsonl(dataset, [{"id": 1}])
    manifest_path = tmp_path / "manifest.json"

    # missing sha256
    manifest_path.write_text(json.dumps({"total_records": 1}), encoding="utf-8")
    assert unified.verify_integrity(dataset, manifest_path) is False

    # missing count
    manifest_path.write_text(json.dumps({"sha256": "abc"}), encoding="utf-8")
    assert unified.verify_integrity(dataset, manifest_path) is False


def test_verify_integrity_hash_mismatch(tmp_path):
    records = [{"id": 1}, {"id": 2}]
    dataset = tmp_path / "data.jsonl"
    _write_jsonl(dataset, records)

    # correct count but wrong hash
    manifest = {"sha256": "0" * 64, "total_records": len(records)}
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    assert unified.verify_integrity(dataset, manifest_path) is False


def test_verify_integrity_line_count_mismatch(tmp_path):
    records = [{"id": 1}, {"id": 2}]
    dataset = tmp_path / "data.jsonl"
    _write_jsonl(dataset, records)

    sha = _compute_sha256(dataset)
    # correct hash but wrong count
    manifest = {"sha256": sha, "total_records": 999}
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    assert unified.verify_integrity(dataset, manifest_path) is False


def test_verify_integrity_dataset_binary_open_error(tmp_path):
    # Use a directory path to trigger OSError on binary open (line 143‑144)
    dataset_dir = tmp_path / "dir"
    dataset_dir.mkdir()
    manifest = {"sha256": "x" * 64, "total_records": 0}
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    # Should return False because opening the directory as a file fails
    assert unified.verify_integrity(dataset_dir, manifest_path) is False


def test_verify_integrity_dataset_text_open_error(tmp_path, monkeypatch):
    # Create a valid file so binary read succeeds
    records = [{"id": 1}]
    dataset = tmp_path / "data.jsonl"
    _write_jsonl(dataset, records)
    sha = _compute_sha256(dataset)
    manifest = {"sha256": sha, "total_records": len(records)}
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    # Monkeypatch Path.open to raise OSError on text mode only for the dataset file
    original_open = Path.open

    def fake_open(self, *args, **kwargs):
        # Determine mode argument (first positional or keyword)
        mode = kwargs.get("mode", args[0] if args else "r")
        if self == dataset and mode == "r":
            raise OSError("simulated text open error")
        return original_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fake_open, raising=False)

    # Binary pass succeeds, text pass fails -> False (covers lines 152‑153)
    assert unified.verify_integrity(dataset, manifest_path) is False
