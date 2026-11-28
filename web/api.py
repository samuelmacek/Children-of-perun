"""Small, read-only adapter between the investigation engine and the workbench."""
from __future__ import annotations

from copy import copy, deepcopy
from functools import lru_cache
import pandas as pd

from drhouse.core.engine import Engine, Investigation
from drhouse.core.report import build_report, evidence_matrix
from drhouse.data.generator import GENERATORS, make
from web import sk
from web.branding import PRODUCT_NAME


UNITS = {'hero_dsl': 'sťažnosti', 'cell_gps': 'hodiny-merania so zhoršením', 'churn_sms': 'odchody'}

def symptom_rows(ctx):
    return ctx.symptom_rows[ctx.symptom_rows['_in_window']]

# Map positions and scenario settings describe synthetic demonstrations.
SITUATIONS = {
    'a7': ('Bratislava', 'Večerné výpadky internetu', 'hero_dsl', 'all', 1, 120, 230),
    'b4': ('Trnava', 'Večerné výpadky internetu', 'hero_dsl', 'obvious', 2, 200, 188),
    'c9': ('Žilina', 'Zhoršenie mobilnej siete', 'cell_gps', 'all', 3, 345, 100),
    'd2': ('Banská Bystrica', 'Zhoršenie mobilnej siete', 'cell_gps', 'obvious', 4, 418, 200),
    'e8': ('Nitra', 'Odchod zákazníkov', 'churn_sms', 'all', 5, 260, 258),
    'f3': ('Košice', 'Odchod zákazníkov', 'churn_sms', 'obvious', 6, 700, 230),
    'g6': ('Prešov', 'Večerné výpadky internetu', 'hero_dsl', 'all', 7, 690, 155),
    'h1': ('Trenčín', 'Zhoršenie mobilnej siete', 'cell_gps', 'noisy', 8, 250, 115),
    'j5': ('Poprad', 'Odchod zákazníkov', 'churn_sms', 'unknown', 9, 520, 140),
}

def symptom_spec(case):
    from drhouse.core.engine import find_case
    return find_case(case)['symptom']


def inventory_spec(case):
    from drhouse.core.engine import find_case
    return find_case(case).get('inventory', {})


def dataset_symptom_rows(ds):
    return symptom_rows(Engine(ds).ctx)


def situation_list():
    # Only the initial symptom table is used: no diagnoses or investigation outcomes.
    from drhouse.core.engine import find_case
    items = []
    for identifier, (city, symptom, case, scenario, seed, x, y) in SITUATIONS.items():
        ds = dataset(case, 'obvious' if scenario == 'obvious' else 'hidden', seed,
                     0.9 if scenario == 'noisy' else 0.3)
        spec = find_case(ds.case)['symptom']
        rows = symptom_rows(Engine(ds).ctx)
        counts = rows.groupby(rows[spec['time']].dt.strftime('%Y-%m-%d')).size()
        items.append({'id': identifier, 'city': city, 'symptom': symptom, 'x': x, 'y': y,
                      'type': {'hero_dsl': 'internet', 'cell_gps': 'mobil', 'churn_sms': 'zakaznici'}[case],
                      'affected_unit': {'hero_dsl': 'line', 'cell_gps': 'cell', 'churn_sms': 'customer'}[case],
                      'unit': UNITS[case], 'records': len(rows), 'affected': int(rows[spec['entity']].nunique()),
                      'daily': [{'date': str(day), 'count': int(count)} for day, count in counts.items()]})
    return items

def investigate_situation(identifier, step=0, disabled=None):
    if identifier not in SITUATIONS:
        raise ValueError('Unknown situation')
    city, symptom, case, scenario, seed, _, _ = SITUATIONS[identifier]
    if disabled is None:
        disabled = ('city',) if identifier == 'g6' else ()
    result = investigate(case, step, disabled, seed=seed, situation=scenario)
    result['title'] = city + ' · ' + symptom
    return result


@lru_cache(maxsize=12)
def dataset(case, variant, seed, noise=0.3):
    return make(case, mode=variant, seed=seed, noise=noise)


def investigate(case='hero_dsl', step=0, disabled=(), variant='hidden', seed=0, situation='all'):
    # Cache immutable keys and return a private copy to callers.
    return deepcopy(_investigate_cached(case, int(step), tuple(sorted(set(disabled))), variant, int(seed), situation))


@lru_cache(maxsize=512)
def _investigate_cached(case, step, disabled, variant, seed, situation):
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
                obs = row['obs']
                text = sk.evidence(obs, inv.measured.get(obs)) if obs in sk.QUESTIONS else row['evidence'] or row['question']
                evidence[bucket].append(text)
        suspects.append({'id': h, 'name': sk.NAMES.get(h, eng.hyps[h]['name']), 'score': round(score * 100), **evidence})
    # Only source-owned rows already consulted may leave the adapter.
    invspec = eng.case.get('inventory', {})
    invtable = invspec.get('table')
    owner = original.source_of(invtable) if invtable else None
    inventory = []
    if owner and owner.name in active:
        inventory = ds.tables[invtable].fillna('').astype(str).to_dict('records')
    symptom = symptom_rows(eng.ctx) if spec['source'] in active else ds.tables[spec['table']].iloc[0:0]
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
        records = [{'date': str(row[spec['time']])[:10], 'time': str(row[spec['time']]), 'entity': str(row[spec['entity']]),
                    'detail': ' · '.join(f'{sk.field(col)}: {sk.event(str(row[col]))}' for col in symptom.columns
                                         if col not in (spec['time'], spec['entity'], '_in_window') and pd.notna(row[col]))}
                   for _, row in symptom.iterrows()]
    rep['status_reasons'] = [sk.reason(x) for x in rep['status_reasons']]
    rep['missing_data'] = [{'source': x['source'], 'title': sk.SOURCES[x['source']], 'why': sk.reason(x['why'])} for x in rep['missing_data']]
    rep['verdict_name'] = sk.NAMES.get(inv.verdict, rep['verdict_name'])
    # Compare each measured fact with the posterior-weighted rival mixture.
    support = []
    for obs, measured in inv.measured.items():
        if measured.result.value is None:
            continue
        llr = eng.log_lr(inv.verdict, measured, inv.final.posterior)
        if llr > 0:
            support.append({'obs': obs, 'text': sk.evidence(obs, measured), 'llr': llr,
                            'against_rivals': not measured.result.value})
    support.sort(key=lambda item: -item['llr'])
    rejected = []
    for rival in rep['rejected']:
        if not rival['obvious']:
            continue
        facts = []
        for obs, measured in inv.measured.items():
            if measured.result.value is not None and eng.likelihood(rival['id'], measured) < 0.4 and eng.likelihood(inv.verdict, measured) > eng.likelihood(rival['id'], measured):
                facts.append(sk.evidence(obs, measured))
        rejected.append({'name': sk.NAMES.get(rival['id'], rival.get('name', rival['id'])), 'facts': facts})
    rep['rejected'] = rejected
    rep['support'] = support
    report = {k: rep[k] for k in ('status','status_reasons','missing_data','verdict_name','confidence','onset','rejected','support')}
    if second := rep.get('second_cause'):
        second = {**second, 'name': sk.NAMES.get(second['id'], second['name'])}
        for key in ('leader_evidence', 'second_evidence'):
            second[key] = [
                {**item, 'question': sk.QUESTIONS[item['obs']],
                 'evidence': sk.evidence(item['obs'], inv.measured[item['obs']])}
                if item['obs'] in sk.QUESTIONS else item
                for item in second[key]
            ]
        report['second_cause'] = second
    series = []
    measurement = inv.measured.get('onset_sunset')
    if measurement and set(measurement.sources) <= active:
        values = measurement.result.details.get('series', {})
        series = [{'date': d, 'onset': float(o), 'sunset': float(s)}
                  for d, o, s in zip(values.get('date', []), values.get('onset', []), values.get('m', []))]
    sunsets = []
    if case == 'hero_dsl' and {'line', 'env'} <= active:
        for _, row in ds.tables['sun'].iterrows():
            hour, minute = str(row['sunset']).split(':')
            sunsets.append({'date': str(row['date'])[:10], 'sunset': int(hour) * 60 + int(minute)})
    # Aggregate only tables whose owners have been consulted. Values retain their
    # table and date so the UI can open the corresponding source records.
    chart_series = []
    affected = set(symptom[spec['entity']].astype(str)) if not symptom.empty else set()
    def daily_mean(table, value, group=None):
        frame = ds.tables[table].copy()
        frame['date'] = pd.to_datetime(frame['time']).dt.strftime('%Y-%m-%d')
        if group:
            frame['group'] = frame[group].astype(str).isin(affected).map({True: 'Dotknuté', False: 'Ostatné'})
        else:
            frame['group'] = 'Všetky'
        return [{'date': str(day), 'group': str(g), 'value': float(v)}
                for (day, g), v in frame.groupby(['date', 'group'])[value].mean().items()]
    if case == 'hero_dsl' and {'line', spec['source']} <= active and affected:
        chart_series.append({'id': 'crc', 'table': 'line_stats', 'rows': daily_mean('line_stats', 'crc_errors', 'line_id')})
    if case == 'hero_dsl' and 'nms' in active:
        chart_series.append({'id': 'uplink', 'table': 'nms_util', 'rows': daily_mean('nms_util', 'uplink_util_pct')})
    if case == 'cell_gps' and 'kpi' in active:
        frame = ds.tables['kpi']
        values = frame.groupby(frame['time'].dt.hour)['drop_rate_pct'].mean()
        chart_series.append({'id': 'drop', 'table': 'kpi', 'rows': [{'hour': int(h), 'value': float(v)} for h, v in values.items()]})
    if case == 'cell_gps' and 'oss' in active:
        frame = ds.tables['oss_alarms']
        frame = frame[frame['alarm'].str.contains('GPS|SYNC|TIMING', case=False, regex=True)]
        values = frame.groupby(frame['time'].dt.hour).size()
        chart_series.append({'id': 'alarms', 'table': 'oss_alarms', 'rows': [{'hour': int(h), 'value': int(v)} for h, v in values.items()]})
    if case == 'churn_sms':
        for name, source in [('sms_log', 'sms'), ('billing_jobs', 'billing')]:
            if source in active:
                frame = ds.tables[name]
                values = frame.groupby(frame['time'].dt.strftime('%Y-%m-%d')).size()
                chart_series.append({'id': name, 'table': name, 'rows': [{'date': str(day), 'value': int(v)} for day, v in values.items()]})
    history = [{'step': i + 1, 'scores': {h: round(v * 100) for h, v in r.posterior.items()},
                'sources': [sk.SOURCES[s] for s in (r.sources if i == 0 else [r.added_source]) if s],
                'findings': [sk.evidence(o, inv.measured.get(o)) for o in r.new_obs if o in inv.measured]}
               for i, r in enumerate(rounds)]
    return {'history': history, 'sunset_series': series, 'sunsets': sunsets, 'case': case, 'title': sk.TITLES[case], 'step': n, 'max_step': len(full.rounds)-1,
            'next_source': sk.SOURCES[inv.final.next_source] if inv.final.next_source else None,
            'sources': [{'id': k, 'title': sk.SOURCES[k], 'enabled': k not in disabled, 'consulted': k in active} for k, v in original.sources.items()],
            'report': report,
            'action': sk.ACTIONS[inv.verdict] if rep['status'] == 'DIAGNOSED' else None,
            'suspects': suspects, 'inventory': inventory, 'inventory_key': invspec.get('key'),
            'daily': daily, 'records': records, 'events': events, 'chart_series': chart_series, 'unit': UNITS[case],
            'symptom_table': spec['table'], 'symptom_entity': spec['entity'], 'symptom_source': spec['source'],
            'event_tables': [{'table': table, 'source': sk.SOURCES[src.name]} for table in ds.meta.get('timeline', {}) if table != spec['table'] and (src := original.source_of(table)) and src.name in active]}


def markdown(data):
    r = data['report']
    lines = [f'# Vyšetrovanie {PRODUCT_NAME}', '', data['title'], '']
    second = r.get('second_cause')
    if r['status'] == 'MULTIPLE':
        lines += [f"Nepotvrdené. Podozrivé príčiny: {r['verdict_name']} a {second['name']}.", '']
    else:
        lines += [('Príčina: ' if r['status'] == 'DIAGNOSED' else 'Nepotvrdené. Vedúca hypotéza: ') + r['verdict_name'] + '.', '']
    if second:
        lines += [f"## Možná druhá príčina: {second['name']}"] + ['- ' + x['evidence'] for x in second['second_evidence']] + ['']
    lines += ['## Najsilnejšie dôkazy pre vedúcu hypotézu']
    lines += ['- ' + x['text'] + (' Neprítomnosť tohto javu hovorí proti alternatívam.' if x['against_rivals'] else '') for x in r['support']] or ['- Zatiaľ nie je dostupný pozitívny dôkaz.']
    lines += ['', '## Zdanlivo očividné vysvetlenie']
    lines += ['- ' + x['name'] + ': ' + ('; '.join(x['facts']) if x['facts'] else 'Zatiaľ nie je k dispozícii rozlišujúci dôkaz.') for x in r['rejected']] or ['- Žiadna odlišná očividná alternatíva nie je určená.']
    lines += ['', '## Stav'] + ['- ' + x for x in r['status_reasons']]
    lines += ['', '## Čo ešte nevieme'] + (['- ' + x['title'] + ': ' + x['why'] for x in r['missing_data']] or ['- Ďalšie chýbajúce zdroje neboli označené.'])
    lines += ['', f"Záznamy príznaku: {len(data['records'])} ({data['unit']}); dotknuté entity: {len({x['entity'] for x in data['records']})}."]
    if r['status'] == 'DIAGNOSED':
        lines += ['', '## Odporúčaný postup', data['action']]
    else:
        lines += ['', '## Dáta na doplnenie'] + (['- Ďalšie zdroje ešte neboli preverené.'] if data['step'] < data['max_step'] else (['- ' + x['title'] + ': ' + x['why'] for x in r['missing_data']] or ['- Preverte neoverené pozorovania a dôvody stavu.']))
    return '\n'.join(lines) + '\n'
