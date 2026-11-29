import numpy as np
import pandas as pd
import pytest
from drhouse.data.generator.extra_causes import CAUSES, generate
from drhouse.data.generator.common import START
from drhouse.core.loaders import clean


@pytest.mark.parametrize('cause', CAUSES)
def test_truth_cleaning_and_reproducibility(cause):
    a, b = generate(cause, .3, 123), generate(cause, .3, 123)
    assert a.truth['cause'] == cause
    assert a.truth == b.truth
    for name in a.tables:
        pd.testing.assert_frame_equal(a.tables[name], b.tables[name])
    assert clean(a).case == clean(b).case


def test_wet_fault_tracks_rain_and_card_is_localised():
    ds = generate('water_ingress', .3, 123)
    stats = ds.tables['line_stats'].copy()
    stats['time'] = pd.to_datetime(stats.time)
    stats = stats[(stats.time >= START + pd.Timedelta(days=13)) & stats.line_id.isin(ds.tables['inventory'].query("street == 'Kvetná'").line_id)]
    rain = ds.tables['weather'].set_index(pd.to_datetime(ds.tables['weather'].time)).rain_mm.rolling(7, min_periods=1).max()
    wet = rain.reindex(stats.time.dt.floor('h')).to_numpy() > 0
    assert stats.loc[wet, 'crc_errors'].mean() > 40
    assert stats.loc[~wet, 'crc_errors'].mean() < 4
    ds = generate('card_fault', .3, 123)
    frame = ds.tables['line_stats'].merge(ds.tables['inventory'], on='line_id')
    frame = frame[pd.to_datetime(frame.time) >= START + pd.Timedelta(days=13)]
    card_means = frame.groupby('card').crc_errors.mean().sort_values(ascending=False)
    assert card_means.iloc[0] > 40 and card_means.iloc[1] < 4


def test_radio_fault_is_one_sector():
    ds = generate('hw_fault', .9, 123)
    kpi = ds.tables['kpi']
    means = kpi[pd.to_datetime(kpi.time) >= START + pd.Timedelta(days=15)].groupby('cell_id').drop_rate_pct.mean()
    assert (means[['BA-012-BL8', 'BA-012-BL18']] > 3).all()
    assert means.drop(['BA-012-BL8', 'BA-012-BL18']).max() < 1
    assert 'GPS_SYNC_LOSS' not in set(ds.tables['oss_alarms'].alarm)


def test_measure_uses_app_investigation():
    from scripts.measure_extra_causes import measure
    counts, leaders, reasons = measure('hw_fault', .3, [123])
    assert sum(counts[k] for k in ('confirmed correct', 'confirmed WRONG', 'not confirmed, leader correct', 'not confirmed, leader incorrect')) == 1
    assert sum(leaders.values()) in (0, 1)
