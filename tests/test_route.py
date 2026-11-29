"""Sample route on the map: payload, gating, impact and shared map component."""
import json
import re

import pytest

from web.api import SITUATIONS, investigate_situation, route_situation
from web.analytics import analytics_markdown

NETWORK = [key for key, value in SITUATIONS.items() if value[2] in ('hero_dsl', 'cell_gps')]


@pytest.mark.parametrize('identifier', list(SITUATIONS))
def test_route_payload_is_json_safe_and_clearly_sample(identifier):
    payload = route_situation(identifier, 0)
    json.dumps(payload, ensure_ascii=False, allow_nan=False)
    assert payload['sample'] is True
    assert 'Ukážková trasa' in payload['sample_label']
    assert 'nie skutočná sieť' in payload['sample_label']
    assert payload['center']['lat'] and payload['center']['lon']


@pytest.mark.parametrize('identifier', NETWORK)
def test_route_does_not_reveal_a_cause_before_sources(identifier):
    early = route_situation(identifier, 0)
    assert early['cause'] is None
    assert early['cause_confirmed'] is False
    final = route_situation(identifier, 999)
    assert final['cause_confirmed'] is True
    assert final['cause']['id']
    by_id = {node['id']: node for node in final['nodes']}
    assert by_id[final['cause']['id']]['status'] == 'cause'


def test_route_marks_unconfirmed_cause_as_suspect():
    middle = route_situation('a7', 2)
    assert middle['status'] == 'UNDETERMINED'
    assert middle['cause_confirmed'] is False
    assert middle['cause'] is not None
    assert 'podozrivé, nepotvrdené' in middle['cause']['note']
    by_id = {node['id']: node for node in middle['nodes']}
    assert by_id[middle['cause']['id']]['status'] == 'suspect'
    assert any('Príčina nie je potvrdená' in note for note in middle['notes'])


def test_route_only_uses_consulted_evidence():
    off = route_situation('a7', 999, ['crm'])
    assert off['nodes']
    assert off['cause'] is None
    assert not off['impact']['dependent_nodes']
    assert any('Evidencia' in note for note in off['notes'])

    early = route_situation('a7', 0)
    assert early['impact']['affected'] >= 0
    assert all(node['status'] != 'cause' for node in early['nodes'])


def test_route_segments_name_both_ends_and_types():
    route = route_situation('c9', 999)
    assert {segment['type'] for segment in route['segments']} <= {'fiber', 'radio', 'access'}
    for segment in route['segments']:
        assert segment['from_name'] and segment['to_name']
        assert segment['status'] in ('normal', 'affected', 'suspect', 'cause')
    assert any(segment['type'] == 'radio' for segment in route['segments'])
    assert any(segment['carries'] for segment in route['segments'])


def test_route_sectors_and_impact_counts_come_from_incident():
    route = route_situation('c9', 999)
    assert route['sectors']
    assert all(0 <= sector['start'] < 360 for sector in route['sectors'])
    assert all(sector['radius_km'] > 0 for sector in route['sectors'])
    state = investigate_situation('c9', 999)
    affected = {record['entity'] for record in state['records']}
    assert route['impact']['affected'] == len(affected)
    assert route['impact']['cells'] == len(affected)
    assert 'ukážkový odhad' in route['impact']['coverage_note']
    assert 'obyvateľov' in route['impact']['coverage_note']


def test_route_related_links_are_possible_not_proof():
    route = route_situation('c9', 999)
    assert route['related']
    for item in route['related']:
        assert item['note'] == 'možná súvislosť, nepotvrdená'
        assert item['reasons']
        # Reused synthetic site IDs and changes must not look like a shared device.
        assert item['strength'] == 'weak'
        assert not any('BA-012' in reason or 'zmen' in reason.split(';')[0]
                       for reason in item['reasons'])


def test_cause_location_follows_the_knowledge_base():
    from web.topology import DSL_CAUSE, MOBILE_CAUSE
    assert MOBILE_CAUSE['gps_timing'][0] == 'site'
    assert MOBILE_CAUSE['sw_regression'][0] == 'site'
    # A firmware bug follows the modem model, not a street.
    assert 'cpe_firmware' not in DSL_CAUSE


@pytest.mark.parametrize('identifier', ['a7', 'j5', 'b4', 'c9', 'd2'])
def test_quality_lists_only_consulted_measurements(identifier):
    for step in range(6):
        state = investigate_situation(identifier, step)
        consulted = {s['id'] for s in state['sources'] if s['consulted']}
        for block in (state['report']['quality'], state['analytics']['why']['quality']):
            for record in block['measurements']:
                sources = record.get('provenance') or record['sources']
                ids = {x.rsplit('(', 1)[-1].rstrip(')') for x in sources}
                assert ids <= consulted, (identifier, step, record['obs'])


def test_route_is_in_the_analytical_report():
    text = analytics_markdown(investigate_situation('a7', 999))
    assert '## Trasa spojenia (ukážková)' in text
    assert 'nie skutočná sieť operátora' in text


def test_one_shared_map_component_is_used_everywhere():
    from pathlib import Path
    static = Path(__file__).resolve().parents[1] / 'web' / 'static'
    places = (static / 'places.js').read_text(encoding='utf-8')
    overview = (static / 'overview.js').read_text(encoding='utf-8')
    app = (static / 'app.js').read_text(encoding='utf-8')
    route_map = (static / 'route-map.js').read_text(encoding='utf-8')
    analytics = (static / 'analytics.js').read_text(encoding='utf-8')
    assert 'window.DrMap={tileMap}' in places
    assert 'window.DrMap.tileMap' in overview
    assert 'DrRouteMap.render' in app
    assert 'window.DrMap.tileMap' in route_map
    # Analysis no longer embeds its own map; it links to the shared route screen.
    assert 'DrRouteScreen' in analytics
    page = (static / 'index.html').read_text(encoding='utf-8')
    assert 'id="route-screen"' in page
    assert '/route-map.js' in page and '/route-screen.js' in page
    # The attribution lives once in the shared map component; overview reuses it.
    assert '© prispievatelia OpenStreetMap' in places


def test_route_map_legend_and_summary_fake_dom():
    import subprocess
    route = route_situation('c9', 999)
    payload = json.dumps(route, ensure_ascii=False, allow_nan=False)
    script = r'''
const fs=require('fs'),vm=require('vm'),route=JSON.parse(fs.readFileSync(0,'utf8'));
class E{constructor(t){this.tagName=t;this.children=[];this.attributes={};this.textContent=''}
 append(...a){this.children.push(...a)} replaceChildren(...a){this.children=[...a]} setAttribute(k,v){this.attributes[k]=String(v)}}
global.window=global;global.document={createElement:t=>new E(t),createElementNS:(n,t)=>new E(t)};
vm.runInThisContext(fs.readFileSync('web/static/route-map.js','utf8'));
const root=new E('div');DrRouteMap.legend(root,false);root.append(DrRouteMap.summary(route));
let text='';const walk=n=>{text+=(n.textContent||'')+' ';(n.children||[]).forEach(walk)};walk(root);
if(!/Ukážková trasa, nie skutočná sieť operátora/.test(text))throw Error('missing sample label');
if(!/ukážkový odhad/.test(text))throw Error('missing coverage caveat');
if(/line_stats|crc_errors|drop_rate_pct|DIAGNOSED/.test(text))throw Error('raw technical text');
'''
    result = subprocess.run(['node', '-e', script], input=payload, text=True,
                            capture_output=True, encoding='utf-8')
    assert result.returncode == 0, result.stderr


def test_map_points_are_separate_and_match_places():
    from web.api import situation_list, situation_points
    from web.places import search

    points = situation_points()
    assert set(points) == {item['id'] for item in situation_list()}
    for identifier, point in points.items():
        assert point['lat'] and point['lon']
    assert all('lat' not in item and 'lon' not in item for item in situation_list())
    bratislava = [p for p in search('Bratislava', 5) if p['name'] == 'Bratislava'][0]
    assert abs(points['a7']['lat'] - bratislava['lat']) < 0.001


def test_country_view_shares_map_and_has_layers():
    from pathlib import Path

    static = Path(__file__).resolve().parents[1] / 'web' / 'static'
    overview = (static / 'overview.js').read_text(encoding='utf-8')
    places = (static / 'places.js').read_text(encoding='utf-8')
    assert 'window.DrMap.tileMap' in overview
    assert 'Ukážkové trasy' in overview
    assert 'Zasiahnuté územie (ukážkový odhad)' in overview
    assert 'Možné súvislosti (nepotvrdené)' in overview
    assert 'Len vybraný incident a súvislosti' in overview
    # The country view does not duplicate the credit: the shared map draws it.
    assert '© prispievatelia OpenStreetMap' in places


@pytest.mark.parametrize('identifier', NETWORK)
def test_real_positions_are_mapped_masts_and_links_stay_sample(identifier):
    from web.topology import _anchors
    route = route_situation(identifier, 999)
    masts = {(m['lat'], m['lon']) for m in _anchors(route['title'].split(' · ')[0])}
    real = [n for n in route['nodes'] if n['position'] == 'osm']
    assert real, 'at least the hub sits on a mapped mast'
    for node in real:
        assert (node['lat'], node['lon']) in masts
        assert 'vymyslené' in node['position_note']
    assert len({(n['lat'], n['lon']) for n in real}) == len(real)
    assert all(n['position'] == 'sample' for n in route['nodes']
               if n['kind'] in ('card', 'street', 'sector'))
    assert route['sample'] is True


def test_route_counts_and_sector_parents_match_inventory():
    dsl = investigate_situation('a7', 999)
    route = route_situation('a7', 999)
    assert route['impact']['unit'] == 'liniek'
    affected = {row['entity'] for row in dsl['records']}
    edges = [edge for edge in route['segments'] if edge['id'].startswith('card-street:')]
    for edge in edges:
        members = [row for row in dsl['inventory']
                   if 'card:' + row['card'] == edge['from'] and 'street:' + row['street'] == edge['to']]
        assert [item['count'] for item in edge['carries']] == [
            sum(row[dsl['inventory_key']] in affected for row in members), len(members)]
    kvetna = next(edge for edge in edges if edge['from'] == 'card:DSLAM-A/card2' and edge['to'] == 'street:Kvetná')
    assert [item['count'] for item in kvetna['carries']] == [5, 6]

    mobile = route_situation('c9', 999)
    assert mobile['impact']['unit'] == 'buniek'
    nodes = {node['id']: node for node in mobile['nodes']}
    for sector in mobile['sectors']:
        expected_site = 'site:' + sector['id'].split(':')[1]
        assert sector['node'] == expected_site
        assert any(edge['from'] == expected_site and edge['to'] == sector['id'] for edge in mobile['segments'])
        assert (nodes[sector['id']]['lat'], nodes[sector['id']]['lon']) == (nodes[expected_site]['lat'], nodes[expected_site]['lon'])
