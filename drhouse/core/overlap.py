"""Conservative residual-evidence and cross-incident suspicions.

These are heuristics, not a calibrated joint-cause probability model.
"""
from __future__ import annotations

from itertools import combinations
import pandas as pd


def _independent(items):
    return any(set(a['sources']).isdisjoint(b['sources']) for a, b in combinations(items, 2))


def residual_overlap(eng, inv):
    leader = inv.verdict
    if leader.lower() == 'unknown':
        return None
    candidates = []
    for other in eng.hyps:
        if other == leader or other.lower() == 'unknown':
            continue
        support = {leader: [], other: []}
        for m in inv.measured.values():
            if m.result.value is not True or m.c < 0.65:
                continue
            for h, rival in ((leader, other), (other, leader)):
                # Positive, distinctive evidence; absence alone is never support.
                if eng.expects(h, m.obs_id) >= 0.70 and eng.expects(rival, m.obs_id) <= 0.35:
                    support[h].append({'obs': m.obs_id, 'question': m.question,
                                       'evidence': m.result.evidence, 'sources': list(m.sources),
                                       'confidence': round(m.c, 3)})
        if len(support[other]) >= 2:
            candidates.append((other, support))
    if not candidates:
        return None
    # Ambiguous residuals are not resolved by arbitrary iteration order.
    candidates.sort(key=lambda x: (-len(x[1][x[0]]), x[0]))
    other, support = candidates[0]
    enough = (_independent(support[leader]) and _independent(support[other])
              and len(candidates) == 1)
    return {'id': other, 'name': eng.hyps[other]['name'],
            'leader_evidence': support[leader], 'second_evidence': support[other],
            'independent': enough}


def shared_change_suspicions(datasets, max_lag='7 days'):
    """Link datasets with recorded same change AND device before both onsets.

    Each dataset supplies a source-owned ``incident_links`` table with columns
    change_id, device_id, change_time, onset_time. Timestamps must be comparable;
    inputs are normally cleaned Datasets. Results are suspicions, never proof.
    """
    lag = pd.Timedelta(max_lag)
    if lag <= pd.Timedelta(0):
        raise ValueError('max_lag must be positive')
    records = []
    for index, ds in enumerate(datasets):
        df = ds.tables.get('incident_links')
        if df is None or ds.source_of('incident_links') is None:
            continue
        cols = ['change_id', 'device_id', 'change_time', 'onset_time']
        if not set(cols) <= set(df.columns):
            continue
        for _, row in df[cols].dropna().iterrows():
            change, device = str(row.change_id).strip(), str(row.device_id).strip()
            if not change or not device or change.lower() in ('nan', 'none') or device.lower() in ('nan', 'none'):
                continue
            try:
                t = pd.to_datetime(row.change_time, utc=True, errors='coerce')
                onset = pd.to_datetime(row.onset_time, utc=True, errors='coerce')
                if pd.isna(t) or pd.isna(onset) or not (pd.Timedelta(0) < onset - t <= lag):
                    continue
            except (ValueError, TypeError, OverflowError):
                continue
            records.append((index, change, device, t, onset))
    links = []
    seen = set()
    for a, b in combinations(records, 2):
        if a[0] == b[0] or a[1:4] != b[1:4]:
            continue
        key = (a[0], b[0], a[1], a[2], a[3])
        if key in seen:
            continue
        seen.add(key)
        links.append({'incidents': [a[0], b[0]], 'status': 'SUSPECTED',
                      'change_id': a[1], 'device_id': a[2], 'change_time': a[3].isoformat(),
                      'onsets': [a[4].isoformat(), b[4].isoformat()],
                      'evidence': 'Same recorded change on the same device preceded both incident onsets.'})
    return links
