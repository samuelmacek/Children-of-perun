"""Analytics workspace payload for one incident.

The workspace answers four questions with the data that has actually been
consulted: what happened and when, who it hit, what coincided with it, and why
the engine believes one cause over another.  Nothing here reads a source that
is disabled or not yet consulted; sections that cannot be built say why.

Counts are descriptive, not causal.  Coincidence in time is explicitly labelled
as coincidence, never as proof of a cause.
"""
from __future__ import annotations

import re
from collections import Counter
from math import isfinite

import pandas as pd

from drhouse.core.openworld import next_question
from web import sk

ATTRIBUTE_INFO = {
    'hero_dsl': [('street', 'Ulica'), ('dslam', 'DSLAM'), ('card', 'Karta'),
                 ('cpe_model', 'Model modemu')],
    'cell_gps': [('site', 'Stanovište'), ('sector', 'Sektor'), ('cell_id', 'Bunka')],
    'churn_sms': [('segment', 'Segment'), ('bill_cycle', 'Fakturačný cyklus'),
                  ('region', 'Región')],
}
CATEGORY = {
    'nms_alarms': 'Alarmy', 'oss_alarms': 'Alarmy',
    'change_log': 'Zmeny',
    'city_works': 'Povolenia a práce', 'permits': 'Povolenia a práce',
    'billing_jobs': 'Fakturácia', 'tariff_notices': 'Oznamy', 'market': 'Trh',
    'weather': 'Počasie', 'sun': 'Slnko',
}
CATEGORY_ORDER = ('Alarmy', 'Zmeny', 'Povolenia a práce', 'Fakturácia', 'Oznamy',
                  'Trh', 'Počasie', 'Slnko', 'Udalosti')
FLAG_TEXT = {
    'not_measurable': 'meranie nebolo dostupné',
    'stale_feed': 'zdroj je zastaraný',
    'duplicate_rows': 'veľa duplicitných riadkov',
    'quality_check_failed': 'kontrola kvality zlyhala',
}
EFFECT_TEXT = {'stable': 'stabilné', 'fragile': 'krehké', 'flip': 'prevráti záver'}
PHASE_TEXT = {
    'INVESTIGATING': 'Prebieha vyšetrovanie',
    'INSUFFICIENT_EVIDENCE': 'Málo dôkazov',
    'INCONCLUSIVE': 'Nejednoznačný záver',
    'PROVISIONAL_DIAGNOSIS': 'Predbežný záver',
    'VERIFIED': 'Overené dostupnými zdrojmi',
}
COUNT_TEXT = {'EXPLAINED': 'Vysvetlené', 'UNEXPLAINED': 'Nevysvetlené',
              'CONTRADICTED': 'Odporujúce', 'UNKNOWN': 'Neznáme'}


def _finite(value, digits=2):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return round(number, digits) if isfinite(number) else None


def _obs_label(obs):
    return sk.QUESTIONS.get(obs, obs)


def _hyp_name(hid, eng):
    return sk.NAMES.get(hid, eng.hyps.get(hid, {}).get('name', hid))


def _table_of(obs, eng, state):
    spec = (getattr(eng, 'obs_defs', {}) or {}).get(obs, {}) or {}
    params = spec.get('params', {}) or {}
    table = params.get('table') or params.get('ref_table')
    if table:
        return table
    primitive = spec.get('primitive')
    if primitive == 'concentration':
        return (getattr(eng, 'case', {}) or {}).get('inventory', {}).get('table')
    if primitive in ('time_of_day_share', 'symptom_value_share'):
        return state.get('symptom_table')
    return None


def _source_gap(state, sources):
    """Explain why a section is empty, naming disabled or unconsulted sources."""
    info = {s['id']: s for s in state['sources']}
    parts = []
    for source in sources:
        row = info.get(source)
        if not row:
            continue
        if not row['enabled']:
            parts.append(f"zdroj „{row['title']}“ je vypnutý")
        elif not row['consulted']:
            parts.append(f"zdroj „{row['title']}“ ešte nebol preverený")
    return '; '.join(parts)


def _timing(state, ds, active):
    records = state['records']
    hourly = []
    if records:
        counts = Counter(record['time'][11:13] for record in records if len(record['time']) >= 13)
        hourly = [{'hour': int(hour), 'count': count} for hour, count in sorted(counts.items())]
    return {
        'onset': state['report'].get('onset'),
        'step': state['step'],
        'max_step': state['max_step'],
        'daily': state['daily'],
        'hourly': hourly,
        'symptom_table': state['symptom_table'],
        'unit': state['unit'],
        'records': len(records),
        'entities': len({record['entity'] for record in records}),
        'control': _control(state, ds, active),
    }


def _control(state, ds, active):
    """Affected entities vs the unaffected control group in the same hours."""
    case = state['case']
    records = state['records']
    inventory = state['inventory']
    key = state['inventory_key']
    if case == 'churn_sms':
        return {'available': False,
                'reason': ('Pri odchodoch zákazníkov neexistuje prirodzená kontrolná '
                           'skupina v tých istých hodinách; porovnanie by nemalo oporu '
                           'v dátach, preto ho nezobrazujeme.'),
                'rows': []}
    if not records or not inventory:
        return {'available': False,
                'reason': 'Chýba zdroj príznakov alebo evidencia entít: ' +
                          (_source_gap(state, ['crm'] if case == 'hero_dsl' else ['kpi'])
                           or 'zdroje ešte neboli preverené') + '.',
                'rows': []}
    affected = {record['entity'] for record in records}
    if case == 'hero_dsl':
        if 'line' not in active:
            return {'available': False,
                    'reason': 'Porovnanie chýba: ' + _source_gap(state, ['line']) + '.',
                    'rows': []}
        frame = ds.tables['line_stats'].copy()
        frame['hour'] = pd.to_datetime(frame['time']).dt.hour
        frame['group'] = frame['line_id'].astype(str).isin(affected)
        means = frame.groupby(['hour', 'group'])['crc_errors'].mean().unstack()
        rows = []
        for hour, row in means.sort_index().iterrows():
            inside, outside = _finite(row.get(True)), _finite(row.get(False))
            if inside is None and outside is None:
                continue
            rows.append({'hour': int(hour), 'affected': inside, 'other': outside})
        return {'available': bool(rows),
                'reason': None if rows else 'V porovnávaných hodinách chýbajú merania.',
                'metric': 'crc_errors', 'metric_label': 'Chyby CRC na meranie',
                'table': 'line_stats', 'rows': rows}
    if 'kpi' not in active:
        return {'available': False,
                'reason': 'Porovnanie chýba: ' + _source_gap(state, ['kpi']) + '.',
                'rows': []}
    frame = ds.tables['kpi'].copy()
    frame['hour'] = pd.to_datetime(frame['time']).dt.hour
    frame['group'] = frame[key].astype(str).isin(affected)
    means = frame.groupby(['hour', 'group'])['drop_rate_pct'].mean().unstack()
    rows = []
    for hour, row in means.sort_index().iterrows():
        inside, outside = _finite(row.get(True)), _finite(row.get(False))
        if inside is None and outside is None:
            continue
        rows.append({'hour': int(hour), 'affected': inside, 'other': outside})
    return {'available': bool(rows),
            'reason': None if rows else 'V porovnávaných hodinách chýbajú merania.',
            'metric': 'drop_rate_pct', 'metric_label': 'Miera prerušených hovorov (%)',
            'table': 'kpi', 'rows': rows}


def _who(state, original):
    case = state['case']
    inventory = state['inventory']
    key = state['inventory_key']
    records = state['records']
    if not inventory:
        spec = (getattr(original, 'case', None) and state.get('inventory_key')) or None
        owners = []
        if case == 'hero_dsl':
            owners = ['crm']
        elif case in ('cell_gps', 'churn_sms'):
            owners = ['kpi' if case == 'cell_gps' else 'crm']
        return {'available': False,
                'reason': 'Rozpad chýba: ' + (_source_gap(state, owners)
                                             or 'evidencia entít nie je dostupná') + '.',
                'attributes': [], 'total_affected': 0, 'population': 0}
    affected = {record['entity'] for record in records}
    total_affected = len(affected)
    population = len(inventory)
    attributes = []
    for attribute, label in ATTRIBUTE_INFO[case]:
        if not inventory or attribute not in inventory[0]:
            continue
        groups = {}
        for row in inventory:
            value = str(row.get(attribute, '') or '')
            if not value:
                continue
            item = groups.setdefault(value, {'total': 0, 'ids': []})
            item['total'] += 1
            item['ids'].append(str(row.get(key, '')))
        rows = []
        for value, item in groups.items():
            hit = sum(1 for member in item['ids'] if member in affected)
            if not hit:
                continue
            share_group = hit / item['total'] if item['total'] else 0.0
            population_share = item['total'] / population if population else 0.0
            rows.append({
                'value': value,
                'affected': hit,
                'group_total': item['total'],
                'share_affected': round(hit / total_affected, 3) if total_affected else 0.0,
                'share_group': round(share_group, 3),
                'population_share': round(population_share, 3),
                'lift': round((hit / total_affected) / population_share, 2) if population_share and total_affected else None,
                'member_ids': item['ids'][:400],
            })
        rows.sort(key=lambda row: (-row['affected'], -row['share_group'], row['value']))
        if rows:
            attributes.append({'id': attribute, 'label': label, 'rows': rows})
    return {'available': bool(attributes), 'attributes': attributes,
            'reason': None if attributes else 'Evidencia neobsahuje rozpadové atribúty.',
            'total_affected': total_affected, 'population': population,
            'key': key}


def _concurrence(state, ds, active):
    rows = []
    for event in state['events']:
        table = event.get('table', '')
        rows.append({'date': event.get('date', ''), 'time': event.get('time', ''),
                     'kind': event.get('kind', ''), 'detail': event.get('detail', ''),
                     'source': event.get('source', ''), 'entity': event.get('entity', ''),
                     'table': table, 'category': CATEGORY.get(table, 'Udalosti')})
    weather_note = None
    if 'env' in active and 'weather' in ds.tables:
        frame = ds.tables['weather'].copy()
        frame['date'] = pd.to_datetime(frame['time']).dt.strftime('%Y-%m-%d')
        daily = frame.groupby('date').agg(rain=('rain_mm', 'mean'), temp=('temp_c', 'mean'))
        rainy = [(day, row) for day, row in daily.iterrows() if float(row['rain']) > 0.05]
        if rainy:
            for day, row in rainy:
                rows.append({'date': str(day), 'time': '', 'kind': 'Počasie',
                             'detail': f"priemer zrážok {float(row['rain']):.1f} mm, "
                                       f"priemer teploty {float(row['temp']):.1f} °C",
                             'source': sk.SOURCES['env'], 'entity': '',
                             'table': 'weather', 'category': 'Počasie'})
        else:
            weather_note = 'V sledovanom období nebol zaznamenaný významný dážď.'
    if 'env' in active and 'sun' in ds.tables:
        for _, row in ds.tables['sun'].iterrows():
            rows.append({'date': str(row['date'])[:10], 'time': '', 'kind': 'Západ slnka',
                         'detail': f"západ {row['sunset']}, východ {row['sunrise']}",
                         'source': sk.SOURCES['env'], 'entity': '',
                         'table': 'sun', 'category': 'Slnko'})
    rows.sort(key=lambda row: (row['date'], CATEGORY_ORDER.index(row['category'])
                               if row['category'] in CATEGORY_ORDER else len(CATEGORY_ORDER),
                               row['kind']))
    missing = _source_gap(state, ['env']) if 'env' not in active else ''
    reason = None
    if not rows and not state['daily']:
        reason = 'Súbeh sa nedá zostaviť: ' + (missing or 'žiadne zdroje udalostí nie sú preverené') + '.'
    return {'available': bool(rows or state['daily']), 'reason': reason,
            'note': 'Súbeh v čase nie je dôkaz príčiny; ukazuje len to, čo sa dialo súčasne.',
            'rows': rows, 'weather_note': weather_note,
            'categories': [name for name in CATEGORY_ORDER
                           if any(row['category'] == name for row in rows)],
            'symptom_daily': state['daily'], 'unit': state['unit']}


def _why(state, eng, inv, active, enabled, matrix):
    measured = inv.measured
    hypotheses = [{'id': hid, 'name': _hyp_name(hid, eng)}
                  for hid in eng.hyps if hid in inv.final.posterior]
    rows = []
    for row in matrix:
        sources = row.get('sources', [])
        untested = row.get('answer') == 'untested'
        if untested and not all(source in active and enabled.get(source, True)
                                for source in sources):
            continue
        measurement = measured.get(row['obs'])
        rows.append({
            'obs': row['obs'],
            'question': _obs_label(row['obs']),
            'evidence': (sk.evidence(row['obs'], measurement)
                         if measurement is not None and measurement.result.value is not None
                         else row.get('evidence', '')),
            'answer': row.get('answer', 'untested'),
            'sources': [sk.SOURCES.get(source, source) for source in sources],
            'table': _table_of(row['obs'], eng, state),
            'cells': {hid: row.get(hid, '·') for hid in eng.hyps if hid in inv.final.posterior},
        })
    coverage = _coverage(state, eng, inv)
    return {
        'leader': {'id': inv.verdict, 'name': _hyp_name(inv.verdict, eng),
                   'score': round(inv.final.posterior.get(inv.verdict, 0) * 100)},
        'scores': state['history'],
        'hypotheses': hypotheses,
        'matrix': rows,
        'coverage': coverage,
        'quality': _quality(state, eng),
        'sensitivity': _sensitivity(state, eng),
        'composite': _composite(state, eng),
        'contradictions': coverage['leader']['contradicted'] if coverage.get('leader') else [],
    }


def _coverage(state, eng, inv):
    raw = state['report'].get('coverage') or {}
    entries = []
    for hid, row in raw.items():
        entries.append({
            'id': hid, 'name': _hyp_name(hid, eng),
            'coverage': _finite(row.get('coverage'), 3),
            'counts': row.get('counts', {}),
            'unexplained': [_coverage_item(obs, eng, state) for obs in row.get('unexplained', [])],
            'contradicted': [_coverage_item(obs, eng, state) for obs in row.get('contradicted', [])],
            'unknown': [_coverage_item(obs, eng, state) for obs in row.get('unknown', [])],
        })
    leader = next((item for item in entries if item['id'] == inv.verdict), None)
    if leader is None and entries:
        leader = entries[0]
    return {'leader': leader, 'hypotheses': entries,
            'unexplained_now': [_coverage_item(obs, eng, state)
                                for obs in (state['report'].get('unexplained') or [])]}


def _coverage_item(obs, eng, state):
    if isinstance(obs, dict):
        oid = obs.get('obs')
        return {'obs': oid, 'label': obs.get('question') or _obs_label(oid),
                'table': _table_of(oid, eng, state)}
    return {'obs': obs, 'label': _obs_label(obs), 'table': _table_of(obs, eng, state)}


def _flag_text(flag):
    head, _, tail = flag.partition(':')
    if head == 'frozen':
        return f'séria zamrzla na hodnote ({tail})'
    if head == 'incomplete':
        return f'neúplný stĺpec ({tail})'
    if head == 'implausible':
        return f'nepravdepodobná hodnota ({tail})'
    return FLAG_TEXT.get(head, flag)


def _quality(state, eng):
    raw = state['report'].get('quality') or {}
    summary = raw.get('summary', {})
    measurements = []
    for rec in raw.get('measurements', []):
        flags = rec.get('flags', [])
        measurements.append({
            'obs': rec.get('obs'),
            'question': _obs_label(rec.get('obs')),
            'sources': [sk.SOURCES.get(source, source) for source in rec.get('sources', [])],
            'provenance': [f"{sk.SOURCES.get(source, source)} ({source})"
                           for source in rec.get('sources', [])],
            'flags': flags,
            'flag_text': [_flag_text(flag) for flag in flags],
            'factor': rec.get('factor'),
            'reliability': rec.get('reliability'),
            'table': rec.get('table'),
        })
    sizes = Counter(rec.get('group') for rec in raw.get('measurements', []))
    largest = max(sizes.values()) if sizes else 0
    dependency = (f"Merania sú v {summary.get('group_count', 0)} skupinách podľa zdrojovej "
                  f'udalosti; najviac {largest} meraní v jednej skupine.')
    if largest <= 1:
        dependency += ' V tejto situácii je v každej skupine najviac jedno meranie, takže tlmenie závislých dôkazov sa neuplatňuje.'
    return {
        'summary': summary,
        'measurements': measurements,
        'dependency_note': dependency,
    }


def _sensitivity(state, eng):
    raw = state['report'].get('sensitivity') or {}
    groups = []
    for row in raw.get('groups', []):
        observation_ids = list(row.get('observations', []))
        groups.append({
            'group': row.get('group'),
            'label': _obs_label(row.get('group')),
            'effect': EFFECT_TEXT.get(row.get('effect'), row.get('effect')),
            'leader_without': _finite(row.get('leader_without'), 3),
            'drop': _finite(row.get('drop'), 3),
            'flip': bool(row.get('flip')),
            'new_leader': (_hyp_name(row['new_leader'], eng)
                           if row.get('new_leader') else None),
            'observations': [_obs_label(obs) for obs in observation_ids],
            'observation_ids': observation_ids,
            'table': _table_of(observation_ids[0], eng, state) if observation_ids else None,
        })
    groups.sort(key=lambda row: (not row['flip'], -(row['drop'] or 0)))
    return {'leader': _hyp_name(raw.get('leader'), eng) if raw.get('leader') else None,
            'fragile': bool(raw.get('fragile')), 'groups': groups,
            'summary': raw.get('summary'),
            'explanation': ('Krehké: vynechanie jednej skupiny by zmenilo vedúci záver.'
                            if raw.get('fragile') else
                            'Stabilné: žiadna jedna skupina sama neprevráti vedúci záver.')}


def _composite(state, eng):
    raw = state['report'].get('composite') or {}
    single = raw.get('single')
    if single:
        single = {**single, 'name': _hyp_name(single.get('cause'), eng)}
    best = raw.get('best_composite')
    if best:
        best = {**best,
                'causes': [_hyp_name(cause, eng) for cause in best.get('causes', [])],
                'unexplained': [_obs_label(obs) for obs in best.get('unexplained', [])]}
    return {'single': single, 'best_composite': best,
            'claimable': bool(raw.get('claimable')),
            'ambiguous': bool(raw.get('ambiguous')),
            'reason': raw.get('reason')}


def analytics_view(*, state, eng, inv, ds, original, active, enabled, matrix):
    """Build the analytics payload from the already source-gated state."""
    report = state['report']
    phase = report.get('phase')
    status = {'status': report.get('status'), 'missing_data': report.get('missing_data') or []}
    local_next = sk.next_action(next_question(status, phase) if phase else None)
    decision = state.get('decision') or {}
    scenarios = []
    for row in (decision.get('overturn') or {}).get('scenarios', []):
        scenarios.append({**row, 'table': _table_of(row.get('obs'), eng, state)})
    decision = {**decision,
                'overturn': {**(decision.get('overturn') or {}), 'scenarios': scenarios}}
    return {
        'title': state.get('title'),
        'case': state['case'],
        'step': state['step'], 'max_step': state['max_step'],
        'phase': phase, 'phase_label': PHASE_TEXT.get(phase, phase),
        'next_action': local_next,
        'timing': _timing(state, ds, active),
        'who': _who(state, original),
        'concurrence': _concurrence(state, ds, active),
        'why': _why(state, eng, inv, active, enabled, matrix),
        'next': {'decision': decision, 'phase': phase,
                 'phase_label': PHASE_TEXT.get(phase, phase),
                 'next_action': local_next,
                 'status': report.get('status'),
                 'status_reasons': report.get('status_reasons', [])},
        'notes': {'coincidence': 'Súbeh nie je dôkaz príčiny.',
                  'quality': 'Kvalita a závislosť dôkazov ovplyvňujú váhu, nie smer záveru.',
                  'sample': 'Všetky situácie a hodnoty sú ukážkové.'},
    }


def analytics_markdown(state):
    """Downloadable analytical report; mirrors the on-screen sections."""
    data = state.get('analytics') or {}
    title = state.get('title') or 'Analýza incidentu'
    lines = [f'# Analytická správa – {title}', '',
             f"Krok {state.get('step', 0)} z {state.get('max_step', 0)}. "
             'Všetky situácie a hodnoty sú ukážkové.', '']
    timing = data.get('timing') or {}
    lines += ['## Čo sa stalo a kedy',
              f"Začiatok: {timing.get('onset') or 'neurčený'}.",
              f"Záznamy príznaku: {timing.get('records', 0)} ({timing.get('unit', '')}); "
              f"dotknuté entity: {timing.get('entities', 0)}."]
    control = timing.get('control') or {}
    if control.get('available'):
        lines.append(f"Kontrolná skupina v tých istých hodinách: {control.get('metric_label')}.")
    else:
        lines.append('Kontrolná skupina: ' + (control.get('reason') or 'nedostupná.'))
    who = data.get('who') or {}
    lines += ['', '## Koho to zasiahlo']
    if who.get('available'):
        for attribute in who.get('attributes', []):
            lines.append(f"### {attribute['label']}")
            for row in attribute.get('rows', [])[:10]:
                lines.append(f"- {row['value']}: {row['affected']} z {row['group_total']} "
                             f"({row['share_group'] * 100:.0f} %), podiel na dotknutých "
                             f"{row['share_affected'] * 100:.0f} %, populácia "
                             f"{row['population_share'] * 100:.0f} %.")
    else:
        lines.append(who.get('reason') or 'Rozpad nie je dostupný.')
    conc = data.get('concurrence') or {}
    lines += ['', '## Súbeh udalostí', conc.get('note') or '']
    if conc.get('rows'):
        for row in conc['rows'][:40]:
            lines.append(f"- {row['date']} · {row['category']} · {row['kind']}"
                         + (f" ({row['detail']})" if row.get('detail') else ''))
    else:
        lines.append(conc.get('reason') or 'Súbeh nie je dostupný.')
    why = data.get('why') or {}
    lines += ['', '## Prečo']
    leader = why.get('leader') or {}
    lines.append(f"Vedúca hypotéza: {leader.get('name')} ({leader.get('score')} %).")
    if why.get('matrix'):
        lines.append('Matica hypotéza × meranie:')
        for row in why['matrix']:
            marks = ', '.join(f"{item['name']}: {row['cells'].get(item['id'], '·')}"
                              for item in why.get('hypotheses', []))
            lines.append(f"- {row['question']} ({'áno' if row['answer'] == 'YES' else 'nie' if row['answer'] == 'NO' else 'nezistené'}): {marks}")
    coverage = (why.get('coverage') or {}).get('leader')
    if coverage:
        lines.append(f"Pokrytie vedúcej príčiny: {coverage['coverage'] * 100:.0f} %.")
        if coverage.get('unexplained'):
            lines.append('Nevysvetlené: ' + ', '.join(x['label'] for x in coverage['unexplained']) + '.')
        if coverage.get('contradicted'):
            lines.append('Odporujúce: ' + ', '.join(x['label'] for x in coverage['contradicted']) + '.')
    sensitivity = why.get('sensitivity') or {}
    if sensitivity.get('groups'):
        lines.append('Citlivosť: ' + (sensitivity.get('explanation') or ''))
    try:
        from web.topology import route_view
        route = route_view(state, identifier=state.get('id'))
        lines += ['', '## Trasa spojenia (ukážková)',
                  'Ukážková trasa, nie skutočná sieť operátora. Polohy, topológia aj výseče sú ilustračné.']
        if route.get('cause'):
            lines.append(('Miesto príčiny: ' if route.get('cause_confirmed') else 'Podozrivé, nepotvrdené: ')
                         + route['cause']['name'] + '.')
        if route.get('impact'):
            impact = route['impact']
            lines.append(f"Dotknuté: {impact.get('affected', 0)} {impact.get('unit') or 'prvkov'}; "
                         f"mesto {impact.get('place')}.")
    except Exception:
        pass
    nxt = data.get('next') or {}
    lines += ['', '## Čo ďalej',              f"Fáza: {nxt.get('phase_label')}.",
              f"Odporúčanie: {nxt.get('next_action')}."]
    decision = nxt.get('decision') or {}
    for row in (decision.get('overturn') or {}).get('scenarios', []):
        if row.get('flips'):
            lines.append(f"- Záver by zmenilo: {row.get('question')} → {row.get('new_leader_name')}.")
    action = decision.get('action')
    if action:
        recommendation = {'act': 'opraviť', 'verify': 'najprv overiť'}.get(
            action.get('recommendation'), action.get('recommendation'))
        reason = {'cheaper': 'oprava je lacnejšia než čakanie',
                  'not_confirmed': 'záver ešte nie je potvrdený'}.get(
                      action.get('reason'), action.get('reason'))
        lines.append(f'Opraviť alebo overiť: {recommendation} ({reason}), '
                     f"pravdepodobnosť {action.get('probability'):.0%}.")
    return '\n'.join(line for line in lines if line is not None) + '\n'
