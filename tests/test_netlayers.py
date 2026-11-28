# tests/test_netlayers.py
import json
from pathlib import Path

import pytest

from web.netlayers import national, Unavailable


# ----------------------------------------------------------------------
# Helper fake fetch
# ----------------------------------------------------------------------
class FakeFetcher:
    def __init__(self, responses):
        """
        responses: dict mapping query string -> JSON‑serialisable dict.
        """
        self.responses = responses
        self.calls = []

    def __call__(self, query: str) -> dict:
        self.calls.append(query)
        resp = next(iter(self.responses.values()), None)  # the exact query text is not part of the contract
        if resp is None:
            raise RuntimeError("Unexpected query")
        return resp


# ----------------------------------------------------------------------
# Sample Overpass queries (only the suffix after the common prefix matters)
# ----------------------------------------------------------------------
def query_suffix(layer: str) -> str:
    if layer == "masts":
        return "nwr(area.sk)[man_made=communications_tower];nwr(area.sk)[man_made~\"^(mast|tower)$\"];nwr(area.sk)[tower:type=communication];nwr(area.sk)[communication:mobile_phone=yes];out center tags;"
    if layer == "substations":
        return "nwr(area.sk)[power=substation][voltage];out center tags;"
    if layer == "powerlines":
        return "way(area.sk)[power=line];out geom;"
    raise ValueError


@pytest.fixture
def cache_dir(tmp_path: Path):
    return tmp_path / "cache"


def test_masts_basic(cache_dir):
    # one node with lat/lon, one way with center, missing coordinates ignored
    resp = {
        "elements": [
            {"type": "node", "id": 1, "lat": 48.1234567, "lon": 17.9876543, "tags": {"name": "Tower A"}},
            {
                "type": "way",
                "id": 2,
                "center": {"lat": 48.1111111, "lon": 18.2222222},
                "tags": {"operator": "Telecom"},
            },
            {"type": "node", "id": 3, "tags": {}},  # no coordinates
        ]
    }
    fetcher = FakeFetcher({query_suffix("masts"): resp})
    result = national("masts", fetcher, cache_dir)

    assert result["layer"] == "masts"
    assert len(result["items"]) == 2
    # first item – name from "name"
    first = result["items"][0]
    assert first["lat"] == 48.12346
    assert first["lon"] == 17.98765
    assert first["name"] == "Tower A"
    # second item – name from "operator"
    second = result["items"][1]
    assert second["lat"] == 48.11111
    assert second["lon"] == 18.22222
    assert second["name"] == "Telecom"


def test_response_with_remark_raises(cache_dir):
    resp = {"remark": "over query limit"}
    fetcher = FakeFetcher({query_suffix("substations"): resp})
    with pytest.raises(Unavailable):
        national("substations", fetcher, cache_dir)


def test_empty_elements_raises(cache_dir):
    resp = {"elements": []}
    fetcher = FakeFetcher({query_suffix("substations"): resp})
    with pytest.raises(Unavailable):
        national("substations", fetcher, cache_dir)


def test_powerlines_voltage_and_simplification(cache_dir):
    # A zig‑zag line (four points) where middle point deviates enough to stay
    resp = {
        "elements": [
            {
                "type": "way",
                "id": 10,
                "tags": {"voltage": "400000;110000"},
                "geometry": [
                    {"lat": 48.0, "lon": 18.0},
                    {"lat": 48.001, "lon": 18.001},
                    {"lat": 48.002, "lon": 18.0005},
                    {"lat": 48.003, "lon": 18.0},
                ],
            }
        ]
    }
    fetcher = FakeFetcher({query_suffix("powerlines"): resp})
    result = national("powerlines", fetcher, cache_dir)

    assert result["layer"] == "powerlines"
    assert len(result["items"]) == 1
    item = result["items"][0]
    assert item["kv"] == 400  # highest voltage in kV
    # Expect three points: start, middle (kept because of bend), end
    assert item["line"] == [
        [18.0, 48.0],
        [18.001, 48.001],
        [18.0, 48.003],
    ]


def test_powerlines_collinear_simplifies_to_two(cache_dir):
    # Straight line with many points – should reduce to start/end
    resp = {
        "elements": [
            {
                "type": "way",
                "id": 20,
                "tags": {"voltage": "220000"},
                "geometry": [{"lat": 48.0, "lon": 18.0},
                             {"lat": 48.0005, "lon": 18.0005},
                             {"lat": 48.001, "lon": 18.001}],
            }
        ]
    }
    fetcher = FakeFetcher({query_suffix("powerlines"): resp})
    result = national("powerlines", fetcher, cache_dir)

    assert len(result["items"]) == 1
    line = result["items"][0]["line"]
    assert line == [[18.0, 48.0], [18.001, 48.001]]  # only endpoints kept


def test_caching_behavior(tmp_path):
    cache = tmp_path / "cache"
    resp = {"elements": [{"type": "node", "id": 1, "lat": 48.0, "lon": 18.0, "tags": {"name": "A"}}]}
    fetcher = FakeFetcher({query_suffix("masts"): resp})

    # First call – fetch is used and cache is written
    result1 = national("masts", fetcher, cache)
    assert len(fetcher.calls) == 1
    assert (cache / "national-masts.json").is_file()

    # Reset call recorder
    fetcher.calls.clear()

    # Second call – should read from cache, fetch not invoked
    result2 = national("masts", fetcher, cache)
    assert len(fetcher.calls) == 0
    assert result1 == result2


def test_corrupted_cache_is_ignored(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    bad_path = cache / "national-masts.json"
    bad_path.write_text("THIS IS NOT JSON", encoding="utf-8")

    resp = {"elements": [{"type": "node", "id": 2, "lat": 48.5, "lon": 18.5, "tags": {"name": "B"}}]}
    fetcher = FakeFetcher({query_suffix("masts"): resp})

    result = national("masts", fetcher, cache)
    # fetch should have been called because cache was unreadable
    assert len(fetcher.calls) == 1
    assert result["items"][0]["name"] == "B"


def test_mast_query_asks_only_for_communication_equipment(tmp_path):
    seen = []

    def fetch(query):
        seen.append(query)
        return {"elements": [{"lat": 48.1, "lon": 17.1, "tags": {}}]}

    national("masts", fetch, tmp_path)
    assert '"tower:type"="communication"' in seen[0] and seen[0].count("(nwr") == 1

