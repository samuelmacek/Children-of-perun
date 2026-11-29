"""Offline real-world context for fictional situations; never changes engine input."""
from datetime import datetime, timedelta, time, timezone
from urllib.parse import parse_qs, urlparse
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



def context_sources(city, days):
    """Summarize archived events within the inclusive local incident window."""
    if not days:
        return None, None
    first, last = min(days), max(days)
    start = datetime.combine(datetime.fromisoformat(first).date(), time.min, LOCAL).astimezone(timezone.utc)
    end = datetime.combine(datetime.fromisoformat(last).date() + timedelta(days=1), time.min, LOCAL).astimezone(timezone.utc)
    holiday_path = DATA / 'sviatky-sk-2026.json'
    holidays = None
    if holiday_path.is_file():
        holidays = [dict(date=h['date'], name=h['localName'], symptom=h['date'] in days,
                         types=', '.join(h.get('types', [])))
                    for h in json.loads(holiday_path.read_text()) if first <= h['date'] <= last]
    path = DATA / 'ripe-atlas-sk.json'
    atlas = None
    if path.is_file():
        source = json.loads(path.read_text())
        slug = FILES.get(city)
        if slug in source['towns']:
            ids = set(source['towns'][slug])
            asns = sorted({p['asn_v4'] for p in source['probes'] if p['id'] in ids and p.get('asn_v4') is not None})
            params = parse_qs(urlparse(source['url']).query)
            coverage_start = datetime.fromtimestamp(int(params['start'][0]), timezone.utc)
            coverage_end = datetime.fromtimestamp(int(params['stop'][0]), timezone.utc)
            daily = []
            day = datetime.fromisoformat(first).date()
            while day.isoformat() <= last:
                a = datetime.combine(day, time.min, LOCAL).astimezone(timezone.utc)
                b = datetime.combine(day + timedelta(days=1), time.min, LOCAL).astimezone(timezone.utc)
                daily.append(dict(date=day.isoformat(), symptom=day.isoformat() in days,
                                  disconnects=0, offline_seconds=0, covered=a >= coverage_start and b <= coverage_end))
                day += timedelta(days=1)
            by_day = {r['date']: r for r in daily}
            events = sorted((e for e in source['events'] if e['prb_id'] in ids and e.get('event') in ('connect', 'disconnect')),
                            key=lambda e: e['timestamp'])
            pending, unmatched_connect, unmatched_disconnect = {}, 0, 0
            for event in events:
                instant = datetime.fromtimestamp(event['timestamp'], timezone.utc)
                probe = event['prb_id']
                if event['event'] == 'disconnect':
                    local_day = instant.astimezone(LOCAL).date().isoformat()
                    if start <= instant < end:
                        by_day[local_day]['disconnects'] += 1
                    if probe in pending:
                        unmatched_disconnect += 1
                    pending[probe] = instant
                elif probe in pending:
                    a, b = max(pending.pop(probe), start, coverage_start), min(instant, end, coverage_end)
                    while a < b:
                        local_day = a.astimezone(LOCAL).date()
                        next_day = datetime.combine(local_day + timedelta(days=1), time.min, LOCAL).astimezone(timezone.utc)
                        stop = min(b, next_day)
                        by_day[local_day.isoformat()]['offline_seconds'] += (stop - a).total_seconds()
                        a = stop
                else:
                    unmatched_connect += 1
            unmatched_disconnect += len(pending)
            for row in daily:
                row['offline_hours'] = round(row.pop('offline_seconds') / 3600, 2)
            atlas = dict(probes=len(ids), asns=asns, days=daily,
                         unmatched_connect=unmatched_connect, unmatched_disconnect=unmatched_disconnect,
                         coverage_start=coverage_start.isoformat(), coverage_end=coverage_end.isoformat())
    return atlas, holidays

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
    result['atlas'], result['holidays'] = context_sources(city, days)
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
        result['sunset'] = {'date': days[0], 'real': actual.strftime('%H:%M:%S'), 'simulated': simulated,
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
