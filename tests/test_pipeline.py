from drhouse.data.generator import make_raw
from drhouse.core.loaders import clean
from web.api import SITUATIONS, investigate_situation
from web.data import explore


def test_pipeline_counts_match_actual_cleaning():
    for identifier in ('a7', 'h1', 'e8'):
        _, _, case, scenario, seed, _, _ = SITUATIONS[identifier]
        raw = make_raw(case, mode='obvious' if scenario == 'obvious' else 'hidden',
                       seed=seed, noise=0.9 if scenario == 'noisy' else 0.3)
        counts = {name: len(df) for name, df in raw.tables.items()}
        cleaned = clean(raw)
        pipeline = explore(identifier, 999)['pipeline']
        for row in pipeline['tables']:
            frame = cleaned.tables[row['id']]
            assert row['raw'] == counts[row['id']]
            assert row['cleaned'] == len(frame)
            if row['missing_numeric'] is not None:
                assert row['missing_numeric'] == int(frame.select_dtypes('number').isna().sum().sum())
        assert all('duplicate rows removed' not in n for n in pipeline['notes'])


def test_pipeline_observations_follow_step_and_disabled_sources():
    for step, disabled in ((0, []), (999, []), (999, ['line'])):
        state = investigate_situation('a7', step, disabled)
        active = {s['id'] for s in state['sources'] if s['enabled'] and s['consulted']}
        expected = {r['obs'] for r in state['report']['quality']['measurements']
                    if set(r['sources']) <= active}
        pipeline = explore('a7', step, disabled)['pipeline']
        assert {r['id'] for r in pipeline['observations']} == expected
        for row in pipeline['tables']:
            owner = next(t['source'] for t in explore('a7', step, disabled)['tables'] if t['id'] == row['id'])
            assert (row['duplicates'] is not None) == (owner in active)
    assert explore('a7', 999, before=True)['pipeline']['observations'] == []
    assert explore('a7', 999, before=True)['pipeline']['notes'] == []
