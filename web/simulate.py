"""Blind trial: a fault is simulated on fresh random data and diagnosed without telling the engine the answer.

The true cause stays on the server until it is revealed. A SHA-256 seal sent with the diagnosis
shows that it was fixed beforehand and not adjusted afterwards.
"""
import hashlib
import re
import secrets
from collections import OrderedDict
from threading import Lock

import numpy as np
import pandas as pd

from drhouse.data.generator import make
from drhouse.data.generator import cell_gps, hero_dsl
from web import sk
from web.api import investigate

NETWORKS = {'hero_dsl': 'Pevný internet (DSL)', 'cell_gps': 'Mobilná sieť'}
CAUSES = ('random', 'hidden', 'obvious')
CONDITIONS = ('all', 'noisy', 'missing', 'unknown')
# Deliberately misleading leads, added to the simulated data only.  They are
# never part of the generator or the knowledge base.
LEADS = {
    'hero_dsl': {'none': 'Žiadna',
                 'rain': 'Dážď v rovnakom čase (pridaný do simulácie)',
                 'technician': 'Nepravdivá poznámka technika o poruche karty'},
    'cell_gps': {'none': 'Žiadna',
                 'technician': 'Nepravdivá poznámka technika o zmene softvéru'},
}
LEAD_TARGET = {'rain': 'water_ingress',
               'technician': {'hero_dsl': 'card_fault', 'cell_gps': 'sw_regression'}}
_runs: 'OrderedDict[str, dict]' = OrderedDict()
_lock = Lock()


def _cause_of(network, variant, noise, seed):
    return make(network, mode=variant, seed=seed, noise=noise).truth['cause']


def options():
    """Cause names a person can pick from, per network type."""
    return {network: {'name': title,
                      'causes': {variant: sk.NAMES[_cause_of(network, variant, 0.3, 0)] for variant in ('hidden', 'obvious')},
                      'leads': LEADS[network]}
            for network, title in NETWORKS.items()}


def start(network, cause='random', condition='all', lead='none'):
    if network not in NETWORKS or cause not in CAUSES or condition not in CONDITIONS:
        raise ValueError('Unknown trial settings')
    if lead not in LEADS[network]:
        raise ValueError('Unknown trial lead')
    variant = secrets.choice(('hidden', 'obvious')) if cause == 'random' else cause
    seed = 10_000 + secrets.randbelow(900_000)  # never one of the prepared demo situations
    truth = _cause_of(network, variant, 0.9 if condition == 'noisy' else 0.3, seed)
    salt, token = secrets.token_hex(16), secrets.token_urlsafe(16)
    seal = hashlib.sha256(f'{truth}|{salt}'.encode()).hexdigest()
    baseline = investigate(network, 999, (), variant, seed, condition)
    result = investigate(network, 999, (), variant, seed, condition, lead=lead)
    leader = result['suspects'][0]
    confirmed = result['report']['status'] == 'DIAGNOSED' and leader['id'] != 'unknown'
    with _lock:
        _runs[token] = {'truth': truth, 'salt': salt, 'leader': leader['id'], 'confirmed': confirmed,
                        'condition': condition, 'network': network, 'lead': lead,
                        'variant': variant, 'seed': seed, 'noise': 0.9 if condition == 'noisy' else 0.3,
                        'baseline_leader': baseline['suspects'][0]['id']}
        while len(_runs) > 100:
            _runs.popitem(last=False)
    titles = {source['id']: source['title'] for source in result['sources']}
    steps = []
    for item in result['history']:
        best = max(item['scores'], key=item['scores'].get)
        steps.append({'sources': item['sources'], 'leader': sk.NAMES.get(best, best), 'score': item['scores'][best],
                      'findings': item['findings'][:3]})
    return {'token': token, 'seal': seal, 'seed': seed, 'network': NETWORKS[network], 'confirmed': confirmed,
            'verdict': leader['name'], 'score': leader['score'], 'steps': steps, 'lead': lead,
            'lead_name': LEADS[network][lead],
            'suspects': [{'name': s['name'], 'score': s['score']} for s in result['suspects'][:3]],
            'unavailable': [titles[s['id']] for s in result['sources'] if not s['enabled']],
            'action': result['action']}


def reveal(token):
    with _lock:
        run = _runs.get(token)
    if run is None:
        raise ValueError('Unknown trial')
    truth, confirmed = run['truth'], run['confirmed']
    right = run['leader'] == truth
    if run['condition'] == 'unknown':  # the true cause was removed, so the only right move is not to confirm it
        outcome = 'wrong' if confirmed else 'abstained'
    elif confirmed:
        outcome = 'correct' if right else 'wrong'
    else:
        outcome = 'leading' if right else 'abstained'
    target = LEAD_TARGET.get(run['lead'])
    if isinstance(target, dict):
        target = target.get(run['network'])
    fooled = bool(run['lead'] != 'none' and target and run['leader'] == target
                  and run['baseline_leader'] != target)
    return {'truth': sk.NAMES.get(truth, truth), 'truth_id': truth, 'salt': run['salt'], 'outcome': outcome,
            'removed_from_knowledge': run['condition'] == 'unknown',
            'lead': run['lead'], 'lead_name': LEADS[run['network']][run['lead']],
            'lead_target': sk.NAMES.get(target, target) if target else None,
            'fooled': fooled, 'changed': run['leader'] != run['baseline_leader'],
            'baseline_verdict': sk.NAMES.get(run['baseline_leader'], run['baseline_leader']),
            'lead_verdict': sk.NAMES.get(run['leader'], run['leader'])}


REPAIR_LABELS = {
    'correct': 'Simulovaná správna oprava',
    'incorrect': 'Simulovaná nesprávna oprava (iný prvok)',
}


def _target_of(network: str, ds) -> tuple[str, str]:
    """Which street / DSLAM / site the generator says is faulty."""
    explanation = str((ds.truth or {}).get('explanation', ''))
    if network == 'hero_dsl':
        match = re.search(r'installed on (\S+)', explanation)
        if match:
            return 'street', match.group(1)
        match = re.search(r'(DSLAM-[A-Z]) uplink', explanation)
        if match:
            return 'dslam', match.group(1)
        return 'dslam', 'DSLAM-A'
    match = re.search(r'(BA-\d+)', explanation)
    return 'site', match.group(1) if match else 'BA-012'


def _entity_ids(ds, network: str, target_kind: str, target_value: str) -> tuple[list[str], list[str]]:
    if network == 'hero_dsl':
        inventory = ds.tables['inventory']
        if target_kind == 'street':
            affected = inventory.loc[inventory['street'] == target_value, 'line_id'].tolist()
            other = inventory.loc[inventory['street'] != target_value, 'line_id'].tolist()
        else:
            affected = inventory.loc[inventory['dslam'] == target_value, 'line_id'].tolist()
            other = inventory.loc[inventory['dslam'] != target_value, 'line_id'].tolist()
    else:
        cells = ds.tables['cells']
        affected = cells.loc[cells['site'] == target_value, 'cell_id'].tolist()
        other = cells.loc[cells['site'] != target_value, 'cell_id'].tolist()
    return affected, other


def _wrong_group(ds, network: str, target_kind: str, target_value: str) -> tuple[str, list[str]]:
    """Pick a different, equally plausible element for the incorrect repair."""
    if network == 'hero_dsl':
        inventory = ds.tables['inventory']
        if target_kind == 'street':
            options = [s for s in inventory['street'].unique() if s != target_value]
            value = max(options, key=lambda s: (inventory['street'] == s).sum())
            return value, inventory.loc[inventory['street'] == value, 'line_id'].tolist()
        options = [s for s in inventory['dslam'].unique() if s != target_value]
        value = max(options, key=lambda s: (inventory['dslam'] == s).sum())
        return value, inventory.loc[inventory['dslam'] == value, 'line_id'].tolist()
    cells = ds.tables['cells']
    options = [s for s in cells['site'].unique() if s != target_value]
    value = max(options, key=lambda s: (cells['site'] == s).sum())
    return value, cells.loc[cells['site'] == value, 'cell_id'].tolist()


def _replace_with_controls(frame, id_col: str, repair_ids: list[str], value_cols: list[str],
                          repair_at: pd.Timestamp, exclude_ids: list[str] = ()) -> None:
    """After the repair the repaired element behaves like the control elements.

    The baseline never includes the truly affected element, even when the
    simulated repair was aimed at a different one.
    """
    post = frame['time'] >= repair_at
    repaired = post & frame[id_col].isin(repair_ids)
    excluded = set(repair_ids) | set(exclude_ids)
    controls = post & ~frame[id_col].isin(excluded)
    if not repaired.any() or not controls.any():
        return
    baseline = frame.loc[controls].groupby('time')[value_cols].mean()
    for col in value_cols:
        mapped = frame.loc[repaired, 'time'].map(baseline[col])
        frame.loc[repaired, col] = mapped.to_numpy()


def _repair_dataset(network: str, variant: str, noise: float, seed: int, kind: str):
    """Return a fresh dataset whose repaired element is (correct) or is not (incorrect) healed."""
    if kind not in REPAIR_LABELS:
        raise ValueError('Unknown repair kind')
    ds = make(network, mode=variant, noise=noise, seed=seed)
    target_kind, target_value = _target_of(network, ds)
    affected, _ = _entity_ids(ds, network, target_kind, target_value)
    if kind == 'correct':
        repaired_value, repaired_ids = target_value, affected
    else:
        repaired_value, repaired_ids = _wrong_group(ds, network, target_kind, target_value)
    offset = hero_dsl.ONSET_DAY if network == 'hero_dsl' else cell_gps.ONSET_DAY
    start = hero_dsl.START if network == 'hero_dsl' else cell_gps.START
    onset = start + pd.Timedelta(days=offset)
    repair_at = onset + pd.Timedelta(days=10, hours=12)
    rng = np.random.default_rng(seed + 1)
    if network == 'hero_dsl':
        stats = ds.tables['line_stats']
        _replace_with_controls(stats, 'line_id', repaired_ids, ['crc_errors', 'snr_db'],
                               repair_at, exclude_ids=affected)
        # Resyncs are a symptom, so the repaired lines return to the control rate.
        post = stats['time'] >= repair_at
        repaired = post & stats['line_id'].isin(repaired_ids)
        controls = post & ~stats['line_id'].isin(set(repaired_ids) | set(affected))
        if repaired.any() and controls.any():
            base = stats.loc[controls].groupby('time')['resyncs'].mean()
            stats.loc[repaired, 'resyncs'] = (stats.loc[repaired, 'time'].map(base).fillna(0)
                                              + rng.integers(0, 2, size=int(repaired.sum()))).astype(int)
        tickets = ds.tables['tickets']
        ds.tables['tickets'] = tickets[~(tickets['line_id'].isin(repaired_ids)
                                         & (tickets['time'] >= repair_at))].reset_index(drop=True)
        if 'nms_alarms' in ds.tables and target_kind == 'dslam':
            alarms = ds.tables['nms_alarms']
            ds.tables['nms_alarms'] = alarms[~(alarms['dslam'].eq(repaired_value)
                                               & (alarms['time'] >= repair_at))].reset_index(drop=True)
    else:
        kpi = ds.tables['kpi']
        _replace_with_controls(kpi, 'cell_id', repaired_ids, ['drop_rate_pct'],
                               repair_at, exclude_ids=affected)
        if 'oss_alarms' in ds.tables:
            alarms = ds.tables['oss_alarms']
            ds.tables['oss_alarms'] = alarms[~(alarms['site'].eq(repaired_value)
                                               & (alarms['time'] >= repair_at))].reset_index(drop=True)
    return ds, onset, repair_at, target_kind, target_value, repaired_value


def _symptoms(network: str, ds, affected: list[str], onset, repair_at) -> dict:
    if network == 'hero_dsl':
        tickets = ds.tables['tickets']
        symptom = tickets[tickets['category'].isin(['vypadok', 'pomaly'])
                          & tickets['line_id'].isin(affected)
                          & (tickets['time'] >= onset)]
        stats = ds.tables.get('line_stats')
        before_days = max((repair_at - onset).total_seconds() / 86400, 1)
        end = pd.Timestamp(ds.tables['tickets']['time'].max())
        after_days = max((end - repair_at).total_seconds() / 86400, 1)
        before = int((symptom['time'] < repair_at).sum())
        after = int((symptom['time'] >= repair_at).sum())
        result = {'before_count': before, 'after_count': after,
                  'before_per_day': round(before / before_days, 1),
                  'after_per_day': round(after / after_days, 1),
                  'unit': 'ohlásení na dotknutú linku a deň'}
        if stats is not None and affected:
            crc = stats[stats['line_id'].isin(affected)]
            result['before_crc'] = round(float(crc.loc[crc['time'] < repair_at, 'crc_errors'].mean()), 1)
            result['after_crc'] = round(float(crc.loc[crc['time'] >= repair_at, 'crc_errors'].mean()), 1)
        return result
    kpi = ds.tables['kpi']
    cell = kpi[kpi['cell_id'].isin(affected) & (kpi['time'] >= onset)].copy()
    cell = cell[(cell['time'].dt.day_of_week < 5)
                & (cell['time'].dt.hour >= 7) & (cell['time'].dt.hour < 16)]
    threshold = 2.5
    before = cell[cell['time'] < repair_at]
    after = cell[cell['time'] >= repair_at]
    return {
        'before_count': int((before['drop_rate_pct'] > threshold).sum()),
        'after_count': int((after['drop_rate_pct'] > threshold).sum()),
        'before_share': round(100 * float((before['drop_rate_pct'] > threshold).mean()), 1) if len(before) else None,
        'after_share': round(100 * float((after['drop_rate_pct'] > threshold).mean()), 1) if len(after) else None,
        'before_mean': round(float(before['drop_rate_pct'].mean()), 2) if len(before) else None,
        'after_mean': round(float(after['drop_rate_pct'].mean()), 2) if len(after) else None,
        'unit': 'meraní nad prahom 2,5 % vypadnutých hovorov',
    }


def repair(token, kind='correct'):
    """Simulate a repair on fresh data and report whether the symptoms receded."""
    with _lock:
        run = _runs.get(token)
    if run is None:
        raise ValueError('Unknown trial')
    if kind not in REPAIR_LABELS:
        raise ValueError('Unknown repair kind')
    ds, onset, repair_at, target_kind, target_value, repaired_value = _repair_dataset(
        run['network'], run['variant'], run['noise'], run['seed'], kind)
    affected, _ = _entity_ids(ds, run['network'], target_kind, target_value)
    symptoms = _symptoms(run['network'], ds, affected, onset, repair_at)
    if run['network'] == 'hero_dsl':
        receded = symptoms['after_per_day'] < symptoms['before_per_day'] * 0.6
    else:
        receded = (symptoms['after_share'] is not None and symptoms['before_share'] is not None
                   and symptoms['after_share'] < symptoms['before_share'] * 0.6)
    target_label = {'street': 'ulica', 'dslam': 'DSLAM', 'site': 'stanovište'}[target_kind]
    return {
        'simulation': True,
        'repair': kind,
        'repair_label': REPAIR_LABELS[kind],
        'repair_time': repair_at.strftime('%Y-%m-%d %H:%M'),
        'target': f'{target_label} {target_value}',
        'repaired': repaired_value,
        'same_element': repaired_value == target_value,
        'symptoms': symptoms,
        'receded': bool(receded),
        'verdict': ('Príznaky po simulovanej oprave ustúpili.' if receded
                    else 'Príznaky po simulovanej oprave neustúpili.'),
        'note': ('Simulácia, nie skutočná oprava. Dáta po oprave sú vygenerované '
                 'a dotknutý prvok sa správa ako kontrolná skupina.' if kind == 'correct'
                 else 'Simulácia, nie skutočná oprava. Opravený bol iný prvok, '
                      'preto sa dáta dotknutého prvku nezmenili.'),
    }


def api(path, params):
    get = lambda key, default='': params.get(key, [default])[0]
    try:
        if path == '/api/simulate/options':
            return 200, options()
        if path == '/api/simulate/start':
            return 200, start(get('network'), get('cause', 'random'), get('condition', 'all'), get('lead', 'none'))
        if path == '/api/simulate/reveal':
            return 200, reveal(get('token'))
        if path == '/api/simulate/repair':
            return 200, repair(get('token'), get('kind', 'correct'))
    except ValueError as exc:
        return 400, {'error': str(exc)}
    return 404, {'error': 'Not found'}
