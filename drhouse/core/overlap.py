"""Conservative cross-incident suspicions.

These are heuristics, not a calibrated joint-cause probability model.  The
single-investigation multi-fault decision lives in :mod:`composite`; this
module keeps the cross-incident link detector.
"""
from __future__ import annotations

from itertools import combinations
import pandas as pd


def _within_side_disjoint(items):
    """Original independence test: two observations on one side use different sources."""
    return any(set(a['sources']).isdisjoint(b['sources']) for a, b in combinations(items, 2))


def residual_overlap(eng, inv):
    """Legacy status adapter over :func:`drhouse.core.composite.suspicions`.

    The support computation lives in :mod:`composite`, but the returned shape
    and the meaning of ``independent`` remain the original ones: a second cause
    is surfaced when it has at least two distinctive positive observations; the
    pair is independent only when both sides use at least two observations with
    disjoint sources and exactly one rival qualifies (an ambiguous residual is
    not resolved by iteration order).  A weak pair is still returned with
    ``independent=False`` so the status layer can downgrade a claim.
    """
    leader = inv.verdict
    if str(leader).lower() == 'unknown' or leader not in eng.hyps:
        return None
    measured = [m for m in inv.measured.values() if m.result.value is not None]
    from .composite import suspicions

    candidates = suspicions(eng, measured, leader)
    if not candidates:
        return None
    best = candidates[0]
    other = best['other']
    leader_support = best['support'].get(leader, [])
    second_support = best['support'].get(other, [])
    enough = (_within_side_disjoint(leader_support)
              and _within_side_disjoint(second_support)
              and len(candidates) == 1)
    return {'id': other, 'name': eng.hyps[other].get('name', other),
            'leader_evidence': leader_support,
            'second_evidence': second_support,
            'independent': bool(enough)}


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
