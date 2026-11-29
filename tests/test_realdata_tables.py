import json
from datetime import datetime, timedelta, time
from web.api import investigate_situation
from web.data import explore
from web.realdata import DATA, LOCAL


def test_real_tables_are_filtered_and_match_files():
    result = explore('a7')
    tables = {t['id']: t for t in result['real_tables']}
    assert set(tables) == {'weather', 'sunset', 'kp', 'roadworks', 'atlas', 'holidays'}
    first, last = tables['weather']['period'].split(' – ')
    hourly = json.loads((DATA / 'bratislava.json').read_text())['hourly']
    assert tables['weather']['count'] == sum(first <= t[:10] <= last for t in hourly['time'])
    assert all(first <= row['time'][:10] <= last for row in tables['weather']['rows'])
    assert tables['sunset']['count'] == (datetime.fromisoformat(last) - datetime.fromisoformat(first)).days + 1
    kp = json.loads((DATA / 'gfz-kp.json').read_text())
    begin = datetime.combine(datetime.fromisoformat(first).date(), time.min, LOCAL)
    end = datetime.combine(datetime.fromisoformat(last).date() + timedelta(days=1), time.min, LOCAL)
    expected = [stamp for stamp in kp['datetime'] if datetime.fromisoformat(stamp.replace('Z', '+00:00')) < end and datetime.fromisoformat(stamp.replace('Z', '+00:00')) + timedelta(hours=3) > begin]
    assert [r['time'] for r in tables['kp']['rows']] == expected
    works = json.loads((DATA / 'bratislava-rozkopavky.json').read_text())['features']
    def local_date(value):
        return datetime.fromtimestamp(value / 1000, LOCAL).date().isoformat() if value is not None else None
    expected_works = []
    for feature in works:
        a = feature['attributes']
        start, end_date = local_date(a.get('datum_vzniku')), local_date(a.get('termin_finalnej_upravy'))
        if start and ((end_date and start <= last and end_date >= first) or (not end_date and first <= start <= last)):
            expected_works.append(a)
    assert tables['roadworks']['count'] == len(expected_works)
    assert all(set(r) == {'address', 'district', 'kind', 'title', 'start', 'end'} for r in tables['roadworks']['rows'])
    assert all(t['count'] == len(t['rows']) and t['score'] == 'Nevstupuje do skóre' for t in tables.values())
    assert all(t['fetched'] is None for t in tables.values())
    assert 'Vydavateľ licenciu neuvádza' == tables['roadworks']['license']


def test_sources_depend_on_town_and_do_not_enter_prepared_score():
    before = investigate_situation('e8', 999)
    tables = {t['id']: t for t in explore('e8', 999)['real_tables']}
    assert set(tables) == {'sunset', 'kp', 'holidays'}
    assert 'Globálny' in tables['kp']['note']
    assert investigate_situation('e8', 999) == before
    assert 'Vypočítané zo skutočných súradníc' in tables['sunset']['note']
    assert all('perun' not in t['id'] for t in tables.values())


def test_atlas_pairs_cross_local_midnight_and_excludes_unmatched(tmp_path, monkeypatch):
    from web import realdata
    from datetime import timezone
    def epoch(s):
        return int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp())
    source = {
        'url': f'https://atlas.ripe.net/?start={epoch("2026-10-24T00:00:00")}&stop={epoch("2026-10-27T00:00:00")}',
        'towns': {'bratislava': [1, 2]},
        'probes': [{'id': 1, 'asn_v4': 123}, {'id': 2, 'asn_v4': 123}],
        'events': [
            {'prb_id': 1, 'event': 'disconnect', 'timestamp': epoch('2026-10-24T21:00:00')},
            {'prb_id': 1, 'event': 'connect', 'timestamp': epoch('2026-10-25T03:00:00')},
            {'prb_id': 2, 'event': 'disconnect', 'timestamp': epoch('2026-10-25T12:00:00')},
            {'prb_id': 1, 'event': 'connect', 'timestamp': epoch('2026-10-25T13:00:00')},
        ],
    }
    (tmp_path / 'ripe-atlas-sk.json').write_text(json.dumps(source))
    monkeypatch.setattr(realdata, 'DATA', tmp_path)
    atlas, _ = realdata.context_sources('Bratislava', ['2026-10-24', '2026-10-26'])
    assert atlas['probes'] == 2 and atlas['asns'] == [123]
    assert [r['offline_hours'] for r in atlas['days']] == [1, 5, 0]
    assert [r['symptom'] for r in atlas['days']] == [True, False, True]
    assert [r['covered'] for r in atlas['days']] == [False, True, True]
    assert atlas['unmatched_disconnect'] == atlas['unmatched_connect'] == 1


def test_atlas_zero_probes_and_holiday_context():
    from web.realdata import context_sources
    atlas, holidays = context_sources('Trenčín', ['2026-10-31', '2026-11-02'])
    assert atlas['probes'] == 0 and not atlas['asns']
    assert [(h['date'], h['symptom']) for h in holidays] == [('2026-11-01', False)]
