"""Sample transport topology for the map.

The synthetic datasets contain no coordinates and no transport topology, and
OSM cannot tell us an operator's real routes.  Everything here is therefore a
clearly labelled sample: city centres come from the offline place list, while
exchanges, aggregation nodes, cards and sectors are placed around them at
illustrative offsets.  The payload always carries ``sample=True`` and a Slovak
label; nothing in this module is presented as the real network of an operator.

The module only describes; it does not diagnose.  The cause location is
revealed only when the engine reports DIAGNOSED, and all counts come from the
source-gated incident payload.
"""
from __future__ import annotations

import json
from pathlib import Path
from collections import Counter, defaultdict

from web import places

# Regions only group sample aggregation nodes; they are not operator data.
REGIONS = {
    'Bratislava': 'západ', 'Trnava': 'západ', 'Nitra': 'západ',
    'Trenčín': 'sever', 'Žilina': 'sever',
    'Banská Bystrica': 'stred',
    'Prešov': 'východ', 'Košice': 'východ', 'Poprad': 'východ',
}
REGION_NAMES = {'západ': 'Západný agregačný uzol',
                'sever': 'Severný agregačný uzol',
                'stred': 'Stredný agregačný uzol',
                'východ': 'Východný agregačný uzol'}
SAMPLE_LABEL = 'Ukážková trasa, nie skutočná sieť operátora'
SUSPECT_LABEL = 'podozrivé, nepotvrdené'

# Where the leading hypothesis would sit on the sample route.  A hypothesis
# without a mapping simply has no highlighted location.
DSL_CAUSE = {
    'congestion': ('dslam', 'preťažený uplink DSLAM'),
    'card_fault': ('card', 'chybná linková karta'),
    'water_ingress': ('street', 'voda v káblovom spoji'),
    'rein_led': ('street', 'rušenie z pouličného osvetlenia'),
}
MOBILE_CAUSE = {
    'commuter_load': ('site', 'preťažené stanovište'),
    'hw_fault': ('sector', 'chybná anténa v sektore'),
    'sw_regression': ('site', 'regresia softvéru na stanovišti'),
    'interference': ('sector', 'externé rádiové rušenie'),
    'gps_timing': ('site', 'strata časovania GPS na stanovišti'),
}


ANCHOR_NOTE = ('Poloha: skutočný stožiar alebo veža z OpenStreetMap. Jeho úloha v tejto '
               'trase, majiteľ aj prepojenia sú vymyslené (ukážkové).')
SAMPLE_NOTE = 'Poloha aj prepojenie sú vymyslené (ukážkové).'


def _anchors(city):
    """Real mapped masts near a city, nearest first (saved OpenStreetMap snapshot)."""
    path = Path(__file__).with_name('route_anchors.json')
    if not path.is_file():
        return []
    return json.loads(path.read_text(encoding='utf-8'))['cities'].get(city, [])


def _place_on_masts(nodes, city):
    """Move network nodes onto real masts; roles and links stay illustrative.

    Sectors follow their site, cards and streets keep their sample offset from
    the DSLAM, so only the positions of mapped objects are presented as real.
    """
    from web.clusters import _haversine

    for node in nodes:
        node['position'], node['position_note'] = 'sample', SAMPLE_NOTE
    free = list(_anchors(city))
    if not free:
        return
    origin = {}

    def take(node, min_km=0.0, from_node=None):
        for index, mast in enumerate(free):
            if from_node is None or _haversine(from_node['lat'], from_node['lon'],
                                               mast['lat'], mast['lon']) >= min_km:
                free.pop(index)
                origin[node['id']] = (node['lat'], node['lon'])
                node['lat'], node['lon'] = mast['lat'], mast['lon']
                node['position'], node['position_note'] = 'osm', ANCHOR_NOTE
                return

    sites = [n for n in nodes if n['kind'] == 'site']
    hub = next((n for n in nodes if n['kind'] == 'dslam'), sites[0] if sites else None)
    if hub is None:
        return
    take(hub)
    for node in sites:
        if node is not hub:
            take(node, 0.5, hub)
    for kind, distance in (('aggregation', 2.0), ('core', 4.0)):
        for node in nodes:
            if node['kind'] == kind:
                take(node, distance, hub)
    old = origin.get(hub['id'])
    for node in nodes:
        if node['kind'] == 'sector':
            site_id = node['id'].rsplit(':', 1)[0].replace('sector:', 'site:', 1)
            parent = next((site for site in sites if site['id'] == site_id), hub)
            node['lat'], node['lon'] = parent['lat'], parent['lon']
            node['position_note'] = 'Sektor je pri svojom vysielači; jeho smer a dosah sú ukážkové.'
        elif node['kind'] in ('card', 'street') and old:
            node['lat'] = round(node['lat'] + hub['lat'] - old[0], 5)
            node['lon'] = round(node['lon'] + hub['lon'] - old[1], 5)


def city_point(city):
    found = [place for place in places.search(city, 8) if place['name'] == city]
    if found:
        return float(found[0]['lat']), float(found[0]['lon'])
    return 48.7, 19.5


def _offset(lat, lon, dx, dy):
    """Small illustrative offset; ~0.01° is about a kilometre."""
    return round(lat + dy, 5), round(lon + dx, 5)


def _node(identifier, name, kind, point, status='normal', affected=0, total=0, note=None):
    return {'id': identifier, 'name': name, 'kind': kind,
            'lon': point[1], 'lat': point[0], 'status': status,
            'affected': affected, 'total': total, 'note': note}


def _segment(identifier, kind, start, end, status='normal', carries=None, note=None):
    return {'id': identifier, 'type': kind, 'from': start['id'], 'to': end['id'],
            'from_name': start['name'], 'to_name': end['name'], 'status': status,
            'carries': carries or [], 'note': note}


def _affected_entities(state):
    return {record['entity'] for record in (state.get('records') or [])}


def _mark(status, affected):
    return status if affected else 'normal'


def _dsl_route(state, alive, cause):
    """Core → exchange/DSLAM → line card → street and affected lines."""
    inventory = state.get('inventory') or []
    key = state.get('inventory_key') or 'line_id'
    hit = _affected_entities(state)
    city = state['title'].split(' · ')[0]
    lat, lon = city_point(city)
    core = _node('core', 'Jadro siete', 'core', _offset(lat, lon, 0, .042))
    agg = _node('aggregation', 'Krajský agregačný uzol', 'aggregation',
                _offset(lat, lon, 0, .028))
    dslam = _node('dslam', 'Ústredňa a DSLAM', 'dslam', _offset(lat, lon, 0, .010))
    segments = [_segment('core-agg', 'fiber', core, agg,
                         carries=[{'label': 'spojené ústredne', 'count': 1}]),
                _segment('agg-dslam', 'fiber', agg, dslam,
                         carries=[{'label': 'prístupové linky v evidencii', 'count': len(inventory)}])]
    nodes = [core, agg, dslam]
    streets = defaultdict(lambda: {'total': 0, 'affected': 0, 'lines': []})
    cards = defaultdict(lambda: {'total': 0, 'affected': 0, 'streets': set()})
    card_streets = defaultdict(lambda: {'total': 0, 'affected': 0})
    dslam_total = defaultdict(int)
    for row in inventory:
        street = str(row.get('street') or '')
        card = str(row.get('card') or '')
        modem = str(row.get('dslam') or '')
        line = str(row.get(key) or '')
        if street:
            streets[street]['total'] += 1
            streets[street]['lines'].append(line)
            if line in hit:
                streets[street]['affected'] += 1
        if card:
            cards[card]['total'] += 1
            if street:
                cards[card]['streets'].add(street)
                card_streets[(card, street)]['total'] += 1
                if line in hit:
                    card_streets[(card, street)]['affected'] += 1
            if line in hit:
                cards[card]['affected'] += 1
        if modem:
            dslam_total[modem] += 1
    if not inventory:
        placeholder = _node('access', 'Prístupová sieť', 'street',
                            _offset(lat, lon, 0, -.014), note='Evidencia liniek nebola preverená.')
        nodes.append(placeholder)
        segments.append(_segment('dslam-access', 'access', dslam, placeholder,
                                 note='Bez evidencie nie je čo zobraziť.'))
        return nodes, segments, [], None
    dslam['affected'] = sum(streets[s]['affected'] for s in streets)
    dslam['total'] = len(inventory)
    dslam['status'] = _mark('affected', dslam['affected'])
    card_nodes = []
    for index, (card, info) in enumerate(sorted(cards.items())):
        point = _offset(lat, lon, -.028 + index * .028, -.014)
        node = _node('card:' + card, card, 'card', point,
                     _mark('affected', info['affected']), info['affected'], info['total'])
        card_nodes.append(node)
        nodes.append(node)
        segments.append(_segment('dslam-' + card, 'access', dslam, node,
                                 _mark('affected', info['affected']),
                                 [{'label': 'linky na karte', 'count': info['total']},
                                  {'label': 'ulice', 'count': len(info['streets'])}]))
    street_nodes = []
    ordered = sorted(streets.items(), key=lambda item: (-item[1]['affected'], item[0]))[:8]
    for index, (street, info) in enumerate(ordered):
        point = _offset(lat, lon, -.028 + index * .008, -.034)
        node = _node('street:' + street, street, 'street', point,
                     _mark('affected', info['affected']), info['affected'], info['total'],
                     note='Ukážková poloha ulice, nie adresa.')
        street_nodes.append(node)
        nodes.append(node)
        parents = [(card, counts) for (card, name), counts in sorted(card_streets.items())
                   if name == street]
        for card, counts in parents:
            start = next(item for item in card_nodes if item['id'] == 'card:' + card)
            segments.append(_segment('card-street:' + card + ':' + street, 'access', start, node,
                                     _mark('affected', counts['affected']),
                                     [{'label': 'dotknuté linky na karte v ulici', 'count': counts['affected']},
                                      {'label': 'linky na karte v ulici', 'count': counts['total']}]))
        if not parents:
            segments.append(_segment('dslam-street:' + street, 'access', dslam, node,
                                     _mark('affected', info['affected']),
                                     [{'label': 'dotknuté linky v ulici', 'count': info['affected']},
                                      {'label': 'linky v ulici', 'count': info['total']}]))
    cause_node = None
    if alive and cause:
        kind, why = cause
        pool = {'dslam': [dslam], 'card': card_nodes, 'street': street_nodes}.get(kind, [])
        if pool:
            cause_node = max(pool, key=lambda node: node['affected'])
            cause_node['note'] = why
    return nodes, segments, street_nodes, cause_node


def _mobile_route(state, alive, cause):
    """Affected cells and sectors → site → transport → aggregation → core."""
    inventory = state.get('inventory') or []
    key = state.get('inventory_key') or 'cell_id'
    hit = _affected_entities(state)
    city = state['title'].split(' · ')[0]
    lat, lon = city_point(city)
    core = _node('core', 'Jadro siete', 'core', _offset(lat, lon, 0, .048))
    agg = _node('aggregation', REGION_NAMES.get(REGIONS.get(city), 'Agregačný uzol'),
                'aggregation', _offset(lat, lon, 0, .032))
    nodes = [core, agg]
    segments = [_segment('core-agg', 'fiber', core, agg,
                         carries=[{'label': 'agregačné okruhy', 'count': 1}])]
    if not inventory:
        site = _node('site', 'Vysielač', 'site', _offset(lat, lon, 0, 0),
                     note='Evidencia buniek nebola preverená.')
        nodes.append(site)
        segments.append(_segment('agg-site', 'fiber', agg, site))
        return nodes, segments, [], None
    sites = defaultdict(lambda: {'total': 0, 'affected': 0, 'sectors': set()})
    sectors = defaultdict(lambda: {'total': 0, 'affected': 0, 'cells': []})
    for row in inventory:
        site_id = str(row.get('site') or '')
        sector = str(row.get('sector') or '')
        cell = str(row.get(key) or '')
        if site_id:
            sites[site_id]['total'] += 1
            if sector:
                sites[site_id]['sectors'].add(sector)
            if cell in hit:
                sites[site_id]['affected'] += 1
        if sector:
            sectors[(site_id, sector)]['total'] += 1
            sectors[(site_id, sector)]['cells'].append(cell)
            if cell in hit:
                sectors[(site_id, sector)]['affected'] += 1
    main = max(sites.items(), key=lambda item: (item[1]['affected'], item[1]['total']))[0]
    site = _node('site:' + main, main, 'site', _offset(lat, lon, 0, 0),
                 _mark('affected', sites[main]['affected']),
                 sites[main]['affected'], sites[main]['total'],
                 note='Poloha je stred mesta; presné miesto vysielača v dátach nie je.')
    nodes.append(site)
    segments.append(_segment('agg-site', 'fiber', agg, site,
                             _mark('affected', sites[main]['affected']),
                             [{'label': 'bunky na stanovišti', 'count': sites[main]['total']},
                              {'label': 'sektory', 'count': len(sites[main]['sectors'])}]))
    site_nodes = {main: site}
    for site_id, info in sorted(sites.items()):
        if site_id == main:
            continue
        node = _node('site:' + site_id, site_id, 'site', _offset(lat, lon, .026, -.012),
                     _mark('affected', info['affected']), info['affected'], info['total'])
        nodes.append(node)
        site_nodes[site_id] = node
        segments.append(_segment('agg-' + node['id'], 'fiber', agg, node,
                                 _mark('affected', info['affected']),
                                 [{'label': 'bunky na stanovišti', 'count': info['total']}]))
    sector_items = []
    for index, ((site_id, sector), info) in enumerate(
            sorted(sectors.items(), key=lambda item: (-item[1]['affected'], item[0]))[:6]):
        parent = site_nodes.get(site_id)
        if parent is None:
            continue
        start = 15 + index * 56
        item = {'id': f'sector:{site_id}:{sector}', 'label': sector,
                'node': parent['id'], 'start': start, 'end': start + 56,
                'radius_km': 1.2, 'affected': info['affected'], 'total': info['total'],
                'cells': info['cells'][:60]}
        sector_items.append(item)
        sector_node = _node('sector:' + site_id + ':' + sector,
                            'Sektor ' + sector, 'sector', (parent['lat'], parent['lon']),
                            _mark('affected', info['affected']),
                            info['affected'], info['total'],
                            note='Výseč je ukážkový odhad pokrytia, nie meranie signálu.')
        nodes.append(sector_node)
        segments.append(_segment('site-' + sector_node['id'], 'radio', parent, sector_node,
                                 _mark('affected', info['affected']),
                                 [{'label': 'dotknuté bunky', 'count': info['affected']},
                                  {'label': 'bunky v sektore', 'count': info['total']}]))
    cause_node = None
    if alive and cause:
        kind, why = cause
        if kind == 'core':
            cause_node = core
        elif kind == 'aggregation':
            cause_node = agg
        elif kind == 'site':
            cause_node = site
        elif kind == 'sector':
            pool = [node for node in nodes if node['kind'] == 'sector']
            cause_node = max(pool, key=lambda node: node['affected']) if pool else None
        if cause_node:
            cause_node['note'] = why
    return nodes, segments, sector_items, cause_node


def route_view(state, identifier=None, related=None):
    """Build the sample route payload for one incident state."""
    report = state.get('report') or {}
    status = report.get('status')
    analytics = state.get('analytics') or {}
    leader = ((analytics.get('why') or {}).get('leader') or {})
    hypothesis = leader.get('id')
    case = state.get('case')
    consulted = {source['id'] for source in state.get('sources', [])
                 if source['enabled'] and source['consulted']}
    symptom_source = state.get('symptom_source')
    symptom_seen = bool(state.get('records')) and (symptom_source in consulted)
    inventory_seen = bool(state.get('inventory'))
    diagnosed = status == 'DIAGNOSED' and symptom_seen
    suspect = (not diagnosed and inventory_seen and symptom_seen
               and int(state.get('step') or 0) > 0
               and hypothesis not in (None, 'unknown'))
    if case == 'hero_dsl':
        mapping, builder = DSL_CAUSE, _dsl_route
    elif case == 'cell_gps':
        mapping, builder = MOBILE_CAUSE, _mobile_route
    else:
        mapping, builder = {}, None
    cause = mapping.get(hypothesis) if (diagnosed or suspect) else None
    nodes, segments, areas, cause_node = (builder(state, diagnosed or suspect, cause)
                                          if builder else ([], [], [], None))
    _place_on_masts(nodes, state['title'].split(' · ')[0])
    if cause_node is not None and not diagnosed:
        cause_node['status'] = 'suspect'
        cause_node['note'] = (cause_node.get('note') or '') + ' · ' + SUSPECT_LABEL
    elif cause_node is not None:
        cause_node['status'] = 'cause'
    # A cause node makes the segments that touch it part of the affected route,
    # but only a diagnosed cause is drawn as the cause itself.
    by_id = {node['id']: node for node in nodes}
    for segment in segments:
        endpoints = [by_id.get(segment['from']), by_id.get(segment['to'])]
        if any(node and node['status'] in ('cause', 'suspect') for node in endpoints):
            segment['status'] = 'cause' if any(
                node and node['status'] == 'cause' for node in endpoints) else 'suspect'
        elif any(node and node['status'] == 'affected' for node in endpoints):
            segment['status'] = 'affected'
    affected = _affected_entities(state)
    counts = Counter()
    for row in state.get('inventory') or []:
        identifier = str(row.get(state.get('inventory_key') or '') or '')
        if identifier in affected:
            counts[row.get('street') or row.get('sector') or row.get('site') or '?'] += 1
    impact = {
        'affected': len(affected),
        'unit': {'hero_dsl': 'liniek', 'cell_gps': 'buniek', 'churn_sms': 'zákazníkov'}.get(case, 'prvkov'),
        'lines': len(affected) if case == 'hero_dsl' else 0,
        'cells': len(affected) if case == 'cell_gps' else 0,
        'groups': [{'name': name, 'count': count} for name, count in counts.most_common(6)],
        'dependent_nodes': [
            {'id': node['id'], 'name': node['name'], 'kind': node['kind'],
             'affected': node['affected'], 'total': node['total']}
            for node in nodes if node['affected'] and node['kind'] in
            ('card', 'street', 'sector', 'site')],
        'place': state['title'].split(' · ')[0],
        'coverage_note': ('Tvar a dosah pokrytia je ukážkový odhad, nie meranie signálu '
                          'ani skutočné pokrytie operátora. Počet obyvateľov ani zákazníkov '
                          'z dát neodvodzujeme.'),
    }
    notes = []
    city = state['title'].split(' · ')[0]
    center_lat, center_lon = city_point(city)
    if not symptom_seen:
        notes.append('Príznaky ešte neboli preverené, preto trasa nevyznačuje dotknuté úseky.')
    if not inventory_seen:
        notes.append('Evidencia entít ešte nebola preverená, preto trasa neuvádza karty, ulice ani bunky.')
    if status and status != 'DIAGNOSED' and inventory_seen and int(state.get('step') or 0) > 0:
        notes.append('Príčina nie je potvrdená. Miesto na trase je len podozrivé, nie potvrdené.')
    return {
        'situation': identifier or state.get('id'),
        'title': state.get('title'),
        'case': case,
        'sample': True,
        'sample_label': SAMPLE_LABEL,
        'center': {'lat': center_lat, 'lon': center_lon},
        'region': REGIONS.get(state['title'].split(' · ')[0]),
        'status': status,
        'cause_confirmed': bool(diagnosed and builder is not None),
        'cause': ({'id': cause_node['id'], 'name': cause_node['name'],
                   'kind': cause_node['kind'], 'note': cause_node.get('note')}
                  if cause_node else None),
        'nodes': nodes,
        'segments': segments,
        'sectors': areas,
        'impact': impact,
        'related': (related or []) if symptom_seen else [],
        'notes': notes,
    }


def related_situations(identifier, limit=4):
    """Possible links between demo incidents; never proof and never a score input.

    Only the sample route (shared aggregation node) and proximity are used.
    Change logs are not compared: they may not have been consulted, and the
    synthetic generators reuse the same site IDs and changes across cities, so
    a match is not evidence of a shared change or device.
    """
    from web.api import SITUATIONS, _situation_dataset
    from drhouse.core.engine import Engine

    if identifier not in SITUATIONS:
        return []
    city, _, case, scenario, seed, _, _ = SITUATIONS[identifier]
    own = _situation_dataset(case, scenario, seed)
    own_onset = Engine(own).ctx.onset
    out = []
    for other, (other_city, _, other_case, other_scen, other_seed, _, _) in SITUATIONS.items():
        if other == identifier:
            continue
        ds = _situation_dataset(other_case, other_scen, other_seed)
        reasons = []
        if REGIONS.get(city) and REGIONS.get(city) == REGIONS.get(other_city):
            reasons.append('spoločný vyššie položený uzol na ukážkovej trase: '
                           + REGION_NAMES[REGIONS[city]])
        other_lat, other_lon = city_point(other_city)
        self_lat, self_lon = city_point(city)
        from web.clusters import _haversine
        km = _haversine(self_lat, self_lon, other_lat, other_lon)
        if km <= 5.0:
            reasons.append(f'blízkosť v čase a mieste (približne {km:.0f} km); '
                           'blízkosť sama o sebe nemení skóre ani stav diagnózy')
        if not reasons:
            continue
        onset = Engine(ds).ctx.onset
        hours = abs((onset - own_onset).total_seconds()) / 3600 if onset and own_onset else None
        if hours is not None and hours > 24:
            continue
        out.append({'id': other, 'city': other_city,
                    'title': SITUATIONS[other][0] + ' · ' + SITUATIONS[other][1],
                    'reasons': reasons, 'strength': 'weak',
                    'hours_apart': round(hours, 1) if hours is not None else None,
                    'note': 'možná súvislosť, nepotvrdená'})
    out.sort(key=lambda item: item['id'])
    return out[:limit]
