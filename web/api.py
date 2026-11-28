"""Small, read-only adapter between the investigation engine and the workbench."""
from __future__ import annotations

from copy import copy, deepcopy
from functools import lru_cache
import pandas as pd

from drhouse.core.engine import Engine, Investigation
from drhouse.core.report import build_report, evidence_matrix
from drhouse.data.generator import GENERATORS, make
from web import sk


@lru_cache(maxsize=12)
def dataset(case, variant, seed, noise=0.3):
    return make(case, mode=variant, seed=seed, noise=noise)


def investigate(case='hero_dsl', step=0, disabled=(), variant='hidden', seed=0, situation='all'):
    if case not in GENERATORS:
        raise ValueError('Unknown case')
    if variant not in ('hidden', 'obvious'):
        raise ValueError('Unknown variant')
    if situation not in ('all', 'obvious', 'missing', 'interrupt', 'unknown', 'noisy'):
        raise ValueError('Unknown situation')
    variant = 'obvious' if situation == 'obvious' else variant
    original = dataset(case, variant, int(seed), 0.9 if situation == 'noisy' else 0.3)
    if situation == 'missing':
        disabled = (*disabled, {'hero_dsl':'line', 'cell_gps':'oss', 'churn_sms':'sms'}[case])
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
    case_spec = None
    if situation == 'unknown':
        case_spec = deepcopy(find_case(ds.case))
        case_spec['hypotheses'].pop(original.truth['cause'], None)
    eng = Engine(ds, case_spec)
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
                evidence[bucket].append(sk.evidence(row['obs'], inv.measured.get(row['obs'])))
        suspects.append({'id': h, 'name': sk.NAMES[h], 'score': round(score * 100), **evidence})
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
            events.append({'date': str(time)[:10], 'entity': str(row.get(cfg.get('entity', ''), '')), 'kind': sk.event(str(row.get(kind, kind))), 'detail': sk.event(' | '.join(str(row.get(c, '')) for c in cfg.get('detail', []))), 'source': sk.SOURCES[src.name]})
    # Symptom records are provided for entity-specific history, not hidden sources.
    records = []
    if not symptom.empty:
        records = [{'date': str(row[spec['time']])[:10], 'entity': str(row[spec['entity']]),
                    'detail': ' · '.join(f'{sk.field(col)}: {sk.event(str(row[col]))}' for col in symptom.columns
                                         if col not in (spec['time'], spec['entity'], '_in_window') and pd.notna(row[col]))}
                   for _, row in symptom.iterrows()]
    rep['status_reasons'] = [sk.reason(x) for x in rep['status_reasons']]
    rep['missing_data'] = [{'source': x['source'], 'title': sk.SOURCES[x['source']], 'why': sk.reason(x['why'])} for x in rep['missing_data']]
    rep['verdict_name'] = sk.NAMES[inv.verdict]
    rep['rejected'] = []
    return {'case': case, 'title': sk.TITLES[case], 'step': n, 'max_step': len(full.rounds)-1,
            'next_source': sk.SOURCES[inv.final.next_source] if inv.final.next_source else None,
            'sources': [{'id': k, 'title': sk.SOURCES[k], 'enabled': k not in disabled, 'consulted': k in active} for k, v in original.sources.items()],
            'report': {k: rep[k] for k in ('status','status_reasons','missing_data','verdict_name','confidence','onset','rejected')},
            'action': sk.ACTIONS[inv.verdict] if rep['status'] == 'DIAGNOSED' else None,
            'suspects': suspects, 'inventory': inventory, 'inventory_key': invspec.get('key'),
            'daily': daily, 'records': records, 'events': events}


def markdown(data):
    r = data['report']
    lines = ['# Vyšetrovanie Dr. House', '', data['title'], '']
    lines += [('Príčina: ' if r['status'] == 'DIAGNOSED' else 'Nepotvrdené. Vedúca hypotéza: ') + r['verdict_name'] + '.', '']
    lines += ['## Dôkazy'] + ['- ' + x for x in data['suspects'][0]['fits']] + ['', '## Stav'] + ['- ' + x for x in r['status_reasons']]
    if r['status'] == 'DIAGNOSED':
        lines += ['', '## Odporúčaný postup', data['action']]
    else:
        lines += ['', '## Dáta na doplnenie'] + (['- ' + x['title'] + ': ' + x['why'] for x in r['missing_data']] or ['- Preverte neoverené pozorovania a dôvody stavu.'])
    return '\n'.join(lines) + '\n'
