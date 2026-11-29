from drhouse.ticketing import db, service
from drhouse.ticketing.models import Actor
from web import places, triage

HEADERS = {'X-User': 'demo', 'X-Role': 'viewer', 'X-Project': 'demo'}


def test_overview_ranks_visible_tickets_and_finds_a_shared_area(monkeypatch, tmp_path):
    monkeypatch.setenv('DRHOUSE_TICKETING_DB', str(tmp_path / 'tickets.db'))
    village = places.search('vydrovo')[0]['id']
    actor = Actor('op', 'operator', 'demo')
    conn = db.connect()
    db.migrate(conn)
    for number in range(3):
        service.create_ticket(conn, actor, f'Výpadok {number}', f'Miesto: Vydrovo (miesto {village})')
    service.create_ticket(conn, Actor('op', 'operator', 'other'), 'Cudzí projekt', f'(miesto {village})')
    conn.close()
    status, result = triage.overview(HEADERS)
    assert status == 200 and len(result['ranked']) == 3
    assert result['clusters'][0]['ticket_ids'] == [1, 2, 3]
    assert result['ranked'][0]['reasons']
    assert triage.overview({})[0] in (400, 403)


def test_existing_shared_diagnostic_is_reported_so_it_is_not_created_twice(monkeypatch, tmp_path):
    monkeypatch.setenv('DRHOUSE_TICKETING_DB', str(tmp_path / 'tickets.db'))
    village = places.search('vydrovo')[0]['id']
    actor = Actor('op', 'operator', 'demo')
    conn = db.connect()
    db.migrate(conn)
    tickets = [service.create_ticket(conn, actor, f'Výpadok {n}', f'(miesto {village})')['id'] for n in range(3)]
    headers = {'X-User': 'op', 'X-Role': 'operator', 'X-Project': 'demo'}
    assert 'shared_task_id' not in triage.overview(headers)[1]['clusters'][0]
    task = service.create_task(conn, actor, 'DIAGNOSTIC', 'Preveriť spoločnú príčinu')['id']
    for ticket in tickets[:2]:
        service.link_task(conn, actor, ticket, task)
    group = triage.overview(headers)[1]['clusters'][0]
    assert group['shared_task_id'] == task and group['unlinked_ids'] == tickets[2:]
    service.link_task(conn, actor, tickets[2], task)
    assert triage.overview(headers)[1]['clusters'][0]['unlinked_ids'] == []
    conn.close()
