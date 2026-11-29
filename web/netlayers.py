# web/netlayers.py
"""Fetch and process national OSM layers for Slovakia.

Only the Python standard library is used.
"""
from __future__ import annotations

import json
import math
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Tuple

# ----------------------------------------------------------------------
# Public exception
# ----------------------------------------------------------------------
class Unavailable(Exception):
    """Raised when the Overpass response is incomplete or empty."""
    pass


# ----------------------------------------------------------------------
# Helper functions
# ----------------------------------------------------------------------
def _round_coord(value: float) -> float:
    """Round latitude or longitude to 5 decimal places."""
    return round(value, 5)


def _extract_point(element: dict) -> Tuple[float, float] | None:
    """Return (lon, lat) if present, otherwise None."""
    if "lon" in element and "lat" in element:
        return _round_coord(element["lon"]), _round_coord(element["lat"])
    center = element.get("center")
    if isinstance(center, dict) and "lon" in center and "lat" in center:
        return _round_coord(center["lon"]), _round_coord(center["lat"])
    return None


def _parse_voltage(tags: dict) -> int | None:
    """Return the highest voltage in kV, or None."""
    v_str = tags.get("voltage")
    if not v_str:
        return None
    try:
        volts = max(int(v) for v in v_str.replace(" ", "").split(";") if v)
        return volts // 1000
    except ValueError:
        return None


def _perpendicular_distance(
    pt: Tuple[float, float],
    line_start: Tuple[float, float],
    line_end: Tuple[float, float],
) -> float:
    """Distance of pt to the infinite line defined by line_start‑line_end."""
    x, y = pt
    x1, y1 = line_start
    x2, y2 = line_end
    num = abs((x2 - x1) * (y1 - y) - (x1 - x) * (y2 - y1))
    den = math.hypot(x2 - x1, y2 - y1)
    return num / den if den != 0 else 0.0


def _douglas_peucker(points: List[Tuple[float, float]], tol: float) -> List[Tuple[float, float]]:
    """Iterative Douglas‑Peucker simplification."""
    if len(points) < 3:
        return points[:]

    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack: List[Tuple[int, int]] = [(0, len(points) - 1)]

    while stack:
        start, end = stack.pop()
        max_dist = 0.0
        index = -1
        for i in range(start + 1, end):
            dist = _perpendicular_distance(points[i], points[start], points[end])
            if dist > max_dist:
                max_dist = dist
                index = i
        if max_dist > tol:
            keep[index] = True
            stack.append((start, index))
            stack.append((index, end))

    return [pt for pt, k in zip(points, keep) if k]


def _simplify_line(coords: List[Dict[str, float]]) -> List[List[float]]:
    """Simplify a line geometry and return [[lon, lat], …]."""
    points = [(c["lon"], c["lat"]) for c in coords if "lon" in c and "lat" in c]
    simplified = _douglas_peucker(points, tol=0.0005)
    if len(simplified) < 2:
        return []
    return [[lon, lat] for lon, lat in simplified]


def _build_query(layer: str) -> str:
    base = '[out:json][timeout:90];area["ISO3166-1"="SK"][admin_level=2]->.sk;'
    if layer == "masts":
        # Union of communication equipment only; a plain "tower" may be a church or a lookout.
        return (base + '(nwr(area.sk)["man_made"="communications_tower"];'
                'nwr(area.sk)["man_made"~"^(mast|tower)$"]["tower:type"="communication"];'
                'nwr(area.sk)["communication:mobile_phone"="yes"];);out center tags;')
    if layer == "substations":
        return base + 'nwr(area.sk)["power"="substation"]["voltage"];out center tags;'
    if layer == "powerlines":
        return base + 'way(area.sk)["power"="line"];out geom;'
    raise ValueError(f"Unsupported layer: {layer}")


# ----------------------------------------------------------------------
# Public API
# ----------------------------------------------------------------------
def national(
    layer: str,
    fetch: Callable[[str], dict],
    cache_dir: Path,
) -> dict:
    """Return processed OSM data for a Slovak national layer.

    Parameters
    ----------
    layer: "masts", "substations" or "powerlines".
    fetch: callable that receives an Overpass query string and returns the JSON response.
    cache_dir: directory where cache files are stored.

    Returns
    -------
    dict with keys ``layer``, ``items``, ``fetched_at``, ``attribution``.
    """
    if layer not in {"masts", "substations", "powerlines"}:
        raise ValueError(f"Unsupported layer: {layer}")

    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path = cache_dir / f"national-{layer}.json"

    # --------------------------------------------------------------
    # Try cached result
    # --------------------------------------------------------------
    if cache_path.is_file():
        try:
            with cache_path.open("rt", encoding="utf-8") as fh:
                cached = json.load(fh)
            # Very light sanity check – must contain required top‑level keys
            if all(k in cached for k in ("layer", "items", "fetched_at", "attribution")):
                return cached
        except Exception:
            # corrupted cache – ignore and refetch
            pass

    # --------------------------------------------------------------
    # Fetch fresh data
    # --------------------------------------------------------------
    query = _build_query(layer)
    response = fetch(query)  # let any exception bubble up

    # --------------------------------------------------------------
    # Validate response
    # --------------------------------------------------------------
    if response.get("remark") or not isinstance(response.get("elements"), list) or not response["elements"]:
        raise Unavailable("Response is incomplete or empty")

    items: List[dict] = []

    for element in response["elements"]:
        tags = element.get("tags", {})

        if layer in {"masts", "substations"}:
            point = _extract_point(element)
            if point is None:
                continue
            lon, lat = point
            name = tags.get("name") or tags.get("operator") or ""
            items.append(
                {
                    "lon": lon,
                    "lat": lat,
                    "name": name,
                }
            )
        else:  # powerlines
            geometry = element.get("geometry")
            if not isinstance(geometry, list):
                continue
            line = _simplify_line(geometry)
            if not line:
                continue
            kv = _parse_voltage(tags)
            items.append(
                {
                    "kv": kv,
                    "line": line,
                }
            )

    result = {
        "layer": layer,
        "items": items,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "attribution": "© prispievatelia OpenStreetMap (ODbL)",
    }

    # --------------------------------------------------------------
    # Write cache atomically
    # --------------------------------------------------------------
    try:
        with tempfile.NamedTemporaryFile(
            mode="wt",
            encoding="utf-8",
            delete=False,
            dir=str(cache_dir),
            prefix=f".tmp-{layer}-",
        ) as tmp:
            json.dump(result, tmp, ensure_ascii=False, separators=(",", ":"))
            tmp_path = Path(tmp.name)
        tmp_path.replace(cache_path)
    except Exception:
        # If caching fails we simply ignore it – the caller still gets the data.
        pass

    return result
