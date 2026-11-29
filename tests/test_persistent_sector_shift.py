"""The observation separates an all-day sector shift from timed/site-wide changes."""
import pandas as pd

from drhouse.core.events import Dataset
from drhouse.core.primitives import Context, persistent_local_shift


def context(pattern, days=28, counts=False):
    inventory = pd.DataFrame([(f'{sector}{cell}', 'site', sector)
                              for sector in 'ABC' for cell in range(2)],
                             columns=['cell_id', 'site', 'sector'])
    times = pd.date_range('2026-01-01', periods=days * 8, freq='3h')
    rows = []
    for cell in inventory.itertuples():
        for t in times:
            delta = 3 if t.day > 14 and pattern(cell.sector, t) else 0
            rows.append((t, cell.cell_id, .5 + delta, 100))
    frame = pd.DataFrame(rows, columns=['time', 'cell_id', 'drop_rate_pct', 'call_count'])
    if not counts:
        frame = frame.drop(columns='call_count')
    ds = Dataset('example', 'example', {'kpi': frame, 'cells': inventory}, {})
    return Context(ds, [], pd.DataFrame(), 'cell_id', [], None, inventory, 'cell_id')


def measure(ctx):
    return persistent_local_shift(ctx, 'kpi', 'time', 'cell_id', 'drop_rate_pct', ['site', 'sector'])


def test_persistent_sector_increase_with_or_without_call_counts():
    for weighted in (False, True):
        result = measure(context(lambda sector, t: sector == 'B', counts=weighted))
        assert result.value is True
        assert result.details['sector'] == 'site, B'
        assert result.details['weighted_by_calls'] is weighted


def test_workday_hours_and_site_wide_changes_are_not_persistent_sector_shifts():
    timed = measure(context(lambda sector, t: sector == 'B' and 6 <= t.hour < 18))
    shared = measure(context(lambda sector, t: True))
    assert timed.value is False
    assert shared.value is False
    assert timed.confidence == .5


def test_short_history_is_not_treated_as_absence():
    assert measure(context(lambda sector, t: sector == 'B', days=10)).value is None
