"""Priority and shared-cause suggestions for the tickets the caller is allowed to see."""
from contextlib import closing

from drhouse.ticketing import db
from drhouse.ticketing.models import TicketingError
from web import clusters, places, priority, ticketing_api


def overview(headers):
    """Return (status, payload). Reading goes through the ticketing API, so project and role rules apply."""
    try:
        with closing(db.connect()) as conn:
            db.migrate(conn)
            _, tickets = ticketing_api.dispatch(conn, 'GET', '/api/tickets', headers)
    except TicketingError as exc:
        return exc.status, {'error': {'code': exc.code, 'message': str(exc)}}
    groups = clusters.suggest(tickets, places.get)
    sizes = {identifier: group['count'] for group in groups for identifier in group['ticket_ids']}
    return 200, {'ranked': priority.rank(tickets, sizes), 'clusters': groups}
