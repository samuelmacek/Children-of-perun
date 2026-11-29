import json

import pandas as pd

from drhouse.data.generator import make
from scripts import measure_external as m
from web import api


def test_weather_is_archive_values_and_full_period():
    ds = make('hero_dsl', mode='hidden', seed=10001)
    archive = m.weather('trnava')
    m.replace_weather(ds, 'trnava')
    pd.testing.assert_frame_equal(ds.tables['weather'].reset_index(drop=True), archive.reset_index(drop=True))
    assert len(archive) == 45 * 24


def test_lure_schema_timezone_and_skips():
    ds = make('cell_gps', mode='hidden', seed=10002)
    lures = json.loads((m.DATA / 'perun-lures.raw.txt').read_text())['lures']
    lure = next(x for x in lures if x['id'] == 'B1')
    modified, audit = m.inject(ds, [lure])
    assert audit[('B1', 'tickets', 'table absent from scenario schema')] == 2
    assert audit[('B1', 'oss_alarms', 'injected')] == 2
    alarm = modified.tables['oss_alarms'].query("alarm == 'POWER_LOSS'").iloc[-1]
    assert alarm.time == pd.Timestamp('2026-10-18 07:45')
    assert not (ds.tables['oss_alarms'].alarm == 'POWER_LOSS').any()
    bad = {'id': 'bad', 'rows': {'oss_alarms': [{'time': '2026-10-18'}]}}
    _, audit = m.inject(ds, [bad])
    assert audit[('bad', 'oss_alarms', 'columns do not match schema')] == 1


def test_injected_rows_reach_investigation_engine(monkeypatch):
    ds = make('hero_dsl', mode='hidden', seed=10003)
    lure = next(x for x in json.loads((m.DATA / 'perun-lures.raw.txt').read_text())['lures'] if x['id'] == 'A1')
    modified, audit = m.inject(ds, [lure])
    actual_engine = api.Engine
    seen = []
    def recording_engine(dataset, *args, **kwargs):
        seen.append(dataset)
        return actual_engine(dataset, *args, **kwargs)
    monkeypatch.setattr(api, 'Engine', recording_engine)
    result = m.diagnose(modified, 'hero_dsl', 'hidden', 10003)
    assert result['category'] in {'correct', 'unconfirmed', 'wrong'}
    assert seen
    assert (seen[0].tables['nms_alarms'].alarm == 'MEMORY_LEAK').any()
    assert (seen[0].tables['tickets'].ticket_id == 'perun-A1-0').any()
    assert audit[('A1', 'nms_alarms', 'injected')] == 3


def test_water_mechanism_uses_real_rain():
    ds = m.water_dataset(10004, 'presov')
    pd.testing.assert_frame_equal(ds.tables['weather'], m.weather('presov'))
    stats = ds.tables['line_stats']
    ids = ds.tables['inventory'].query("street == 'Kvetná'").line_id
    rain = ds.tables['weather'].set_index('time').rain_mm.rolling(7, min_periods=1).max()
    affected = stats[stats.line_id.isin(ids) & (stats.time >= pd.Timestamp('2026-10-14'))]
    wet = affected.time.dt.floor('h').map(rain).gt(0)
    assert wet.any() and (~wet).any()
    assert affected.loc[wet, 'crc_errors'].mean() > affected.loc[~wet, 'crc_errors'].mean() + 30


def test_all_lures_reach_engine_input_tables(monkeypatch):
    lures = json.loads((m.DATA / 'perun-lures.raw.txt').read_text())['lures']
    actual_engine = api.Engine
    seen = []
    def recording_engine(dataset, *args, **kwargs):
        seen.append(dataset)
        return actual_engine(dataset, *args, **kwargs)
    monkeypatch.setattr(api, 'Engine', recording_engine)
    for scenario, letter in [('hero_dsl', 'A'), ('cell_gps', 'B')]:
        base = make(scenario, mode='hidden', seed=10005)
        subset = [lure for lure in lures if lure['scenario'] == letter]
        for group in [[lure] for lure in subset] + [subset]:
            modified, audit = m.inject(base, group)
            seen.clear()
            m.diagnose(modified, scenario, 'hidden', 10005)
            assert seen
            for table in modified.tables:
                pd.testing.assert_frame_equal(seen[0].tables[table], modified.tables[table])
            assert sum(audit.values()) == sum(len(rows) for lure in group for rows in lure['rows'].values())
