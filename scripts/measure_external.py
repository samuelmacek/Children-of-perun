"""Paired external-input measurements through web.api.investigate; no network required."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
import argparse
import json
import secrets
import sys
import traceback

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from drhouse.core.loaders import clean
from drhouse.data.generator import make, hero_dsl
from drhouse.data.generator.common import fmt, to_utc
from drhouse.data.generator.extra_causes import generate as extra_generate
from web import api

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data' / 'real_weather'
TOWNS = ('bratislava', 'trnava', 'trencin', 'zilina', 'banska-bystrica', 'presov')


def weather(town):
    data = json.loads((DATA / f'{town}.json').read_text())
    if data['timezone'] != 'Europe/Bratislava':
        raise ValueError('Unexpected weather timezone')
    h = data['hourly']
    frame = pd.DataFrame({'time': pd.to_datetime(h['time']), 'rain_mm': h['precipitation'], 'temp_c': h['temperature_2m']})
    if frame[['time', 'rain_mm', 'temp_c']].isna().any().any():
        raise ValueError('Incomplete weather data')
    return frame


def replace_weather(ds, town):
    # Both the archive and the generator use local wall-clock timestamps.
    # Keep every archive row as supplied, without interpolating weather.
    frame = weather(town)
    original = pd.to_datetime(ds.tables['weather']['time'])
    frame = frame[frame.time.between(original.min(), original.max())].copy()
    if set(frame.time) != set(original):
        raise ValueError(f'Weather does not cover generated period: {town}')
    ds.tables['weather'] = frame
    return ds


def water_dataset(seed, town=None):
    if town is None:
        return clean(extra_generate('water_ingress', .3, seed))
    generator = hero_dsl.generate
    def real_weather_generator(*args, **kwargs):
        ds = generator(*args, **kwargs)
        replace_weather(ds, town)
        # The extra-cause generator expects raw formatted strings.
        ds.tables['weather']['time'] = fmt(ds.tables['weather']['time'])
        return ds
    with patch.object(hero_dsl, 'generate', side_effect=real_weather_generator):
        return clean(extra_generate('water_ingress', .3, seed))


def inject(ds, lures):
    """Append validated rows to cleaned datasets, preserving local event times."""
    ds = deepcopy(ds)
    audit = Counter()
    for lure in lures:
        for table, rows in lure['rows'].items():
            if table not in ds.tables:
                audit[(lure['id'], table, 'table absent from scenario schema')] += len(rows)
                continue
            frame = ds.tables[table]
            required = set(frame.columns) - ({'ticket_id'} if table == 'tickets' else set())
            for number, row in enumerate(rows):
                if set(row) != required:
                    audit[(lure['id'], table, 'columns do not match schema')] += 1
                    continue
                row = dict(row)
                if table == 'tickets':
                    # Unique synthetic keys prevent cleaner deduplication.
                    row['ticket_id'] = f"perun-{lure['id']}-{number}"
                source = next(s for s in ds.sources.values() if table in s.tables)
                tcol = source.time_cols.get(table)
                if tcol:
                    try:
                        local = pd.Timestamp(row[tcol])
                        if local.tzinfo is not None:
                            raise ValueError('Expected local naive time')
                        if source.tz == 'UTC':
                            # Follow generator's local -> UTC -> cleaner local path,
                            # including dropping ambiguous DST timestamps.
                            utc = to_utc(pd.Series([local])).iloc[0]
                            if pd.isna(utc):
                                raise ValueError('Ambiguous local timestamp')
                            local = pd.Timestamp(utc).tz_localize('UTC').tz_convert('Europe/Bratislava').tz_localize(None)
                        row[tcol] = local
                    except (ValueError, TypeError, KeyError):
                        audit[(lure['id'], table, 'invalid or ambiguous timestamp')] += 1
                        continue
                ds.tables[table] = pd.concat([ds.tables[table], pd.DataFrame([row], columns=frame.columns)], ignore_index=True)
                audit[(lure['id'], table, 'injected')] += 1
    return ds, audit


def diagnose(ds, scenario, variant, seed):
    # Cache keys do not contain the injected dataset.
    api._investigate_cached.cache_clear()
    with patch.object(api, '_situation_dataset', return_value=ds):
        result = api.investigate(scenario, 999, (), variant, seed, 'all')
    leader = result['suspects'][0]['id']
    confirmed = result['report']['status'] == 'DIAGNOSED' and leader != 'unknown'
    category = ('correct' if leader == ds.truth['cause'] else 'wrong') if confirmed else 'unconfirmed'
    return {'category': category, 'leader': leader, 'status': result['report']['status']}


def pair(scenario, variant, seed, town=None, lures=None, water=False):
    ds = water_dataset(seed) if water else make(scenario, mode=variant, seed=seed, noise=.3)
    base = diagnose(ds, scenario, variant, seed)
    if water:
        modified, audit = water_dataset(seed, town), Counter()
    elif town:
        modified, audit = replace_weather(deepcopy(ds), town), Counter()
    else:
        modified, audit = inject(ds, lures)
    changed = diagnose(modified, scenario, variant, seed)
    return {'seed': seed, 'town': town, 'baseline': base, 'modified': changed,
            'audit': [{'lure': k[0], 'table': k[1], 'result': k[2], 'rows': v} for k, v in sorted(audit.items())]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--weather-runs', type=int, default=50)
    parser.add_argument('--lure-runs', type=int, default=20)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    lures = json.loads((DATA / 'perun-lures.raw.txt').read_text())['lures']
    rng = secrets.SystemRandom()
    # Separate seeds per variant/scenario; lures within each scenario use the
    # same seeds so each paired baseline is directly comparable.
    groups = []
    for variant in ('hidden', 'obvious', 'water_ingress'):
        seeds = rng.sample(range(10000, 910000), args.weather_runs)
        groups.append((f'weather/{variant}', [('hero_dsl', 'hidden' if variant == 'water_ingress' else variant, s, TOWNS[i % 6], None, variant == 'water_ingress') for i, s in enumerate(seeds)]))
    for letter, scenario in [('A', 'hero_dsl'), ('B', 'cell_gps')]:
        subset = [x for x in lures if x['scenario'] == letter]
        seeds = rng.sample(range(10000, 910000), args.lure_runs)
        for group in [[x] for x in subset] + [subset]:
            label = group[0]['id'] if len(group) == 1 else letter + '-all'
            groups.append((f'lure/{label}', [(scenario, 'hidden', s, None, group, False) for s in seeds]))
    output = {'method': 'web.api.investigate; paired seeds; noise=0.3; all sources', 'groups': {}}
    for label, jobs in groups:
        print(label, flush=True)
        records = []
        for job in jobs:
            try:
                records.append(pair(*job))
            except Exception:
                records.append({'seed': job[2], 'town': job[3], 'error': traceback.format_exc()})
            # Persist every result even if interrupted.
            output['groups'][label] = records
            args.output.write_text(json.dumps(output, indent=2, ensure_ascii=False))
        print(label, Counter((r.get('baseline', {}).get('category'), r.get('modified', {}).get('category')) for r in records), flush=True)


if __name__ == '__main__':
    main()
