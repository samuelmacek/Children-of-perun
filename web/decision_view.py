"""Localized view of drhouse.core.decision. Costs are illustrative, not operator data."""
from math import isfinite

from drhouse.core.decision import act_or_verify, evidence_cost, overturn
from web import sk


def decision_view(eng, inv, active, status, affected, unit):
    post = dict(inv.final.posterior)
    name = lambda h: sk.NAMES.get(h, eng.hyps[h]['name']) if h in eng.hyps else None
    title = lambda s: sk.SOURCES.get(s, s) if s else None
    flips = overturn(eng, post, inv.measured, set(active))
    flips['leader_name'] = name(flips['leader'])
    for row in flips['scenarios']:
        row['question'] = sk.QUESTIONS.get(row['obs'], eng.obs_defs[row['obs']]['question'])
        row['new_leader_name'] = name(row['new_leader'])
        row['sources'] = [title(s) for s in row['sources']]
    eig = {k: float(v) for k, v in inv.final.eig.items() if isfinite(v)}
    cost = evidence_cost(eig, set(eng.ds.sources) - set(active))
    for row in cost['options']:
        row['title'] = title(row['source'])
    for key in ('best_value', 'best_gain'):
        cost[key + '_title'] = title(cost[key])
    action = None
    if inv.verdict in post and affected:
        action = act_or_verify(inv.verdict, post[inv.verdict], status == 'DIAGNOSED', int(affected), unit)
    return {'overturn': flips, 'cost': cost, 'action': action}
