"""Blind trial: a fault is simulated on fresh random data and diagnosed without telling the engine the answer.

The true cause stays on the server until it is revealed. A SHA-256 seal sent with the diagnosis
shows that it was fixed beforehand and not adjusted afterwards.
"""
import hashlib
import secrets
from collections import OrderedDict
from threading import Lock

from drhouse.data.generator import make
from web import sk
from web.api import investigate

NETWORKS = {'hero_dsl': 'Pevný internet (DSL)', 'cell_gps': 'Mobilná sieť'}
CAUSES = ('random', 'hidden', 'obvious')
CONDITIONS = ('all', 'noisy', 'missing', 'unknown')
_runs: 'OrderedDict[str, dict]' = OrderedDict()
_lock = Lock()


def _cause_of(network, variant, noise, seed):
    return make(network, mode=variant, seed=seed, noise=noise).truth['cause']


def options():
    """Cause names a person can pick from, per network type."""
    return {network: {'name': title,
                      'causes': {variant: sk.NAMES[_cause_of(network, variant, 0.3, 0)] for variant in ('hidden', 'obvious')}}
            for network, title in NETWORKS.items()}


def start(network, cause='random', condition='all'):
    if network not in NETWORKS or cause not in CAUSES or condition not in CONDITIONS:
        raise ValueError('Unknown trial settings')
    variant = secrets.choice(('hidden', 'obvious')) if cause == 'random' else cause
    seed = 10_000 + secrets.randbelow(900_000)  # never one of the prepared demo situations
    truth = _cause_of(network, variant, 0.9 if condition == 'noisy' else 0.3, seed)
    salt, token = secrets.token_hex(16), secrets.token_urlsafe(16)
    seal = hashlib.sha256(f'{truth}|{salt}'.encode()).hexdigest()
    result = investigate(network, 999, (), variant, seed, condition)
    leader = result['suspects'][0]
    confirmed = result['report']['status'] == 'DIAGNOSED' and leader['id'] != 'unknown'
    with _lock:
        _runs[token] = {'truth': truth, 'salt': salt, 'leader': leader['id'], 'confirmed': confirmed, 'condition': condition}
        while len(_runs) > 100:
            _runs.popitem(last=False)
    titles = {source['id']: source['title'] for source in result['sources']}
    steps = []
    for item in result['history']:
        best = max(item['scores'], key=item['scores'].get)
        steps.append({'sources': item['sources'], 'leader': sk.NAMES.get(best, best), 'score': item['scores'][best],
                      'findings': item['findings'][:3]})
    return {'token': token, 'seal': seal, 'seed': seed, 'network': NETWORKS[network], 'confirmed': confirmed,
            'verdict': leader['name'], 'score': leader['score'], 'steps': steps,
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
    return {'truth': sk.NAMES.get(truth, truth), 'truth_id': truth, 'salt': run['salt'], 'outcome': outcome,
            'removed_from_knowledge': run['condition'] == 'unknown'}


def api(path, params):
    get = lambda key, default='': params.get(key, [default])[0]
    try:
        if path == '/api/simulate/options':
            return 200, options()
        if path == '/api/simulate/start':
            return 200, start(get('network'), get('cause', 'random'), get('condition', 'all'))
        if path == '/api/simulate/reveal':
            return 200, reveal(get('token'))
    except ValueError as exc:
        return 400, {'error': str(exc)}
    return 404, {'error': 'Not found'}
