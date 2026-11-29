"""Offline source tables relevant to a prepared incident, without changing its score."""
from datetime import datetime, timedelta, time
import json
from astral import Observer
from astral.sun import sun
from web.realdata import DATA, FILES, LOCAL, context_sources
from web.topology import city_point


def _read(name):
    path = DATA / name
    return json.loads(path.read_text()) if path.is_file() else None


def real_tables(city, incident_days):
    days = sorted(set(incident_days))
    if not days:
        return []
    first, last = days[0], days[-1]
    tables = []

    def add(id, title, origin, source, url, license, columns, rows, period, note=''):
        tables.append(dict(id=id, title=title, origin=origin, source=source, url=url,
                           license=license, fetched=None, columns=columns, rows=rows,
                           count=len(rows), period=period, note=note, score='Nevstupuje do skóre'))

    weather = _read(FILES[city] + '.json') if city in FILES else None
    if weather:
        h = weather['hourly']
        rows = [dict(time=t, precipitation=p, temperature=v) for t, p, v in
                zip(h['time'], h['precipitation'], h['temperature_2m']) if first <= t[:10] <= last]
        add('weather', 'Hodinové počasie · ' + city, 'Reálne', 'Open-Meteo archív',
            'https://open-meteo.com/en/docs/historical-weather-api', 'CC BY 4.0',
            ['time', 'precipitation', 'temperature'], rows, first + ' – ' + last,
            'Modelové a reanalyzované hodnoty, nie meranie na mieste; miestny čas')

    lat, lon = city_point(city)
    start, end = datetime.fromisoformat(first).date(), datetime.fromisoformat(last).date()
    rows = []
    day = start
    while day <= end:
        rows.append(dict(date=day.isoformat(), sunset=sun(Observer(lat, lon), date=day, tzinfo=LOCAL)['sunset'].isoformat(timespec='minutes')))
        day += timedelta(days=1)
    add('sunset', 'Astronomický západ slnka · ' + city, 'Vypočítané', 'Astral',
        'https://sffjunkie.github.io/astral/', 'Apache-2.0 (knižnica); vypočítané hodnoty',
        ['date', 'sunset'], rows, first + ' – ' + last,
        f'Vypočítané zo skutočných súradníc ({lat}, {lon}); miestny čas')

    kp = _read('gfz-kp.json')
    if kp:
        begin = datetime.combine(start, time.min, LOCAL)
        finish = datetime.combine(end + timedelta(days=1), time.min, LOCAL)
        rows = []
        for stamp, value, status in zip(kp['datetime'], kp['Kp'], kp['status']):
            instant = datetime.fromisoformat(stamp.replace('Z', '+00:00'))
            if instant < finish and instant + timedelta(hours=3) > begin:
                rows.append(dict(time=stamp, kp=value, status=status))
        add('kp', 'Geomagnetický index Kp', 'Reálne', 'GFZ Potsdam',
            'https://kp.gfz-potsdam.de/', kp.get('meta', {}).get('license', 'Neuvedená'),
            ['time', 'kp', 'status'], rows, first + ' – ' + last,
            'Globálny index, nie údaj pre mesto; trojhodinové intervaly v UTC prekrývajú miestne dni incidentu')

    works = _read('bratislava-rozkopavky.json') if city == 'Bratislava' else None
    if works:
        def date(value):
            return datetime.fromtimestamp(value / 1000, tz=LOCAL).date().isoformat() if value is not None else None
        rows = []
        for feature in works['features']:
            a = feature['attributes']
            begin, end_date = date(a.get('datum_vzniku')), date(a.get('termin_finalnej_upravy'))
            # A missing endpoint does not prove an unbounded interval.
            if begin and ((end_date and begin <= last and end_date >= first) or
                          (not end_date and first <= begin <= last)):
                rows.append(dict(address=a.get('adresa_rozkopavky'), district=a.get('mestska_cast'),
                                 kind=a.get('druh_rozkopavky'), title=a.get('predmet_nadpis'),
                                 start=begin, end=end_date))
        add('roadworks', 'Rozkopávky a uzávierky · Bratislava', 'Reálne', 'ArcGIS · Rozkopavky_CSO_view',
            'https://services8.arcgis.com/pRlN1m0su5BYaFAS/arcgis/rest/services/Rozkopavky_CSO_view/FeatureServer',
            'Vydavateľ licenciu neuvádza', ['address', 'district', 'kind', 'title', 'start', 'end'], rows,
            first + ' – ' + last, 'Záznamy prekrývajúce obdobie; bez dátumu konca iba tie, ktoré v ňom začali. Účet vydavateľa nie je overený ako oficiálny')
    atlas, holidays = context_sources(city, days)
    if atlas is not None:
        asns = ', '.join('AS' + str(a) for a in atlas['asns']) or 'žiadne známe'
        sym = [r for r in atlas['days'] if r['symptom'] and r['covered']]
        hours = f"{sum(r['offline_hours'] for r in sym):.1f}".replace('.', ',')
        note = (f"{atlas['probes']} meracích sond do 20 km. V dňoch s problémom: {sum(r['disconnects'] for r in sym)} odpojení, "
                f"{hours} hodiny bez pripojenia v spárovaných intervaloch. Sú to pripojenia dobrovoľníkov, "
                "odpojiť ich môže aj výpadok elektriny alebo majiteľ. Nemeria sieť tohto incidentu")
        rows = [dict(date=r['date'], symptom='áno' if r['symptom'] else 'nie', disconnects=r['disconnects'],
                     offline_hours=r['offline_hours'], coverage='úplné' if r['covered'] else 'neúplné') for r in atlas['days']]
        add('atlas', 'Dostupnosť sond RIPE Atlas · ' + city, 'Reálne', 'RIPE Atlas · meranie 7000',
            'https://atlas.ripe.net', 'Verejné dáta RIPE Atlas; komerčné použitie vyžaduje súhlas RIPE NCC',
            ['date', 'symptom', 'disconnects', 'offline_hours', 'coverage'], rows, first + ' – ' + last, note)
    if holidays is not None:
        rows = [dict(date=h['date'], name=h['name'], symptom='áno' if h['symptom'] else 'nie', types=h['types']) for h in holidays]
        add('holidays', 'Sviatky na Slovensku', 'Reálne', 'Nager.Date', 'https://date.nager.at/', 'MIT',
            ['date', 'name', 'symptom', 'types'], rows, first + ' – ' + last,
            'Kontext podľa lokálneho archívu Nager.Date pre rok 2026; typ rozlišuje verejný sviatok a pamätný deň')
    return tables
