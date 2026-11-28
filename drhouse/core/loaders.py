"""Save/load datasets and clean raw data (timezones, duplicates, missing values).

Every cleaning step is recorded in ``Dataset.quality`` so the UI can show how
noisy the input was - part of the "signal vs. noise" pillar.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .events import LOCAL_TZ, Dataset, Source


def save_dataset(ds: Dataset, out_dir: str | Path) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for name, df in ds.tables.items():
        df.to_csv(out / f"{name}.csv", index=False)
    meta = {
        "scenario": ds.scenario,
        "case": ds.case,
        "sources": {k: v.to_dict() for k, v in ds.sources.items()},
        "meta": ds.meta,
    }
    (out / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    if ds.truth is not None:
        (out / "truth.json").write_text(json.dumps(ds.truth, indent=2, ensure_ascii=False), encoding="utf-8")
    return out


def load_dataset(path: str | Path, with_truth: bool = False) -> Dataset:
    """Load raw CSVs written by the generator (or by hand) and clean them."""
    p = Path(path)
    meta = json.loads((p / "meta.json").read_text(encoding="utf-8"))
    sources = {k: Source(**v) for k, v in meta["sources"].items()}
    tables = {}
    for src in sources.values():
        for t in src.tables:
            f = p / f"{t}.csv"
            if f.exists():
                tables[t] = pd.read_csv(f)
    truth = None
    if with_truth and (p / "truth.json").exists():
        truth = json.loads((p / "truth.json").read_text(encoding="utf-8"))
    ds = Dataset(meta["scenario"], meta["case"], tables, sources, truth=truth, meta=meta.get("meta", {}))
    return clean(ds)


def clean(ds: Dataset) -> Dataset:
    """Normalise timestamps to local naive time, drop duplicates, report gaps."""
    notes: list[str] = []
    dedup_keys: dict[str, list[str]] = ds.meta.get("dedup", {})
    for src in ds.sources.values():
        for table in src.tables:
            # Process each table independently – any error should become a quality note,
            # not abort the whole cleaning run.
            try:
                df = ds.tables.get(table)
                if df is None:
                    notes.append(
                        f"[{src.title}] table '{table}' is missing - observations needing it stay untested."
                    )
                    continue

                tcol = src.time_cols.get(table)
                if tcol and tcol in df.columns:
                    # Parse timestamps, coercing unparsable values to NaT.
                    ts = pd.to_datetime(df[tcol], errors="coerce")
                    bad = int(ts.isna().sum())
                    if bad:
                        notes.append(
                            f"[{src.title}] {bad} rows in '{table}' with unparseable time dropped."
                        )

                    # If the source timezone differs from the local one, localise/convert.
                    # Use explicit handling for ambiguous/non‑existent times.
                    if src.tz != LOCAL_TZ:
                        # If timestamps are still naive, localise them with the required
                        # ambiguous and nonexistent policies.
                        if ts.dt.tz is None:
                            ts = ts.dt.tz_localize(
                                src.tz, ambiguous="NaT", nonexistent="shift_forward"
                            )
                        # Count any NaT introduced by ambiguous localisation (excluding
                        # those already counted as unparsable).
                        ambig_na = int(ts.isna().sum()) - bad
                        if ambig_na:
                            notes.append(
                                f"[{src.title}] {ambig_na} ambiguous timestamps in '{table}' dropped."
                            )
                        # Convert to local timezone and strip tz‑info.
                        ts = ts.dt.tz_convert(LOCAL_TZ).dt.tz_localize(None)
                        notes.append(
                            f"[{src.title}] timestamps in '{table}' were in {src.tz}; converted to local time "
                            f"(without this, windows would be misaligned by 1-2 h)."
                        )
                    else:
                        # Source timezone matches local, but timestamps may already be tz‑aware.
                        if ts.dt.tz is not None:
                            ts = ts.dt.tz_convert(LOCAL_TZ).dt.tz_localize(None)

                    # Assign the cleaned timestamps and drop rows where the timestamp is NaT.
                    df = df.assign(**{tcol: ts}).dropna(subset=[tcol])

                # Deduplication.
                keys = dedup_keys.get(table)
                if keys:
                    before = len(df)
                    df = df.drop_duplicates(subset=keys)
                    removed = before - len(df)
                    if removed:
                        notes.append(
                            f"[{src.title}] {removed} duplicate rows removed from '{table}'."
                        )

                # Numeric missing values.
                num_na = df.select_dtypes("number").isna().sum().sum()
                if num_na:
                    notes.append(
                        f"[{src.title}] {int(num_na)} missing numeric values in '{table}' (ignored in aggregates)."
                    )

                ds.tables[table] = df.reset_index(drop=True)

            except Exception as e:  # pragma: no cover – defensive, should not happen in tests
                notes.append(f"[{src.title}] error processing table '{table}': {e}")

    ds.quality = notes
    return ds
