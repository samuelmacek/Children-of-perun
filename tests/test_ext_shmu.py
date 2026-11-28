import re
from datetime import datetime, timezone, timedelta
from typing import Callable, Tuple

import pytest
from defusedxml.common import EntitiesForbidden

from drhouse.external.providers.shmu_alerts import (
    ShmuAlertsProvider,
    parse_cap,
    point_in_polygon,
    relevant_alerts,
)
from drhouse.external.models import IncidentContext, Status, Mode
from drhouse.external.http import HttpError

# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #
@pytest.fixture
def real_cap_bytes() -> bytes:
    path = (
        "tests/fixtures/external/shmu_real_20261127_2240_00001.cap.xml"
    )
    with open(path, "rb") as f:
        return f.read()


# --------------------------------------------------------------------------- #
# CAP parsing tests
# --------------------------------------------------------------------------- #
def test_parse_cap_real_fixture(real_cap_bytes: bytes):
    parsed = parse_cap(real_cap_bytes)
    assert parsed is not None
    # Slovak info preferred – event should be in Slovak
    assert parsed["event"] == "Výstraha pred snehovými závejmi"
    # identifier present – use the actual identifier from the fixture
    assert parsed["identifier"] == "2.49.0.0.703.0.SK.261126102200.6b080852_KM"
    # one area with polygon
    area = parsed["areas"][0]
    assert area["polygons"], "polygon missing"
    poly = area["polygons"][0]
    # first point matches fixture description (approx)
    assert isinstance(poly[0], tuple) and len(poly[0]) == 2
    # geocode contains EMMA_ID
    assert "EMMA_ID" in area["geocodes"]
    assert "SK504" in area["geocodes"]["EMMA_ID"]


def test_point_in_polygon():
    # polygon from real fixture (simplified to a square around the point)
    poly = [(49.0, 18.0), (49.0, 19.0), (50.0, 19.0), (50.0, 18.0)]
    assert point_in_polygon(49.30, 18.78, poly) is True
    assert point_in_polygon(48.15, 17.11, poly) is False  # Bratislava


# --------------------------------------------------------------------------- #
# relevance logic tests
# --------------------------------------------------------------------------- #
def make_alert(**overrides):
    base = {
        "identifier": "ID",
        "sent": "2026-11-27T12:00:00+00:00",
        "status": "Actual",
        "msgType": "Alert",
        "onset": "2026-11-27T17:00:00+00:00",
        "expires": "2026-11-28T17:00:00+00:00",
        "areas": [
            {
                "polygons": [[(49.0, 18.0), (49.0, 19.0), (50.0, 19.0), (50.0, 18.0)]],
                "circles": [],
                "geocodes": {},
            }
        ],
    }
    base.update(overrides)
    return base


def test_relevant_alerts_various_cases():
    ctx = IncidentContext(
        incident_id="test",
        latitude=49.30,
        longitude=18.78,
        incident_start=datetime(2026, 11, 27, 18, 0, tzinfo=timezone.utc),
        lookback_hours=6,
    )
    window_start = ctx.incident_start - timedelta(hours=ctx.lookback_hours)
    window_end = ctx.incident_start

    # 1. outside location
    alert_out_geo = make_alert(identifier="A1", areas=[{"polygons": [], "circles": [], "geocodes": {}}])
    # 2. outside time window
    alert_out_time = make_alert(
        identifier="A2",
        onset="2026-12-01T00:00:00+00:00",
        expires="2026-12-02T00:00:00+00:00",
    )
    # 3. test status
    alert_test = make_alert(identifier="A3", status="Test")
    # 4. update supersedes older
    old = make_alert(identifier="A4", sent="2026-11-27T10:00:00+00:00", event="Old")
    new = make_alert(identifier="A4", sent="2026-11-27T13:00:00+00:00", event="New")
    # 5. cancel removes
    to_cancel = make_alert(identifier="A5")
    cancel = make_alert(identifier="A5", msgType="Cancel")
    # 6. geocode‑only ambiguous
    ambiguous = make_alert(
        identifier="A6",
        areas=[{"polygons": [], "circles": [], "geocodes": {"EMMA_ID": ["SK999"]}}],
    )
    # 7. valid matching alert
    match = make_alert(identifier="A7")

    alerts = [
        alert_out_geo,
        alert_out_time,
        alert_test,
        old,
        new,
        to_cancel,
        cancel,
        ambiguous,
        match,
    ]

    matched, amb = relevant_alerts(alerts, ctx, window_start, window_end)
    # only A4 (new) and A7 should match
    matched_ids = {a["identifier"] for a in matched}
    assert matched_ids == {"A4", "A7"}
    # ambiguous should contain A6
    amb_ids = {a["identifier"] for a in amb}
    assert amb_ids == {"A6"}


def test_parse_cap_invalid_xml():
    bad = b"<root><unclosed>"
    parsed = parse_cap(bad)
    assert "_parse_error" in parsed
    assert "XML parse error" in parsed["_parse_error"]


def test_parse_cap_entity_attack():
    # Billion laughs payload – defusedxml should raise an exception (EntitiesForbidden)
    payload = b"""<?xml version="1.0"?>
<!DOCTYPE lolz [
 <!ENTITY lol "lol">
 <!ENTITY lol1 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">
]>
<lolz>&lol1;</lolz>"""
    with pytest.raises(EntitiesForbidden):
        parse_cap(payload)


# --------------------------------------------------------------------------- #
# Provider mock HTTP tests
# --------------------------------------------------------------------------- #
def make_mock_http(responses: dict[str, Tuple[bytes, bool]]) -> Callable[[str, float], Tuple[bytes, bool]]:
    def _http(url: str, ttl: float):
        if url in responses:
            return responses[url]
        raise HttpError("network", f"unknown url {url}")
    return _http


def test_provider_disabled():
    prov = ShmuAlertsProvider(enabled=False)
    ctx = IncidentContext(
        incident_id="x",
        latitude=0,
        longitude=0,
        incident_start=datetime.now(timezone.utc),
    )
    res = prov.fetch(ctx)
    assert res.status == Status.DISABLED
    assert res.mode == Mode.LIVE


def test_provider_out_of_coverage():
    # index lists only 20261128, but needed date is 20261127
    index_html = b'<a href="20261128/">20261128/</a>'
    mock_http = make_mock_http({ShmuAlertsProvider().source_url: (index_html, False)})
    prov = ShmuAlertsProvider(http_get=mock_http)
    ctx = IncidentContext(
        incident_id="x",
        latitude=49.3,
        longitude=18.78,
        incident_start=datetime(2026, 11, 27, 18, 0, tzinfo=timezone.utc),
        lookback_hours=6,
    )
    res = prov.fetch(ctx)
    assert res.status == Status.OUT_OF_COVERAGE
    assert any("historické výstrahy" in w for w in res.warnings)


def test_provider_network_error():
    mock_http = make_mock_http({})
    prov = ShmuAlertsProvider(http_get=mock_http)
    ctx = IncidentContext(
        incident_id="x",
        latitude=49.3,
        longitude=18.78,
        incident_start=datetime.now(timezone.utc),
    )
    res = prov.fetch(ctx)
    assert res.status == Status.UNAVAILABLE
    assert any("network" in w for w in res.warnings)


def test_provider_no_relevant_data(real_cap_bytes: bytes):
    # Build minimal directory structure that returns the real CAP (which matches
    # a different location than we will query).
    source = ShmuAlertsProvider().source_url
    index_html = b'<a href="20261127/">20261127/</a>'
    day_html = b'<a href="2240/">2240/</a>'
    folder_html = b'<a href="sk.shmu.meteo.alert.00001.cap.xml">sk.shmu.meteo.alert.00001.cap.xml</a>'

    responses = {
        source: (index_html, False),
        f"{source}20261127/": (day_html, False),
        f"{source}20261127/2240/": (folder_html, False),
        f"{source}20261127/2240/sk.shmu.meteo.alert.00001.cap.xml": (real_cap_bytes, False),
    }
    prov = ShmuAlertsProvider(http_get=make_mock_http(responses))
    # Query a location far from the alert polygon (Bratislava)
    ctx = IncidentContext(
        incident_id="x",
        latitude=48.15,
        longitude=17.11,
        incident_start=datetime(2026, 11, 27, 18, 0, tzinfo=timezone.utc),
        lookback_hours=6,
    )
    res = prov.fetch(ctx)
    assert res.status == Status.NO_RELEVANT_DATA
    assert any("absencia výstrahy" in w for w in res.warnings)
    assert not res.evidence  # no matched evidence