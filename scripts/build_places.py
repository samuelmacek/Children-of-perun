"""Build web/places_sk.json from the GeoNames Slovakia dump.

Source: https://download.geonames.org/export/dump/SK.zip (GeoNames, CC BY 4.0).
Usage: python scripts/build_places.py path/to/SK.zip
"""
import json
import sys
import unicodedata
import zipfile
from pathlib import Path

REGIONS = {'01': 'Banskobystrický', '02': 'Bratislavský', '03': 'Košický', '04': 'Nitriansky',
           '05': 'Prešovský', '06': 'Trenčiansky', '07': 'Trnavský', '08': 'Žilinský'}

CITIES = ('Bratislava', 'Košice')


def key(text):
    return ''.join(c for c in unicodedata.normalize('NFKD', text) if not unicodedata.combining(c)).casefold()


def build(archive):
    with zipfile.ZipFile(archive) as z:
        rows = [line.split('\t') for line in z.read('SK.txt').decode('utf-8').splitlines()]
    districts = {r[11]: r[1] for r in rows if r[7] == 'ADM2'}
    settlements = [r for r in rows if r[6] == 'P' and r[7] not in ('PPLH', 'PPLQ', 'PPLW')]
    by_name = {}
    for r in settlements:
        by_name.setdefault((key(r[1]), r[11]), []).append(r)
    municipalities = {r[12]: r for r in rows if r[7] == 'ADM3'}
    places, used = [], set()

    def add(row, kind, point, parent=''):
        district = districts.get(row[11], '')
        places.append([int(row[0]), row[1], kind, district.removeprefix('Okres ').removeprefix('District of ').replace('Kosice-okolie', 'Košice-okolie'),
                       REGIONS.get(row[10], ''), round(float(point[4]), 5), round(float(point[5]), 5),
                       int(point[14] or 0), parent])

    names = set()
    for r in municipalities.values():
        # Bratislava and Košice boroughs are registered as "City-Borough"; show them as parts of the city.
        city, _, borough = (x.strip() for x in r[1].partition('-'))
        if not (borough and city in CITIES):
            city, borough = '', r[1]
        names.add((key(borough), r[11]))
        # A settlement point marks the village itself; the area centroid can fall into a forest.
        match = max(by_name.get((key(borough), r[11]), []), key=lambda x: int(x[14] or 0), default=None)
        if match:
            used.add(match[0])
        add([*r[:1], borough, *r[2:]], 'cast' if city else 'obec', match or r, city)
    for r in settlements:
        if r[1] in CITIES and int(r[14] or 0) > 100000:
            add(r, 'obec', r, '')  # the whole city
            continue
        if r[0] in used or (key(r[1]), r[11]) in names:
            continue
        parent = municipalities.get(r[12])
        city = parent[1].partition('-')[0].strip() if parent else ''
        add(r, 'cast', r, city)
    places.sort(key=lambda p: (-p[7], p[1], p[0]))
    return places


if __name__ == '__main__':
    result = build(sys.argv[1])
    target = Path(__file__).resolve().parent.parent / 'web' / 'places_sk.json'
    payload = {'source': 'GeoNames (https://www.geonames.org), CC BY 4.0', 'places': result}
    target.write_text(json.dumps(payload, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8', newline='\n')
    kinds = [p[2] for p in result]
    print(f"{kinds.count('obec')} municipalities, {kinds.count('cast')} localities, {target.stat().st_size} B")
