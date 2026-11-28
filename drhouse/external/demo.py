# drhouse/external/demo.py
"""Demo mode for external intelligence – synthetic data only.

Never used in production, only when explicitly requested via the external API.
"""
from __future__ import annotations

import json
import os
import tempfile
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Dict, List

from zoneinfo import ZoneInfo

import pandas as pd

from ..data.generator import make
from ..core.engine import Engine, find_case
from . import service
from .models import Mode, ProviderResult
from .providers.open_meteo import OpenMeteoProvider
from .providers.astral_provider import AstralSolarProvider
from .providers.shmu_alerts import ShmuAlertsProvider
from .registry import live_providers
from .evidence_adapter import bind_external
from .models import IncidentContext

# --------------------------------------------------------------------------- #
# Helper: fake Open-Meteo HTTP GET
# --------------------------------------------------------------------------- #
def _fake_weather_get(kind: str, ds, eng) -> Callable[[str, float], tuple[bytes, bool]]:
    """Return a callable mimicking ``http_get`` for Open-Meteo.

    The URL must contain ``start_date`` and ``end_date`` query parameters in ISO
    format (e.g. ``2023-01-01``).  The returned JSON follows the Open-Meteo
    hourly schema.
    """
    from urllib.parse import urlparse, parse_qs

    # Pre‑compute complaint windows in UTC
    tz_local = ZoneInfo(eng.ctx.tz if hasattr(eng.ctx, "tz") else "Europe/Bratislava")
    windows_utc: List[tuple[datetime, datetime]] = []
    for s, e in eng.ctx.windows:
        # s/e are naive local times – attach tz then convert to UTC
        s_utc = pd.Timestamp(s).tz_localize(tz_local).to_pydatetime().astimezone(timezone.utc)
        e_utc = pd.Timestamp(e).tz_localize(tz_local).to_pydatetime().astimezone(timezone.utc)
        windows_utc.append((s_utc, e_utc))

    def http_get(url: str, ttl: float) -> tuple[bytes, bool]:
        qs = parse_qs(urlparse(url).query)
        start_str = qs.get("start_date", [None])[0]
        end_str = qs.get("end_date", [None])[0]
        if not start_str or not end_str:
            raise ValueError("Missing start_date or end_date in Open-Meteo request")

        start_dt = datetime.fromisoformat(start_str).replace(tzinfo=timezone.utc)
        end_dt = datetime.fromisoformat(end_str).replace(tzinfo=timezone.utc)
        end_dt = end_dt + timedelta(hours=23)  # end_date is inclusive: cover the whole last day

        # Build hourly series
        times: List[str] = []
        precipitation: List[float] = []
        rain: List[float] = []
        temperature: List[float] = []
        gusts: List[float] = []

        cur = start_dt
        while cur <= end_dt:
            times.append(cur.isoformat(timespec="seconds"))
            # defaults (scenario A)
            precip = 0.0
            r = 0.0
            gust = 15.0
            temp = 10.0

            if kind == "B":
                # heavy rain during complaint windows
                in_window = any(s <= cur < e for s, e in windows_utc)
                if in_window:
                    precip = 3.0
                    r = 3.0
                    gust = 40.0
            elif kind == "C":
                # storm outside windows: every 3rd day, 02‑05 UTC
                day_index = (cur.date() - start_dt.date()).days
                in_window = any(s <= cur < e for s, e in windows_utc)
                if not in_window and (day_index % 3 == 0) and (2 <= cur.hour < 5):
                    precip = 4.0
                    r = 4.0
                    gust = 85.0

            precipitation.append(precip)
            rain.append(r)
            temperature.append(temp)
            gusts.append(gust)

            cur += timedelta(hours=1)

        payload = {
            "hourly": {
                "time": times,
                "precipitation": precipitation,
                "rain": rain,
                "temperature_2m": temperature,
                "wind_gusts_10m": gusts,
                "wind_speed_10m": [round(g * 0.5, 1) for g in gusts],
                "relative_humidity_2m": [95 if p > 0 else 70 for p in precipitation],
                "snowfall": [0.0] * len(times),
                "weather_code": [63 if p >= 3 else (61 if p > 0 else 1) for p in precipitation],
                "cloud_cover": [100 if p > 0 else 30 for p in precipitation],
            },
            "hourly_units": {"temperature_2m": "°C", "precipitation": "mm", "rain": "mm", "snowfall": "cm",
                             "wind_speed_10m": "km/h", "wind_gusts_10m": "km/h", "relative_humidity_2m": "%",
                             "weather_code": "wmo code", "cloud_cover": "%"},
        }
        return json.dumps(payload).encode(), False

    return http_get


# --------------------------------------------------------------------------- #
# Helper: generate synthetic CAP files for SHMÚ provider
# --------------------------------------------------------------------------- #
_KOSICE_LAT = 48.7164
_KOSICE_LON = 21.2611
_POLY_DELTA = 0.2  # degrees, square around Košice


def _polygon_coords() -> str:
    """Return a space‑separated list of lat,lon pairs defining a square."""
    lat0, lon0 = _KOSICE_LAT - _POLY_DELTA, _KOSICE_LON - _POLY_DELTA
    lat1, lon1 = _KOSICE_LAT + _POLY_DELTA, _KOSICE_LON + _POLY_DELTA
    # order does not matter for the simple point‑in‑polygon test
    return f"{lat0},{lon0} {lat0},{lon1} {lat1},{lon1} {lat1},{lon0}"


def _cap_xml(
    identifier: str,
    sent: str,
    onset: str,
    expires: str,
    event: str,
    severity: str,
    awareness_level: str,
) -> str:
    """Very small CAP XML sufficient for the provider's parser."""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<alert xmlns="urn:oasis:names:tc:emergency:cap:1.2">
  <identifier>{identifier}</identifier>
  <sender>shmu@example.com</sender>
  <sent>{sent}</sent>
  <status>Actual</status>
  <msgType>Alert</msgType>
  <info>
    <event>{event}</event>
    <severity>{severity}</severity>
    <urgency>Immediate</urgency>
    <certainty>Observed</certainty>
    <effective>{onset}</effective>
    <onset>{onset}</onset>
    <expires>{expires}</expires>
    <area>
      <areaDesc>Košice</areaDesc>
      <polygon>{_polygon_coords()}</polygon>
    </area>
    <parameter>
      <valueName>awareness_level</valueName>
      <value>{awareness_level}</value>
    </parameter>
  </info>
</alert>
"""


def _write_fixture_structure(root: Path, day: str, time: str, caps: List[tuple[str, str]]) -> None:
    """
    Create a minimal directory tree that mimics the SHMÚ OpenData layout.

    ``caps`` is a list of (filename, xml_content) tuples.
    """
    day_dir = root / day
    time_dir = day_dir / time
    time_dir.mkdir(parents=True, exist_ok=True)

    # index.html in root – list day folder
    (root / "index.html").write_text(f'<a href="{day}/">day</a>\n', encoding="utf-8")
    # index.html in day folder – list time folder
    (day_dir / "index.html").write_text(f'<a href="{time}/">time</a>\n', encoding="utf-8")
    # index.html in time folder – list CAP files
    links = "\n".join(f'<a href="{fn}">{fn}</a>' for fn, _ in caps)
    (time_dir / "index.html").write_text(links + "\n", encoding="utf-8")

    for fn, xml in caps:
        (time_dir / fn).write_text(xml, encoding="utf-8")


def _prepare_shmu_fixtures(scenario: str, eng: Engine) -> ShmuAlertsProvider:
    """
    Build a temporary directory with synthetic CAP files for the given scenario
    and return a ``ShmuAlertsProvider`` configured to read from it.
    """
    # incident start in UTC (engine already localises)
    start_utc = pd.Timestamp(eng.ctx.onset).tz_localize("Europe/Bratislava").tz_convert("UTC").to_pydatetime()
    onset_iso = start_utc.isoformat(timespec="seconds")
    expires_iso = (start_utc + timedelta(hours=2)).isoformat(timespec="seconds")
    day_str = start_utc.strftime("%Y%m%d")
    time_str = "1200"  # arbitrary hour folder

    caps: List[tuple[str, str]] = []

    if scenario == "B":
        identifier = "demo-b"
        xml = _cap_xml(
            identifier=identifier,
            sent=onset_iso,
            onset=onset_iso,
            expires=expires_iso,
            event="Výstraha pred dažďom",
            severity="Severe",
            awareness_level="3; orange; Severe",
        )
        caps.append((f"sk.shmu.meteo.alert.{len(caps) + 1:05d}.cap.xml", xml))

    elif scenario == "C":
        identifier = "demo-c"
        xml = _cap_xml(
            identifier=identifier,
            sent=onset_iso,
            onset=onset_iso,
            expires=expires_iso,
            event="Výstraha pred búrkami",
            severity="Moderate",
            awareness_level="2; yellow; Moderate",
        )
        caps.append((f"sk.shmu.meteo.alert.{len(caps) + 1:05d}.cap.xml", xml))

    # scenario A has no alerts – leave caps empty

    tmp_dir = Path(tempfile.mkdtemp(prefix="shmu_demo_"))
    if True:  # also for scenario A: verified (empty) coverage -> NO_RELEVANT_DATA, not UNAVAILABLE
        _write_fixture_structure(tmp_dir, day_str, time_str, caps)

    # Provider in REPLAY mode reading from the fixture directory
    provider = ShmuAlertsProvider.from_fixture_dir(tmp_dir)
    # Monkey‑patch the fixture getter to actually read files from the temp dir
    def _fixture_get(url: str, ttl: float) -> tuple[bytes, bool]:
        # URL is interpreted as a relative path under the fixture root
        rel_path = url.replace(ShmuAlertsProvider.source_url, "")
        file_path = provider._fixture_root / rel_path
        if file_path.is_dir():  # emulate the OpenData directory index (only our own files)
            links = "".join(f'<a href="{c.name}{"/" if c.is_dir() else ""}">{c.name}</a>\n' for c in sorted(file_path.iterdir()))
            return f"<html><body>{links}</body></html>".encode(), False
        return file_path.read_bytes(), False

    provider.http_get = _fixture_get  # type: ignore[assignment]
    return provider


# --------------------------------------------------------------------------- #
# Demo runner
# --------------------------------------------------------------------------- #
_TITLE_MAP = {
    "A": "Porucha po západe slnka",
    "B": "Meteorologická príčina?",
    "C": "Zavádzajúce počasie",
}


def run_demo(scenario: str) -> dict:
    """
    Execute a synthetic demo for the given scenario identifier (``A``, ``B`` or ``C``).

    Returns a JSON‑serialisable dictionary ready for the external API.
    """
    if scenario not in {"A", "B", "C"}:
        raise ValueError("Invalid scenario")

    # ------------------------------------------------------------------- #
    # Build dataset, engine and context (coordinates of Košice, demo precision)
    # ------------------------------------------------------------------- #
    from web.api import SITUATIONS  # noqa: E402

    # seed for the hero dataset – taken from the predefined situation 'a7'
    seed = SITUATIONS["a7"][5]  # tuple: (..., seed, ...)
    ds = make("hero_dsl", "hidden", 0.3, seed)
    case = find_case(ds.case)
    eng = Engine(ds, find_case(ds.case))
    eng.run()
    ctx = service.context_from_engine(
        "demo-" + scenario,
        eng,
        lat=_KOSICE_LAT,
        lon=_KOSICE_LON,
        precision="demo",
    )

    # ------------------------------------------------------------------- #
    # Prepare providers
    # ------------------------------------------------------------------- #
    fake_http = _fake_weather_get(scenario, ds, eng)

    providers = {
        "open_meteo": OpenMeteoProvider(http_get=fake_http),
        "astral": AstralSolarProvider(),
        "shmu_alerts": _prepare_shmu_fixtures(scenario, eng),
    }

    # ------------------------------------------------------------------- #
    # Run providers and force synthetic mode + warning
    # ------------------------------------------------------------------- #
    results = service.run_providers(ctx, providers)

    for r in results.values():
        r.mode = Mode.SYNTHETIC
        r.warnings.append("SYNTETICKÉ DEMO DÁTA")

    # ------------------------------------------------------------------- #
    # Compare engine before/after external data
    # ------------------------------------------------------------------- #
    engine_compare = service.compare_engine(
        ds,
        case,
        _KOSICE_LAT,
        _KOSICE_LON,
        results=list(results.values()),
        http_get=fake_http,
    )

    # ------------------------------------------------------------------- #
    # Assemble final payload
    # ------------------------------------------------------------------- #
    story = {
        "A": "Po západe slnka sa vyskytla porucha, ktorá nie je spôsobená žiadnym počasiovým javom.",
        "B": "Testuje sa, či silný dážď počas výpadkov môže byť príčinou poruchy.",
        "C": "Ukazuje sa, že zavádzajúce počasie mimo výpadkov môže ovplyvniť diagnostiku.",
    }[scenario]

    return {
        "scenario": scenario,
        "title_sk": _TITLE_MAP[scenario],
        "story_sk": story,
        "mode": Mode.SYNTHETIC.value,
        "results": {pid: r.to_dict() for pid, r in results.items()},
        "engine": engine_compare,
    }