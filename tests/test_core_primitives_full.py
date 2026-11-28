import importlib
import pathlib
import sys
import re
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import pytest

# Import the real modules
from drhouse.core import primitives as pr
from drhouse.core.events import Dataset, Source


# --------------------------------------------------------------------------- Simple mock Dataset
class DummyDataset:
    def __init__(self, tables=None, meta=None):
        self.tables = tables or {}
        self.meta = meta or {}


# --------------------------------------------------------------------------- Helper to build a minimal Context
def make_context(
    *,
    tables=None,
    windows=None,
    symptom_rows=None,
    entity_col="entity",
    affected=None,
    onset=None,
    inventory=None,
    inv_key=None,
    time_col="time",
):
    ds = DummyDataset(tables=tables or {})
    return pr.Context(
        ds=ds,
        windows=windows or [],
        symptom_rows=symptom_rows if symptom_rows is not None else pd.DataFrame(),
        entity_col=entity_col,
        affected=affected or [],
        onset=onset,
        inventory=inventory,
        inv_key=inv_key,
        time_col=time_col,
    )


# --------------------------------------------------------------------------- _parse_td
def test_parse_td():
    td = pr._parse_td("2h")
    assert isinstance(td, pd.Timedelta) and td == pd.Timedelta(hours=2)


# --------------------------------------------------------------------------- Context.attr_values
def test_attr_values_various_cases():
    ctx = make_context(affected=["a", "b"], inventory=pd.DataFrame({"k": ["a"]}), inv_key="k")
    assert ctx.attr_values("k") == ["a", "b"]

    ctx = make_context(affected=["x"], inventory=None, inv_key="k")
    assert ctx.attr_values("any") == ["x"]

    inv = pd.DataFrame({"k": ["a", "a", "b"], "attr": ["v1", "v1", "v2"]})
    ctx = make_context(affected=["a"], inventory=inv, inv_key="k")
    assert ctx.attr_values("attr", min_share=0.4) == ["v1"]

    ctx = make_context(affected=["a"], inventory=inv, inv_key="k")
    # min_share high -> fallback to most common
    assert ctx.attr_values("attr", min_share=0.9) == ["v1"]

    ctx = make_context(affected=["a"], inventory=pd.DataFrame(columns=["k", "attr"]), inv_key="k")
    assert ctx.attr_values("attr") == []


# --------------------------------------------------------------------------- in_windows
def test_in_windows_empty_and_populated():
    times = pd.Series(pd.date_range("2023-01-01", periods=3))
    res = pr.in_windows(times, [])
    assert isinstance(res, np.ndarray) and not res.any()

    w = [(times.iloc[0], times.iloc[1] + pd.Timedelta(seconds=1))]
    res = pr.in_windows(times, w)
    assert list(res) == [True, True, False]

    # overlapping windows test
    w2 = [
        (times.iloc[0] - pd.Timedelta(minutes=5), times.iloc[0] + pd.Timedelta(minutes=5)),
        (times.iloc[0] + pd.Timedelta(minutes=1), times.iloc[2] + pd.Timedelta(minutes=1)),
    ]
    res2 = pr.in_windows(times, w2)
    assert list(res2) == [True, True, True]


# --------------------------------------------------------------------------- _margin_conf
@pytest.mark.parametrize(
    "n,expected",
    [
        (10, 0.5 + (0.55 + 0.4 * min(1.0, 0.0 / 0.3) - 0.5) * 10 / 20),
        (25, 0.55),
    ],
)
def test_margin_conf_branches(n, expected):
    conf = pr._margin_conf(0.0, 0.0, n, scale=0.3)
    assert round(conf, 3) == round(expected, 3)


# --------------------------------------------------------------------------- concentration
def test_concentration_missing_inventory_or_affected():
    ctx = make_context(affected=[], inventory=None, inv_key="k")
    res = pr.concentration(ctx, "attr")
    assert res.value is None and "No affected entities" in res.evidence


def test_concentration_true_false_and_pop_zero():
    inv = pd.DataFrame({"k": ["a", "b", "c"], "attr": ["x", "x", "y"]})
    ctx = make_context(affected=["a", "b"], inventory=inv, inv_key="k")
    res = pr.concentration(ctx, "attr", threshold=0.5, min_lift=1.0)
    assert res.value is True
    res = pr.concentration(ctx, "attr", threshold=0.9, min_lift=2.0)
    assert res.value is False

    inv2 = pd.DataFrame({"k": ["a"], "attr": ["z"]})
    ctx2 = make_context(affected=["a"], inventory=inv2, inv_key="k")
    res2 = pr.concentration(ctx2, "attr", threshold=0.5, min_lift=2.0)
    assert res2.value is False


# --------------------------------------------------------------------------- build_context
def test_build_context_alert_from_meta():
    meta = {"alert_time": "2023-01-01T00:00:00", "end_time": "2023-01-01T01:00:00"}
    ds = DummyDataset(meta=meta)
    case = {"symptom": {"alert_from_meta": True}}
    ctx = pr.build_context(ds, case)
    assert ctx.onset == pd.Timestamp(meta["alert_time"])
    assert ctx.windows == [(ctx.onset, pd.Timestamp(meta["end_time"]))]


def test_build_context_filters_and_where_and_windows():
    times = pd.date_range("2023-01-01", periods=6, freq="h")
    df = pd.DataFrame(
        {
            "time": times,
            "entity": ["e1", "e2", "e1", "e2", "e1", "e2"],
            "val": [1, 2, 3, 4, 5, 6],
            "cat": ["A", "B", "A", "B", "A", "B"],
        }
    )
    ds = DummyDataset(tables={"tbl": df})
    case = {
        "symptom": {
            "table": "tbl",
            "time": "time",
            "filter": {"cat": "A"},
            "where": {"val": {"gt": 2, "lt": 6}},
            "bin": "2h",
            "pad": "0h",
            "min_count": 1,
            "entity": "entity",
            "min_entity_count": 1,
            "onset_persist": 1,
        }
    }
    ctx = pr.build_context(ds, case)
    assert set(ctx.affected) == {"e1"}
    assert len(ctx.windows) == 1
    s, e = ctx.windows[0]
    assert s == pd.Timestamp("2023-01-01 02:00")
    assert e == pd.Timestamp("2023-01-01 06:00")
    assert ctx.onset == s


def test_build_context_no_windows():
    df = pd.DataFrame({"time": pd.to_datetime([]), "entity": []})
    ds = DummyDataset(tables={"tbl": df})
    case = {"symptom": {"table": "tbl", "time": "time", "entity": "entity"}}
    ctx = pr.build_context(ds, case)
    assert ctx.windows == []
    assert ctx.onset is None


def test_build_context_onset_one_off_burst():
    times = pd.date_range("2023-01-01", periods=3, freq="h")
    df = pd.DataFrame({"time": times, "entity": ["e"] * 3, "val": [10, 10, 10]})
    ds = DummyDataset(tables={"tbl": df})
    case = {
        "symptom": {
            "table": "tbl",
            "time": "time",
            "entity": "entity",
            "bin": "1h",
            "pad": "0h",
            "min_count": 1,
        }
    }
    ctx = pr.build_context(ds, case)
    assert len(ctx.windows) == 1
    assert ctx.onset == ctx.windows[0][0]


def test_build_context_onset_persistence_multiple_days():
    # three consecutive days with enough counts to trigger persistence=2
    times = pd.date_range("2023-01-01", periods=72, freq="h")  # 3 days
    df = pd.DataFrame(
        {
            "time": times,
            "entity": ["e"] * len(times),
            "val": [1] * len(times),
        }
    )
    ds = DummyDataset(tables={"tbl": df})
    case = {
        "symptom": {
            "table": "tbl",
            "time": "time",
            "entity": "entity",
            "bin": "1D",  # uppercase to avoid Pandas4Warning
            "pad": "0h",
            "min_count": 1,
            "onset_persist": 2,
        }
    }
    ctx = pr.build_context(ds, case)
    # windows merge into a single window, so persistence branch not hit; onset falls back to first window start
    assert ctx.onset == pd.Timestamp("2023-01-01")


def test_build_context_onset_persistence_triggered():
    # Ensure the branch that sets onset via lines 92‑93 is exercised.
    times = pd.date_range("2023-01-01", periods=3, freq="1D")
    df = pd.DataFrame(
        {
            "time": times,
            "entity": ["e"] * 3,
            "val": [1, 1, 1],
        }
    )
    ds = DummyDataset(tables={"tbl": df})
    case = {
        "symptom": {
            "table": "tbl",
            "time": "time",
            "entity": "entity",
            "bin": "1D",
            # negative pad prevents merging of adjacent windows
            "pad": "-1h",
            "min_count": 1,
            "onset_persist": 2,
        }
    }
    ctx = pr.build_context(ds, case)
    # The first day should be selected as onset because the next two days are within a 3‑day window.
    # With a negative pad the window start is shifted forward by 1 hour.
    assert ctx.onset == pd.Timestamp("2023-01-01 01:00:00")
    # Ensure we have three separate windows (no merging) to hit the persistence logic.
    assert len(ctx.windows) == 3


def test_build_context_overlapping_bins_merge():
    # Create data that yields two hot bins that overlap after padding
    times = pd.date_range("2023-01-01", periods=4, freq="h")
    df = pd.DataFrame(
        {"time": times, "entity": ["e"] * 4, "val": [1, 1, 1, 1]}
    )
    ds = DummyDataset(tables={"tbl": df})
    case = {
        "symptom": {
            "table": "tbl",
            "time": "time",
            "entity": "entity",
            "bin": "2h",
            "pad": "1h",
            "min_count": 1,
        }
    }
    ctx = pr.build_context(ds, case)
    # Two bins (0-2h) and (2-4h) with 1h padding should merge into a single window
    assert len(ctx.windows) == 1
    s, e = ctx.windows[0]
    # The start should be the floor of the first bin minus padding (23:00 previous day)
    assert s == pd.Timestamp("2022-12-31 23:00")
    # End should be last bin end + pad = 4h + 1h = 5h
    assert e == pd.Timestamp("2023-01-01 05:00")


# --------------------------------------------------------------------------- _scope
def test_scope_filters_dataframe():
    df = pd.DataFrame({"col": ["a", "b", "c"], "val": [1, 2, 3]})
    inv = pd.DataFrame({"k": ["a"], "attr": ["a"]})
    ctx = make_context(inventory=inv, inv_key="k", affected=["a"])
    scope = {"col": "col", "attr": "attr"}
    res = pr._scope(df, ctx, scope)
    assert list(res["col"]) == ["a"]


def test_scope_none_returns_original():
    df = pd.DataFrame({"a": [1, 2]})
    ctx = make_context()
    res = pr._scope(df, ctx, None)
    pd.testing.assert_frame_equal(res, df)


# --------------------------------------------------------------------------- metric_in_windows helpers
def make_metric_ctx():
    times = pd.date_range("2023-01-01", periods=10, freq="h")
    df = pd.DataFrame(
        {
            "time": times,
            "val": np.arange(10),
            "entity": ["e"] * 10,
        }
    )
    windows = [(times[0], times[4] + pd.Timedelta(hours=1))]
    symptom_rows = pd.DataFrame({"time": times, "_in_window": [True] * 10})
    return make_context(
        tables={"tbl": df},
        windows=windows,
        symptom_rows=symptom_rows,
        affected=["e"],
        entity_col="entity",
        inventory=None,
        inv_key=None,
    )


def test_metric_in_windows_few_inside():
    ctx = make_metric_ctx()
    ctx.windows = [(ctx.windows[0][0], ctx.windows[0][0] + pd.Timedelta(hours=2))]
    res = pr.metric_in_windows(ctx, "tbl", "time", "val", op=">", threshold=0, mode="absolute")
    assert res.value is None
    assert "Too few" in res.evidence


def test_metric_in_windows_few_inside_window_share():
    ctx = make_metric_ctx()
    ctx.windows = [(ctx.windows[0][0], ctx.windows[0][0] + pd.Timedelta(hours=1))]
    res = pr.metric_in_windows(ctx, "tbl", "time", "val", op=">", threshold=0, mode="window_share")
    assert res.value is None
    assert "Too few" in res.evidence


def test_metric_in_windows_window_share():
    ctx = make_metric_ctx()
    # add a second window to have two complaint windows
    ctx.windows.append((ctx.windows[0][1], ctx.windows[0][1] + pd.Timedelta(hours=2)))
    res = pr.metric_in_windows(
        ctx, "tbl", "time", "val", op=">", threshold=3, mode="window_share"
    )
    assert res.value is True
    assert res.details["frac"] == 1.0


def test_metric_in_windows_window_share_partial():
    ctx = make_metric_ctx()
    # create three windows, one of which has no data (to hit the continue branch)
    ctx.windows.append((ctx.windows[0][1] + pd.Timedelta(hours=5), ctx.windows[0][1] + pd.Timedelta(hours=6)))
    ctx.windows.append((ctx.windows[0][1] + pd.Timedelta(hours=7), ctx.windows[0][1] + pd.Timedelta(hours=8)))
    # set threshold high so only first window hits
    res = pr.metric_in_windows(
        ctx, "tbl", "time", "val", op=">", threshold=8, mode="window_share"
    )
    # only first window hits, second has data but below threshold, third empty
    assert res.value is False
    assert 0.0 <= res.details["frac"] <= 1.0


def test_metric_in_windows_vs_control_and_ratio():
    ctx = make_metric_ctx()
    original_df = ctx.ds.tables["tbl"].copy()

    # add a row for a different entity (control) that lies outside the symptom window
    extra = pd.DataFrame(
        {"time": [ctx.windows[0][1] + pd.Timedelta(hours=5)], "val": [100], "entity": ["e2"]}
    )
    ctx.ds.tables["tbl"] = pd.concat([ctx.ds.tables["tbl"], extra], ignore_index=True)

    # Use a scope that limits df to the affected entity only, so ctrl will be non‑empty
    scope = {"col": "entity", "attr": "entity"}

    # vs_control: now ctrl contains the extra row
    res_vs = pr.metric_in_windows(
        ctx, "tbl", "time", "val", op=">", threshold=0, mode="vs_control", scope=scope
    )
    # With empty control (because df and ctrl share same index after scope), x becomes nan -> value False
    assert res_vs.value is False
    assert np.isnan(res_vs.details["x"])

    # ---- Normal ratio case (outside mean non‑zero) ----
    # Reset table to original plus a non‑zero outside row
    ctx.ds.tables["tbl"] = pd.concat(
        [
            original_df,
            pd.DataFrame({"time": [ctx.windows[0][1] + pd.Timedelta(hours=5)], "val": [10], "entity": ["e3"]}),
        ],
        ignore_index=True,
    )
    res_ratio_norm = pr.metric_in_windows(
        ctx, "tbl", "time", "val", op=">", threshold=0, mode="ratio"
    )
    # Inside values are 0‑4 (mean 2.0), outside values are 5‑9 plus the extra 10 (mean 7.5)
    expected_ratio = 2.0 / 7.5
    assert np.isclose(res_ratio_norm.details["x"], expected_ratio)
    assert res_ratio_norm.value is True  # 0.266... > threshold 0

    # ---- Zero‑outside case (should yield inf) ----
    # Keep only inside rows (strictly before window end) and add an outside row with value 0.0
    # Exclude the boundary row (time == window end) to avoid a non‑zero outside value.
    inside_strict = original_df[original_df["time"] < ctx.windows[0][1]]
    outside_zero = pd.DataFrame(
        {"time": [ctx.windows[0][1] + pd.Timedelta(hours=6)], "val": [0.0], "entity": ["e4"]}
    )
    ctx.ds.tables["tbl"] = pd.concat([inside_strict, outside_zero], ignore_index=True)

    res_ratio = pr.metric_in_windows(
        ctx, "tbl", "time", "val", op=">", threshold=0, mode="ratio"
    )
    # x should be infinite because outside mean is zero
    assert res_ratio.value is True
    assert np.isinf(res_ratio.details["x"])


def test_metric_in_windows_absolute_path():
    ctx = make_metric_ctx()
    # Ensure the window fully contains at least 5 samples
    ctx.windows = [(ctx.windows[0][0], ctx.windows[0][1] + pd.Timedelta(hours=5))]
    res = pr.metric_in_windows(
        ctx, "tbl", "time", "val", op=">", threshold=0, mode="absolute", agg="mean"
    )
    # Inside mean should be >0, outside mean should be computed (may be NaN if no outside)
    assert isinstance(res.value, bool)
    # In 'absolute' mode x == x_in
    assert res.details["x"] == res.details["inside"]
    # Label should contain the aggregation name and both inside/outside values
    assert "mean val inside complaint windows" in res.evidence


def test_metric_in_windows_no_data_or_no_windows():
    ctx = make_context()
    res = pr.metric_in_windows(ctx, "missing", "time", "val")
    assert res.value is None
    ctx = make_context(tables={"tbl": pd.DataFrame({"time": [], "val": []})}, windows=[])
    res = pr.metric_in_windows(ctx, "tbl", "time", "val")
    assert res.value is None


# --------------------------------------------------------------------------- onset_tracks_reference
def test_onset_tracks_reference_branches():
    ctx = make_context()
    res = pr.onset_tracks_reference(ctx, "t", "time", "val", 1.0, "ref", "date", "time")
    assert res.value is None

    # No hot episodes
    df = pd.DataFrame(
        {"time": pd.date_range("2023-01-01", periods=5, freq="h"), "val": [0, 0, 0, 0, 0]}
    )
    ref = pd.DataFrame(
        {
            "date": pd.date_range("2023-01-01", periods=5, freq="D").strftime("%Y-%m-%d"),
            "time": ["12:00"] * 5,
        }
    )
    ctx = make_context(tables={"t": df, "ref": ref})
    res = pr.onset_tracks_reference(
        ctx, "t", "time", "val", 0.5, "ref", "date", "time", after_hour=0
    )
    assert res.value is False and "No recurring" in res.evidence

    # Too few days
    df["val"] = [2, 2, 2, 2, 2]
    ctx = make_context(tables={"t": df, "ref": ref})
    res = pr.onset_tracks_reference(
        ctx, "t", "time", "val", 1.0, "ref", "date", "time", after_hour=0, min_days=10
    )
    assert res.value is False and "too few" in res.evidence.lower()

    # Positive correlation case
    dates = pd.date_range("2023-01-01", periods=5, freq="D")
    rows = []
    for i, d in enumerate(dates):
        hour = 10 + i  # 10,11,12,13,14
        rows.append({"time": d + pd.Timedelta(hours=hour), "val": 2})
    df = pd.DataFrame(rows)
    ref = pd.DataFrame(
        {
            "date": dates.strftime("%Y-%m-%d"),
            "time": [f"{10+i}:00" for i in range(5)],
        }
    )
    ctx = make_context(tables={"t": df, "ref": ref})
    res = pr.onset_tracks_reference(
        ctx, "t", "time", "val", 0.0, "ref", "date", "time", after_hour=0, min_days=3
    )
    assert res.value is True
    assert "correlation" in res.evidence.lower()

    # Correlation low -> triggers the `if not val` branch (line 242)
    df2 = pd.DataFrame(
        {
            "time": pd.date_range("2023-01-01", periods=5, freq="D") + pd.Timedelta(hours=0),
            "val": [5, 5, 5, 5, 5],
        }
    )
    ref2 = pd.DataFrame(
        {
            "date": pd.date_range("2023-01-01", periods=5, freq="D").strftime("%Y-%m-%d"),
            "time": ["00:00", "06:00", "12:00", "18:00", "23:00"],
        }
    )
    ctx2 = make_context(tables={"t": df2, "ref": ref2})
    res2 = pr.onset_tracks_reference(
        ctx2, "t", "time", "val", 0.0, "ref", "date", "time", after_hour=0, min_days=3
    )
    assert res2.value is False
    assert "pattern tied to" in res2.evidence.lower()


# --------------------------------------------------------------------------- event_near_onset
def test_event_near_onset_branches():
    ctx = make_context(onset=None)
    res = pr.event_near_onset(ctx, "tbl", "time", "msg", "error")
    assert res.value is None

    onset = pd.Timestamp("2023-01-10")
    times = pd.date_range(onset - pd.Timedelta(days=5), periods=10, freq="D")
    df = pd.DataFrame(
        {
            "time": times,
            "msg": ["ok", "error occurred", "ok", "error", "ok", "ok", "ok", "ok", "ok", "ok"],
            "loc": ["X"] * 10,
        }
    )
    ctx = make_context(tables={"tbl": df}, onset=onset)
    res = pr.event_near_onset(ctx, "tbl", "time", "msg", "error")
    assert res.value is True
    assert "days before onset" in res.evidence

    df2 = pd.DataFrame(
        {"time": [onset], "msg": ["error"], "loc": ["Z"]},
    )
    ctx2 = make_context(tables={"tbl": df2}, onset=onset)
    res2 = pr.event_near_onset(ctx2, "tbl", "time", "msg", "error")
    assert "on the day the symptoms started" in res2.evidence

    # location filter with matching inventory
    location = {"attr": "loc", "col": "loc"}
    inv = pd.DataFrame({"loc": ["X"], "entity": ["e"]})
    ctx3 = make_context(
        tables={"tbl": df},
        onset=onset,
        inventory=inv,
        inv_key="entity",
        affected=["e"],
    )
    res3 = pr.event_near_onset(ctx3, "tbl", "time", "msg", "error", location=location)
    assert len(res3.details["events"]) == 2  # both rows with loc X match
    assert res3.details["events"][0]["loc"] == "X"

    ctx4 = make_context(tables={"tbl": df}, onset=onset)
    # Corrected call: time column is "time", text column is "msg", regex is "nomatch"
    res4 = pr.event_near_onset(ctx4, "tbl", "time", "msg", regex="nomatch")
    assert res4.value is False


# --------------------------------------------------------------------------- alarm_overlap
def test_alarm_overlap_branches():
    ctx = make_context()
    res = pr.alarm_overlap(ctx, "tbl", "time", "msg", "foo")
    assert res.value is None

    times = pd.date_range("2023-01-01", periods=4, freq="h")
    df = pd.DataFrame({"time": times, "msg": ["foo", "bar", "foo", "baz"]})
    windows = [(times[0], times[1]), (times[2], times[3])]
    ctx = make_context(tables={"tbl": df}, windows=windows)
    res = pr.alarm_overlap(ctx, "tbl", "time", "msg", "foo")
    assert res.value is True
    assert "Other alarms present" in res.evidence

    # threshold not met – set a high threshold to force False
    res_low = pr.alarm_overlap(ctx, "tbl", "time", "msg", "foo", threshold=1.1)
    assert res_low.value is False

    # no other alarms
    df2 = pd.DataFrame({"time": times, "msg": ["foo", "foo", "foo", "foo"]})
    ctx2 = make_context(tables={"tbl": df2}, windows=windows)
    res2 = pr.alarm_overlap(ctx2, "tbl", "time", "msg", "foo")
    assert "Other alarms present" not in res2.evidence


# --------------------------------------------------------------------------- entity_event_precedes
def test_entity_event_precedes_branches():
    ctx = make_context()
    res = pr.entity_event_precedes(ctx, "tbl", "time", "entity", "msg", "foo")
    assert res.value is None

    symptom_times = pd.date_range("2023-01-10", periods=2, freq="h")
    symptom_rows = pd.DataFrame(
        {"time": symptom_times, "entity": ["e1", "e2"], "_in_window": [True, True]}
    )
    event_df = pd.DataFrame(
        {
            "time": [
                symptom_times[0] - pd.Timedelta(hours=1),
                symptom_times[1] + pd.Timedelta(hours=1),
            ],
            "entity": ["e1", "e2"],
            "msg": ["foo", "foo"],
        }
    )
    ctx = make_context(
        tables={"tbl": event_df},
        symptom_rows=symptom_rows,
        entity_col="entity",
        affected=["e1", "e2"],
        inventory=pd.DataFrame({"entity": ["e1", "e2"]}),
        inv_key="entity",
    )
    res = pr.entity_event_precedes(ctx, "tbl", "time", "entity", "msg", "foo")
    assert res.value is True
    assert res.details["base"] == 1.0

    # inventory None path
    ctx_no_inv = make_context(
        tables={"tbl": event_df},
        symptom_rows=symptom_rows,
        entity_col="entity",
        affected=["e1", "e2"],
        inventory=None,
        inv_key=None,
    )
    res_no_inv = pr.entity_event_precedes(ctx_no_inv, "tbl", "time", "entity", "msg", "foo")
    assert isinstance(res_no_inv.details["base"], float)


# --------------------------------------------------------------------------- time_of_day_share
def test_time_of_day_share_branches():
    times = pd.date_range("2023-01-01", periods=5, freq="h")
    symptom_rows = pd.DataFrame({"time": times})
    ctx = make_context(symptom_rows=symptom_rows, windows=[(times[0], times[-1])])
    res = pr.time_of_day_share(ctx, [0, 12])
    assert res.value is None

    times = pd.date_range("2023-01-01", periods=12, freq="h")
    symptom_rows = pd.DataFrame({"time": times})
    ctx = make_context(symptom_rows=symptom_rows, windows=[(times[0], times[-1])])
    res = pr.time_of_day_share(ctx, [0, 12])
    assert isinstance(res.value, bool)
    # ensure busiest hours string appears
    assert any("h" in part for part in res.evidence.split())


# --------------------------------------------------------------------------- symptom_value_share
def test_symptom_value_share_branches():
    df = pd.DataFrame({"col": ["a"] * 5, "time": pd.date_range("2023-01-01", periods=5, freq="h")})
    symptom_rows = df.assign(_in_window=True)
    ctx = make_context(symptom_rows=symptom_rows, windows=[(df["time"].iloc[0], df["time"].iloc[-1])])
    res = pr.symptom_value_share(ctx, "col", "a")
    assert res.value is None

    df = pd.DataFrame(
        {
            "col": ["a", "b", "a", "c", "a", "b", "a", "c", "a", "b"],
            "time": pd.date_range("2023-01-01", periods=10, freq="h"),
        }
    )
    symptom_rows = df.assign(_in_window=True)
    ctx = make_context(symptom_rows=symptom_rows, windows=[(df["time"].iloc[0], df["time"].iloc[-1])])
    res = pr.symptom_value_share(ctx, "col", "a")
    assert isinstance(res.value, bool)
    # verify that top values appear in evidence string
    assert "a" in res.evidence and "b" in res.evidence


# --------------------------------------------------------------------------- _robust_shift
def test_robust_shift_branches():
    pre = np.arange(5, dtype=float)
    post = np.arange(5, dtype=float)
    zz, med, lev = pr._robust_shift(pre, post)
    assert np.isnan(zz)

    pre = np.random.normal(0, 1, size=20)
    post = np.random.normal(2, 1, size=20)
    zz, med, lev = pr._robust_shift(pre, post)
    assert isinstance(zz, float)


# --------------------------------------------------------------------------- metric_shift
def test_metric_shift_branches():
    ctx = make_context()
    res = pr.metric_shift(ctx, "tbl", "col")
    assert res.value is None

    times = pd.date_range("2023-01-01", periods=5, freq="h")
    df = pd.DataFrame({"time": times, "col": np.arange(5)})
    ctx = make_context(tables={"tbl": df}, onset=times[2])
    res = pr.metric_shift(ctx, "tbl", "col")
    assert res.value is None  # insufficient samples -> NaN -> None

    times = pd.date_range("2023-01-01", periods=30, freq="h")
    vals = np.concatenate([np.zeros(15), np.full(15, 10)])
    df = pd.DataFrame({"time": times, "col": vals})
    ctx = make_context(tables={"tbl": df}, onset=times[15])
    res = pr.metric_shift(ctx, "tbl", "col", z=2.0, direction="up")
    assert isinstance(res.value, bool)


# --------------------------------------------------------------------------- dominant_metric
def test_dominant_metric_branches():
    ctx = make_context()
    res = pr.dominant_metric(ctx, "tbl", "svc", "cpu", ["cpu"], time="time")
    assert res.value is None

    times = pd.date_range("2023-01-01", periods=20, freq="h")
    df = pd.DataFrame(
        {
            "time": times,
            "svc_cpu": np.concatenate([np.zeros(10), np.full(10, 5)]),
            "svc_mem": np.concatenate([np.zeros(10), np.full(10, 1)]),
        }
    )
    ctx = make_context(tables={"tbl": df}, onset=times[10])
    res = pr.dominant_metric(ctx, "tbl", "svc", "cpu", ["cpu", "mem"])
    assert res.value is True

    # false case: strongest not the requested kind
    df_false = pd.DataFrame(
        {
            "time": times,
            "svc_cpu": np.full(20, 5),
            "svc_mem": np.full(20, 10),
        }
    )
    ctx_false = make_context(tables={"tbl": df_false}, onset=times[10])
    res_false = pr.dominant_metric(ctx_false, "tbl", "svc", "cpu", ["cpu", "mem"])
    assert res_false.value is None  # max zs < 4 leads to None

    # kind not present in zs
    df3 = pd.DataFrame(
        {
            "time": times,
            "svc_cpu": np.concatenate([np.zeros(10), np.full(10, 5)]),
        }
    )
    ctx3 = make_context(tables={"tbl": df3}, onset=times[10])
    res3 = pr.dominant_metric(ctx3, "tbl", "svc", "mem", ["cpu", "mem"])
    assert res3.value is None


# --------------------------------------------------------------------------- log_error_shift
def test_log_error_shift_branches():
    ctx = make_context()
    res = pr.log_error_shift(ctx, "tbl", "svc")
    assert res.value is None

    df = pd.DataFrame(
        {
            "time": pd.date_range("2023-01-01", periods=5),
            "container_name": ["other"] * 5,
            "message": ["ok"] * 5,
        }
    )
    ctx = make_context(tables={"tbl": df}, onset=pd.Timestamp("2023-01-02"))
    res = pr.log_error_shift(ctx, "tbl", "svc")
    assert res.value is None

    times = pd.date_range("2023-01-01", periods=20, freq="h")
    msgs = ["error"] * 5 + ["ok"] * 5 + ["error"] * 10
    df = pd.DataFrame({"time": times, "container_name": ["svc"] * 20, "message": msgs})
    ctx = make_context(tables={"tbl": df}, onset=times[10])
    res = pr.log_error_shift(ctx, "tbl", "svc", ratio=1.0)
    assert res.value is True

    # false case: not enough post‑onset errors (need >=5)
    msgs2 = ["error"] * 5 + ["ok"] * 15
    df2 = pd.DataFrame({"time": times, "container_name": ["svc"] * 20, "message": msgs2})
    ctx2 = make_context(tables={"tbl": df2}, onset=times[10])
    res2 = pr.log_error_shift(ctx2, "tbl", "svc", ratio=1.0)
    assert res2.value is False


# --------------------------------------------------------------------------- table_flag
def test_table_flag_branches():
    ctx = make_context()
    res = pr.table_flag(ctx, "tbl", "k", "col")
    assert res.value is None

    df = pd.DataFrame({"alarm": ["other"], "col": [1.0]})
    ctx = make_context(tables={"tbl": df})
    res = pr.table_flag(ctx, "tbl", "k", "col")
    assert res.value is None

    df = pd.DataFrame({"alarm": ["k"], "col": [0.5], "n": [3]})
    ctx = make_context(tables={"tbl": df})
    res = pr.table_flag(ctx, "tbl", "k", "col", n_col="n")
    assert res.value is None

    # n_col present but n < 5 -> None
    df_small = pd.DataFrame({"alarm": ["k"], "col": [0.5], "n": [4]})
    ctx = make_context(tables={"tbl": df_small})
    res = pr.table_flag(ctx, "tbl", "k", "col", n_col="n")
    assert res.value is None

    for op, expected in [(">=", True), ("<=", False), (">", True), ("<", False)]:
        df = pd.DataFrame({"alarm": ["k"], "col": [0.6], "n": [10]})
        ctx = make_context(tables={"tbl": df})
        res = pr.table_flag(ctx, "tbl", "k", "col", op=op, threshold=0.5, n_col="n", scale=0.1)
        assert res.value == expected

    # test scaling when n_col omitted (default n=50) and n<20 branch via manual n_col
    df = pd.DataFrame({"alarm": ["k"], "col": [0.6], "n": [12]})
    ctx = make_context(tables={"tbl": df})
    res = pr.table_flag(ctx, "tbl", "k", "col", n_col="n")
    assert res.value is True
    assert res.confidence < 0.95

    df = pd.DataFrame({"alarm": ["k"], "col": [0.9], "n": [30]})
    ctx = make_context(tables={"tbl": df})
    res = pr.table_flag(ctx, "tbl", "k", "col", op=">=", threshold=0.5, n_col="n")
    assert res.value is True
    assert res.confidence >= 0.5
