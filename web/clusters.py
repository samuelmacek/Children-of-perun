"""Suggests a shared cause when several faults come from one area (drafted by PERUN, reviewed)."""
import re
import math
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Callable, Any

_PLACE_RE = re.compile(r"\(miesto (\d+)\)")

_CLOSED_STATUSES = {"CLOSED", "CANCELLED", "ARCHIVED"}

_HAVERSINE_R = 6371.0  # Earth radius in km


def _haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return distance in km between two lat/lon points."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = phi2 - phi1
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    return 2 * _HAVERSINE_R * math.asin(math.sqrt(a))


def suggest(
    tickets: List[Dict[str, Any]],
    locate: Callable[[int], Dict[str, Any]],
    now: datetime | None = None,
    radius_km: float = 3.0,
    window_hours: float = 24,
    minimum: int = 3,
) -> List[Dict[str, Any]]:
    """Return clusters of tickets that likely share a common cause."""
    if now is None:
        now = datetime.now(timezone.utc)

    # ---------- 1. Parse and filter tickets ----------
    parsed = []
    for t in tickets:
        # status filter
        if t.get("status", "").upper() in _CLOSED_STATUSES:
            continue

        # description / place extraction
        descr = t.get("description") or ""
        m = _PLACE_RE.search(descr)
        if not m:
            continue
        place_id = int(m.group(1))

        # locate, ignore unknown places
        try:
            place = locate(place_id)
        except Exception:
            continue

        # created_at parsing
        created_raw = t.get("created_at")
        try:
            created = datetime.fromisoformat(created_raw)
        except Exception:
            continue
        if created.tzinfo is None:
            continue  # naive datetime not allowed
        # time window checks
        age = now - created
        if age > timedelta(days=7):
            continue
        if created - now > timedelta(minutes=5):
            continue

        parsed.append(
            {
                "id": int(t["id"]),
                "title": t["title"],
                "created": created,
                "place_id": place_id,
                "place": place,
            }
        )

    if not parsed:
        return []

    # ---------- 2. Helper to build a cluster for a given anchor ----------
    def build_cluster(anchor: Dict) -> Dict | None:
        anchor_loc = (anchor["place"]["lat"], anchor["place"]["lon"])
        # Candidates: all remaining tickets within radius
        cand = [
            tick
            for tick in remaining
            if _haversine(
                anchor_loc[0],
                anchor_loc[1],
                tick["place"]["lat"],
                tick["place"]["lon"],
            )
            <= radius_km
        ]
        # the largest group of nearby tickets that fits into the time window (newest wins a tie)
        cand.sort(key=lambda c: (c["created"], c["id"]))
        window, best, start = timedelta(hours=window_hours), [], 0
        for end, item in enumerate(cand):
            while item["created"] - cand[start]["created"] > window:
                start += 1
            if end - start + 1 >= len(best):
                best = cand[start:end + 1]
        cand = best
        if not cand:
            return None
        times = [c["created"] for c in cand]
        # compute spread km (max distance from anchor)
        max_dist = max(
            _haversine(
                anchor_loc[0],
                anchor_loc[1],
                c["place"]["lat"],
                c["place"]["lon"],
            )
            for c in cand
        )
        # sort tickets by id for deterministic ordering later
        cand_sorted = sorted(cand, key=lambda x: x["id"])
        return {
            "anchor": anchor,
            "tickets": cand_sorted,
            "spread_km": round(max_dist, 1),
            "first": min(times),
            "last": max(times),
        }

    # ---------- 3. Greedy selection of disjoint clusters ----------
    remaining = parsed.copy()
    clusters = []

    while remaining:
        # try every ticket as anchor
        candidates = []
        for ticket in remaining:
            cl = build_cluster(ticket)
            if cl:
                candidates.append(cl)

        if not candidates:
            break  # no more valid clusters

        # pick best cluster according to rules
        # 1) largest count, 2) newest last timestamp, 3) smallest anchor place id
        candidates.sort(
            key=lambda c: (
                -len(c["tickets"]),
                -c["last"].timestamp(),
                c["anchor"]["place_id"],
                c["anchor"]["id"],
            )
        )
        chosen = candidates[0]
        clusters.append(chosen)
        # remove its tickets from remaining
        chosen_ids = {t["id"] for t in chosen["tickets"]}
        remaining = [t for t in remaining if t["id"] not in chosen_ids]

    # ---------- 4. Build final output ----------
    output = []
    for cl in clusters:
        if len(cl["tickets"]) < minimum:
            continue
        place_info = {
            "id": cl["anchor"]["place"]["id"],
            "name": cl["anchor"]["place"]["name"],
            "district": cl["anchor"]["place"]["district"],
        }
        ticket_ids = [t["id"] for t in cl["tickets"]]
        titles = [t["title"] for t in cl["tickets"]]
        output.append(
            {
                "place": place_info,
                "ticket_ids": ticket_ids,
                "titles": titles,
                "count": len(ticket_ids),
                "first": cl["first"].astimezone(timezone.utc).isoformat(),
                "last": cl["last"].astimezone(timezone.utc).isoformat(),
                "spread_km": cl["spread_km"],
            }
        )

    # sort as requested
    output.sort(
        key=lambda d: (-d["count"], -datetime.fromisoformat(d["last"]).timestamp())
    )
    return output
