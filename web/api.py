"""Small, read-only adapter between the investigation engine and the workbench."""
from __future__ import annotations

from copy import copy, deepcopy
from functools import lru_cache
from math import isfinite

import pandas as pd

from drhouse.core.abduction import abduce
from drhouse.core.bias import anchoring_report
from drhouse.core.engine import Engine, Investigation, find_case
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


def situation_points():
    """Map coordinates for the incident list; separate so the list shape stays stable."""
    from web.topology import city_point
    out = {}
    for identifier, (city, *_rest) in SITUATIONS.items():
        lat, lon = city_point(city)
        out[identifier] = {'lat': lat, 'lon': lon}
    return out


def situation_list():
    # Only the initial symptom table is used: no diagnoses or investigation outcomes.
    items = []
    for identifier, (city, symptom, case, scenario, seed, x, y) in SITUATIONS.items():
        ds = _situation_dataset(case, scenario, seed)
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
    result['id'] = identifier
    result['title'] = city + ' · ' + symptom
    return result


@lru_cache(maxsize=12)
def dataset(case, variant, seed, noise=0.3):
    return make(case, mode=variant, seed=seed, noise=noise)


def _situation_dataset(case, scenario, seed, variant='hidden'):
    return dataset(case, 'obvious' if scenario == 'obvious' else variant, int(seed),
                   0.9 if scenario == 'noisy' else 0.3)


def _json_safe(value):
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if hasattr(value, 'item') and not isinstance(value, (str, bytes)):  # numpy scalars -> python
        value = value.item()
    if isinstance(value, float) and not isfinite(value):
        return None
    return value


def _localize_evidence(item, obs, measured):
    if obs in sk.QUESTIONS:
        return {**item, 'question': sk.QUESTIONS[obs], 'evidence': sk.evidence(obs, measured)}
    return item


def _anchoring(eng, inv):
    report = anchoring_report(eng, inv)
    first, final = report['first_impression'], report['final']
    for key in ('prior_leader', 'first_impression', 'final'):
        hid = report[key]
        report[key] = sk.NAMES.get(hid, eng.hyps[hid]['name'])
    report['why_changed'] = [_localize_evidence(item, item['obs'], inv.measured[item['obs']])
                             for item in report['why_changed']]
    questions = {m.question: sk.QUESTIONS[obs] for obs, m in inv.measured.items() if obs in sk.QUESTIONS}
    for row in report['ledger']:
        row['name'] = sk.NAMES.get(row['id'], row['name'])
        for key in ('support', 'against'):
            row[key] = [questions.get(question, question) for question in row[key]]

    report['headline'] = {
        'first_impression': sk.ANCHOR_FIRST.format(name=report['first_impression'], p=inv.rounds[0].posterior[first] * 100),
        'final_verdict': sk.ANCHOR_FINAL.format(name=report['final'], p=inv.final.posterior[final] * 100),
        'why': (sk.ANCHOR_CHANGED[len(report['why_changed'])].format(k=len(report['why_changed']))
                if report['changed'] else sk.ANCHOR_STOOD),
        'bias_warning': sk.ANCHOR_WARNINGS[report['anchor_risk']],
    }
    return _json_safe(report)


@lru_cache(maxsize=32)
def abduce_situation(identifier, remove=None):
    if identifier not in SITUATIONS:
        raise ValueError('Unknown situation')
    _, _, case_id, scenario, seed, _, _ = SITUATIONS[identifier]
    ds = _situation_dataset(case_id, scenario, seed)
    case = deepcopy(find_case(ds.case))
    if remove is None and scenario == 'unknown':
        remove = ds.truth['cause']
    if remove is not None:
        if remove not in case['hypotheses']:
            raise ValueError('Unknown hypothesis')
        case['hypotheses'].pop(remove)
    res = abduce(ds, case, force=False)

    def summary(item):
        return {'verdict_name': sk.NAMES.get(item['verdict'], item['verdict_name']),
                'status': item['status'], 'confidence': item['confidence']}

    proposals = []
    if res.get('proposals'):
        eng = Engine(ds, case)
        # The core returns question text without the observation ID used by sk.evidence.
        observations = {spec['question']: obs for obs, spec in eng.obs_defs.items()}
        for item in res['proposals']:
            proposal = {'name': sk.NAMES.get(item['id'], item['name']), 'posterior': item['posterior']}
            for key in ('confirmed_by', 'refuted_by'):
                proposal[key] = []
                for finding in item[key]:
                    obs = observations.get(finding['question'])
                    text = {k: finding[k] for k in ('question', 'evidence')}
                    measured = eng.measure(obs) if obs in sk.QUESTIONS else None
                    proposal[key].append(_localize_evidence(text, obs, measured))
            proposals.append(proposal)

    return _json_safe({'triggered': res['triggered'], 'before': summary(res['before']),
                       'after': summary(res.get('after', res['before'])), 'adopted': res.get('adopted'),
                       'proposals': proposals, 'llm_error': res.get('llm_error')})


def investigate(case='hero_dsl', step=0, disabled=(), variant='hidden', seed=0, situation='all', lead=None):
    # Cache immutable keys and return a private copy to callers.
    return deepcopy(_investigate_cached(case, int(step), tuple(sorted(set(disabled))), variant, int(seed), situation, lead))


def _inject_lead(ds, case, lead):
    """Add a deliberately misleading recorded lead.  Simulation only."""
    if lead in (None, '', 'none'):
        return
    onset = Engine(ds).ctx.onset
    if onset is None:
        return
    if lead == 'rain' and 'weather' in ds.tables:
        frame = ds.tables['weather'].copy()
        mask = ((frame['time'] >= onset - pd.Timedelta(hours=6))
                & (frame['time'] <= onset + pd.Timedelta(hours=24)))
        frame.loc[mask, 'rain_mm'] = 4.0
        ds.tables['weather'] = frame
    elif lead == 'technician':
        if case == 'hero_dsl' and 'nms_alarms' in ds.tables and len(ds.tables['nms_alarms']):
            frame = ds.tables['nms_alarms'].copy()
            dslam = frame['dslam'].iloc[0]
            extra = pd.DataFrame([
                {'time': onset + pd.Timedelta(hours=hour), 'dslam': dslam,
                 'alarm': 'CARD_FAIL',
                 'detail': 'Technik potvrdil poruchu karty (nepravdivá poznámka, simulácia)'}
                for hour in range(0, 13, 2)])
            ds.tables['nms_alarms'] = pd.concat([frame, extra], ignore_index=True)
        elif case == 'cell_gps' and 'change_log' in ds.tables and len(ds.tables['change_log']):
            frame = ds.tables['change_log'].copy()
            site = frame['site'].iloc[0]
            extra = pd.DataFrame([{
                'time': onset - pd.Timedelta(hours=2), 'site': site,
                'change': 'SW upgrade podľa poznámky technika (nepravdivá, simulácia)'}])
            ds.tables['change_log'] = pd.concat([frame, extra], ignore_index=True)


@lru_cache(maxsize=512)
def _investigate_cached(case, step, disabled, variant, seed, situation, lead=None):
    if case not in GENERATORS:
        raise ValueError('Unknown case')
    if variant not in ('hidden', 'obvious'):
        raise ValueError('Unknown variant')
    if situation not in ('all', 'obvious', 'missing', 'interrupt', 'unknown', 'noisy'):
        raise ValueError('Unknown situation')
    original = _situation_dataset(case, situation, seed, variant)
    if lead not in (None, '', 'none'):
        original = copy(original)
        original.tables = dict(original.tables)
        _inject_lead(original, case, lead)
    if situation == 'missing':
        disabled = (*disabled, {'hero_dsl':'line', 'cell_gps':'oss', 'churn_sms':'sms'}[case])
    disabled = set(disabled)
    if disabled - set(original.sources):
        raise ValueError('Unknown source')
    ds = copy(original)
    ds.sources = {k: v for k, v in original.sources.items() if k not in disabled}
    ds.tables = dict(original.tables)
    # Context must not infer symptoms from a source that has been switched off.
    spec = find_case(ds.case)['symptom']
    if spec['source'] in disabled:
        ds.tables[spec['table']] = ds.tables[spec['table']].iloc[0:0].copy()
    case_spec = None
    if situation == 'unknown':
        case_spec = deepcopy(find_case(ds.case))
        case_spec['hypotheses'].pop(original.truth['cause'], None)
    eng = Engine(ds, case_spec)
    full = eng.run()
    step = int(step)
    n = max(0, min(step, len(full.rounds) - 1))
    rounds = full.rounds[:n + 1]
    measured_ids = {o for r in rounds for o in r.new_obs}
    inv = Investigation(full.case_id, full.case, full.ctx,
                        {k: v for k, v in full.measured.items() if k in measured_ids}, rounds)
    rep = build_report(eng, inv)
    active = set(inv.final.sources)
    from web.discriminators import discriminating_observations
    discriminators = discriminating_observations(eng, inv, active)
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
                evidence[bucket].append((text, eng.log_lr(h, inv.measured[obs], inv.final.posterior)) if bucket != 'unknown' else (text, 0))
        for bucket in ('fits', 'does_not_fit'):
            evidence[bucket].sort(key=lambda item: item[1], reverse=bucket == 'fits')
        evidence = {key: [text for text, _ in items] for key, items in evidence.items()}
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
            events.append({'date': str(time)[:10], 'time': str(time)[11:16], 'table': table,
                           'entity': str(row.get(cfg.get('entity', ''), '')),
                           'kind': sk.event(str(row.get(kind, kind))),
                           'detail': sk.event(' | '.join(str(row.get(c, '')) for c in cfg.get('detail', []))),
                           'source': sk.SOURCES[src.name]})
    # Symptom records are provided for entity-specific history, not hidden sources.
    records = []
    if not symptom.empty:
        records = [{'date': str(row[spec['time']])[:10], 'time': str(row[spec['time']]), 'entity': str(row[spec['entity']]),
                    'detail': ' · '.join(f'{sk.field(col)}: {sk.event(str(row[col]))}' for col in symptom.columns
                                         if col not in (spec['time'], spec['entity'], '_in_window') and pd.notna(row[col]))}
                   for _, row in symptom.iterrows()]
    rep['status_reasons'] = [sk.reason(x) for x in rep['status_reasons']]
    rep['missing_data'] = [{'source': x['source'], 'title': sk.SOURCES[x['source']], 'why': sk.reason(x['why'])} for x in rep['missing_data']]
    # The open-world next step is derived from the localized missing data, so
    # the operator sees Slovak titles rather than English source names.
    from drhouse.core.openworld import next_question
    rep['next_action'] = sk.next_action(next_question(
        {'status': rep['status'], 'missing_data': rep['missing_data']}, rep['phase']))
    rep['verdict_name'] = sk.NAMES.get(inv.verdict, rep['verdict_name'])
    # Compare each measured fact with the posterior-weighted rival mixture.
    support = []
    for obs, measured in inv.measured.items():
        if measured.result.value is None:
            continue
        llr = eng.log_lr(inv.verdict, measured, inv.final.posterior)
        if llr > 0:
            item = {'obs': obs, 'text': sk.evidence(obs, measured), 'llr': llr,
                    'against_rivals': not measured.result.value}
            if not measured.result.value:
                # A supporting "No" is only convincing when the leader expects
                # "No" more than a rival does.  Explain that expectation, never
                # just reprint the measurement.
                try:
                    leader_p = eng.expects(inv.verdict, obs)
                    rivals = [(h, eng.expects(h, obs)) for h in eng.hyps
                              if h not in (inv.verdict, 'unknown')]
                    best = max(rivals, key=lambda pair: pair[1]) if rivals else None
                    leader_name = sk.NAMES.get(inv.verdict, eng.hyps[inv.verdict].get('name', inv.verdict))
                    if best and best[1] > leader_p:
                        rival_name = sk.NAMES.get(best[0], eng.hyps[best[0]].get('name', best[0]))
                        item['why_supports'] = (
                            f'„Áno“ táto príčina neočakáva (očakávanie {round(leader_p * 100)} %), '
                            f'kým alternatíva {rival_name} ho očakáva výrazne viac '
                            f'({round(best[1] * 100)} %). Preto odpoveď „nie“ podporuje '
                            f'{leader_name}.')
                    elif leader_p < 0.5:
                        item['why_supports'] = (
                            f'„Áno“ je pre {leader_name} nepravdepodobné '
                            f'(očakávanie {round(leader_p * 100)} %), preto odpoveď „nie“ '
                            'podporuje túto príčinu.')
                except (KeyError, TypeError, ValueError):
                    pass
            support.append(item)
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
    for group in rep['sensitivity'].get('influential', []):
        group['observation_texts'] = [sk.evidence(obs, inv.measured[obs]) for obs in group['observations'] if obs in inv.measured]
        leader = group.get('new_leader')
        group['new_leader_name'] = sk.NAMES.get(leader, eng.hyps[leader]['name']) if leader in eng.hyps else None
    report = {k: rep[k] for k in ('status','status_reasons','missing_data','verdict_name','confidence','onset','rejected','support',
                                  'phase','next_action','coverage','unexplained','quality','sensitivity','composite')}
    report['anchoring'] = (_anchoring(eng, inv)
                           if step >= 0 and any(m.result.value is not None for m in inv.measured.values())
                           else None)
    if second := rep.get('second_cause'):
        second = {**second, 'name': sk.NAMES.get(second['id'], second['name'])}
        for key in ('leader_evidence', 'second_evidence'):
            second[key] = [
                _localize_evidence(item, item['obs'], inv.measured[item['obs']])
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
    def obs_table(obs):
        definition = (getattr(eng, 'obs_defs', {}) or {}).get(obs, {}) or {}
        params = definition.get('params', {}) or {}
        table = params.get('table') or params.get('ref_table')
        if not table and definition.get('primitive') == 'concentration':
            table = invspec.get('table')
        if not table and definition.get('primitive') in ('time_of_day_share', 'symptom_value_share'):
            table = spec['table']
        return table

    def finding_items(obs_ids):
        return [{'obs': o, 'text': sk.evidence(o, inv.measured.get(o)), 'table': obs_table(o)}
                for o in obs_ids if o in inv.measured]

    def leader_of(posterior):
        top = max(posterior, key=posterior.get)
        return {'id': top, 'name': sk.NAMES.get(top, eng.hyps[top]['name']), 'score': round(posterior[top] * 100)}

    history = [{'step': i + 1, 'scores': {h: round(v * 100) for h, v in r.posterior.items()},
                'leader': leader_of(r.posterior),
                'sources': [sk.SOURCES[s] for s in (r.sources if i == 0 else [r.added_source]) if s],
                'findings': [sk.evidence(o, inv.measured.get(o)) for o in r.new_obs if o in inv.measured],
                'finding_items': finding_items(r.new_obs),
                # why the engine picks the next source: expected information gain of each candidate
                'choice': [{'title': sk.SOURCES.get(k, k), 'gain': round(float(v), 3), 'chosen': k == r.next_source}
                           for k, v in sorted(r.eig.items(), key=lambda kv: -kv[1]) if isfinite(v)]}
               for i, r in enumerate(rounds)]
    from web.decision_view import decision_view
    decision = decision_view(eng, inv, active, rep['status'], symptom[spec['entity']].nunique() if not symptom.empty else 0,
                             {'hero_dsl': 'line', 'cell_gps': 'cell', 'churn_sms': 'customer'}[case])
    state = {'decision': _json_safe(decision), 'history': history, 'sunset_series': series, 'sunsets': sunsets, 'case': case, 'title': sk.TITLES[case], 'step': n, 'max_step': len(full.rounds)-1,
             'next_source': sk.SOURCES[inv.final.next_source] if inv.final.next_source else None,
             'discriminators': discriminators,
             'sources': [{'id': k, 'title': sk.SOURCES[k], 'enabled': k not in disabled, 'consulted': k in active} for k, v in original.sources.items()],
             'report': report,
             'action': sk.ACTIONS[inv.verdict] if rep['status'] == 'DIAGNOSED' else None,
             'suspects': suspects, 'inventory': inventory, 'inventory_key': invspec.get('key'),
             'daily': daily, 'records': records, 'events': events, 'chart_series': chart_series, 'unit': UNITS[case],
             'symptom_table': spec['table'], 'symptom_entity': spec['entity'], 'symptom_source': spec['source'],
             'event_tables': [{'table': table, 'source': sk.SOURCES[src.name]} for table in ds.meta.get('timeline', {}) if table != spec['table'] and (src := original.source_of(table)) and src.name in active]}
    from web.analytics import analytics_view
    enabled = {k: k not in disabled for k in original.sources}
    state['analytics'] = _json_safe(analytics_view(
        state=state, eng=eng, inv=inv, ds=ds, original=original,
        active=active, enabled=enabled, matrix=matrix))
    return state


def route_situation(identifier, step=0, disabled=None):
    """Sample transport route for the map; the cause follows the engine status."""
    from web.topology import related_situations, route_view
    state = investigate_situation(identifier, step, disabled)
    return route_view(state, identifier=identifier,
                      related=related_situations(identifier))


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
