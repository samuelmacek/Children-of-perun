"""Read-only exploration of source-owned tables."""
from collections import Counter
from functools import lru_cache
import re
import pandas as pd
from web.api import SITUATIONS, dataset, investigate_situation, symptom_spec, dataset_symptom_rows, inventory_spec
from web import sk
from web.realtables import real_tables
from drhouse.data.generator import make_raw
from drhouse.core.loaders import clean


def _quality_note(note):
    """Translate the messages emitted by clean, keeping unfamiliar errors visible."""
    patterns = [
        (r"\[(.*?)\] (\d+) duplicate rows removed from '(.*?)'\.", r"Tabuľka \3: odstránené duplicitné riadky: \2"),
        (r"\[(.*?)\] (\d+) missing numeric values in '(.*?)' \(ignored in aggregates\)\.", r"Tabuľka \3: chýbajúce číselné hodnoty: \2, pri agregáciách sa ignorujú"),
        (r"\[(.*?)\] (\d+) rows in '(.*?)' with unparseable time dropped\.", r"Tabuľka \3: odstránené riadky s nečitateľným časom: \2"),
        (r"\[(.*?)\] (\d+) ambiguous timestamps in '(.*?)' dropped\.", r"Tabuľka \3: odstránené nejednoznačné časové údaje: \2"),
        (r"\[(.*?)\] timestamps in '(.*?)' were in (.*?); converted to local time .*", r"Tabuľka \2: časové údaje z \3 prevedené na miestny čas"),
        (r"\[(.*?)\] table '(.*?)' is missing - observations needing it stay untested\.", r"Tabuľka \2 chýba; pozorovania, ktoré ju potrebujú, zostávajú neoverené"),
        (r"\[(.*?)\] error processing table '(.*?)': (.*)", r"Chyba pri spracovaní tabuľky \2: \3"),
    ]
    for pattern, replacement in patterns:
        if re.fullmatch(pattern, note):
            return re.sub(pattern, replacement, note)
    return note


@lru_cache(maxsize=16)
def _cleaning_dataset(case, scenario, seed):
    variant = 'obvious' if scenario == 'obvious' else 'hidden'
    noise = 0.9 if scenario == 'noisy' else 0.3
    raw = make_raw(case, mode=variant, seed=seed, noise=noise)
    raw_counts = {name: len(frame) for name, frame in raw.tables.items()}
    cleaned = clean(raw)
    return raw_counts, cleaned


def _pipeline(case, scenario, seed, state, active):
    raw_counts, cleaned = _cleaning_dataset(case, scenario, seed)
    notes = list(cleaned.quality)
    rows = []
    for name, frame in cleaned.tables.items():
        duplicates = sum(int(m.group(1)) for note in notes
                         if (m := re.search(r"\] (\d+) duplicate rows removed from '" + re.escape(name) + r"'\.", note)))
        rows.append({'id': name, 'source': sk.SOURCES.get(cleaned.source_of(name).name, cleaned.source_of(name).name),
                     'raw': raw_counts[name], 'cleaned': len(frame), 'duplicates': duplicates if cleaned.source_of(name).name in active else None,
                     'missing_numeric': int(frame.select_dtypes('number').isna().sum().sum()) if cleaned.source_of(name).name in active else None})
    records = state['report']['quality']['measurements'] if active else []
    records = [r for r in records if set(r['sources']) <= active]
    observations = [{'id': r['obs'], 'question': sk.QUESTIONS.get(r['obs'], r['obs']),
                     'sources': [sk.SOURCES.get(src, src) for src in r['sources']],
                     'reliability': r['reliability'], 'factor': r['factor'], 'group': r['group'],
                     'unavailable': 'not_measurable' in r['flags']} for r in records]
    visible_titles = {src.title for src in cleaned.sources.values() if src.name in active}
    visible_notes = [n for n in notes if any(n.startswith('[' + title + ']') for title in visible_titles)]
    return {'tables': rows, 'notes': [_quality_note(n) for n in visible_notes], 'observations': observations}

def explore(identifier, step=0, disabled=None, table=None, search='', column='', value='', sort='', direction='', page=0, before=False, scope='', group_column='', group_value=''):
    if identifier not in SITUATIONS:
        raise ValueError('Unknown situation')
    _, _, case, scenario, seed, _, _ = SITUATIONS[identifier]
    ds = dataset(case, 'obvious' if scenario == 'obvious' else 'hidden', seed, 0.9 if scenario == 'noisy' else 0.3)
    state = investigate_situation(identifier, step, disabled)
    active = {s['id'] for s in state['sources'] if s['consulted'] and s['enabled']} if not before else set()
    tables = [{'id': name, 'source': ds.source_of(name).name, 'available': True, 'used': ds.source_of(name).name in active}
              for name in ds.tables if ds.source_of(name)]
    days = sorted({str(t.date()) for t in dataset_symptom_rows(ds)[symptom_spec(ds.case)['time']]})
    result = {'tables': tables, 'pipeline': _pipeline(case, scenario, seed, state, active),
              'real_tables': real_tables(SITUATIONS[identifier][0], days)}
    if table is None:
        return result
    entry = next((t for t in tables if t['id'] == table), None)
    if not entry:
        raise ValueError('Table unavailable')
    frame = ds.tables[table].copy()
    spec = symptom_spec(ds.case)
    if scope == 'symptoms':
        if table != spec['table']:
            raise ValueError('Invalid symptom table')
        frame = dataset_symptom_rows(ds).copy()
        if group_column:
            invspec = inventory_spec(ds.case)
            inventory_owner = ds.source_of(invspec.get('table'))
            inventory = ds.tables[invspec['table']]
            if group_column not in inventory.columns or invspec['key'] not in inventory.columns:
                raise ValueError('Invalid group')
            ids = set(inventory.loc[inventory[group_column].astype(str) == group_value, invspec['key']].astype(str))
            frame = frame[frame[spec['entity']].astype(str).isin(ids)]
    frame = frame.loc[:, [c for c in frame.columns if not str(c).startswith('_')]]
    columns = list(frame.columns)
    if column and column not in columns or sort and sort not in columns:
        raise ValueError('Unknown column')
    frame = frame.astype(object).fillna('').astype(str)
    if search:
        mask = frame.apply(lambda col: col.str.contains(search, case=False, regex=False)).any(axis=1)
        frame = frame[mask]
    # Chip choices describe the search result before applying the selected chip.
    choices = {}
    for c in columns:
        counts = frame[c].value_counts()
        if len(counts) <= 25:
            choices[c] = [{'value': str(v), 'count': int(n)} for v, n in counts.items()]
    if column:
        frame = frame[frame[column] == value]
    total = len(frame)
    time = next((c for c in columns if c in ('time', 'date', 'churn_time')), None)
    daily = []
    if time:
        days = frame[time].str.slice(0, 10).value_counts().sort_index()
        daily = [{'date': str(k), 'count': int(v)} for k, v in days.items() if re.fullmatch(r'\d{4}-\d\d-\d\d', str(k))]
    spec = symptom_spec(ds.case)
    key = spec['entity']
    shares = {}
    if key in columns:
        affected = set(dataset_symptom_rows(ds)[key].astype(str))
        for c in choices:
            if c == key: continue
            group = frame.groupby(c)[key].agg(['size', lambda x: x.isin(affected).sum()])
            shares[c] = [{'value': str(k), 'all': int(row['size']), 'affected': int(row['<lambda_0>'])} for k, row in group.iterrows()]
    if sort:
        frame = frame.sort_values(sort, ascending=direction != 'desc', kind='stable')
    page = max(0, min(int(page), max(0, (total - 1) // 25)))
    result.update(columns=columns, rows=frame.iloc[page*25:(page+1)*25].to_dict('records'), total=total,
                  page=page, daily=daily, choices=choices, shares=shares)
    return result
