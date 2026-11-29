from datetime import datetime, timedelta
import json

import pytest
from astral import Observer
from astral.sun import sun
from web import realdata
from web.api import SITUATIONS, _situation_dataset, symptom_rows
from drhouse.core.engine import Engine, find_case


def test_weather_follows_complaint_hours_and_real_archive():
    result = realdata.realdata('a7')
    _, _, case, scenario, seed, *_ = SITUATIONS['a7']
    ds = _situation_dataset(case, scenario, seed)
    ctx = Engine(ds, find_case(ds.case)).ctx
    expected = {t.to_pydatetime().replace(minute=0, second=0, microsecond=0) + timedelta(hours=i)
                for t in symptom_rows(ctx)[ctx.time_col] for i in (-1, 0, 1)}
    data = json.loads((realdata.DATA / 'bratislava.json').read_text())['hourly']
    archive = {t: (p, c) for t, p, c in zip(data['time'], data['precipitation'], data['temperature_2m'])}
    rows = result['weather']['rows']
    assert {datetime.fromisoformat(r['time']) for r in rows} == expected & {datetime.fromisoformat(t) for t in archive}
    assert all((r['rain'], r['temperature']) == archive[r['time']] for r in rows)
    sim = {str(r.time): r.rain_mm for r in ds.tables['weather'].itertuples()}
    assert all(r['simulated_rain'] == sim[str(datetime.fromisoformat(r['time']))] for r in rows)


def test_sunset_comparison_and_no_archive():
    result = realdata.realdata('g6')
    s = result['sunset']
    actual = sun(Observer(s['latitude'], s['longitude']), date=datetime.fromisoformat(s['date']).date(), tzinfo=realdata.LOCAL)['sunset']
    approx = datetime.fromisoformat(s['date'] + 'T' + s['simulated']).replace(tzinfo=realdata.LOCAL)
    assert s['difference_minutes'] == round((actual - approx).total_seconds() / 60, 1)
    assert s['real'] == actual.strftime('%H:%M:%S')
    assert realdata.realdata('e8')['weather'] is None
    with pytest.raises(ValueError):
        realdata.realdata('missing')


def test_kp_includes_intervals_crossing_local_midnight_and_storms():
    result = realdata.realdata('h1')
    kp = json.loads((realdata.DATA / 'gfz-kp.json').read_text())
    for day in result['kp']['incident']:
        values = []
        for stamp, value in zip(kp['datetime'], kp['Kp']):
            start = datetime.fromisoformat(stamp.replace('Z', '+00:00'))
            end = start + timedelta(hours=3) - timedelta(microseconds=1)
            if value is not None and start.astimezone(realdata.LOCAL).date().isoformat() <= day['date'] <= end.astimezone(realdata.LOCAL).date().isoformat():
                values.append(value)
        assert day['max'] == (max(values) if values else None)
    assert realdata.realdata('a7')['kp'] is None
    assert result['kp']['other']


def test_bratislava_roadworks_match_local_source_and_are_context_only():
    source = json.loads((realdata.DATA / 'bratislava-rozkopavky.json').read_text())
    works = realdata.realdata('a7')['roadworks']
    assert works['total'] == len(source['features']) == len(works['entries'])
    starts = [datetime.fromtimestamp(f['attributes']['datum_vzniku'] / 1000, tz=realdata.LOCAL).date().isoformat()
              for f in source['features'] if f['attributes'].get('datum_vzniku') is not None]
    assert works['started'] == sum(works['start'] <= day <= works['end'] for day in starts)
    light = [entry for entry in works['entries'] if 'Verejné_osvetlenie' in (entry['kind'] or '')]
    assert light and works['entries'][:len(light)] == light
    assert not any('kvetn' in str(f['attributes']).casefold() for f in source['features'])
    assert realdata.realdata('e8')['roadworks'] is None
