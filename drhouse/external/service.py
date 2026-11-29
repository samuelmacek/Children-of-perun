"""External Intelligence service: run providers (isolated, parallel), dedup, compare engine before/after."""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from ..core.engine import Engine
from .evidence_adapter import bind_external
from .models import IncidentContext, Mode, ProviderResult, Status, result
from .registry import live_providers

log = logging.getLogger("drhouse.external")

# Real city-centre coordinates (WGS84) for the demo situations' cities. Precision: city centroid.
CITY_COORDS = {
    "Bratislava": (48.1486, 17.1077), "Trnava": (48.3774, 17.5872), "Žilina": (49.2231, 18.7394),
    "Banská Bystrica": (48.7395, 19.1535), "Nitra": (48.3069, 18.0864), "Košice": (48.7164, 21.2611),
    "Prešov": (48.9984, 21.2339), "Trenčín": (48.8945, 18.0444), "Poprad": (49.0614, 20.2970),
}

# per-incident store: incident_id -> {"results": {...}, "evidence_keys": set()}
_STORE: dict[str, dict[str, Any]] = {}


def run_providers(ctx: IncidentContext, providers: dict | None = None) -> dict[str, ProviderResult]:
    """Run all providers in parallel; a failing provider never stops the others."""
    providers = providers or live_providers()
    out: dict[str, ProviderResult] = {}
    miss = ctx.missing_inputs()

    def one(pid, p):
        if miss:
            return result(p, Status.INVALID_INPUT, Mode.LIVE, warnings=[f"chýba: {', '.join(miss)}"])
        try:
            return p.fetch(ctx)
        except Exception as e:  # isolation: one broken provider must not break diagnosis
            log.warning("provider %s failed: %s", pid, e)
            return result(p, Status.UNAVAILABLE, Mode.LIVE, warnings=[f"chyba poskytovateľa: {type(e).__name__}"])

    with ThreadPoolExecutor(max_workers=max(1, len(providers))) as ex:
        futs = {pid: ex.submit(one, pid, p) for pid, p in providers.items()}
        for pid, f in futs.items():
            out[pid] = f.result()
    return out


def refresh(ctx: IncidentContext, providers: dict | None = None,
            results: dict[str, ProviderResult] | None = None) -> dict[str, Any]:
    """Idempotent: re-fetching the same data does not add duplicate evidence.

    ``results`` lets a caller that already ran the providers reuse them instead
    of paying for a second round of network waits."""
    results = results if results is not None else run_providers(ctx, providers)
    st = _STORE.setdefault(ctx.incident_id, {"results": {}, "evidence_keys": set()})
    added = 0
    for r in results.values():
        for e in r.evidence:
            if e.key not in st["evidence_keys"]:
                st["evidence_keys"].add(e.key)
                added += 1
    st["results"] = results
    return {"incident_id": ctx.incident_id, "new_evidence": added, "total_evidence": len(st["evidence_keys"]),
            "results": {k: v.to_dict() for k, v in results.items()}}


def stored(incident_id: str) -> dict[str, Any] | None:
    st = _STORE.get(incident_id)
    if not st:
        return None
    return {"incident_id": incident_id, "total_evidence": len(st["evidence_keys"]),
            "results": {k: v.to_dict() for k, v in st["results"].items()}}


def context_from_engine(incident_id: str, eng: Engine, city: str | None = None, lat: float | None = None,
                        lon: float | None = None, precision: str = "exact", tz: str = "Europe/Bratislava") -> IncidentContext:
    """Incident place/time from the engine context. Coordinates are never invented:
    explicit lat/lon win, else a known city centroid (marked), else None (INVALID_INPUT)."""
    if lat is None and lon is None:  # only when NO coordinate was given; a half-given pair stays invalid
        if city in CITY_COORDS:
            lat, lon = CITY_COORDS[city]
            precision = "city_centroid"
    onset = eng.ctx.onset
    start = pd.Timestamp(onset).tz_localize(ZoneInfo(tz)).to_pydatetime() if onset is not None else None
    days: dict = {}
    for s, _e in eng.ctx.windows:  # first symptom window per day -> repeated outage starts
        ts = pd.Timestamp(s)
        days.setdefault(ts.date(), ts)
    reps = tuple(pd.Timestamp(t).tz_localize(ZoneInfo(tz)).to_pydatetime() for t in sorted(days.values())[:60])
    return IncidentContext(incident_id, lat, lon, start, location_name=city, repeated_starts=reps,
                           location_precision=precision, tz=tz)


def compare_engine(ds, case: dict, lat: float, lon: float, results: list[ProviderResult] | None = None,
                   http_get=None) -> dict[str, Any]:
    """Run the existing engine without and with real external tables; report the real difference."""
    before = Engine(ds, case).run()
    ds2, report = bind_external(ds, case, lat, lon, http_get=http_get, results=results)
    if not report["bound"]:
        return {"changed": False, "bound": [], "report": report, "note": "žiadna väzba na engine; externé dáta sú iba kontext"}
    after = Engine(ds2, case).run()
    pb, pa = before.final.posterior, after.final.posterior
    diff = sorted(({"hypothesis": h, "before": round(pb[h], 4), "after": round(pa.get(h, 0.0), 4),
                    "delta": round(pa.get(h, 0.0) - pb[h], 4)} for h in pb), key=lambda x: -abs(x["delta"]))
    changed = any(abs(d["delta"]) >= 0.005 for d in diff) or before.verdict != after.verdict
    obs_changes = []
    for o, m in after.measured.items():
        mb = before.measured.get(o)
        if mb is None or mb.result.value != m.result.value or mb.result.evidence != m.result.evidence:
            if any(s in [b["source"] for b in report["bound"]] for s in m.sources):
                obs_changes.append({"obs": o, "question": m.question,
                                    "before": None if mb is None else mb.result.value, "after": m.result.value,
                                    "evidence_after": m.result.evidence})
    return {"changed": changed, "verdict_before": before.verdict, "verdict_after": after.verdict,
            "posterior_diff": diff, "observations_changed": obs_changes, "bound": report["bound"], "report": report}
