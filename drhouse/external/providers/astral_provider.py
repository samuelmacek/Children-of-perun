# drhouse/external/providers/astral_provider.py
"""Astral solar provider – computes sun‑related values offline."""

from __future__ import annotations

import statistics
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from typing import Callable, List, Tuple

from astral import Observer
from astral.sun import sun, elevation

from drhouse.external.models import (
    IncidentContext,
    Evidence,
    ProviderResult,
    Status,
    Mode,
    DataType,
    result,
    LOCAL_TZ,
)

# ---------------------------------------------------------------------------


def _median(values: List[float]) -> float:
    """Return median of a list; empty list raises ValueError."""
    return statistics.median(values)


def _mad(values: List[float], med: float | None = None) -> float:
    """Median absolute deviation."""
    if not values:
        raise ValueError("empty list")
    if med is None:
        med = _median(values)
    return statistics.median([abs(v - med) for v in values])


class AstralSolarProvider:
    """Compute solar information using the Astral library (offline)."""

    source_id = "astral"
    source_name = "Astral"
    license = "Apache-2.0 (library); computed values"
    attribution = "Astronomické údaje: vypočítané pomocou Astral"
    source_url = "https://sffjunkie.github.io/astral/"

    def __init__(self, http_get: Callable = None):
        # http_get is unused – kept for signature compatibility with other providers.
        self._http_get = http_get

    # --------------------------------------------------------------------- #
    def fetch(self, ctx: IncidentContext) -> ProviderResult:
        """Return solar evidence for the incident context."""
        # -----------------------------------------------------------------
        # Input validation
        missing = ctx.missing_inputs()
        if missing:
            return result(
                self,
                Status.INVALID_INPUT,
                Mode.LIVE,
                warnings=[f"missing input: {i}" for i in missing],
            )

        # -----------------------------------------------------------------
        # Prepare observer and dates
        lat, lon = ctx.latitude, ctx.longitude  # type: ignore[assignment]
        observer = Observer(latitude=lat, longitude=lon, elevation=0)

        # Incident start in UTC and in local tz
        incident_start_utc = ctx.incident_start.astimezone(timezone.utc)
        tz_local = ZoneInfo(ctx.tz or LOCAL_TZ)
        incident_start_local = ctx.incident_start.astimezone(tz_local)
        local_date = incident_start_local.date()

        # -----------------------------------------------------------------
        # Compute sun times; handle polar day/night
        try:
            sun_times = sun(observer, date=local_date, tzinfo=tz_local)
        except ValueError as exc:
            # Polar day/night – no sunrise/sunset
            ev = Evidence(
                kind="sun.no_sunrise_or_sunset",
                value=True,
                unit=None,
                observed_at=None,
                data_type=DataType.COMPUTED,
                source_id=self.source_id,
                dependency_group="astronomy",
                source_url=self.source_url,
                license=self.license,
                origin_event_id=f"sun:{local_date.isoformat()}",
                detail={"reason": str(exc)},
            )
            return result(
                self,
                Status.PARTIAL,
                Mode.LIVE,
                evidence=[ev],
                warnings=[f"Polar condition: {exc}"],
                attribution=self.attribution,
                source_url=self.source_url,
                license=self.license,
            )

        # -----------------------------------------------------------------
        # Helper to format ISO strings
        def iso_local(dt: datetime | None) -> str | None:
            return dt.isoformat(timespec="seconds") if dt else None

        def iso_utc(dt: datetime | None) -> str | None:
            return dt.astimezone(timezone.utc).isoformat(timespec="seconds") if dt else None

        # -----------------------------------------------------------------
        # Extract individual times
        sunrise = sun_times.get("sunrise")
        sunset = sun_times.get("sunset")
        dawn = sun_times.get("dawn")
        dusk = sun_times.get("dusk")

        # Elevation at incident moment (local tz)
        elev_deg = elevation(observer, incident_start_local)

        # Daylight minutes
        daylight_minutes = None
        if sunrise and sunset:
            daylight_minutes = int((sunset - sunrise).total_seconds() / 60)

        # Minutes from sunrise / sunset
        minutes_from_sunrise = (
            int((incident_start_local - sunrise).total_seconds() / 60) if sunrise else None
        )
        minutes_from_sunset = (
            int((incident_start_local - sunset).total_seconds() / 60) if sunset else None
        )

        is_daylight = bool(sunrise and sunset and sunrise <= incident_start_local <= sunset)

        # -----------------------------------------------------------------
        # Repeated outages analysis
        repeated_offsets: List[float] = []
        repeated_within_window = 0
        window_minutes = 45  # default as per spec
        sun_table_dates: List[datetime] = []

        # Build sun table from earliest repeated start (or incident date) to incident date
        earliest_date = local_date
        if ctx.repeated_starts:
            earliest_date = min(
                dt.astimezone(tz_local).date() for dt in ctx.repeated_starts
            )
        date_cursor = earliest_date
        while date_cursor <= local_date:
            sun_table_dates.append(date_cursor)
            date_cursor += timedelta(days=1)

        # Pre‑compute sunset per date for repeated analysis
        sunset_by_date: dict[datetime.date, datetime | None] = {}
        for d in sun_table_dates:
            try:
                st = sun(observer, date=d, tzinfo=tz_local).get("sunset")
            except ValueError:
                st = None
            sunset_by_date[d] = st

        daily_summary: List[dict] = []
        for rpt in ctx.repeated_starts:
            rpt_local = rpt.astimezone(tz_local)
            rpt_date = rpt_local.date()
            rpt_sunset = sunset_by_date.get(rpt_date)
            offset_min = (
                (rpt_local - rpt_sunset).total_seconds() / 60
                if rpt_sunset
                else None
            )
            if offset_min is not None and abs(offset_min) <= window_minutes:
                repeated_within_window += 1
            if offset_min is not None:
                repeated_offsets.append(offset_min)

            daily_summary.append(
                {
                    "date": rpt_date.isoformat(),
                    "sunset_local": iso_local(rpt_sunset),
                    "onset_local": iso_local(rpt_local),
                    "offset_min": offset_min,
                }
            )

        # Repeated statistics
        repeated_stats: List[Evidence] = []
        n_repeated = len(ctx.repeated_starts)
        if n_repeated:
            median_offset = _median(repeated_offsets) if repeated_offsets else None
            mad_offset = _mad(repeated_offsets, median_offset) if repeated_offsets else None

            # Clock minutes‑of‑day
            clock_mins = [
                dt.astimezone(tz_local).hour * 60 + dt.astimezone(tz_local).minute
                for dt in ctx.repeated_starts
            ]
            median_clock = _median(clock_mins)
            mad_clock = _mad(clock_mins, median_clock)

            within_share = (
                repeated_within_window / n_repeated if n_repeated else 0.0
            )
            pattern = "inconclusive"
            if n_repeated >= 7:
                if mad_offset is not None and mad_clock is not None:
                    if mad_offset < mad_clock / 2 and within_share >= 0.7:
                        pattern = "sunset_linked"
                    elif mad_clock < mad_offset / 2:
                        pattern = "fixed_clock"

            # Build evidence items for repeated stats
            def _e(k: str, v, u: str | None = None):
                return Evidence(
                    kind=f"sun.repeated.{k}",
                    value=v,
                    unit=u,
                    observed_at=None,
                    data_type=DataType.COMPUTED,
                    source_id=self.source_id,
                    dependency_group="astronomy",
                    source_url=self.source_url,
                    license=self.license,
                    origin_event_id=f"sun:{local_date.isoformat()}",
                )

            repeated_stats.extend(
                [
                    _e("count", n_repeated),
                    _e("within_window_count", repeated_within_window),
                    _e("median_offset_min", median_offset),
                    _e("mad_offset_min", mad_offset),
                    _e("mad_clock_min", mad_clock),
                    _e("pattern", pattern),
                ]
            )

        # -----------------------------------------------------------------
        # Build evidence list for primary sun data
        def _make_evidence(
            kind: str,
            value,
            unit: str | None,
            observed_at_dt: datetime | None,
            detail: dict | None = None,
        ) -> Evidence:
            return Evidence(
                kind=kind,
                value=value,
                unit=unit,
                observed_at=iso_utc(observed_at_dt) if observed_at_dt else None,
                data_type=DataType.COMPUTED,
                source_id=self.source_id,
                dependency_group="astronomy",
                source_url=self.source_url,
                license=self.license,
                origin_event_id=f"sun:{local_date.isoformat()}",
                detail=detail or {},
            )

        evidence: List[Evidence] = [
            _make_evidence(
                "sun.sunrise",
                iso_local(sunrise),
                "iso_local",
                sunrise,
            ),
            _make_evidence(
                "sun.sunset",
                iso_local(sunset),
                "iso_local",
                sunset,
            ),
            _make_evidence(
                "sun.dawn",
                iso_local(dawn),
                "iso_local",
                dawn,
            ),
            _make_evidence(
                "sun.dusk",
                iso_local(dusk),
                "iso_local",
                dusk,
            ),
            _make_evidence(
                "sun.elevation_deg",
                round(elev_deg, 2),
                "deg",
                incident_start_local,
            ),
            _make_evidence(
                "sun.daylight_minutes",
                daylight_minutes,
                "min",
                incident_start_local,
            ),
            _make_evidence(
                "sun.minutes_from_sunrise",
                minutes_from_sunrise,
                "min",
                incident_start_local,
            ),
            _make_evidence(
                "sun.minutes_from_sunset",
                minutes_from_sunset,
                "min",
                incident_start_local,
            ),
            _make_evidence(
                "sun.is_daylight",
                is_daylight,
                None,
                incident_start_local,
            ),
        ]
        evidence.extend(repeated_stats)

        # -----------------------------------------------------------------
        # Build raw_summary tables
        # Sun table for each date in range
        sun_table: List[dict] = []
        for d in sun_table_dates:
            try:
                st = sun(observer, date=d, tzinfo=tz_local)
                sunrise_local = iso_local(st.get("sunrise"))
                sunset_local = iso_local(st.get("sunset"))
            except ValueError:
                sunrise_local = None
                sunset_local = None
            sun_table.append(
                {
                    "date": d.isoformat(),
                    "sunrise": sunrise_local,
                    "sunset": sunset_local,
                }
            )

        raw_summary = {
            "daily": daily_summary,
            "sun_table": sun_table,
        }

        # -----------------------------------------------------------------
        # Assemble final ProviderResult
        return result(
            self,
            Status.AVAILABLE,
            Mode.LIVE,
            coverage={"window_start": incident_start_utc.isoformat(timespec="seconds")},
            evidence=evidence,
            warnings=[],
            attribution=self.attribution,
            source_url=self.source_url,
            license=self.license,
            raw_summary=raw_summary,
        )