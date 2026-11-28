"""Read-only exploration of source-owned tables."""
from collections import Counter
import re
import pandas as pd
from drhouse.core.engine import find_case
from web.api import SITUATIONS, dataset, investigate_situation


def explore(identifier, step=0, disabled=None, table=None, search='', column='', value='', sort='', direction='', page=0, before=False, scope='', group_column='', group_value=''):
    if identifier not in SITUATIONS:
        raise ValueError('Unknown situation')
    _, _, case, scenario, seed, _, _ = SITUATIONS[identifier]
    ds = dataset(case, 'obvious' if scenario == 'obvious' else 'hidden', seed, 0.9 if scenario == 'noisy' else 0.3)
    state = investigate_situation(identifier, step, disabled)
    active = {s['id'] for s in state['sources'] if s['consulted'] and s['enabled']} if not before else set()
    tables = [{'id': name, 'source': ds.source_of(name).name, 'available': ds.source_of(name).name in active}
              for name in ds.tables if ds.source_of(name)]
    result = {'tables': tables}
    if table is None:
        return result
    entry = next((t for t in tables if t['id'] == table), None)
    if not entry or not entry['available']:
        raise ValueError('Table unavailable')
    frame = ds.tables[table].copy()
    spec = find_case(ds.case)['symptom']
    if scope == 'symptoms':
        if table != spec['table']:
            raise ValueError('Invalid symptom table')
        from drhouse.core.engine import Engine
        from web.api import symptom_rows
        frame = symptom_rows(Engine(ds).ctx).copy()
        if group_column:
            invspec = find_case(ds.case).get('inventory', {})
            inventory = ds.tables[invspec['table']]
            if group_column not in inventory.columns or invspec['key'] not in inventory.columns:
                raise ValueError('Invalid group')
            ids = set(inventory.loc[inventory[group_column].astype(str) == group_value, invspec['key']].astype(str))
            frame = frame[frame[spec['entity']].astype(str).isin(ids)]
    frame = frame.loc[:, [c for c in frame.columns if not str(c).startswith('_')]]
    columns = list(frame.columns)
    if column and column not in columns or sort and sort not in columns:
        raise ValueError('Unknown column')
    frame = frame.fillna('').astype(str)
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
    spec = find_case(ds.case)['symptom']
    key = spec['entity']
    shares = {}
    if key in columns and spec['source'] in active:
        affected = {row['entity'] for row in state['records']}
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
