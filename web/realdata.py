"""Offline real-world context for fictional situations; never changes engine input."""
from datetime import datetime, timedelta
from pathlib import Path
import json
from zoneinfo import ZoneInfo

from astral import Observer
from astral.sun import sun
from drhouse.core.engine import Engine, find_case
from web.api import SITUATIONS, _situation_dataset, symptom_rows
from web.topology import city_point

DATA = Path(__file__).resolve().parent.parent / 'data' / 'real_weather'
FILES = {'Bratislava': 'bratislava', 'Trnava': 'trnava', 'Prešov': 'presov',
         'Žilina': 'zilina', 'Banská Bystrica': 'banska-bystrica', 'Trenčín': 'trencin'}
LOCAL = ZoneInfo('Europe/Bratislava')


def realdata(identifier):
    if identifier not in SITUATIONS:
        raise ValueError('Unknown situation')
    city, _, case, scenario, seed, *_ = SITUATIONS[identifier]
    ds = _situation_dataset(case, scenario, seed)
    engine = Engine(ds, find_case(ds.case))
    times = symptom_rows(engine.ctx)[engine.ctx.time_col]
    hours = {t.to_pydatetime().replace(minute=0, second=0, microsecond=0) + timedelta(hours=offset)
             for t in times for offset in (-1, 0, 1)}
    days = sorted({t.date().isoformat() for t in times})
    result = {'city': city, 'case': case, 'incident_days': days, 'weather': None, 'sunset': None, 'kp': None, 'roadworks': None}
    data = json.loads((DATA / (FILES[city] + '.json')).read_text()) if city in FILES else None
    hourly = data['hourly'] if data else {'time': [], 'precipitation': [], 'temperature_2m': []}
    sim = {str(row.time): (float(row.rain_mm), float(row.temp_c)) for row in ds.tables['weather'].itertuples()} if 'weather' in ds.tables else {}
    rows = []
    for stamp, rain, temp in zip(hourly['time'], hourly['precipitation'], hourly['temperature_2m']):
        dt = datetime.fromisoformat(stamp)
        if dt in hours:
            simulated = sim.get(str(dt))
            rows.append({'time': stamp, 'rain': rain, 'temperature': temp,
                         'simulated_rain': simulated[0] if simulated else None,
                         'simulated_temperature': simulated[1] if simulated else None})
    if data:
        result['weather'] = {'rows': rows, 'requested_hours': len(hours), 'latitude': data['latitude'], 'longitude': data['longitude']}
    if days:
        lat, lon = city_point(city)
        day = datetime.fromisoformat(days[0]).date()
        actual = sun(Observer(lat, lon), date=day, tzinfo=LOCAL)['sunset']
        simulated = None
        difference = None
        if 'sun' in ds.tables:
            matches = ds.tables['sun'].loc[ds.tables['sun']['date'] == days[0], 'sunset']
            if not matches.empty:
                simulated = str(matches.iloc[0])
                approximate = datetime.fromisoformat(days[0] + 'T' + simulated).replace(tzinfo=LOCAL)
                difference = round((actual - approximate).total_seconds() / 60, 1)
        result['sunset'] = {'date': days[0], 'real': actual.strftime('%H:%M'), 'simulated': simulated,
                            'difference_minutes': difference, 'latitude': lat, 'longitude': lon}
    if city == 'Bratislava':
        source = json.loads((DATA / 'bratislava-rozkopavky.json').read_text())
        def local_date(value):
            return datetime.fromtimestamp(value / 1000, tz=LOCAL).date().isoformat() if value is not None else None

        works = []
        for feature in source['features']:
            attrs = feature['attributes']
            works.append({'address': attrs.get('adresa_rozkopavky'),
                          'district': attrs.get('mestska_cast'),
                          'kind': attrs.get('druh_rozkopavky'),
                          'title': attrs.get('predmet_nadpis'),
                          'start': local_date(attrs.get('datum_vzniku')),
                          'end': local_date(attrs.get('termin_finalnej_upravy'))})
        works.sort(key=lambda work: ('Verejné_osvetlenie' not in (work['kind'] or ''),
                                     work['start'] or '', work['address'] or ''))
        result['roadworks'] = {'start': '2026-10-01', 'end': '2026-11-14',
                               'total': len(works),
                               'started': sum(1 for work in works if work['start'] and
                                              '2026-10-01' <= work['start'] <= '2026-11-14'),
                               'entries': works}
    if case == 'cell_gps' and data:
        kp = json.loads((DATA / 'gfz-kp.json').read_text())
        daily = {}
        for stamp, value in zip(kp['datetime'], kp['Kp']):
            if value is None:
                continue
            start = datetime.fromisoformat(stamp.replace('Z', '+00:00'))
            # A three-hour UTC Kp interval can cross local midnight.
            covered = {start.astimezone(LOCAL).date(), (start + timedelta(hours=3) - timedelta(microseconds=1)).astimezone(LOCAL).date()}
            for day in covered:
                key = day.isoformat()
                daily[key] = max(daily.get(key, 0), value)
        # Restrict comparison to the local days covered by the weather archive.
        first, last = hourly['time'][0][:10], hourly['time'][-1][:10]
        result['kp'] = {'incident': [{'date': d, 'max': daily.get(d)} for d in days],
                        'other': [{'date': d, 'max': v} for d, v in sorted(daily.items()) if first <= d <= last and d not in days],
                        'start': first, 'end': last}
    return result
