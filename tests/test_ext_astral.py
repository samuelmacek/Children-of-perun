# tests/test_ext_astral.py
import pytest
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

from drhouse.external.providers.astral_provider import AstralSolarProvider
from drhouse.external.models import IncidentContext, Status, DataType


def get_evidence(res, kind):
    for ev in res.evidence:
        if ev.kind == kind:
            return ev.value
    return None


@pytest.fixture
def provider():
    return AstralSolarProvider()


def test_bratislava_sunset_approx(provider):
    tz = ZoneInfo("Europe/Bratislava")
    # 2026-10-14 incident at 17:50 (before sunset)
    start_before = datetime(2026, 10, 14, 17, 50, tzinfo=tz)
    ctx_before = IncidentContext(
        incident_id="br_before",
        latitude=48.1486,
        longitude=17.1077,
        incident_start=start_before,
    )
    res_before = provider.fetch(ctx_before)
    assert res_before.status == Status.AVAILABLE
    sunset_iso = get_evidence(res_before, "sun.sunset")
    assert sunset_iso is not None
    sunset_dt = datetime.fromisoformat(sunset_iso)
    # sunset should be around 18:04 ±3 min
    assert abs((sunset_dt - datetime(2026, 10, 14, 18, 4, tzinfo=tz)).total_seconds()) <= 3 * 60
    mins_before = get_evidence(res_before, "sun.minutes_from_sunset")
    assert isinstance(mins_before, int) and mins_before < 0

    # 2026-10-14 incident at 18:10 (after sunset)
    start_after = datetime(2026, 10, 14, 18, 10, tzinfo=tz)
    ctx_after = IncidentContext(
        incident_id="br_after",
        latitude=48.1486,
        longitude=17.1077,
        incident_start=start_after,
    )
    res_after = provider.fetch(ctx_after)
    mins_after = get_evidence(res_after, "sun.minutes_from_sunset")
    assert isinstance(mins_after, int) and mins_after > 0


def test_dst_transition_sunset_difference(provider):
    tz = ZoneInfo("Europe/Bratislava")
    # 24 Oct 2026 (still DST, UTC+2)
    ctx_dst = IncidentContext(
        incident_id="dst",
        latitude=48.1486,
        longitude=17.1077,
        incident_start=datetime(2026, 10, 24, 12, 0, tzinfo=tz),
    )
    res_dst = provider.fetch(ctx_dst)
    sunset_dst = datetime.fromisoformat(get_evidence(res_dst, "sun.sunset"))

    # 26 Oct 2026 (standard time, UTC+1)
    ctx_std = IncidentContext(
        incident_id="std",
        latitude=48.1486,
        longitude=17.1077,
        incident_start=datetime(2026, 10, 26, 12, 0, tzinfo=tz),
    )
    res_std = provider.fetch(ctx_std)
    sunset_std = datetime.fromisoformat(get_evidence(res_std, "sun.sunset"))

    # Convert both to the same local timezone to compare clock times only
    sunset_dst_local = sunset_dst.astimezone(tz)
    sunset_std_local = sunset_std.astimezone(tz)

    # Compute minutes since midnight for each local sunset
    minutes_dst = (
        sunset_dst_local.hour * 60
        + sunset_dst_local.minute
        + sunset_dst_local.second / 60
    )
    minutes_std = (
        sunset_std_local.hour * 60
        + sunset_std_local.minute
        + sunset_std_local.second / 60
    )
    diff_min = minutes_dst - minutes_std

    # Expect about 60 min minus a few minutes (sunset earlier by ~1 h)
    assert 55 <= diff_min <= 65


def test_is_daylight_noon_and_night(provider):
    tz = ZoneInfo("Europe/Bratislava")
    # Noon on a summer day
    ctx_noon = IncidentContext(
        incident_id="noon",
        latitude=48.1486,
        longitude=17.1077,
        incident_start=datetime(2026, 7, 1, 12, 0, tzinfo=tz),
    )
    res_noon = provider.fetch(ctx_noon)
    assert get_evidence(res_noon, "sun.is_daylight") is True

    # Late night
    ctx_night = IncidentContext(
        incident_id="night",
        latitude=48.1486,
        longitude=17.1077,
        incident_start=datetime(2026, 7, 1, 23, 0, tzinfo=tz),
    )
    res_night = provider.fetch(ctx_night)
    assert get_evidence(res_night, "sun.is_daylight") is False


def test_repeated_patterns(provider):
    tz = ZoneInfo("Europe/Bratislava")
    base_date = datetime(2026, 8, 1, 0, 0, tzinfo=tz)

    # Helper to build repeated starts
    def make_repeats(offset_minutes, count, fixed_time=None):
        repeats = []
        for i in range(count):
            day = base_date + timedelta(days=i)
            if fixed_time:
                dt = day.replace(hour=fixed_time // 60, minute=fixed_time % 60)
            else:
                # compute sunset for the day then add offset
                ctx_tmp = IncidentContext(
                    incident_id="tmp",
                    latitude=48.1486,
                    longitude=17.1077,
                    incident_start=day,
                )
                sunset_iso = provider.fetch(ctx_tmp).evidence[1].value  # sun.sunset
                sunset_dt = datetime.fromisoformat(sunset_iso)
                dt = sunset_dt + timedelta(minutes=offset_minutes)
            repeats.append(dt)
        return tuple(repeats)

    # Sunset linked: sunset +20 min for 10 days
    repeats_sunset = make_repeats(20, 10)
    ctx_sunset = IncidentContext(
        incident_id="sunset_linked",
        latitude=48.1486,
        longitude=17.1077,
        incident_start=datetime(2026, 8, 10, 12, 0, tzinfo=tz),
        repeated_starts=repeats_sunset,
    )
    res_sunset = provider.fetch(ctx_sunset)
    pattern = get_evidence(res_sunset, "sun.repeated.pattern")
    assert pattern == "sunset_linked"

    # Fixed clock: 21:00 each day for 10 days
    repeats_fixed = make_repeats(0, 10, fixed_time=21 * 60)
    ctx_fixed = IncidentContext(
        incident_id="fixed_clock",
        latitude=48.1486,
        longitude=17.1077,
        incident_start=datetime(2026, 8, 10, 12, 0, tzinfo=tz),
        repeated_starts=repeats_fixed,
    )
    res_fixed = provider.fetch(ctx_fixed)
    pattern = get_evidence(res_fixed, "sun.repeated.pattern")
    assert pattern == "fixed_clock"

    # Inconclusive: only 3 events at arbitrary times
    repeats_three = (
        datetime(2026, 8, 1, 10, 0, tzinfo=tz),
        datetime(2026, 8, 2, 15, 0, tzinfo=tz),
        datetime(2026, 8, 3, 20, 0, tzinfo=tz),
    )
    ctx_three = IncidentContext(
        incident_id="inconclusive",
        latitude=48.1486,
        longitude=17.1077,
        incident_start=datetime(2026, 8, 4, 12, 0, tzinfo=tz),
        repeated_starts=repeats_three,
    )
    res_three = provider.fetch(ctx_three)
    pattern = get_evidence(res_three, "sun.repeated.pattern")
    assert pattern == "inconclusive"


def test_invalid_inputs(provider):
    # Invalid latitude
    ctx_bad_lat = IncidentContext(
        incident_id="bad_lat",
        latitude=95.0,
        longitude=0.0,
        incident_start=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc),
    )
    res_bad_lat = provider.fetch(ctx_bad_lat)
    assert res_bad_lat.status == Status.INVALID_INPUT

    # Missing incident_start
    ctx_no_start = IncidentContext(
        incident_id="no_start",
        latitude=48.0,
        longitude=17.0,
        incident_start=None,
    )
    res_no_start = provider.fetch(ctx_no_start)
    assert res_no_start.status == Status.INVALID_INPUT


def test_polar_location_partial(provider):
    tz = ZoneInfo("Europe/Bratislava")  # tz not used for polar calc, any tz works
    ctx_polar = IncidentContext(
        incident_id="polar",
        latitude=78.0,
        longitude=15.0,
        incident_start=datetime(2026, 6, 21, 12, 0, tzinfo=tz),
    )
    res = provider.fetch(ctx_polar)
    # Expect PARTIAL with evidence kind sun.no_sunrise_or_sunset
    assert res.status == Status.PARTIAL
    kinds = {ev.kind for ev in res.evidence}
    assert "sun.no_sunrise_or_sunset" in kinds