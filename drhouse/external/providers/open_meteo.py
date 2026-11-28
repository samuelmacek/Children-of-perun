# drhouse/external/providers/open_meteo.py
"""Open-Meteo weather provider."""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from typing import Callable, List, Tuple

from ..models import (
    IncidentContext,
    Evidence,
    ProviderResult,
    Status,
    Mode,
    DataType,
    result,
    LOCAL_TZ,
)
from ..http import get, HttpError

# ---------------------------------------------------------------------------

_HOURLY_VARS = [
    "temperature_2m",
    "relative_humidity_2m",
    "precipitation",
    "rain",
    "snowfall",
    "wind_speed_10m",
    "wind_gusts_10m",
    "weather_code",
    "cloud_cover",
]

_HOURLY_VAR_MAP = {
    "temperature_2m": "temp_c",
    "relative_humidity_2m": "humidity",
    "precipitation": "precip_mm",
    "rain": "rain_mm",
    "snowfall": "snow_cm",
    "wind_speed_10m": "wind_kmh",
    "wind_gusts_10m": "gust_kmh",
    "weather_code": "weather_code",
    "cloud_cover": "cloud_cover",
}


def _iso_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds") + "Z"


def _iso_local(dt: datetime, tz_name: str) -> str:
    return dt.astimezone(ZoneInfo(tz_name)).replace(tzinfo=None).isoformat(timespec="seconds")


class OpenMeteoProvider:
    """Open-Meteo weather data provider."""

    source_id = "open_meteo"
    source_name = "Open-Meteo"
    license = "CC-BY-4.0"
    attribution = (
        "Meteorologické údaje: Open-Meteo, CC BY 4.0 (agregované a časovo orezané)"
    )
    source_url = "https://open-meteo.com/"

    def __init__(
        self,
        lookback_hours: int | None = None,
        archive_lag_days: int = 5,
        http_get: Callable[[str, float], Tuple[bytes, bool]] = get,
    ):
        self.lookback_hours = lookback_hours
        self.archive_lag_days = archive_lag_days
        self.http_get = http_get

    # ---------------------------------------------------------------------

    def fetch(self, ctx: IncidentContext) -> ProviderResult:
        # -----------------------------------------------------------------
        # Input validation
        # -----------------------------------------------------------------
        missing = ctx.missing_inputs()
        if missing:
            return result(
                self,
                Status.INVALID_INPUT,
                Mode.LIVE,
                warnings=[f"missing input: {m}" for m in missing],
            )

        # -----------------------------------------------------------------
        # Determine window
        # -----------------------------------------------------------------
        lookback = self.lookback_hours if self.lookback_hours is not None else ctx.lookback_hours
        start_dt = ctx.incident_start - timedelta(hours=lookback)
        end_dt = ctx.incident_end or ctx.incident_start

        # Ensure UTC for API (Open-Meteo expects dates, not datetimes)
        start_date = start_dt.date().isoformat()
        end_date = end_dt.date().isoformat()

        # -----------------------------------------------------------------
        # Choose endpoint
        # -----------------------------------------------------------------
        now_utc = datetime.now(timezone.utc)
        age = now_utc - ctx.incident_start
        use_archive = age > timedelta(days=self.archive_lag_days)

        if use_archive:
            endpoint = "https://archive-api.open-meteo.com/v1/archive"
            data_type = DataType.REANALYSIS
            ttl = 7 * 24 * 3600  # 7 days
        else:
            endpoint = "https://api.open-meteo.com/v1/forecast"
            data_type = DataType.MODEL_ESTIMATE
            ttl = 900.0  # 15 minutes

        # -----------------------------------------------------------------
        # Build request URL
        # -----------------------------------------------------------------
        params = {
            "latitude": f"{ctx.latitude:.6f}",
            "longitude": f"{ctx.longitude:.6f}",
            "hourly": ",".join(_HOURLY_VARS),
            "timezone": "GMT",
            "start_date": start_date,
            "end_date": end_date,
        }
        query = "&".join(f"{k}={v}" for k, v in params.items())
        url = f"{endpoint}?{query}"

        # -----------------------------------------------------------------
        # HTTP request
        # -----------------------------------------------------------------
        try:
            body, from_cache = self.http_get(url, ttl)
        except HttpError as exc:
            if exc.kind == "rate_limited":
                warning = f"HTTP 429 (Retry-After {exc.retry_after}s)" if exc.retry_after else "HTTP 429"
                return result(self, Status.UNAVAILABLE, Mode.LIVE, warnings=[warning])
            return result(self, Status.UNAVAILABLE, Mode.LIVE, warnings=[str(exc)])

        # -----------------------------------------------------------------
        # Parse JSON
        # -----------------------------------------------------------------
        try:
            data = json.loads(body)
        except Exception as exc:
            return result(self, Status.UNAVAILABLE, Mode.CACHED if from_cache else Mode.LIVE,
                          warnings=[f"invalid JSON: {exc}"])

        hourly = data.get("hourly", {})
        units = data.get("hourly_units", {})

        times = hourly.get("time", [])
        if not times:
            return result(self, Status.UNAVAILABLE, Mode.CACHED if from_cache else Mode.LIVE,
                          warnings=["no hourly time data"])

        # -----------------------------------------------------------------
        # Filter to window and collect rows
        # -----------------------------------------------------------------
        rows: List[dict] = []
        missing_counts = {var: 0 for var in _HOURLY_VARS}
        total_points = 0

        for idx, t_str in enumerate(times):
            try:
                t_dt = datetime.fromisoformat(t_str).replace(tzinfo=timezone.utc)
            except Exception:
                continue
            if not (start_dt <= t_dt <= end_dt):
                continue

            total_points += 1
            row: dict = {"time_utc": _iso_utc(t_dt)}
            for var in _HOURLY_VARS:
                val = hourly.get(var, [None] * len(times))[idx]
                if val is None:
                    missing_counts[var] += 1
                else:
                    # unit conversion where needed
                    if var == "snowfall":
                        # Open-Meteo gives snowfall in cm, keep as cm
                        row[_HOURLY_VAR_MAP[var]] = val
                    elif var in ("wind_speed_10m", "wind_gusts_10m"):
                        # Open-Meteo already returns km/h by default (see hourly_units) - no conversion
                        row[_HOURLY_VAR_MAP[var]] = val
                    elif var == "temperature_2m":
                        row[_HOURLY_VAR_MAP[var]] = round(val, 2)
                    else:
                        row[_HOURLY_VAR_MAP[var]] = val
            rows.append(row)

        if total_points == 0:
            return result(
                self,
                Status.OUT_OF_COVERAGE,
                Mode.CACHED if from_cache else Mode.LIVE,
                warnings=["no data inside requested window"],
                raw_summary={"hourly": [], "window": {"start": _iso_utc(start_dt), "end": _iso_utc(end_dt)}, "endpoint": "archive" if use_archive else "forecast"},
            )

        # -----------------------------------------------------------------
        # Determine missing data severity
        # -----------------------------------------------------------------
        missing_fraction = max(missing_counts[var] / total_points for var in _HOURLY_VARS)
        status = Status.PARTIAL if missing_fraction > 0.30 else Status.AVAILABLE

        # -----------------------------------------------------------------
        # Compute aggregates for evidence
        # -----------------------------------------------------------------
        def _extreme(var_key: str, kind: str, unit: str) -> Tuple[Evidence, datetime]:
            values = [(row[var_key], datetime.fromisoformat(row["time_utc"])) for row in rows if row.get(var_key) is not None]
            if not values:
                return None, None
            val, dt = (min(values) if "min" in kind else max(values))
            observed_iso = _iso_utc(dt)
            dep_group = f"weather:{ctx.latitude:.2f},{ctx.longitude:.2f}:{start_date}"
            ev = Evidence(
                kind=kind,
                value=val,
                unit=unit,
                observed_at=observed_iso,
                data_type=data_type,
                source_id=self.source_id,
                dependency_group=dep_group,
                source_url=self.source_url,
                license=self.license,
                origin_event_id=f"{dep_group}:{kind}",
                detail={"observed_at_local": _iso_local(dt, ctx.tz)},
            )
            return ev, dt

        evidence: List[Evidence] = []

        # temperature min/max
        ev_min, dt_min = _extreme("temp_c", "weather.temp_min", "°C")
        ev_max, dt_max = _extreme("temp_c", "weather.temp_max", "°C")
        if ev_min:
            evidence.append(ev_min)
        if ev_max:
            evidence.append(ev_max)

        # precipitation sums
        def _sum(var_key: str, kind: str, unit: str) -> Evidence | None:
            total = sum(row[var_key] for row in rows if row.get(var_key) is not None)
            if math.isnan(total):
                return None
            dep_group = f"weather:{ctx.latitude:.2f},{ctx.longitude:.2f}:{start_date}"
            ev = Evidence(
                kind=kind,
                value=round(total, 2),
                unit=unit,
                observed_at=None,
                data_type=data_type,
                source_id=self.source_id,
                dependency_group=dep_group,
                source_url=self.source_url,
                license=self.license,
                origin_event_id=f"{dep_group}:{kind}",
            )
            return ev

        for var, kind, unit in [
            ("precip_mm", "weather.precip_sum", "mm"),
            ("rain_mm", "weather.rain_sum", "mm"),
            ("snow_cm", "weather.snow_sum", "cm"),
        ]:
            ev = _sum(var, kind, unit)
            if ev:
                evidence.append(ev)

        # wind gust max
        ev_gust, dt_gust = _extreme("gust_kmh", "weather.wind_gust_max", "km/h")
        if ev_gust:
            evidence.append(ev_gust)

        # wind speed max
        ev_wind, _ = _extreme("wind_kmh", "weather.wind_speed_max", "km/h")
        if ev_wind:
            evidence.append(ev_wind)

        # humidity max
        ev_hum, _ = _extreme("humidity", "weather.humidity_max", "%")
        if ev_hum:
            evidence.append(ev_hum)

        # distinct weather codes
        codes = sorted({row["weather_code"] for row in rows if "weather_code" in row})
        if codes:
            dep_group = f"weather:{ctx.latitude:.2f},{ctx.longitude:.2f}:{start_date}"
            ev_codes = Evidence(
                kind="weather.codes",
                value=codes,
                unit=None,
                observed_at=None,
                data_type=data_type,
                source_id=self.source_id,
                dependency_group=dep_group,
                source_url=self.source_url,
                license=self.license,
                origin_event_id=f"{dep_group}:weather.codes",
            )
            evidence.append(ev_codes)

        # minutes from gust max to incident start
        if dt_gust:
            minutes_offset = int((ctx.incident_start - dt_gust).total_seconds() / 60)
            dep_group = f"weather:{ctx.latitude:.2f},{ctx.longitude:.2f}:{start_date}"
            ev_offset = Evidence(
                kind="weather.minutes_from_gust_max_to_incident",
                value=minutes_offset,
                unit="min",
                observed_at=None,
                data_type=data_type,
                source_id=self.source_id,
                dependency_group=dep_group,
                source_url=self.source_url,
                license=self.license,
                origin_event_id=f"{dep_group}:weather.minutes_from_gust_max_to_incident",
            )
            evidence.append(ev_offset)

        # -----------------------------------------------------------------
        # Assemble result
        # -----------------------------------------------------------------
        raw_summary = {
            "hourly": rows,
            "window": {"start": _iso_utc(start_dt), "end": _iso_utc(end_dt)},
            "endpoint": "archive" if use_archive else "forecast",
        }

        mode = Mode.CACHED if from_cache else Mode.LIVE

        return result(
            self,
            status,
            mode,
            coverage={"endpoint": raw_summary["endpoint"], "window": raw_summary["window"]},
            evidence=evidence,
            warnings=[],
            attribution=self.attribution,
            source_url=self.source_url,
            license=self.license,
            raw_summary=raw_summary,
        )