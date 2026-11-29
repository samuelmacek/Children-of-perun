# web/external_api.py
"""External API handlers for sources status, evidence retrieval and refresh.

All returned values are JSON‑serialisable (no NaN/inf, datetimes as ISO strings)."""
from __future__ import annotations

import os
import json
from datetime import datetime
from zoneinfo import ZoneInfo

from drhouse.core.engine import Engine, find_case
from drhouse.external import service, registry, demo
from drhouse.external.models import Mode
from drhouse.external.service import _STORE  # noqa: F401  (access to internal store)
from web import api  # for _json_safe and dataset helper
from web.api import SITUATIONS, dataset as api_dataset, _json_safe  # noqa: F401

# ---------------------------------------------------------------------------


class NotFound(LookupError):
    """Unknown incident / situation id (HTTP 404)."""


def _source_enabled(name: str) -> bool:
    """Return whether a source is enabled (SHMU respects env variable)."""
    if name == "shmu_alerts":
        return os.environ.get("DRHOUSE_SHMU_ENABLED", "1") != "0"
    return True


def sources_status() -> dict:
    """Return status of all external sources and attribution strings."""
    # Build per‑source status dict.
    sources_info = {}
    for src, meta in registry.SOURCES.items():
        enabled = _source_enabled(src)
        # Find last known status from stored incidents, if any.
        last_status = None
        for incident in service._STORE.values():
            res = incident.get("results", {})
            if src in res:
                last_status = res[src].get("status")
        sources_info[src] = {"enabled": enabled, "last_status": last_status}
    # Collect unique attribution strings.
    attributions = list(
        {meta.get("attribution") for meta in registry.SOURCES.values() if meta.get("attribution")}
    )
    return {"sources": sources_info, "attribution": attributions}


def get_evidence(situation_id: str) -> dict:
    """Return stored evidence for an incident, or empty placeholder."""
    stored = service.stored(situation_id)
    if stored is None:
        return {"incident_id": situation_id, "results": {}, "total_evidence": 0}
    return stored


def _parse_iso_datetime(value: str) -> datetime:
    """Parse ISO datetime string, require tz‑aware."""
    try:
        dt = datetime.fromisoformat(value)
    except Exception as exc:
        raise ValueError(f"Invalid ISO datetime: {value}") from exc
    if dt.tzinfo is None:
        raise ValueError("incident_start must be timezone‑aware")
    return dt


def refresh(situation_id: str, body: dict | None = None) -> dict:
    """Refresh external evidence for an incident.

    Body may contain:
        mode: "live" (default) or "demo"
        scenario: required for demo mode ("A", "B", "C")
        latitude, longitude: override location
        incident_start: ISO‑8601 tz‑aware string
    """
    body = body or {}
    mode = body.get("mode", "live")
    if mode == "demo":
        scenario = body.get("scenario")
        if not scenario:
            raise ValueError("Demo mode requires a 'scenario' field")
        # Run the synthetic demo and return its result directly.
        return demo.run_demo(scenario)

    # ----- LIVE MODE -------------------------------------------------------
    if situation_id not in SITUATIONS:
        raise NotFound(f"Unknown situation '{situation_id}'")

    city, _symptom, case, situation, seed, _x, _y = SITUATIONS[situation_id]

    # Build dataset – hidden unless the situation is marked 'obvious'.
    variant = "obvious" if situation == "obvious" else "hidden"
    ds = api_dataset(case, variant, int(seed))

    # Engine preparation.
    eng = Engine(ds, find_case(ds.case))
    eng.run()

    # Build context, possibly overriding lat/lon.
    lat = body.get("latitude")
    lon = body.get("longitude")
    ctx = service.context_from_engine(
        incident_id=situation_id,
        eng=eng,
        city=city,
        lat=lat,
        lon=lon,
        precision="exact",
        tz="Europe/Bratislava",
    )

    # Optional incident start override.
    if "incident_start" in body:
        start_dt = _parse_iso_datetime(body["incident_start"])
        # IncidentContext stores the start as a datetime; we set it directly.
        setattr(ctx, "incident_start", start_dt)

    # Refresh external data. Providers run once; the same results feed the
    # engine comparison, so an offline demo waits one round instead of two.
    prov_results = service.run_providers(ctx)
    refreshed = service.refresh(ctx, results=prov_results)

    # Prepare engine comparison if we have coordinates.
    engine_cmp = None
    if ctx.latitude is not None and ctx.longitude is not None:
        engine_cmp = service.compare_engine(
            ds,
            case=find_case(ds.case),
            lat=ctx.latitude,
            lon=ctx.longitude,
            results=list(prov_results.values()),
            http_get=None,
        )

    # Assemble context summary (JSON‑safe).
    context_summary = {
        "lat": ctx.latitude,
        "lon": ctx.longitude,
        "location_name": ctx.location_name,
        "location_precision": ctx.location_precision,
        "incident_start": getattr(ctx, "incident_start", None).isoformat()
        if getattr(ctx, "incident_start", None)
        else None,
        "repeated_count": len(getattr(ctx, "repeated_starts", [])),
    }

    # Ensure JSON‑safe values.
    result = {
        "incident_id": situation_id,
        "mode": "LIVE",
        "context": _json_safe(context_summary),
        "results": refreshed.get("results", {}),
        "new_evidence": refreshed.get("new_evidence", 0),
        "total_evidence": refreshed.get("total_evidence", 0),
        "engine": _json_safe(engine_cmp) if engine_cmp else None,
    }
    return result