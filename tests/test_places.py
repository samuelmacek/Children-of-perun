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
