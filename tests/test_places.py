"""Place search and map layers, fully offline."""
from web import places


def test_search_ignores_diacritics_and_keeps_namesakes_apart():
    assert places.search('cierny balog')[0]['name'] == 'Čierny Balog'
    villages = [p for p in places.search('bela') if p['name'] == 'Belá' and p['kind'] == 'obec']
    assert len({p['district'] for p in villages}) == len(villages) >= 2
    assert places.search('x') == [] and places.search('neexistujuca dedina') == []


def test_every_municipality_is_listed_and_city_boroughs_belong_to_the_city():
    assert sum(p['kind'] == 'obec' for p in places.places()) >= 2880
    borough = places.search('petrzalka')[0]
    assert (borough['kind'], borough['parent'], borough['region']) == ('cast', 'Bratislava', 'Bratislavský')


def test_nearby_localities_need_no_network():
    village = places.search('cierny balog')[0]
    assert 'Vydrovo' in [p['name'] for p in places.parts(village['id'])]
    assert 'Petržalka' in [p['name'] for p in places.parts(places.search('bratislava')[0]['id'], 60)]


def test_boundary_failure_is_reported_and_not_cached(monkeypatch, tmp_path):
    def offline(*args, **kwargs):
        raise places.Unavailable('offline')

    monkeypatch.setattr(places, 'CACHE', tmp_path)
    monkeypatch.setattr(places, '_fetch', offline)
    status, _ = places.api('/api/places/boundary', {'id': [str(places.search('vydrovo')[0]['id'])]})
    assert status == 503 and not list(tmp_path.iterdir())
    assert places.api('/api/places/detail', {'id': ['1']})[0] == 404


def test_outage_start_is_validated():
    village = str(places.search('vydrovo')[0]['id'])
    for bad in ('zajtra', '2999-01-01T10:00'):
        assert places.api('/api/places/weather', {'id': [village], 'start': [bad]})[0] == 400
    assert places.incident_time('2026-11-20T18:30').utcoffset() is not None


def test_infrastructure_is_classified_cached_and_partial_answers_are_refused(monkeypatch, tmp_path):
    village = places.search('vydrovo')[0]
    near = {'lat': village['lat'], 'lon': village['lon']}
    answer = {'elements': [
        {'type': 'node', 'tags': {'man_made': 'mast'}, **near},
        {'type': 'way', 'tags': {'power': 'substation'}, 'geometry': [near, near]},
        {'type': 'way', 'tags': {'power': 'line'}, 'geometry': [near, near]},
    ]}
    monkeypatch.setattr(places, 'CACHE', tmp_path)
    monkeypatch.setattr(places, '_fetch', lambda *a, **k: dict(answer, remark='runtime error: timeout'))
    assert places.api('/api/places/infrastructure', {'id': [str(village['id'])]})[0] == 503
    monkeypatch.setattr(places, '_fetch', lambda *a, **k: answer)
    result = places.infrastructure(village['id'])
    assert sorted(p['kind'] for p in result['points']) == ['mast', 'substation'] and len(result['lines']) == 1
    monkeypatch.setattr(places, '_fetch', None)  # the second read comes from disk
    assert places.infrastructure(village['id']) == result


def test_overview_labels_largest_places_first_and_adds_localities_when_zoomed():
    country = places.in_view('16.8,47.7,22.6,49.65', limit=5)
    assert [p['name'] for p in country][:2] == ['Bratislava', 'Košice']
    assert all(p['kind'] == 'obec' for p in country)
    assert any(p['kind'] == 'cast' for p in places.in_view('19.6,48.7,19.75,48.78', villages_too=True))
    assert places.api('/api/places/view', {'box': ['nonsense']})[0] == 404

