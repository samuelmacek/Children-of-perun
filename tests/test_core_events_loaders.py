import os
import sys
import pathlib

# Ensure the repository root is on the import path so that `drhouse` can be imported.
repo_root = pathlib.Path(__file__).resolve().parents[1]
sys.path.append(str(repo_root))

import json
import runpy

import pandas as pd
import pytest

from drhouse.core import events, loaders


# ----------------------------------------------------------------------
# Fixtures
# ----------------------------------------------------------------------


@pytest.fixture
def source_a():
    return events.Source(
        name="src_a",
        title="Source A",
        tables=["tbl1", "tbl2"],
        reliability=0.95,
        tz=events.LOCAL_TZ,
        time_cols={"tbl1": "ts"},
        description="test source",
    )


@pytest.fixture
def source_b():
    # Different timezone to trigger conversion note
    return events.Source(
        name="src_b",
        title="Source B",
        tables=["tbl3"],
        tz="UTC",
        time_cols={"tbl3": "ts"},
    )


@pytest.fixture
def dataset(source_a, source_b):
    # Simple tables
    df1 = pd.DataFrame(
        {
            "ts": pd.to_datetime(["2023-01-01 10:00", "2023-01-01 09:00", pd.NaT]),
            "entity": ["e1", "e2", "e3"],
            "kind": ["k1", "k2", "k3"],
            "col1": ["a", "b", "c"],
            "col2": ["x", "y", "z"],
        }
    )
    df2 = pd.DataFrame({"value": [1, 2]})  # empty of timeline spec
    # Raw data for tbl3 with a bad timestamp and a numeric column containing NaN
    df3_raw = pd.DataFrame(
        {
            "ts": ["2023-01-01 12:00", "bad time", "2023-01-01 13:00"],
            "entity": ["e4", "e5", "e6"],
            "numeric": [10, None, 30],
        }
    )
    df3 = df3_raw.assign(ts=pd.to_datetime(df3_raw["ts"], errors="coerce"))
    tables = {"tbl1": df1, "tbl2": df2, "tbl3": df3}
    meta = {
        "timeline": {
            "tbl1": {
                "time": "ts",
                "entity": "entity",
                "kind": "kind",
                "detail": ["col1", "col2"],
            },
            "tbl3": {
                "time": "ts",
                "entity": "entity",
                # kind column missing -> literal fallback
                "kind": "event_type",
                "detail": ["numeric"],
            },
        },
        "dedup": {"tbl3": ["entity"]},
    }
    return events.Dataset(
        scenario="scen",
        case="case1",
        tables=tables,
        sources={"a": source_a, "b": source_b},
        truth={"some": "truth"},
        meta=meta,
    )


# ----------------------------------------------------------------------
# Tests for events.py
# ----------------------------------------------------------------------


def test_source_to_dict_is_copy(source_a):
    d = source_a.to_dict()
    assert d["name"] == source_a.name
    # Mutating the dict should not affect the source
    d["name"] = "changed"
    assert source_a.name == "src_a"


def test_dataset_source_of(source_a, source_b, dataset):
    assert dataset.source_of("tbl1") is source_a
    assert dataset.source_of("tbl3") is source_b
    assert dataset.source_of("nonexistent") is None


@pytest.mark.parametrize(
    "tables_filter,expected_rows",
    [
        (None, 4),  # tbl1 (2 valid) + tbl3 (2 valid after drop NaT)
        (["tbl1"], 2),
        (["tbl3"], 2),
        (["tbl2"], 0),  # tbl2 has no spec
    ],
)
def test_timeline_basic_filtering(dataset, tables_filter, expected_rows):
    out = events.timeline(dataset, tables=tables_filter, limit_per_table=10)
    assert len(out) == expected_rows
    if not out.empty:
        # Ensure sorting by time ascending
        assert out["time"].is_monotonic_increasing


def test_timeline_limit_and_kind_handling(dataset):
    # limit_per_table=1 should keep only first row per table after dropna
    out = events.timeline(dataset, limit_per_table=1)
    # tbl1 first valid row (ts 2023-01-01 10:00) and tbl3 first valid row (ts 2023-01-01 12:00)
    assert len(out) == 2
    # kind column exists for tbl1, should use row value
    row_tbl1 = out[out["table"] == "tbl1"].iloc[0]
    assert row_tbl1["kind"] == "k1"
    # tbl3 kind column missing, should fallback to literal "event_type"
    row_tbl3 = out[out["table"] == "tbl3"].iloc[0]
    assert row_tbl3["kind"] == "event_type"


def test_timeline_detail_and_missing_source(dataset):
    # Remove source for tbl3 to test fallback to table name as source
    del dataset.sources["b"]
    out = events.timeline(dataset)
    # tbl3 rows should have source equal to table name
    src_tbl3 = out[out["table"] == "tbl3"]["source"].unique()
    assert src_tbl3.tolist() == ["tbl3"]
    # Detail column for tbl1 concatenates col1 and col2; verify per entity
    detail_e1 = out[out["entity"] == "e1"]["detail"].iloc[0]
    assert detail_e1 == "a | x"
    detail_e2 = out[out["entity"] == "e2"]["detail"].iloc[0]
    assert detail_e2 == "b | y"


def test_timeline_empty_spec():
    ds = events.Dataset(
        scenario="s",
        case="c",
        tables={},
        sources={},
        meta={},  # no timeline key
    )
    out = events.timeline(ds)
    assert out.empty
    assert isinstance(out, pd.DataFrame)


def test_timeline_skip_missing_and_empty_tables(source_a):
    # Spec contains a table that is missing and one that is present but empty.
    empty_df = pd.DataFrame(columns=["ts", "entity"])
    ds = events.Dataset(
        scenario="s",
        case="c",
        tables={"empty": empty_df},
        sources={"a": source_a},
        meta={
            "timeline": {
                "missing": {"time": "ts"},
                "empty": {"time": "ts"},
            }
        },
    )
    out = events.timeline(ds)
    # Both tables should be skipped, resulting in an empty DataFrame.
    assert out.empty


# ----------------------------------------------------------------------
# Tests for loaders.py
# ----------------------------------------------------------------------


def test_save_and_load_dataset(tmp_path, dataset):
    out_dir = tmp_path / "out"
    # Save
    saved_path = loaders.save_dataset(dataset, out_dir)
    assert saved_path == out_dir
    for name in dataset.tables:
        assert (out_dir / f"{name}.csv").exists()
    assert (out_dir / "meta.json").exists()
    assert (out_dir / "truth.json").exists()

    # Load with truth
    loaded = loaders.load_dataset(out_dir, with_truth=True)
    assert isinstance(loaded, events.Dataset)
    assert loaded.truth == {"some": "truth"}
    # All tables that existed should be loaded
    assert set(loaded.tables.keys()) == set(dataset.tables.keys())
    # Verify a column value round‑trip, ignoring rows that were dropped because of NaT timestamps
    original = dataset.tables["tbl1"]
    # Drop rows where original ts is NaT (they are not persisted as proper timestamps)
    original_clean = original.dropna(subset=["ts"])
    loaded_clean = loaded.tables["tbl1"].dropna(subset=["ts"])
    pd.testing.assert_series_equal(
        loaded_clean["entity"].reset_index(drop=True),
        original_clean["entity"].reset_index(drop=True),
    )

    # Load without truth
    loaded_no_truth = loaders.load_dataset(out_dir, with_truth=False)
    assert loaded_no_truth.truth is None

    # Remove a CSV to test missing‑file handling
    (out_dir / "tbl2.csv").unlink()
    loaded_missing = loaders.load_dataset(out_dir, with_truth=False)
    assert "tbl2" not in loaded_missing.tables


def test_clean_missing_table_and_quality_notes(tmp_path):
    # Build a dataset where source lists a table that is missing
    src = events.Source(
        name="src",
        title="Src",
        tables=["present", "missing"],
        tz="UTC",
        time_cols={"present": "ts"},
    )
    df_present = pd.DataFrame(
        {
            "ts": [
                "2023-01-01 00:00",
                "bad",
                "2023-01-01 01:00",
                "2023-01-01 01:00",
                "2023-01-01 02:00",
            ],
            "entity": ["e1", "e2", "e3", "e3", "e4"],
            "numeric": [1.0, None, 3.0, 3.0, None],
        }
    )
    ds = events.Dataset(
        scenario="s",
        case="c",
        tables={"present": df_present},
        sources={"src": src},
        meta={"dedup": {"present": ["entity"]}},
    )
    cleaned = loaders.clean(ds)

    # Missing table note
    assert any("missing" in note for note in cleaned.quality)

    # Unparseable timestamp note (bad row)
    assert any("unparseable time" in note for note in cleaned.quality)

    # Timezone conversion note (src.tz != LOCAL_TZ)
    assert any("converted to local time" in note for note in cleaned.quality)

    # Duplicate removal note (entity 'e3' duplicated)
    assert any("duplicate rows removed" in note for note in cleaned.quality)

    # Numeric NaN note (row with None that survived timestamp parsing)
    assert any("missing numeric values" in note for note in cleaned.quality)

    # Verify timestamps are naive and correctly shifted (+1h from UTC to Bratislava)
    ts_series = cleaned.tables["present"]["ts"]
    assert ts_series.dt.tz is None
    expected = pd.Series(
        pd.to_datetime(
            ["2023-01-01 01:00", "2023-01-01 02:00", "2023-01-01 03:00"]
        ),
        name="ts",
    ).reset_index(drop=True)
    pd.testing.assert_series_equal(ts_series.reset_index(drop=True), expected, check_names=False)

    # Verify duplicates removed (only one 'e3')
    assert cleaned.tables["present"]["entity"].tolist().count("e3") == 1


def test_clean_no_issues(tmp_path):
    src = events.Source(
        name="src",
        title="Src",
        tables=["clean"],
        tz=events.LOCAL_TZ,
        time_cols={"clean": "ts"},
    )
    df = pd.DataFrame(
        {
            "ts": pd.to_datetime(["2023-01-01 10:00", "2023-01-01 11:00"]),
            "entity": ["e1", "e2"],
            "numeric": [5, 6],
        }
    )
    ds = events.Dataset(
        scenario="s",
        case="c",
        tables={"clean": df},
        sources={"src": src},
        meta={},
    )
    cleaned = loaders.clean(ds)
    # No quality notes expected
    assert cleaned.quality == []
    # Data unchanged
    pd.testing.assert_frame_equal(cleaned.tables["clean"], df)
