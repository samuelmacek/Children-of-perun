"""Additive synthetic overlap fixtures; original generators and modes are unchanged."""
from __future__ import annotations
import numpy as np
import pandas as pd
from ...core.events import Dataset, Source
from ...core.loaders import clean
from . import hero_dsl, cell_gps
from .common import START


def make_overlap(scenario, noise=0.3, seed=0):
    rng = np.random.default_rng(seed + 8721)
    if scenario == 'hero_dsl':
        ds = hero_dsl.generate('hidden', noise, seed)
        util = ds.tables['nms_util']
        local = pd.to_datetime(util.time, utc=True).dt.tz_convert('Europe/Bratislava').dt.tz_localize(None)
        hit = (util.dslam == 'DSLAM-A') & (local >= START + pd.Timedelta(days=hero_dsl.ONSET_DAY)) & (local.dt.hour >= 19) & (local.dt.hour < 23)
        util.loc[hit, 'uplink_util_pct'] = rng.uniform(93, 99, hit.sum())
        # Add real congestion complaints across the affected uplink, alongside LED failures.
        inv = ds.tables['inventory']
        lines = inv.loc[inv.dslam == 'DSLAM-A', 'line_id'].to_numpy()
        rows = []
        for d in range(hero_dsl.ONSET_DAY, hero_dsl.DAYS):
            for _ in range(4):
                rows.append((f'OVER-{d}-{len(rows)}', str(START + pd.Timedelta(days=d, hours=float(rng.uniform(19, 23)))), rng.choice(lines), 'pomaly', 'Uplink congestion: slow service'))
        ds.tables['tickets'] = pd.concat([ds.tables['tickets'], pd.DataFrame(rows, columns=ds.tables['tickets'].columns)], ignore_index=True)
        causes = ['rein_led', 'congestion']
    elif scenario == 'cell_gps':
        ds = cell_gps.generate('hidden', noise, seed)
        load = ds.tables['prb_load']
        local = pd.to_datetime(load.time, utc=True).dt.tz_convert('Europe/Bratislava').dt.tz_localize(None)
        hit = (load.cell_id.str.startswith('BA-012')) & (local >= START + pd.Timedelta(days=cell_gps.ONSET_DAY)) & (local.dt.dayofweek < 5) & (local.dt.hour >= 7) & (local.dt.hour < 10)
        load.loc[hit, 'prb_util_pct'] = rng.uniform(95, 99, hit.sum())
        kpi = ds.tables['kpi']
        ts = pd.to_datetime(kpi.time)
        hit = (kpi.cell_id.str.startswith('BA-012')) & (ts >= START + pd.Timedelta(days=cell_gps.ONSET_DAY)) & (ts.dt.dayofweek < 5) & (ts.dt.hour >= 7) & (ts.dt.hour < 10)
        kpi.loc[hit, 'drop_rate_pct'] += rng.uniform(3, 6, hit.sum())
        causes = ['gps_timing', 'commuter_load']
    else:
        raise ValueError(f'Unknown overlap scenario: {scenario}')
    ds.truth = {'causes': causes, 'seed': seed, 'noise': noise, 'mode': 'overlap'}
    return clean(ds)


def make_shared_incidents(seed=0):
    """Two incidents share an actual change/device; third is a time-only control."""
    rng = np.random.default_rng(seed)
    t = START + pd.Timedelta(days=int(rng.integers(1, 10)), hours=9)
    datasets = []
    for i in range(3):
        df = pd.DataFrame([{'change_id': 'CH-42' if i < 2 else 'CH-control',
                            'device_id': 'RTR-7' if i < 2 else 'RTR-control',
                            'change_time': t, 'onset_time': t + pd.Timedelta(hours=i + 1)}])
        datasets.append(Dataset(f'incident-{i}', 'shared_fixture', {'incident_links': df},
                                {'change_records': Source('change_records', 'Change and incident records', ['incident_links'])},
                                truth={'shared': i < 2}))
    return datasets
