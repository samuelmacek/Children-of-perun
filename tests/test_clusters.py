import pytest
from datetime import datetime, timezone, timedelta
from random import shuffle

from web.clusters import suggest

# ---------- Helper locate ----------
_FAKE_PLACES = {
    1: {"id": 1, "name": "Alpha", "district": "North", "lat": 48.0, "lon": 17.0},
    2: {"id": 2, "name": "Beta", "district": "South", "lat": 48.01, "lon": 17.01},
    3: {"id": 3, "name": "Gamma", "district": "East", "lat": 48.5, "lon": 17.5},
    4: {"id": 4, "name": "Delta", "district": "West", "lat": 49.0, "lon": 18.0},
}


def locate(pid: int):
    if pid in _FAKE_PLACES:
        return _FAKE_PLACES[pid]
    raise ValueError("unknown place")


NOW = datetime.now(timezone.utc)


def iso(hours_ago: int):
    """Return ISO string for now - hours_ago."""
    dt = NOW - timedelta(hours=hours_ago)
    return dt.isoformat()


# ---------- Tests ----------
def make_ticket(tid, place_id, hours_ago, status="OPEN"):
    return {
        "id": tid,
        "title": f"Ticket {tid}",
        "description": f"Some text (miesto {place_id})",
        "status": status,
        "created_at": iso(hours_ago),
    }


def test_minimum_threshold():
    tickets = [
        make_ticket(1, 1, 1),
        make_ticket(2, 1, 2),
        make_ticket(3, 1, 3),
        make_ticket(4, 2, 1),  # 1.4 km away, same area
    ]
    assert suggest(tickets, locate, minimum=5) == []
    assert suggest(tickets, locate, minimum=4)[0]["count"] == 4


def test_radius_limit():
    # ticket 2 just outside 3km radius from place 1
    tickets = [
        make_ticket(1, 1, 1),
        make_ticket(2, 2, 1),  # distance ~1.4km, inside default radius
        make_ticket(3, 3, 1),  # far away (~70km)
    ]
    res = suggest(tickets, locate, radius_km=2.0)
    # only tickets 1 and 2 are within 2km, but need at least 3 tickets -> no cluster
    assert res == []


def test_time_window():
    # tickets within radius but spread > window_hours
    tickets = [
        make_ticket(1, 1, 1),   # now-1h
        make_ticket(2, 1, 20),  # now-20h
        make_ticket(3, 1, 50),  # now-50h -> exceeds default 24h window
    ]
    res = suggest(tickets, locate)
    # cluster invalid because spread 49h > 24h, so no result
    assert res == []


def test_no_chaining():
    # A near B, B near C, but A far from C (> radius)
    # All three share same place id for simplicity but we will create distinct places
    tickets = [
        make_ticket(1, 1, 1),  # place 1
        make_ticket(2, 2, 1),  # place 2 close to 1
        make_ticket(3, 3, 1),  # place 3 far from 1, close to 2 but not to 1
    ]
    # radius small enough that only direct neighbours join
    res = suggest(tickets, locate, radius_km=2.0)
    # No cluster of size 3, but possible clusters of size 2 are below minimum=3
    assert res == []


def test_ignored_statuses():
    tickets = [
        make_ticket(1, 1, 1, status="CLOSED"),
        make_ticket(2, 1, 1, status="cancelled"),
        make_ticket(3, 1, 1, status="OPEN"),
        make_ticket(4, 1, 2, status="ARCHIVED"),
        make_ticket(5, 1, 3, status="open"),
    ]
    res = suggest(tickets, locate, minimum=3)
    # only tickets 3,5,? need 3 tickets: we have 3 and 5 only, so no cluster
    assert res == []


def test_invalid_data():
    tickets = [
        {"id": 1, "title": "Bad", "description": "no place", "status": "OPEN", "created_at": iso(1)},
        {"id": 2, "title": "Naive", "description": "(miesto 1)", "status": "OPEN", "created_at": "2023-01-01T12:00:00"},
        {"id": 3, "title": "Future", "description": "(miesto 1)", "status": "OPEN",
         "created_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()},
        {"id": 4, "title": "Old", "description": "(miesto 1)", "status": "OPEN",
         "created_at": (datetime.now(timezone.utc) - timedelta(days=8)).isoformat()},
    ]
    res = suggest(tickets, locate)
    assert res == []


def test_determinism():
    base = [
        make_ticket(1, 1, 1),
        make_ticket(2, 1, 2),
        make_ticket(3, 1, 3),
        make_ticket(4, 2, 1),
        make_ticket(5, 2, 2),
        make_ticket(6, 2, 3),
    ]
    expected = suggest(base, locate)
    for _ in range(5):
        shuffled = base[:]
        shuffle(shuffled)
        assert suggest(shuffled, locate) == expected


def test_two_separate_clusters():
    # Cluster A: place 1 & 2 (close)
    # Cluster B: place 4 (far)
    tickets = [
        make_ticket(1, 1, 1),
        make_ticket(2, 2, 2),
        make_ticket(3, 1, 3),
        make_ticket(4, 4, 1),
        make_ticket(5, 4, 2),
        make_ticket(6, 4, 3),
    ]
    res = suggest(tickets, locate, minimum=3)
    # should return two clusters ordered by count (both 3) then by newer last timestamp
    assert len(res) == 2
    ids_sets = [set(c["ticket_ids"]) for c in res]
    assert {1, 2, 3} in ids_sets
    assert {4, 5, 6} in ids_sets


def test_one_old_ticket_does_not_hide_a_fresh_cluster():
    tickets = [make_ticket(1, 1, 100), make_ticket(2, 1, 1), make_ticket(3, 1, 2), make_ticket(4, 2, 3)]
    assert suggest(tickets, locate)[0]["ticket_ids"] == [2, 3, 4]
