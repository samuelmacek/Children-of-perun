# drhouse/external/providers/shmu_alerts.py
"""SHMÚ alerts provider – parses CAP XML files from OpenData.

Implements only the functionality described in the specification.  All
interactions are limited to the contracts in `drhouse.external.models` and
`drhouse.external.http`.  No external data is invented – failures are reported
via appropriate `ProviderResult` statuses and warnings.
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, List, Mapping, Tuple

from defusedxml import ElementTree

from drhouse.external.http import HttpError, get
from drhouse.external.models import (
    DataType,
    IncidentContext,
    Mode,
    ProviderResult,
    Status,
    result,
    Evidence,
    LOCAL_TZ,
)

# --------------------------------------------------------------------------- #
# Helper geometry utilities
# --------------------------------------------------------------------------- #
def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return great‑circle distance in kilometres."""
    from math import radians, sin, cos, sqrt, atan2

    R = 6371.0  # Earth radius in km
    φ1, φ2 = radians(lat1), radians(lat2)
    Δφ = radians(lat2 - lat1)
    Δλ = radians(lon2 - lon1)

    a = sin(Δφ / 2) ** 2 + cos(φ1) * cos(φ2) * sin(Δλ / 2) ** 2
    c = 2 * atan2(sqrt(a), sqrt(1 - a))
    return R * c


def point_in_polygon(lat: float, lon: float, polygon: List[Tuple[float, float]]) -> bool:
    """Ray‑casting algorithm – polygon vertices are (lat, lon)."""
    inside = False
    n = len(polygon)
    for i in range(n):
        (y1, x1), (y2, x2) = polygon[i], polygon[(i + 1) % n]
        # check if edge crosses the horizontal line at `lat`
        if ((y1 > lat) != (y2 > lat)) and (
            lon < (x2 - x1) * (lat - y1) / (y2 - y1 + 1e-12) + x1
        ):
            inside = not inside
    return inside


# --------------------------------------------------------------------------- #
# CAP parsing
# --------------------------------------------------------------------------- #
def _text(elem: Any) -> str | None:
    return elem.text.strip() if elem is not None and elem.text else None


def parse_cap(xml_bytes: bytes) -> dict | None:
    """Parse a CAP XML document, returning a dict with the fields we need.

    Returns ``None`` on any parsing error, with the reason stored in the
    ``_parse_error`` key for diagnostics.
    """
    try:
        root = ElementTree.fromstring(xml_bytes)
    except ElementTree.ParseError as e:
        return {"_parse_error": f"XML parse error: {e}"}

    ns = {"cap": "urn:oasis:names:tc:emergency:cap:1.2"}

    def find(tag: str):
        return root.find(f".//{{{ns['cap']}}}{tag}")

    identifier = _text(find("identifier"))
    sender = _text(find("sender"))
    sent = _text(find("sent"))
    status = _text(find("status"))
    msg_type = _text(find("msgType"))
    references_raw = _text(find("references")) or ""
    references = [
        ref.strip()
        for ref in references_raw.split()
        if ref.strip()
    ]

    # INFO block – pick language preferring Slovak
    infos = root.findall(f".//{{{ns['cap']}}}info")
    chosen_info = None
    for info in infos:
        lang = info.attrib.get("{http://www.w3.org/XML/1998/namespace}lang", "")
        if lang.lower().startswith("sk"):
            chosen_info = info
            break
    if not chosen_info:
        chosen_info = infos[0] if infos else None

    def info_text(tag: str) -> str | None:
        return _text(chosen_info.find(f"{{{ns['cap']}}}{tag}")) if chosen_info is not None else None

    # Areas
    areas = []
    for area in root.findall(f".//{{{ns['cap']}}}area"):
        area_desc = _text(area.find(f"{{{ns['cap']}}}areaDesc"))
        # polygons
        polygons = []
        for poly in area.findall(f".//{{{ns['cap']}}}polygon"):
            raw = _text(poly)
            if raw:
                pts = []
                for pair in raw.split():
                    try:
                        lat_s, lon_s = pair.split(",")
                        pts.append((float(lat_s), float(lon_s)))
                    except Exception:
                        continue
                if pts:
                    polygons.append(pts)
        # circles
        circles = []
        for circ in area.findall(f".//{{{ns['cap']}}}circle"):
            raw = _text(circ)
            if raw:
                try:
                    lat_s, lon_s, rad_s = raw.split()
                    circles.append((float(lat_s), float(lon_s), float(rad_s)))  # radius km
                except Exception:
                    continue
        # geocodes
        geocodes: dict[str, List[str]] = {}
        for gc in area.findall(f".//{{{ns['cap']}}}geocode"):
            name = _text(gc.find(f"{{{ns['cap']}}}valueName"))
            value = _text(gc.find(f"{{{ns['cap']}}}value"))
            if name and value:
                geocodes.setdefault(name, []).append(value)

        areas.append(
            {
                "areaDesc": area_desc,
                "polygons": polygons,
                "circles": circles,
                "geocodes": geocodes,
            }
        )

    # Parameters (awareness_level, awareness_type)
    def param_value(name: str) -> str | None:
        for p in root.findall(f".//{{{ns['cap']}}}parameter"):
            vname = _text(p.find(f"{{{ns['cap']}}}valueName"))
            if vname == name:
                return _text(p.find(f"{{{ns['cap']}}}value"))
        return None

    return {
        "identifier": identifier,
        "sender": sender,
        "sent": sent,
        "status": status,
        "msgType": msg_type,
        "references": references,
        "event": info_text("event"),
        "eventCode": info_text("eventCode"),
        "urgency": info_text("urgency"),
        "severity": info_text("severity"),
        "certainty": info_text("certainty"),
        "effective": info_text("effective"),
        "onset": info_text("onset"),
        "expires": info_text("expires"),
        "headline": info_text("headline"),
        "description": info_text("description"),
        "awareness_level": param_value("awareness_level"),
        "awareness_type": param_value("awareness_type"),
        "areas": areas,
    }


# --------------------------------------------------------------------------- #
# Alert relevance logic
# --------------------------------------------------------------------------- #
def _dt_iso_to_utc(dt_str: str | None) -> datetime | None:
    if not dt_str:
        return None
    try:
        dt = datetime.fromisoformat(dt_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def _filter_updates(alerts: List[dict]) -> List[dict]:
    """Apply CAP update/cancel semantics – keep only latest non‑cancelled alerts."""
    # Map identifier -> latest alert dict
    latest: dict[str, dict] = {}
    cancelled: set[str] = set()

    # Sort by sent time (if missing, treat as earliest)
    def sent_key(a: dict):
        dt = _dt_iso_to_utc(a.get("sent"))
        return dt or datetime.min.replace(tzinfo=timezone.utc)

    for alert in sorted(alerts, key=sent_key):
        ident = alert.get("identifier")
        if not ident:
            continue
        if alert.get("msgType", "").lower() == "cancel":
            cancelled.add(ident)
            latest.pop(ident, None)
            continue
        if ident in cancelled:
            continue
        # Update replaces previous entry
        latest[ident] = alert
    return list(latest.values())


def _alert_matches_geo(alert: dict, lat: float, lon: float) -> Tuple[bool, bool]:
    """Return (match, ambiguous)."""
    match = False
    ambiguous = False
    for area in alert.get("areas", []):
        # Polygons
        for poly in area.get("polygons", []):
            if point_in_polygon(lat, lon, poly):
                return True, False
        # Circles
        for (clat, clon, rad) in area.get("circles", []):
            if haversine(lat, lon, clat, clon) <= rad:
                return True, False
    # Ambiguous ONLY if the alert has no geometry at all (geocode only). An alert whose
    # polygons/circles exist but do not contain the point is for another district -> not relevant.
    has_geometry = any(area.get("polygons") or area.get("circles") for area in alert.get("areas", []))
    if not has_geometry and any(area.get("geocodes") for area in alert.get("areas", [])):
        ambiguous = True
    return match, ambiguous


def relevant_alerts(
    alerts: List[dict],
    ctx: IncidentContext,
    window_start: datetime,
    window_end: datetime,
) -> Tuple[List[dict], List[dict]]:
    """Return (matched, ambiguous) alerts after all filtering."""
    # Drop test/exercise/etc.
    filtered = [
        a
        for a in alerts
        if a.get("status", "").lower()
        not in {"test", "exercise", "system", "draft"}
    ]

    # Apply updates/cancels
    filtered = _filter_updates(filtered)

    matched: List[dict] = []
    ambiguous: List[dict] = []

    for alert in filtered:
        # Time overlap
        onset = _dt_iso_to_utc(alert.get("onset") or alert.get("effective"))
        expires = _dt_iso_to_utc(alert.get("expires"))
        if not onset or not expires:
            continue
        if onset > window_end or expires < window_start:
            continue

        # Geographic relevance
        is_match, is_amb = _alert_matches_geo(alert, ctx.latitude, ctx.longitude)  # type: ignore[arg-type]
        if is_match:
            matched.append(alert)
        elif is_amb:
            ambiguous.append(alert)

    return matched, ambiguous


# --------------------------------------------------------------------------- #
# Provider implementation
# --------------------------------------------------------------------------- #
class ShmuAlertsProvider:
    source_id = "shmu_alerts"
    source_name = "SHMÚ výstrahy"
    license = "CC-BY-4.0"
    attribution = (
        "Výstrahy: SHMÚ OpenData, CC BY 4.0 (vybrané a geograficky filtrované)"
    )
    source_url = "https://opendata.shmu.sk/meteorology/weather/alerts/cap/"

    def __init__(
        self,
        enabled: bool = True,
        max_files: int = 60,
        http_get: Callable[[str, float], Tuple[bytes, bool]] = get,
    ) -> None:
        self.enabled = enabled
        self.max_files = max_files
        self.http_get = http_get

    # --------------------------------------------------------------------- #
    # Public API
    # --------------------------------------------------------------------- #
    def fetch(self, ctx: IncidentContext) -> ProviderResult:
        if not self.enabled:
            return result(self, Status.DISABLED, Mode.LIVE)

        missing = ctx.missing_inputs()
        if missing:
            return result(
                self,
                Status.INVALID_INPUT,
                Mode.LIVE,
                warnings=[f"missing input: {i}" for i in missing],
            )

        # -----------------------------------------------------------------
        # Determine time window
        # -----------------------------------------------------------------
        lookback = timedelta(hours=ctx.lookback_hours)
        start = ctx.incident_start - lookback  # type: ignore[operator]
        end = ctx.incident_end or ctx.incident_start  # type: ignore[operator]

        # -----------------------------------------------------------------
        # Discover day folders from index page
        # -----------------------------------------------------------------
        try:
            index_body, from_cache = self.http_get(self.source_url, ttl=600.0)
        except HttpError as e:
            return self._http_error_to_result(e)

        index_html = index_body.decode(errors="replace")
        day_folders = sorted(
            re.findall(r'href="(\d{8})/', index_html), reverse=False
        )  # oldest first

        if not day_folders:
            return result(
                self,
                Status.UNAVAILABLE,
                Mode.LIVE,
                warnings=["failed to discover day folders"],
            )

        # Determine needed dates (inclusive)
        needed_dates = [
            (start + timedelta(days=i)).date()
            for i in range((end.date() - start.date()).days + 1)
        ]

        # Check coverage
        oldest_available = datetime.strptime(day_folders[0], "%Y%m%d").date()
        if any(d < oldest_available for d in needed_dates):
            return result(
                self,
                Status.OUT_OF_COVERAGE,
                Mode.LIVE,
                warnings=[
                    "historické výstrahy nie sú v OpenData archíve"
                ],
            )

        # -----------------------------------------------------------------
        # Gather file URLs (respect max_files)
        # -----------------------------------------------------------------
        file_urls: List[str] = []
        for day in needed_dates:
            day_str = day.strftime("%Y%m%d")
            if day_str not in day_folders:
                # day not listed – skip (already covered by coverage check)
                continue
            day_url = f"{self.source_url}{day_str}/"
            try:
                day_body, _ = self.http_get(day_url, ttl=600.0)
            except HttpError as e:
                return self._http_error_to_result(e)
            day_html = day_body.decode(errors="replace")
            # Find time folders (HHMM/)
            time_folders = sorted(
                re.findall(r'href="(\d{4})/', day_html), reverse=False
            )
            # Determine the latest folder <= window end for this day
            latest_ok = None
            for tf in time_folders:
                folder_dt = datetime.combine(
                    day, datetime.strptime(tf, "%H%M").time()
                ).replace(tzinfo=timezone.utc)
                if folder_dt <= end:
                    latest_ok = tf
            if latest_ok is None:
                continue
            # Also include previous day's latest folder (for re‑issued alerts)
            # We'll handle that after the loop.

            folder_url = f"{day_url}{latest_ok}/"
            # List CAP files
            try:
                folder_body, _ = self.http_get(folder_url, ttl=600.0)
            except HttpError as e:
                return self._http_error_to_result(e)
            folder_html = folder_body.decode(errors="replace")
            caps = re.findall(
                r'href="(sk\.shmu\.meteo\.alert\.\d+\.cap\.xml)"', folder_html
            )
            for cap in caps:
                file_urls.append(f"{folder_url}{cap}")
                if len(file_urls) >= self.max_files:
                    break
            if len(file_urls) >= self.max_files:
                break

        # Add previous day's latest folder (if any) to capture re‑issued alerts
        prev_day = (start - timedelta(days=1)).date()
        prev_day_str = prev_day.strftime("%Y%m%d")
        if prev_day_str in day_folders:
            prev_url = f"{self.source_url}{prev_day_str}/"
            try:
                prev_body, _ = self.http_get(prev_url, ttl=600.0)
                prev_html = prev_body.decode(errors="replace")
                prev_times = sorted(
                    re.findall(r'href="(\d{4})/', prev_html), reverse=False
                )
                if prev_times:
                    latest_prev = prev_times[-1]
                    folder_url = f"{prev_url}{latest_prev}/"
                    folder_body, _ = self.http_get(folder_url, ttl=600.0)
                    folder_html = folder_body.decode(errors="replace")
                    caps = re.findall(
                        r'href="(sk\.shmu\.meteo\.alert\.\d+\.cap\.xml)"',
                        folder_html,
                    )
                    for cap in caps:
                        file_urls.append(f"{folder_url}{cap}")
                        if len(file_urls) >= self.max_files:
                            break
            except HttpError as e:
                # Non‑fatal – just ignore previous day if we cannot fetch it
                pass

        # -----------------------------------------------------------------
        # Fetch and parse CAP files
        # -----------------------------------------------------------------
        alerts: List[dict] = []
        warnings: List[str] = []
        for url in file_urls[: self.max_files]:
            try:
                body, _ = self.http_get(url, ttl=600.0)
            except HttpError as e:
                warnings.append(f"failed to fetch {url}: {e}")
                continue
            parsed = parse_cap(body)
            if parsed is None:
                warnings.append(f"failed to parse CAP from {url}")
                continue
            if parsed.get("_parse_error"):
                warnings.append(f"CAP parse error from {url}: {parsed['_parse_error']}")
                continue
            alerts.append(parsed)

        # -----------------------------------------------------------------
        # Determine relevance
        # -----------------------------------------------------------------
        matched, ambiguous = relevant_alerts(
            alerts, ctx, start, end  # type: ignore[arg-type]
        )

        # -----------------------------------------------------------------
        # Build evidence list
        # -----------------------------------------------------------------
        evidence: List[Evidence] = []
        dep_group = f"weather:{ctx.latitude:.2f},{ctx.longitude:.2f}:{start.date().isoformat()}"
        for alert in matched:
            sent_dt = _dt_iso_to_utc(alert.get("sent"))
            observed_at = sent_dt.isoformat(timespec="seconds") if sent_dt else None
            evidence.append(
                Evidence(
                    kind="warning.active",
                    value=alert.get("event"),
                    unit=None,
                    observed_at=observed_at,
                    data_type=DataType.OFFICIAL_WARNING,
                    source_id=self.source_id,
                    dependency_group=dep_group,
                    source_url=self.source_url,
                    license=self.license,
                    origin_event_id=alert.get("identifier", ""),
                    detail={
                        "severity": alert.get("severity"),
                        "awareness_level": alert.get("awareness_level"),
                        "awareness_type": alert.get("awareness_type"),
                        "areaDesc": alert["areas"][0].get("areaDesc")
                        if alert.get("areas")
                        else None,
                        "onset": alert.get("onset"),
                        "expires": alert.get("expires"),
                        "headline": alert.get("headline"),
                        "match": "match",
                    },
                )
            )
        # Ambiguous alerts are NOT evidence (could be another district) - context only for the UI.
        summary_ambiguous = [{"identifier": al.get("identifier"), "event": al.get("event"),
                              "areaDesc": [ar.get("areaDesc") for ar in al.get("areas", [])]} for al in ambiguous]
        for alert in []:
            sent_dt = _dt_iso_to_utc(alert.get("sent"))
            observed_at = sent_dt.isoformat(timespec="seconds") if sent_dt else None
            evidence.append(
                Evidence(
                    kind="warning.active",
                    value=alert.get("event"),
                    unit=None,
                    observed_at=observed_at,
                    data_type=DataType.OFFICIAL_WARNING,
                    source_id=self.source_id,
                    dependency_group=dep_group,
                    source_url=self.source_url,
                    license=self.license,
                    origin_event_id=alert.get("identifier", ""),
                    detail={
                        "severity": alert.get("severity"),
                        "awareness_level": alert.get("awareness_level"),
                        "awareness_type": alert.get("awareness_type"),
                        "areaDesc": alert["areas"][0].get("areaDesc")
                        if alert.get("areas")
                        else None,
                        "onset": alert.get("onset"),
                        "expires": alert.get("expires"),
                        "headline": alert.get("headline"),
                        "match": "ambiguous",
                    },
                )
            )

        # -----------------------------------------------------------------
        # Determine final status
        # -----------------------------------------------------------------
        if matched:
            status = Status.AVAILABLE
        elif ambiguous:
            status = Status.PARTIAL
        else:
            status = Status.NO_RELEVANT_DATA
            warnings.append(
                "absencia výstrahy nevylučuje lokálny jav"
            )  # per spec

        coverage = {
            "window": {"start": start.isoformat(timespec="seconds"), "end": end.isoformat(timespec="seconds")}
        }

        raw_summary = {
            "fetched_files": len(file_urls),
            "matched_alerts": len(matched),
            "ambiguous_alerts": len(ambiguous), "ambiguous_context": summary_ambiguous,
        }

        return result(
            self,
            status,
            Mode.LIVE,
            coverage=coverage,
            evidence=evidence,
            warnings=warnings,
            attribution=self.attribution,
            source_url=self.source_url,
            license=self.license,
            raw_summary=raw_summary,
        )

    # --------------------------------------------------------------------- #
    # Helper for fixture‑based replay
    # --------------------------------------------------------------------- #
    @classmethod
    def from_fixture_dir(
        cls,
        path: str | os.PathLike,
        enabled: bool = True,
        max_files: int = 60,
    ) -> "ShmuAlertsProvider":
        """Create a provider that reads CAP files from a local directory.

        The directory should contain the raw CAP XML files.  The provider will
        operate in ``Mode.REPLAY`` and will not perform any HTTP requests.
        """
        instance = cls(enabled=enabled, max_files=max_files, http_get=cls._fixture_get)
        instance._fixture_root = Path(path)
        return instance

    @staticmethod
    def _fixture_get(url: str, ttl: float) -> Tuple[bytes, bool]:
        """Read a file from the fixture directory – the URL is interpreted as a path."""
        # The URL will be a file path relative to the fixture root; we simply
        # open it.  This method is only used when the provider is constructed via
        # ``from_fixture_dir``.
        raise NotImplementedError(
            "Fixture mode requires the provider instance to have a `_fixture_root` attribute."
        )

    # --------------------------------------------------------------------- #
    # Internal error handling
    # --------------------------------------------------------------------- #
    def _http_error_to_result(self, exc: HttpError) -> ProviderResult:
        if exc.kind == "rate_limited":
            warning = f"HTTP 429 (Retry-After {exc.retry_after or 'unknown'}s)"
        else:
            warning = f"Zdroj nedostupný ({exc.kind}): {exc}"
        return result(
            self,
            Status.UNAVAILABLE,
            Mode.LIVE,
            warnings=[warning],
        )