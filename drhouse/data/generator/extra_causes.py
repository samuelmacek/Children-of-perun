"""Additional independent physical fault variants; raw datasets like the originals.

Mechanisms specified before measurement:
* A wet street cable joint admits water after rain. Copper insulation degrades
  during rain and for six hours afterwards, raising CRC and lowering SNR on
  lines on that street; complaints arise after wet periods, not at sunset.
* A failing DSLAM line card affects only its ports, continuously after failure;
  CRC, SNR and resyncs worsen on those lines and customers complain over the
  day. An unrelated repaired fan alarm and ordinary evening traffic remain.
* A faulty sector radio affects both bands in one sector of a mobile site,
  continuously after onset; dropped calls rise without PRB saturation. The
  earlier cleared VSWR alarm, software change and crane permit remain as noise.

Base generators provide inventory, normal traffic, distractors and their noise
policies. New symptoms replace the original true-cause symptoms; no knowledge
base probabilities or engine outcomes are used to set their magnitude.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import hero_dsl, cell_gps
from .common import START, fmt

CAUSES = {'water_ingress': 'hero_dsl', 'card_fault': 'hero_dsl', 'hw_fault': 'cell_gps'}


def generate(cause: str, noise: float = 0.3, seed: int = 0):
    if cause not in CAUSES:
        raise ValueError(f'Unknown extra cause: {cause}')
    rng = np.random.default_rng([seed, 731])
    if cause == 'hw_fault':
        ds = cell_gps.generate('hidden', noise, seed)
        kpi = ds.tables['kpi']
        time = pd.to_datetime(kpi.time)
        affected = kpi.cell_id.isin(['BA-012-BL8', 'BA-012-BL18']) & (time >= START + pd.Timedelta(days=cell_gps.ONSET_DAY))
        values = rng.gamma(2, .25, len(kpi))
        values += affected.to_numpy() * rng.uniform(3, 8, len(kpi))
        kpi['drop_rate_pct'] = values.round(2)
        alarms = ds.tables['oss_alarms']
        ds.tables['oss_alarms'] = alarms[alarms.alarm != 'GPS_SYNC_LOSS'].reset_index(drop=True)
        ds.meta['symptom_summary'] = 'Dropped calls on BA-012; the morning rush is an obvious initial suspect.'
        explanation = 'A defective radio in BA-012 sector B causes dropped calls on both bands.'
    else:
        ds = hero_dsl.generate('hidden', noise, seed)
        inv = ds.tables['inventory']
        if cause == 'water_ingress':
            ids = inv.loc[inv.street == hero_dsl.STREETS[0], 'line_id'].to_numpy()
            explanation = 'Rain enters a damaged cable joint on Kvetná; faults persist while it dries.'
        else:
            card = inv.loc[inv.dslam == 'DSLAM-A', 'card'].value_counts().index[0]
            ids = inv.loc[inv.card == card, 'line_id'].to_numpy()
            explanation = f'A defective line card {card} affects its connected lines.'
        stats = ds.tables['line_stats']
        times = pd.to_datetime(stats.time)
        since = times >= START + pd.Timedelta(days=hero_dsl.ONSET_DAY)
        if cause == 'water_ingress':
            weather = ds.tables['weather']
            rain = pd.Series(weather.rain_mm.to_numpy(), index=pd.to_datetime(weather.time))
            wet = rain.rolling(7, min_periods=1).max().reindex(times.dt.floor('h')).to_numpy() > 0
            active = since.to_numpy() & wet
        else:
            active = since.to_numpy()
        affected = stats.line_id.isin(ids).to_numpy() & active
        # Preserve the base frame's missing CRC entries and row loss.
        missing = stats.crc_errors.isna().to_numpy()
        crc = rng.poisson(2, len(stats)) + rng.poisson(55 * affected)
        stats['crc_errors'] = np.where(missing, np.nan, crc)
        stats['snr_db'] = (11 + rng.normal(0, .6, len(stats)) - 6 * affected).round(1)
        stats['resyncs'] = (rng.random(len(stats)) < .002 + .06 * (crc > 40)).astype(int)
        # Keep background non-service tickets and produce ordinary service
        # background at the same rate as the original, including duplicates.
        tickets = []
        weather = ds.tables['weather']
        rain = pd.Series(weather.rain_mm.to_numpy(), index=pd.to_datetime(weather.time))
        wet_hours = rain.rolling(7, min_periods=1).max()
        for day in range(hero_dsl.DAYS):
            date = START + pd.Timedelta(days=day)
            for _ in range(rng.poisson(1 + 4 * noise)):
                cat = str(rng.choice(list(hero_dsl.TICKET_TEXT), p=[.25, .15, .35, .25]))
                tickets.append((date + pd.Timedelta(hours=float(rng.uniform(8, 21))), str(rng.choice(inv.line_id)), cat, str(rng.choice(hero_dsl.TICKET_TEXT[cat]))))
            if day >= hero_dsl.ONSET_DAY:
                hours = np.arange(24) if cause == 'card_fault' else np.array([h for h in range(24) if wet_hours.get(date + pd.Timedelta(hours=h), 0) > 0])
                for _ in range(rng.poisson(6 * len(hours) / 24)):
                    hour = int(rng.choice(hours))
                    cat = str(rng.choice(['vypadok', 'pomaly'], p=[.6, .4]))
                    text = str(rng.choice(['Výpadky pripojenia', 'Modem stráca spojenie'] if cat == 'vypadok' else ['Pomalé pripojenie', 'Internet sa seká']))
                    tickets.append((date + pd.Timedelta(hours=hour, minutes=int(rng.integers(60))), str(rng.choice(ids)), cat, text))
        tk = pd.DataFrame(tickets, columns=['time', 'line_id', 'category', 'text']).sort_values('time').reset_index(drop=True)
        tk.insert(0, 'ticket_id', [f'T{50000+i}' for i in range(len(tk))])
        from .common import duplicate_random
        tk = duplicate_random(tk, .08 * noise, rng)
        tk['time'] = fmt(tk.time)
        ds.tables['tickets'] = tk
        ds.meta['symptom_summary'] = 'Customers report slow or dropped DSL; evening congestion is an obvious initial suspect.'
    ds.truth = {'cause': cause, 'mode': cause, 'noise': noise, 'seed': seed, 'explanation': explanation}
    return ds
