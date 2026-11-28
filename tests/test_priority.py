from datetime import datetime, timedelta, timezone

from web.priority import rank, score

NOW = datetime(2026, 11, 28, 12, tzinfo=timezone.utc)


def ticket(identifier=1, title='Porucha', description='', hours=0, **extra):
    return {'id': identifier, 'title': title, 'description': description, 'status': 'OPEN',
            'created_at': (NOW - timedelta(hours=hours)).isoformat(), **extra}


def test_slovak_words_with_diacritics_count():
    result = score(ticket(title='Výpadok internetu', description='Odrezaná nemocnica'), now=NOW)
    assert (result['score'], result['level']) == (45, 'high')


def test_house_number_112_and_place_line_are_not_sensitive():
    address = ticket(title='Pomalý internet, Hlavná 112', description='Miesto: Školská, okres X (miesto 5)')
    assert score(address, now=NOW)['score'] == 0
    assert score(ticket(title='Nedostupná linka 112'), now=NOW)['score'] == 30


def test_manual_severity_is_a_floor_and_last_tag_wins():
    result = score(ticket(description='(zavaznost 1) (zavaznost 4)'), now=NOW)
    assert (result['manual'], result['level']) == (4, 'critical')
    assert score(ticket(description='(zavaznost 9)'), now=NOW)['manual'] is None


def test_cluster_age_and_reopen_are_capped_and_explained():
    result = score(ticket(hours=500, auto_close_enabled=False), cluster_size=20, now=NOW)
    assert [r['points'] for r in result['reasons']] == [32, 20, 15] and result['score'] == 67
    assert score(ticket(hours=-3), now=NOW)['score'] == 0
    assert score(dict(ticket(), created_at='2026-11-01T00:00:00'), now=NOW)['score'] == 0


def test_rank_orders_by_level_then_score_then_age_and_skips_closed():
    tickets = [ticket(1), ticket(2, title='Výpadok'), ticket(3, description='(zavaznost 4)'),
               dict(ticket(4, title='Výpadok'), status='CLOSED'), ticket(5, hours=1)]
    assert [r['id'] for r in rank(tickets, now=NOW)] == [3, 2, 5, 1]
    assert rank(list(reversed(tickets)), now=NOW) == rank(tickets, now=NOW)
