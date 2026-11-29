import json
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

from drhouse.external.http import HttpError
from web import fieldwork

NOW = datetime(2026, 1, 10, 8, 30, tzinfo=timezone.utc)


def setup_data(monkeypatch):
    start = NOW.replace(minute=0) - timedelta(days=8)
    times = [start + timedelta(hours=i) for i in range(280)]
    hourly = {'time': [t.isoformat(timespec='minutes').replace('+00:00', '') for t in times]}
    for key, value in [('temperature_2m', 5), ('precipitation', 0), ('snowfall', 0), ('wind_gusts_10m', 10), ('weather_code', 0), ('soil_moisture_27_to_81cm', 0.3)]:
        hourly[key] = [value] * len(times)
    daily = {'sunrise': [(NOW + timedelta(days=i)).strftime('%Y-%m-%dT07:00') for i in range(3)], 'sunset': [(NOW + timedelta(days=i)).strftime('%Y-%m-%dT16:00') for i in range(3)]}
    data = {'hourly': hourly, 'daily': daily}
    monkeypatch.setattr(fieldwork.places, 'get', lambda identifier: {'name': 'Test', 'lat': 48, 'lon': 17})
    def fetch(url, ttl):
        assert urlsplit(url).hostname == 'api.open-meteo.com'
        assert parse_qs(urlsplit(url).query)['past_days'] == ['8']
        return json.dumps(data).encode(), False
    monkeypatch.setattr(fieldwork, 'get', fetch)
    return data, times


def test_window_and_context(monkeypatch):
    setup_data(monkeypatch)
    status, result = fieldwork.fieldwork('1', 'height', NOW)
    assert status == 200
    assert result['window']['start'].startswith('2026-01-10T10:00')
    assert len(result['hours']) == 47
    assert result['context']['precipitation_7d_mm'] == 0
    assert result['context']['soil_change_7d'] == 0
    assert any('Tma' in ' '.join(x['reasons']) for x in result['hours'])


def test_hazards_and_missing_data(monkeypatch):
    data, times = setup_data(monkeypatch)
    i = times.index(NOW.replace(minute=0) + timedelta(hours=1))
    for key, value in [('wind_gusts_10m', 45), ('weather_code', 95), ('precipitation', 2), ('snowfall', 0.5), ('temperature_2m', 0)]:
        data['hourly'][key][i] = value
    data['hourly']['wind_gusts_10m'][i+1] = None
    _, result = fieldwork.fieldwork('1', 'height', NOW)
    assert len(result['hours'][0]['reasons']) == 5
    assert 'Chýbajú údaje na posúdenie' in result['hours'][1]['reasons']
    _, ground = fieldwork.fieldwork('1', 'ground', NOW)
    assert 'Silné nárazy vetra' not in ground['hours'][0]['reasons']


def test_missing_context_and_offline(monkeypatch):
    data, times = setup_data(monkeypatch)
    del data['hourly']['soil_moisture_27_to_81cm']
    data['hourly']['precipitation'][times.index(NOW.replace(minute=0) - timedelta(hours=1))] = None
    _, result = fieldwork.fieldwork('1', 'ground', NOW)
    assert 'soil_moisture' not in result['context']
    assert 'precipitation_7d_mm' not in result['context']
    monkeypatch.setattr(fieldwork, 'get', lambda *a, **kw: (_ for _ in ()).throw(HttpError('network', 'offline')))
    assert fieldwork.fieldwork('1', 'ground', NOW)[0] == 503
    assert fieldwork.fieldwork('1', 'invalid', NOW)[0] == 400


def test_freezing_rain_and_unknown_forecast_never_produce_window(monkeypatch):
    data, times = setup_data(monkeypatch)
    start = times.index(NOW.replace(minute=0) + timedelta(hours=1))
    data['hourly']['weather_code'][start] = 66
    for i in range(start + 1, len(times)):
        data['hourly']['wind_gusts_10m'][i] = None
    _, result = fieldwork.fieldwork('1', 'height', NOW)
    assert 'Mrznúci dážď alebo riziko námrazy' in result['hours'][0]['reasons']
    assert result['window'] is None
