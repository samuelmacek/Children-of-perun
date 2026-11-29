"""Priority and shared-cause suggestions for the tickets the caller is allowed to see."""
from contextlib import closing

from drhouse.ticketing import db
from drhouse.ticketing.models import TicketingError
from web import clusters, places, priority, ticketing_api


def _shared_task(conn, project, ticket_ids):
    """A live diagnostic task already shared by at least two tickets of the group, so it is not created twice."""
    marks = ','.join('?' * len(ticket_ids))
    rows = conn.execute(
        f"""SELECT task.id, link.ticket_id FROM tasks AS task JOIN ticket_task_links AS link ON link.task_id = task.id
            WHERE task.project_id = ? AND task.kind = 'DIAGNOSTIC' AND task.status NOT IN ('FAILED', 'CANCELLED')
              AND link.ticket_id IN ({marks})""", (project, *ticket_ids)).fetchall()
    linked = {}
    for task_id, ticket_id in rows:
        linked.setdefault(task_id, set()).add(ticket_id)
    shared = [(len(found), task_id) for task_id, found in linked.items() if len(found) >= 2]
    if not shared:
        return {}
    _, task_id = max(shared)
    return {'shared_task_id': task_id, 'unlinked_ids': [i for i in ticket_ids if i not in linked[task_id]]}


def overview(headers):
    """Return (status, payload). Reading goes through the ticketing API, so project and role rules apply."""
    try:
        with closing(db.connect()) as conn:
            db.migrate(conn)
            _, tickets = ticketing_api.dispatch(conn, 'GET', '/api/tickets', headers)
    except TicketingError as exc:
        return exc.status, {'error': {'code': exc.code, 'message': str(exc)}}
    groups = clusters.suggest(tickets, places.get)
    with closing(db.connect()) as conn:
        for group in groups:
            group.update(_shared_task(conn, headers['X-Project'], group['ticket_ids']))
    sizes = {identifier: group['count'] for group in groups for identifier in group['ticket_ids']}
    return 200, {'ranked': priority.rank(tickets, sizes), 'clusters': groups}
