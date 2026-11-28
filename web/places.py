"""Any Slovak municipality or locality: search, map layers and current weather.

Search is offline (web/places_sk.json, GeoNames, CC BY 4.0). Streets and boundaries come from
OpenStreetMap when a place is first opened and are cached on disk. Weather comes from Open-Meteo.
Only the place name and coordinates are sent to these services.
"""
import json
import math
import os
import re
import ssl
import time
import unicodedata
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
CACHE = Path(os.environ.get('NEXUS_PLACES_CACHE') or ROOT.parent / 'data' / 'places_cache')
AGENT = {'User-Agent': 'network-diagnostics-demo/1.0'}
OVERPASS = 'https://overpass-api.de/api/interpreter'
NOMINATIM = 'https://nominatim.openstreetmap.org/search'
WEATHER = 'https://api.open-meteo.com/v1/forecast'
FIELDS = ('id', 'name', 'kind', 'district', 'region', 'lat', 'lon', 'population', 'parent')
ROAD_CLASS = {'motorway': 2, 'trunk': 2, 'primary': 2, 'secondary': 1, 'tertiary': 1}
_weather = {}


class Unavailable(Exception):
    """An external service did not answer; the caller says so instead of inventing data."""


def fold(text):
    plain = ''.join(c for c in unicodedata.normalize('NFKD', text) if not unicodedata.combining(c))
    return ' '.join(re.split(r'[\s\-,]+', plain.casefold())).strip()


@lru_cache(maxsize=1)
def places():
    data = json.loads((ROOT / 'places_sk.json').read_text(encoding='utf-8'))
    return [dict(zip(FIELDS, row)) for row in data['places']]


def search(query, limit=12):
    wanted = fold(query[:80])
    if len(wanted) < 2:
        return []
    found = []
    for order, place in enumerate(places()):
        name = fold(place['name'])
        full = f"{name} {fold(place['parent'])} {fold(place['district'])}"
        if name == wanted:
            rank = 0
        elif name.startswith(wanted):
            rank = 1
        elif wanted in name:
            rank = 2
        elif all(word in full for word in wanted.split()):
            rank = 3
        else:
            continue
        found.append((rank, place['kind'] != 'obec', order, place))
    return [item[-1] for item in sorted(found, key=lambda item: item[:3])[:limit]]


def get(identifier):
    for place in places():
        if place['id'] == int(identifier):
            return place
    raise ValueError('Unknown place')


@lru_cache(maxsize=1)
def _tls():
    # Some Python installations ship without root certificates; certificate checks stay on.
    context = ssl.create_default_context()
    try:
        import certifi
        context.load_verify_locations(certifi.where())
    except ImportError:
        pass
    return context


def _fetch(url, data=None, timeout=45):
    try:
        request = Request(url, data=urlencode(data).encode() if data else None, headers=AGENT)
        with urlopen(request, timeout=timeout, context=_tls()) as response:
            return json.load(response)
    except (OSError, ValueError) as exc:
        raise Unavailable(str(exc)) from exc


def distance_km(lat1, lon1, lat2, lon2):
    x = math.radians(lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2))
    return 6371 * math.hypot(x, math.radians(lat2 - lat1))


def _streets(place):
    population = place['population']
    big = population > 60000
    radius = 6000 if big else 2800 if population > 10000 else 1800 if place['kind'] == 'obec' else 1200
    kinds = 'motorway|trunk|primary|secondary|tertiary'
    if not big:
        kinds += '|unclassified|residential|living_street'
    point = f"{place['lat']},{place['lon']}"
    query = (f'[out:json][timeout:40];(way(around:{radius},{point})[highway~"^({kinds})$"];'
             f'node(around:{max(radius, 5000)},{point})[place~"^(borough|suburb|quarter|neighbourhood|village|hamlet)$"];'
             ');out geom;')
    ways, parts = [], []
    for element in _fetch(OVERPASS, {'data': query}, 60).get('elements', []):
        tags = element.get('tags', {})
        if element['type'] == 'way' and element.get('geometry'):
            line = [[round(p['lon'], 5), round(p['lat'], 5)] for p in element['geometry']]
            ways.append([ROAD_CLASS.get(tags.get('highway'), 0), line, tags.get('name', '')])
        elif element['type'] == 'node' and tags.get('name'):
            parts.append({'name': tags['name'], 'type': tags['place'], 'lat': element['lat'], 'lon': element['lon']})
    parts.sort(key=lambda p: distance_km(place['lat'], place['lon'], p['lat'], p['lon']))
    return ways, parts[:60]


def _boundary(place):
    context = place['parent'] or (f"okres {place['district']}" if place['district'] else '')
    query = ', '.join(x for x in (place['name'], context, 'Slovensko') if x)
    url = NOMINATIM + '?' + urlencode({'q': query, 'format': 'jsonv2', 'polygon_geojson': 1,
                                       'polygon_threshold': 0.0004, 'limit': 5, 'countrycodes': 'sk'})
    for item in _fetch(url, timeout=25):
        shape = item.get('geojson', {})
        # Reject a namesake elsewhere in the country.
        if distance_km(place['lat'], place['lon'], float(item['lat']), float(item['lon'])) > 15:
            continue
        if shape.get('type') == 'Polygon':
            return [shape['coordinates'][0]]
        if shape.get('type') == 'MultiPolygon':
            return [polygon[0] for polygon in shape['coordinates']]
    return []


def map_layers(identifier):
    place = get(identifier)
    cached = CACHE / f"{place['id']}.json"
    if cached.is_file():
        return json.loads(cached.read_text(encoding='utf-8'))
    ways, parts = _streets(place)
    try:
        boundary, complete = _boundary(place), True
    except Unavailable:
        boundary, complete = [], False
    result = {'ways': ways, 'parts': parts, 'boundary': boundary,
              'attribution': '© prispievatelia OpenStreetMap (ODbL)'}
    if complete and ways:
        CACHE.mkdir(parents=True, exist_ok=True)
        temporary = cached.with_suffix('.tmp')
        temporary.write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')
        temporary.replace(cached)
    return result


def weather(identifier):
    place = get(identifier)
    saved = _weather.get(place['id'])
    if saved and time.time() - saved[0] < 600:
        return saved[1]
    url = WEATHER + '?' + urlencode({
        'latitude': place['lat'], 'longitude': place['lon'], 'timezone': 'Europe/Bratislava',
        'current': 'temperature_2m,precipitation,wind_gusts_10m,relative_humidity_2m',
        'hourly': 'precipitation,wind_gusts_10m', 'daily': 'sunrise,sunset',
        'past_hours': 24, 'forecast_hours': 1, 'forecast_days': 1})
    data = _fetch(url, timeout=15)
    try:
        current = data['current']
        result = {
            'time': current['time'], 'temperature_c': current['temperature_2m'],
            'humidity_pct': current['relative_humidity_2m'], 'precipitation_mm': current['precipitation'],
            'wind_gust_kmh': current['wind_gusts_10m'],
            'rain_24h_mm': round(sum(v or 0 for v in data['hourly']['precipitation'][:24]), 1),
            'max_gust_24h_kmh': max((v for v in data['hourly']['wind_gusts_10m'][:24] if v is not None), default=None),
            'sunrise': data['daily']['sunrise'][0], 'sunset': data['daily']['sunset'][0],
            'attribution': 'Weather data by Open-Meteo.com (CC BY 4.0)', 'kind': 'model',
        }
    except (KeyError, IndexError, TypeError) as exc:
        raise Unavailable('Unexpected weather response') from exc
    _weather[place['id']] = (time.time(), result)
    return result


def api(path, params):
    """Return (status, payload) for /api/places* requests."""
    get_one = lambda key: params.get(key, [''])[0]
    try:
        if path == '/api/places':
            return 200, search(get_one('q'))
        if path == '/api/places/detail':
            return 200, get(get_one('id'))
        if path == '/api/places/map':
            return 200, map_layers(get_one('id'))
        if path == '/api/places/weather':
            return 200, weather(get_one('id'))
    except ValueError:
        return 404, {'error': 'Unknown place'}
    except Unavailable:
        return 503, {'error': 'External data source unavailable'}
    return 404, {'error': 'Not found'}
