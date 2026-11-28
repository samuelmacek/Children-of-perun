"""Expose model expectations for observations not yet available to an investigation."""
from web import sk


def discriminating_observations(eng, inv, active):
    """Rank unmeasured observations by the difference between the two leading models.

    Expectations are model inputs, never actual measurements or predictions that a
    single observation will confirm a diagnosis. Do not evaluate unconsulted data.
    """
    leaders = sorted(inv.final.posterior, key=inv.final.posterior.get, reverse=True)
    if len(leaders) < 2:
        return []
    leaders = leaders[:2]
    rows = []
    for obs, definition in eng.obs_defs.items():
        measured = inv.measured.get(obs)
        if measured is not None and measured.result.value is not None:
            continue
        expected = [float(eng.expects(h, obs)) for h in leaders]
        difference = abs(expected[0] - expected[1])
        if difference < 0.25:
            continue
        sources = definition.get('sources', [])
        disabled = [s for s in sources if s not in eng.ds.sources]
        if disabled:
            status = 'disabled'
        elif measured is not None:
            status = 'unavailable'
        elif all(s in active for s in sources):
            status = 'unavailable'
        else:
            status = 'pending'
        rows.append({
            'question': sk.QUESTIONS.get(obs, definition['question']),
            'sources': [sk.SOURCES.get(s, s) for s in sources],
            'status': status,
            'hypotheses': [{'name': sk.NAMES.get(h, eng.hyps[h]['name']),
                            'expected_yes': round(p * 100)}
                           for h, p in zip(leaders, expected)],
            '_difference': difference,
        })
    rows.sort(key=lambda row: (row['status'] != 'pending', -row['_difference']))
    for row in rows:
        del row['_difference']
    return rows
