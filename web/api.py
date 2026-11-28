"""Small, read-only adapter between the investigation engine and the workbench."""
from __future__ import annotations

from copy import copy
from functools import lru_cache
import pandas as pd

from drhouse.core.engine import Engine, Investigation
from drhouse.core.report import build_report, evidence_matrix
from drhouse.data.generator import GENERATORS, SCENARIO_TITLES, make


@lru_cache(maxsize=12)
def dataset(case, variant, seed):
    return make(case, mode=variant, seed=seed)


def investigate(case='hero_dsl', step=0, disabled=(), variant='hidden', seed=0):
    if case not in GENERATORS:
        raise ValueError('Unknown case')
    if variant not in ('hidden', 'obvious'):
        raise ValueError('Unknown variant')
    original = dataset(case, variant, int(seed))
    disabled = set(disabled)
    if disabled - set(original.sources):
        raise ValueError('Unknown source')
    ds = copy(original)
    ds.sources = {k: v for k, v in original.sources.items() if k not in disabled}
    ds.tables = dict(original.tables)
    # Context must not infer symptoms from a source that has been switched off.
    from drhouse.core.engine import find_case
    spec = find_case(ds.case)['symptom']
    if spec['source'] in disabled:
        ds.tables[spec['table']] = ds.tables[spec['table']].iloc[0:0].copy()
    eng = Engine(ds)
    full = eng.run()
    n = max(0, min(int(step), len(full.rounds) - 1))
    rounds = full.rounds[:n + 1]
    measured_ids = {o for r in rounds for o in r.new_obs}
    inv = Investigation(full.case_id, full.case, full.ctx,
                        {k: v for k, v in full.measured.items() if k in measured_ids}, rounds)
    rep = build_report(eng, inv)
    active = set(inv.final.sources)
    matrix = evidence_matrix(eng, inv)
    suspects = []
    for h, score in sorted(inv.final.posterior.items(), key=lambda x: -x[1]):
        evidence = {'fits': [], 'does_not_fit': [], 'unknown': []}
        for row in matrix:
            marker = row[h]
            bucket = 'fits' if marker == '✅' else 'does_not_fit' if marker == '❌' else 'unknown' if marker == '∅' else None
            if bucket:
                evidence[bucket].append(row['evidence'] or row['question'])
        suspects.append({'id': h, 'name': eng.hyps[h]['name'], 'score': round(score * 100), **evidence})
    # Only source-owned rows already consulted may leave the adapter.
    invspec = eng.case.get('inventory', {})
    invtable = invspec.get('table')
    owner = original.source_of(invtable) if invtable else None
    inventory = []
    if owner and owner.name in active:
        inventory = ds.tables[invtable].fillna('').astype(str).to_dict('records')
    symptom = eng.ctx.symptom_rows if spec['source'] in active else ds.tables[spec['table']].iloc[0:0]
    daily = []
    if not symptom.empty:
        counts = symptom.groupby(symptom[spec['time']].dt.strftime('%Y-%m-%d')).size()
        daily = [{'date': str(k), 'count': int(v)} for k, v in counts.items()]
    events = []
    for table, cfg in ds.meta.get('timeline', {}).items():
        src = original.source_of(table)
        if not src or src.name not in active or table == spec['table']:
            continue
        for _, row in ds.tables[table].head(500).iterrows():
            time = row.get(cfg['time'])
            if pd.isna(time):
                continue
            kind = cfg.get('kind', table)
            events.append({'date': str(time)[:10], 'entity': str(row.get(cfg.get('entity', ''), '')), 'kind': str(row.get(kind, kind)), 'detail': ' | '.join(str(row.get(c, '')) for c in cfg.get('detail', [])), 'source': src.title})
    # Symptom records are provided for entity-specific history, not hidden sources.
    records = []
    if not symptom.empty:
        records = [{'date': str(row[spec['time']])[:10], 'entity': str(row[spec['entity']]),
                    'detail': ' · '.join(f'{col}: {row[col]}' for col in symptom.columns
                                         if col not in (spec['time'], spec['entity'], '_in_window') and pd.notna(row[col]))}
                   for _, row in symptom.iterrows()]
    return {'case': case, 'title': SCENARIO_TITLES[case], 'step': n, 'max_step': len(full.rounds)-1,
            'next_source': original.sources[inv.final.next_source].title if inv.final.next_source else None,
            'sources': [{'id': k, 'title': v.title, 'enabled': k not in disabled, 'consulted': k in active} for k, v in original.sources.items()],
            'report': {k: rep[k] for k in ('status','status_reasons','missing_data','verdict_name','confidence','onset','rejected')},
            'action': rep['action'] if rep['status'] == 'DIAGNOSED' else None,
            'suspects': suspects, 'inventory': inventory, 'inventory_key': invspec.get('key'),
            'daily': daily, 'records': records, 'events': events}


def markdown(data):
    r = data['report']
    lines = ['# Dr. House investigation', '', data['title'], '']
    lines += [('The cause is ' if r['status'] == 'DIAGNOSED' else 'Not proven yet. Leading suspect: ') + r['verdict_name'] + '.', '']
    lines += ['## Evidence'] + ['- ' + x for x in data['suspects'][0]['fits']] + ['', '## Status'] + ['- ' + x for x in r['status_reasons']]
    if r['status'] == 'DIAGNOSED':
        lines += ['', '## Work order', data['action']]
    else:
        lines += ['', '## Data to collect'] + (['- ' + x['title'] + ': ' + x['why'] for x in r['missing_data']] or ['- No specific source identified; review the untested observations and status reasons.'])
    return '\n'.join(lines) + '\n'
