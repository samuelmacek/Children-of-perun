"""Weather context for planning field work, independent of diagnosis."""
import json
import math
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from drhouse.external.http import get, HttpError
from web import places

TZ = ZoneInfo('Europe/Bratislava')
LIMITS = {'gust_height': 40, 'gust_ground': 60, 'precipitation': 2, 'snowfall': 0.5, 'icing_temperature': 0}
HOURLY = ('temperature_2m', 'precipitation', 'snowfall', 'wind_gusts_10m', 'weather_code', 'soil_moisture_27_to_81cm')


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _date(value):
    return datetime.fromisoformat(value).replace(tzinfo=timezone.utc)


def fieldwork(identifier, work, now=None):
    if work not in ('height', 'ground'):
        return 400, {'error': 'Neplatný druh práce.'}
    try:
        place = places.get(identifier)
    except (ValueError, TypeError):
        return 404, {'error': 'Miesto sa nenašlo.'}
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    params = {'latitude': place['lat'], 'longitude': place['lon'], 'hourly': ','.join(HOURLY),
              'daily': 'sunrise,sunset', 'timezone': 'GMT', 'past_days': 8, 'forecast_days': 3}
    try:
        body, cached = get('https://api.open-meteo.com/v1/forecast?' + urlencode(params), ttl=900)
        data = json.loads(body)
        hourly = data['hourly']
        times = hourly['time']
        if not isinstance(times, list) or not times:
            raise ValueError('missing time')
        samples = {}
        for i, value in enumerate(times):
            try:
                dt = _date(value)
            except (ValueError, TypeError):
                continue
            row = {}
            for key in HOURLY:
                arr = hourly.get(key)
                if isinstance(arr, list) and i < len(arr) and _number(arr[i]):
                    row[key] = arr[i]
            samples[dt] = row
        daily = data.get('daily') or {}
        suns = []
        for rise, setting in zip(daily.get('sunrise') or [], daily.get('sunset') or []):
            try:
                suns.append((_date(rise), _date(setting)))
            except (ValueError, TypeError):
                pass
        start = now.replace(minute=0, second=0, microsecond=0)
        if start < now:
            start += timedelta(hours=1)
        rows = []
        gust_limit = LIMITS['gust_' + work]
        required = HOURLY[:5]
        for i in range(48):
            dt = start + timedelta(hours=i)
            # Only complete hours inside the next 48 hours are offered.
            if dt + timedelta(hours=1) > now + timedelta(hours=48):
                break
            sample = samples.get(dt, {})
            reasons = []
            if not all(k in sample for k in required) or not suns:
                reasons.append('Chýbajú údaje na posúdenie')
            if suns and not any(rise <= dt and dt + timedelta(hours=1) <= setting for rise, setting in suns):
                reasons.append('Tma alebo prechod cez východ či západ slnka')
            if sample.get('wind_gusts_10m', -1) >= gust_limit:
                reasons.append('Silné nárazy vetra')
            code = sample.get('weather_code')
            if code is not None and 95 <= code <= 99:
                reasons.append('Búrka')
            if sample.get('precipitation', -1) >= LIMITS['precipitation']:
                reasons.append('Výraznejšie zrážky')
            if sample.get('snowfall', -1) >= LIMITS['snowfall']:
                reasons.append('Výraznejšie sneženie')
            if code in (56, 57, 66, 67) or (sample.get('temperature_2m', 1) <= LIMITS['icing_temperature'] and sample.get('precipitation', 0) > 0):
                reasons.append('Mrznúci dážď alebo riziko námrazy')
            rows.append({'time': dt.astimezone(TZ).isoformat(), 'end': (dt + timedelta(hours=1)).astimezone(TZ).isoformat(), 'values': sample, 'reasons': reasons})
        window = None
        for i, row in enumerate(rows):
            if i + 1 < len(rows) and not row['reasons'] and not rows[i + 1]['reasons']:
                j = i + 2
                while j < len(rows) and not rows[j]['reasons']:
                    j += 1
                window = {'start': row['time'], 'end': rows[j-1]['end']}
                break
        last = now.replace(minute=0, second=0, microsecond=0)
        past = [samples.get(last - timedelta(hours=i), {}) for i in range(1, 169)]
        context = {}
        if all('precipitation' in row for row in past):
            context['precipitation_7d_mm'] = round(sum(row['precipitation'] for row in past), 1)
        current_soil = samples.get(last, {}).get('soil_moisture_27_to_81cm')
        old_soil = samples.get(last - timedelta(days=7), {}).get('soil_moisture_27_to_81cm')
        if current_soil is not None:
            context['soil_moisture'] = current_soil
            if old_soil is not None:
                context['soil_change_7d'] = round(current_soil - old_soil, 4)
        return 200, {'place': place['name'], 'work': work, 'limits': LIMITS, 'hours': rows, 'window': window,
                     'context': context, 'retrieved_at': now.astimezone(TZ).isoformat(), 'cached': cached}
    except (HttpError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
        return 503, {'error': 'Predpoveď sa nepodarilo načítať. Skontrolujte pripojenie a skúste to neskôr.'}
