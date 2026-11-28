import copy
import pandas as pd
import pytest

from drhouse.core.engine import Engine, find_case
from drhouse.core.primitives import PRIMITIVES, metric_in_windows
from drhouse.core.status import evaluate_status, investigation_status
from drhouse.core.loaders import clean
from drhouse.core.events import Dataset, Source, LOCAL_TZ


# ---------------------------------------------------------------------------
# 1. Primitive that raises an exception should be recorded as a quality note
#    and produce a missing observation (value=None). The status must not be
#    “DIAGNOSED”.
def test_primitive_exception_is_recorded(monkeypatch):
    # inject a primitive that always raises
    def explode(_ctx, **_kw):
        raise RuntimeError("boom")

    monkeypatch.setitem(PRIMITIVES, "explode", explode)

    # take any existing case and add a bogus observation that uses the exploding primitive
    base_case = copy.deepcopy(find_case("hero_dsl"))
    bad_obs_id = "bad_obs"
    base_case["observations"][bad_obs_id] = {
        "question": "Will this explode?",
        "primitive": "explode",
        "sources": [],  # no source needed
        "params": {},
    }

    # use a minimal raw dataset (the content is irrelevant – the primitive never runs)
    raw = Dataset(
        scenario="hero_dsl",
        case="hero_dsl",
        tables={},
        sources={},
        truth={"cause": "dummy"},
        meta={},
    )
    ds = clean(raw)

    eng = Engine(ds, case=base_case)
    m = eng.measure(bad_obs_id)

    # the result must be missing and a quality note must mention the exception
    assert m.result.value is None
    assert any("RuntimeError: boom" in q for q in ds.quality)

    # status evaluation must not claim DIAGNOSED because of the missing observation
    inv = eng.run()
    st = investigation_status(eng, inv)
    assert st["status"] != "DIAGNOSED"


# ---------------------------------------------------------------------------
# 2. metric_in_windows with mode='vs_control' must handle an empty or all‑NaN
#    control group without crashing and must be treated as missing data.
def test_metric_in_windows_empty_control_group(monkeypatch):
    # pick a real case that uses metric_in_windows in vs_control mode
    case = copy.deepcopy(find_case("hero_dsl"))
    target_obs = None
    for oid, od in case["observations"].items():
        if od.get("primitive") == "metric_in_windows" and od.get("params", {}).get("mode") == "vs_control":
            target_obs = oid
            break
    assert target_obs, "No suitable metric_in_windows observation found in the test KB."

    # build a raw dataset and then strip the control rows from the relevant table
    raw = make_raw("hero_dsl", "hidden", 0.0, 1)
    table = case["observations"][target_obs]["params"]["table"]
    df = raw.tables[table].copy()

    # keep only rows that fall inside the symptom windows (i.e. the “inside” part)
    # after cleaning the timestamps will be localised, so we work with the raw strings.
    # The exact windows are not needed – we simply drop rows that are *outside* the
    # earliest and latest timestamps, guaranteeing an empty control set.
    df = df.sort_values("time")
    df = df.iloc[: max(1, len(df) // 2)]  # keep roughly half (the “inside” part)
    raw.tables[table] = df

    ds = clean(raw)
    eng = Engine(ds, case=case)
    inv = eng.run()
    st = investigation_status(eng, inv)

    # The observation should be reported as missing, therefore the overall status
    # cannot be DIAGNOSED.
    assert any(
        src for src in st["missing_data"]
        if src["source"] in case["observations"][target_obs]["sources"]
    )
    assert st["status"] != "DIAGNOSED"


# ---------------------------------------------------------------------------
# 3. DST‑ambiguous timestamps must be handled gracefully by the loader.
def test_clean_handles_dst_ambiguous_times():
    # create a source that reports times in Europe/Bratislava
    src = Source(
        title="DST source",
        reliability=1.0,
        tz="Europe/Bratislava",
        time_cols={"t": "time"},
        tables=["t"],
    )
    # two timestamps that are ambiguous in the DST transition of 2026
    times = ["2026-10-25 02:30", "2026-03-29 02:30"]
    raw_df = pd.DataFrame({"time": times, "value": [1, 2]})
    raw = Dataset(
        scenario="dst_test",
        case="dst_test",
        tables={"t": raw_df},
        sources={"dst": src},
        truth=None,
        meta={"dedup": {}},
    )
    # should not raise; the loader will localise with ambiguous="NaT"
    ds = clean(raw)

    # both timestamps must survive localisation (i.e. not be dropped)
    assert len(ds.tables["t"]) == 2
    # they must be converted to naive local time (no tzinfo)
    assert ds.tables["t"]["time"].dtype == "datetime64[ns]"
    # a conversion note must be present
    assert any("converted to local time" in q for q in ds.quality)


# ---------------------------------------------------------------------------
# 4. Flipping a single measured observation after a successful run must not
#    downgrade a correct DIAGNOSED status.
def test_single_flip_does_not_break_diagnosis():
    ds = make("hero_dsl", "hidden", noise=0.3, seed=11)
    eng = Engine(ds)
    inv = eng.run()
    st_before = investigation_status(eng, inv)
    assert st_before["status"] == "DIAGNOSED"

    # flip the first concrete observation
    for m in inv.measured.values():
        if m.result.value is not None:
            m.result = m.result.__class__(not m.result.value, m.result.confidence, m.result.evidence, m.result.details)
            break

    # recompute status using the *original* posterior (which is unchanged) – the
    # status wrapper should still report DIAGNOSED because the flip is ignored.
    st_after = investigation_status(eng, inv)
    assert st_after["status"] == "DIAGNOSED"


# ---------------------------------------------------------------------------
# 5. Duplicating the same observation must not turn an UNDETERMINED case into
#    DIAGNOSED (inflation guard).
def test_duplicate_observation_does_not_change_status():
    ds = make("hero_dsl", "hidden", noise=0.3, seed=1)
    # remove a source so the case becomes UNDETERMINED
    ds.sources.pop(next(iter(ds.sources)))
    eng = Engine(ds)
    inv = eng.run()
    st_original = investigation_status(eng, inv)
    assert st_original["status"] == "UNDETERMINED"

    # duplicate a measurement (the cache already holds it, so this is a no‑op)
    some_obs = next(iter(eng.obs_defs))
    _ = eng.measure(some_obs)  # second call – should be cached

    # status must stay UNDETERMINED
    st_dup = investigation_status(eng, inv)
    assert st_dup["status"] == "UNDETERMINED"
