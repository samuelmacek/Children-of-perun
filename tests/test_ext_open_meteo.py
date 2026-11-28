# tests/test_ext_open_meteo.py
import json
from datetime import datetime, timezone, timedelta
from typing import Tuple

import pytest

from drhouse.external.providers.open_meteo import OpenMeteoProvider, _HOURLY_VARS
from drhouse.external.models import IncidentContext, Status, Mode, Evidence, ProviderResult
from drhouse.external.http import HttpError
from drhouse.core.engine import find_case
from drhouse.external.service import refresh, compare_engine

# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def make_ctx(
    *,
    latitude: float = 48.123456,
    longitude: float = 17.123456,
    incident_start: datetime,
    incident_end: datetime | None = None,
    lookback_hours: int = 6,
) -> IncidentContext:
    return IncidentContext(
        incident_id="test",
        latitude=latitude,
        longitude=longitude,
        incident_start=incident_start,
        incident_end=incident_end,
        tz="Europe/Bratislava",
        lookback_hours=lookback_hours,
    )


def build_response(
    times: list[datetime],
    values: dict[str, list[float | None]],
    units: dict[str, str] | None = None,
) -> bytes:
    """Create a JSON body matching Open-Meteo schema."""
    # Use ISO format with timezone info (e.g., "2026-11-27T10:00:00+00:00")
    hourly = {"time": [t.isoformat() for t in times]}
    for var in _HOURLY_VARS:
        hourly[var] = values.get(var, [None] * len(times))
    payload = {"hourly": hourly}
    if units:
        payload["hourly_units"] = units
    return json.dumps(payload).encode()


# --------------------------------------------------------------------------- #
# Tests
# --------------------------------------------------------------------------- #
def test_successful_response_available(monkeypatch):
    """Happy path – data inside window, all values present → AVAILABLE."""
    incident_start = datetime(2026, 11, 27, 18, 0, tzinfo=timezone.utc)
    ctx = make_ctx(incident_start=incident_start)

    # Build hourly timestamps from 10:00 to 20:00 UTC (11 points)
    base = datetime(2026, 11, 27, 10, 0, tzinfo=timezone.utc)
    times = [base + timedelta(hours=i) for i in range(11)]

    # Provide values (some arbitrary numbers)
    vals = {
        "temperature_2m": [i for i in range(11)],  # 0..10
        "wind_gusts_10m": [5 + i for i in range(11)],  # 5..15
        "precipitation": [0.1 * i for i in range(11)],  # 0..1.0
        "rain": [0.0] * 11,
        "snowfall": [0.0] * 11,
        "wind_speed_10m": [10 + i for i in range(11)],
        "weather_code": [1] * 11,
        "cloud_cover": [20] * 11,
        "relative_humidity_2m": [50] * 11,
    }
    units = {
        "wind_speed_10m": "km/h",
        "wind_gusts_10m": "km/h",
        "precipitation": "mm",
    }

    body = build_response(times, vals, units)

    captured_url = {}

    def fake_http_get(url: str, ttl: float) -> Tuple[bytes, bool]:
        captured_url["url"] = url
        return body, False

    provider = OpenMeteoProvider(http_get=fake_http_get)
    result = provider.fetch(ctx)

    # ---- assertions -------------------------------------------------------
    assert result.status == Status.AVAILABLE
    assert result.mode == Mode.LIVE
    # endpoint should be forecast (recent incident)
    assert result.raw_summary["endpoint"] == "forecast"
    assert "api.open-meteo.com" in captured_url["url"]

    # Only hours 12:00‑18:00 inclusive should be kept (7 points)
    assert len(result.raw_summary["hourly"]) == 7

    # Dependency group must be identical across all evidence
    dep_groups = {e.dependency_group for e in result.evidence}
    assert len(dep_groups) == 1
    expected_dep = f"weather:{ctx.latitude:.2f},{ctx.longitude:.2f}:{(incident_start - timedelta(hours=6)).date().isoformat()}"
    assert dep_groups.pop() == expected_dep

    # Check specific evidence values
    # wind gust max
    gust_ev = next(e for e in result.evidence if e.kind == "weather.wind_gust_max")
    assert gust_ev.value == max(vals["wind_gusts_10m"][2:9])  # indices 2‑8 correspond to 12‑18h
    assert gust_ev.unit == "km/h"

    # precipitation sum
    precip_ev = next(e for e in result.evidence if e.kind == "weather.precip_sum")
    expected_precip = round(sum(vals["precipitation"][2:9]), 2)
    assert precip_ev.value == expected_precip
    assert precip_ev.unit == "mm"

    # temperature min / max
    temp_min_ev = next(e for e in result.evidence if e.kind == "weather.temp_min")
    temp_max_ev = next(e for e in result.evidence if e.kind == "weather.temp_max")
    window_vals = vals["temperature_2m"][2:9]
    assert temp_min_ev.value == min(window_vals)
    assert temp_max_ev.value == max(window_vals)


def test_historical_uses_archive_endpoint(monkeypatch):
    """Incident older than archive_lag_days → archive endpoint."""
    # Use a clearly historic date (2020) which is far older than the 5‑day lag.
    incident_start = datetime(2020, 1, 1, 12, 0, tzinfo=timezone.utc)
    ctx = make_ctx(incident_start=incident_start)

    # Minimal valid response (single hour inside window)
    t = incident_start - timedelta(hours=1)
    body = build_response([t], {var: [1] for var in _HOURLY_VARS}, {"wind_speed_10m": "km/h"})

    captured_url = {}

    def fake_http_get(url: str, ttl: float):
        captured_url["url"] = url
        return body, False

    provider = OpenMeteoProvider(http_get=fake_http_get)
    result = provider.fetch(ctx)

    assert result.raw_summary["endpoint"] == "archive"
    assert "archive-api.open-meteo.com" in captured_url["url"]
    assert result.status == Status.AVAILABLE


def test_missing_coordinates_invalid_input():
    """Provider should reject contexts without coordinates."""
    ctx = IncidentContext(
        incident_id="test",
        latitude=None,
        longitude=None,
        incident_start=datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc),
    )
    provider = OpenMeteoProvider()
    result = provider.fetch(ctx)
    assert result.status == Status.INVALID_INPUT
    assert any("coordinates" in w for w in result.warnings)


def test_partial_due_to_missing_data(monkeypatch):
    """If >30 % of a variable is missing → PARTIAL."""
    incident_start = datetime(2026, 11, 27, 12, 0, tzinfo=timezone.utc)
    ctx = make_ctx(incident_start=incident_start)

    # 10 hourly points, 4 missing temperature (40 %)
    base = datetime(2026, 11, 27, 6, 0, tzinfo=timezone.utc)
    times = [base + timedelta(hours=i) for i in range(10)]

    vals = {
        "temperature_2m": [None, None, None, None, 5, 6, 7, 8, 9, 10],
        "wind_gusts_10m": [5] * 10,
        "precipitation": [0] * 10,
        "rain": [0] * 10,
        "snowfall": [0] * 10,
        "wind_speed_10m": [10] * 10,
        "weather_code": [1] * 10,
        "cloud_cover": [20] * 10,
        "relative_humidity_2m": [50] * 10,
    }
    body = build_response(
        times,
        vals,
        {"wind_speed_10m": "km/h", "wind_gusts_10m": "km/h", "precipitation": "mm"},
    )

    def fake_http_get(url, ttl):
        return body, False

    provider = OpenMeteoProvider(http_get=fake_http_get)
    result = provider.fetch(ctx)

    assert result.status == Status.PARTIAL
    # evidence should still be present for variables that have data
    assert any(e.kind == "weather.wind_gust_max" for e in result.evidence)


def test_http_error_timeout(monkeypatch):
    """Timeout error should map to UNAVAILABLE."""
    ctx = make_ctx(incident_start=datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc))

    def fake_http_get(url, ttl):
        raise HttpError("timeout", "simulated timeout")

    provider = OpenMeteoProvider(http_get=fake_http_get)
    result = provider.fetch(ctx)

    assert result.status == Status.UNAVAILABLE
    assert any("timeout" in w.lower() for w in result.warnings)


def test_http_error_rate_limited(monkeypatch):
    """Rate‑limited error should map to UNAVAILABLE with a 429 warning."""
    ctx = make_ctx(incident_start=datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc))

    def fake_http_get(url, ttl):
        raise HttpError("rate_limited", "HTTP 429", status=429, retry_after=5)

    provider = OpenMeteoProvider(http_get=fake_http_get)
    result = provider.fetch(ctx)

    assert result.status == Status.UNAVAILABLE
    assert any("429" in w for w in result.warnings)
    assert any("Retry-After 5" in w for w in result.warnings)


def test_invalid_json(monkeypatch):
    """Malformed JSON should result in UNAVAILABLE."""
    ctx = make_ctx(incident_start=datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc))

    def fake_http_get(url, ttl):
        return b"not a json", False

    provider = OpenMeteoProvider(http_get=fake_http_get)
    result = provider.fetch(ctx)

    assert result.status == Status.UNAVAILABLE
    assert any("invalid JSON" in w for w in result.warnings)


# --------------------------------------------------------------------------- #
# bind_external and dependency_notes related tests
# --------------------------------------------------------------------------- #
