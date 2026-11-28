"""Any Slovak municipality or locality: search, map layers and current weather.

Search and nearby localities are offline (web/places_sk.json, GeoNames, CC BY 4.0). The browser draws
OpenStreetMap tiles; the outline of a place comes from Nominatim and is cached on disk. Weather, sun and warnings come from
the drhouse.external providers (Open-Meteo, Astral, SHMU).
Only the place name and coordinates are sent to these services.
"""
import json
import math
import os
import re
import unicodedata
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from drhouse.external.http import tls_context
from drhouse.external.models import IncidentContext
from drhouse.external.service import run_providers

ROOT = Path(__file__).resolve().parent
CACHE = Path(os.environ.get('NEXUS_PLACES_CACHE') or ROOT.parent / 'data' / 'places_cache')
AGENT = {'User-Agent': 'network-diagnostics-demo/1.0'}
NOMINATIM = 'https://nominatim.openstreetmap.org/search'
FIELDS = ('id', 'name', 'kind', 'district', 'region', 'lat', 'lon', 'population', 'parent')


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


def _fetch(url, data=None, timeout=45):
    try:
        request = Request(url, data=urlencode(data).encode() if data else None, headers=AGENT)
        with urlopen(request, timeout=timeout, context=tls_context()) as response:
            return json.load(response)
    except (OSError, ValueError) as exc:
        raise Unavailable(str(exc)) from exc


def distance_km(lat1, lon1, lat2, lon2):
    x = math.radians(lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2))
    return 6371 * math.hypot(x, math.radians(lat2 - lat1))


def parts(identifier, limit=30):
    """Nearby localities from the offline list, nearest first."""
    place = get(identifier)
    whole_city = place['population'] > 100000
    found = []
    for other in places():
        if other['id'] == place['id'] or other['kind'] != 'cast':
            continue
        away = distance_km(place['lat'], place['lon'], other['lat'], other['lon'])
        own = other['parent'] == place['name'] and (whole_city or other['district'] == place['district'])
        if own or away <= (2.5 if place['kind'] == 'cast' else 4):
            found.append((not own, away, other))
    return [dict(item[2]) for item in sorted(found, key=lambda item: item[:2])[:limit]]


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


def boundary(identifier):
    place = get(identifier)
    cached = CACHE / f"boundary-{place['id']}.json"
    if cached.is_file():
        return json.loads(cached.read_text(encoding='utf-8'))
    result = {'boundary': _boundary(place)}
    CACHE.mkdir(parents=True, exist_ok=True)
    temporary = cached.with_suffix('.tmp')
    temporary.write_text(json.dumps(result), encoding='utf-8')
    temporary.replace(cached)
    return result


def weather(identifier, providers=None):
    """Current external evidence for a place: weather, sun and SHMU warnings (drhouse.external)."""
    place = get(identifier)
    context = IncidentContext(f"place-{place['id']}", place['lat'], place['lon'], datetime.now(ZoneInfo('Europe/Bratislava')),
                              location_name=place['name'], location_precision='city_centroid', lookback_hours=24)
    return {key: value.to_dict() for key, value in run_providers(context, providers).items()}


def api(path, params):
    """Return (status, payload) for /api/places* requests."""
    get_one = lambda key: params.get(key, [''])[0]
    try:
        if path == '/api/places':
            return 200, search(get_one('q'))
        if path == '/api/places/detail':
            return 200, get(get_one('id'))
        if path == '/api/places/parts':
            return 200, parts(get_one('id'))
        if path == '/api/places/boundary':
            return 200, boundary(get_one('id'))
        if path == '/api/places/weather':
            return 200, weather(get_one('id'))
    except ValueError:
        return 404, {'error': 'Unknown place'}
    except Unavailable:
        return 503, {'error': 'External data source unavailable'}
    return 404, {'error': 'Not found'}
