import copy
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Union

# Resolve default data directory relative to the repository root
_DATA_DIR = Path(__file__).resolve().parents[2] / "data"
DEFAULT_DATASET_PATH: Path = _DATA_DIR / "unified_telco_rca.jsonl"
DEFAULT_MANIFEST_PATH: Path = _DATA_DIR / "unified_telco_rca_manifest.json"

__all__ = [
    "DEFAULT_DATASET_PATH",
    "DEFAULT_MANIFEST_PATH",
    "strip_labels",
    "iter_unified",
    "load_unified",
    "load_manifest",
    "verify_integrity",
]


def strip_labels(record: Dict[str, Any]) -> Dict[str, Any]:
    """
    Return a deep copy of *record* with the ``ground_truth`` and ``provenance``
    fields removed. The original dictionary is never mutated.
    """
    copied = copy.deepcopy(record)
    copied.pop("ground_truth", None)
    copied.pop("provenance", None)
    return copied


def _maybe_path(p: Union[str, Path]) -> Path:
    return p if isinstance(p, Path) else Path(p)


def iter_unified(
    path: Union[str, Path] = DEFAULT_DATASET_PATH,
    *,
    include_labels: bool = True,
    domain: Optional[str] = None,
    split: Optional[str] = None,
) -> Iterator[Dict[str, Any]]:
    """
    Stream the unified dataset line‑by‑line.

    Parameters
    ----------
    path: str | Path
        Path to the JSONL file.
    include_labels: bool
        If ``False`` the returned records have ``ground_truth`` and
        ``provenance`` stripped.
    domain: str | None
        If provided, only records whose ``domain`` field matches are yielded.
    split: str | None
        If provided, only records whose ``split`` field matches are yielded.

    Yields
    ------
    dict
        A (deep‑copied) record respecting the filter criteria.
    """
    dataset_path = _maybe_path(path)
    with dataset_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            record = json.loads(line)

            if domain is not None and record.get("domain") != domain:
                continue
            if split is not None and record.get("split") != split:
                continue

            if include_labels:
                yield copy.deepcopy(record)
            else:
                yield strip_labels(record)


def load_unified(
    path: Union[str, Path] = DEFAULT_DATASET_PATH,
    *,
    include_labels: bool = True,
    domain: Optional[str] = None,
    split: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Load the entire unified dataset into memory, applying the same filtering
    semantics as :func:`iter_unified`.
    """
    return list(
        iter_unified(
            path,
            include_labels=include_labels,
            domain=domain,
            split=split,
        )
    )


def load_manifest(
    path: Union[str, Path] = DEFAULT_MANIFEST_PATH,
) -> Dict[str, Any]:
    """
    Load the manifest JSON file and return its contents as a dictionary.
    """
    manifest_path = _maybe_path(path)
    with manifest_path.open("r", encoding="utf-8") as f:
        return json.load(f)


def verify_integrity(
    dataset_path: Union[str, Path] = DEFAULT_DATASET_PATH,
    manifest_path: Union[str, Path] = DEFAULT_MANIFEST_PATH,
) -> bool:
    """
    Verify that the dataset file matches the SHA‑256 hash and record count
    recorded in the manifest.

    Returns ``True`` if both the hash and the line count match; otherwise
    ``False``.
    """
    manifest = load_manifest(manifest_path)
    expected_hash = manifest.get("sha256")
    expected_count = manifest.get("total_records", manifest.get("record_count"))

    if expected_hash is None or expected_count is None:
        return False

    dataset_path = _maybe_path(dataset_path)

    # Compute SHA‑256 hash
    sha256 = hashlib.sha256()
    line_count = 0
    try:
        with dataset_path.open("rb") as f:
            # Hash with LF line endings so a Windows (CRLF) checkout verifies too.
            sha256.update(f.read().replace(b"\r\n", b"\n"))
    except OSError:
        return False

    # Count lines (records) in a separate pass to avoid mixing binary and text modes
    try:
        with dataset_path.open("r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    line_count += 1
    except OSError:
        return False

    actual_hash = sha256.hexdigest()
    return (actual_hash == expected_hash) and (line_count == expected_count)