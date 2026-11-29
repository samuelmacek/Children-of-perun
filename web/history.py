"""Invented local history, isolated from the diagnostic engine."""
from collections import Counter
from datetime import timedelta
import hashlib
import random

from web import sk
from web.api import SITUATIONS, dataset, dataset_symptom_rows, inventory_spec, symptom_spec
from drhouse.core.engine import find_case

LABEL = 'Ukážková história (vymyslené dáta)'
ATTRS = {'hero_dsl': ('street', 'card'), 'cell_gps': ('site', 'sector'), 'churn_sms': ('segment',)}
UNITS = {'hero_dsl': 'liniek', 'cell_gps': 'buniek', 'churn_sms': 'zákazníkov'}
PATTERNS = ('ráno', 'cez deň', 'večer', 'v noci')


def incidents(identifier):
    if identifier not in SITUATIONS:
        raise ValueError('Unknown situation')
    _, symptom, case, _, seed, _, _ = SITUATIONS[identifier]
    ds = dataset(case, 'hidden', seed)
    spec, invspec = symptom_spec(ds.case), inventory_spec(ds.case)
    rows = dataset_symptom_rows(ds)
    start = rows[spec['time']].min().to_pydatetime().date()
    inv = ds.tables[invspec['table']].fillna('').astype(str)
    elements = [(attr, value) for attr in ATTRS[case] if attr in inv for value in sorted(inv[attr].unique()) if value]
    hypotheses = find_case(ds.case)['hypotheses']
    causes = sorted(h for h in hypotheses if h != 'unknown')
    rng = random.Random(int(hashlib.sha256((identifier + case).encode('utf-8')).hexdigest(), 16))
    result = []
    offset = rng.randrange(len(causes))
    for i in range(6):
        attr, element = elements[rng.randrange(len(elements))]
        cause = causes[(i + offset) % len(causes)]
        date = start - timedelta(days=30 + i * 110 + rng.randrange(40))
        result.append({'date': date.isoformat(), 'duration': str(2 + rng.randrange(35)) + ' hodín',
                       'affected': max(1, round(len(inv) * (0.08 + rng.random() * 0.65))), 'unit': UNITS[case],
                       'symptom': {'hero_dsl': 'Výpadky internetu', 'cell_gps': 'Zhoršenie mobilnej siete', 'churn_sms': 'Odchod zákazníkov'}[case], 'pattern': PATTERNS[rng.randrange(4)], 'element_type': attr,
                       'element': element, 'cause_id': cause,
                       'cause': sk.NAMES.get(cause, hypotheses[cause]['name']),
                       'action': 'Technici odstránili problém: ' + sk.NAMES.get(cause, hypotheses[cause]['name']) + '.',
                       'resolution': 'Po zásahu sa služba stabilizovala.'})
    # Two near-twins have distinct causes; their resemblance cannot identify a cause.
    for key in ('symptom', 'pattern', 'element_type', 'element', 'affected'):
        result[1][key] = result[0][key]
    return result


def history_view(identifier, state):
    cases = incidents(identifier)
    records, inv = state['records'], state['inventory']
    hours = [int(r['time'][11:13]) for r in records if len(r['time']) >= 13 and r['time'][11:13].isdigit()]
    pattern = Counter(PATTERNS[0 if 5 <= h < 11 else 1 if 11 <= h < 17 else 2 if 17 <= h < 23 else 3] for h in hours).most_common(1)[0][0] if hours else None
    affected = {r['entity'] for r in records}
    members = [r for r in inv if r.get(state['inventory_key']) in affected]
    current_elements = {(attr, r.get(attr)) for attr in ATTRS[state['case']] for r in members if r.get(attr)}
    size = len(affected) / len(inv) if inv and records else None
    month = int(records[0]['date'][5:7]) if records else None
    done = state['step'] >= state['max_step']
    for case in cases:
        comparisons = [('Typ problému', True), ('Čas dňa', case['pattern'] == pattern if pattern else None),
                       ('Spoločný prvok', (case['element_type'], case['element']) in current_elements if members else None),
                       ('Relatívny rozsah', abs(case['affected'] / len(inv) - size) <= .2 if size is not None else None),
                       ('Mesiac', int(case['date'][5:7]) == month if month else None)]
        case['criteria'] = [{'label': k, 'value': 'zatiaľ nevieme' if v is None else 'zhoduje sa' if v else 'nezhoduje sa'} for k, v in comparisons]
        known = [v for _, v in comparisons if v is not None]
        matches = sum(v is True for v in known)
        case['_rank'] = matches / len(known)
        case['similarity'] = 'vysoká' if len(known) >= 4 and matches >= 4 else 'stredná' if len(known) >= 3 and matches >= 2 else 'nízka'
        if not done:
            for key in ('cause_id', 'cause', 'action', 'resolution'):
                case.pop(key)
    cases.sort(key=lambda c: (-c['_rank'], c['date']))
    for case in cases:
        del case['_rank']
    comparison = None
    if done and state['report']['status'] == 'DIAGNOSED':
        comparison = 'Najpodobnejší prípad mal ' + ('rovnakú' if cases[0]['cause'] == state['report']['verdict_name'] else 'odlišnú') + ' príčinu ako súčasný výsledok.'
    return {'label': LABEL, 'cases': cases, 'completed': done, 'comparison': comparison,
            'notice': 'Podobnosť s minulosťou nie je dôkaz príčiny.'}


def history_markdown(identifier, state):
    view = history_view(identifier, state)
    lines = ['## História miesta', '', view['label'], '', view['notice']]
    if view['comparison']:
        lines.append(view['comparison'])
    for item in view['cases'][:3]:
        lines += ['', f"### {item['date']} · {item['similarity']} zhoda",
                  f"{item['symptom']} · {item['pattern']} · {item['affected']} {item['unit']} · {item['duration']} · {item['element']}"]
        lines += ['- ' + row['label'] + ': ' + row['value'] for row in item['criteria']]
        if view['completed']:
            lines += ['Príčina: ' + item['cause'], 'Zásah: ' + item['action'], 'Vyriešenie: ' + item['resolution']]
        else:
            lines.append('príčina sa zobrazí po vyšetrení, aby neovplyvnila úsudok')
    return '\n'.join(lines) + '\n'
