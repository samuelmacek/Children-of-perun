"""Bridge: normalised external results -> the EXISTING diagnostic engine.

Rules (no invented numbers):
* A knowledge-base case may declare `external_bindings` - which tables of an existing
  data source can be filled with real external data in the SAME schema. The engine's
  existing observations (e.g. `onset_sunset`, `rain`) and their expectations then use
  real data; nothing in the generic Bayesian core changes, no new likelihoods.
* Everything else (wind gusts, official warnings, ...) is shown as context only.
* Evidence describing the same weather situation (Open-Meteo + SHMU share a
  dependency_group) is never counted twice: at most one bound table per group.
* UNAVAILABLE / NO_RELEVANT_DATA never becomes negative evidence: if a binding cannot
  be filled completely, the original source stays as it is (or the source is marked
  missing), it is never filled with zeros.
"""
from __future__ import annotations

import copy
import json
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd
from astral import Observer
from astral.sun import sun

from ..core.events import Dataset
from . import http
from .models import DataType, LOCAL_TZ, ProviderResult, Status

ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
FORECAST = "https://api.open-meteo.com/v1/forecast"


# ----------------------------------------------------------------- bound table builders
def sun_table(lat: float, lon: float, start: date, end: date, tz: str = LOCAL_TZ) -> pd.DataFrame:
    """Real sunrise/sunset per day (local wall clock), same schema as the engine's `sun` table."""
    rows, d = [], start
    obs = Observer(latitude=lat, longitude=lon)
    while d <= end:
        try:
            s = sun(obs, date=d, tzinfo=ZoneInfo(tz))
            rows.append({"date": d.isoformat(), "sunset": s["sunset"].strftime("%H:%M"), "sunrise": s["sunrise"].strftime("%H:%M")})
        except ValueError:  # polar day/night: no row rather than a made-up time
            pass
        d += timedelta(days=1)
    return pd.DataFrame(rows, columns=["date", "sunset", "sunrise"])


def weather_table(lat: float, lon: float, start: date, end: date, tz: str = LOCAL_TZ, http_get=None,
                  archive_lag_days: int = 5) -> tuple[pd.DataFrame | None, dict]:
    """Real hourly weather for the whole case period, engine `weather` schema (local naive time).
    Returns (None, info) if the period cannot be covered completely - never a partial fill."""
    get = http_get or http.get
    today = datetime.now(timezone.utc).date()
    use_archive = (today - end).days > archive_lag_days
    params = (f"latitude={lat:.4f}&longitude={lon:.4f}&hourly=temperature_2m,precipitation,rain,wind_gusts_10m"
              f"&timezone=GMT&start_date={start.isoformat()}&end_date={end.isoformat()}")
    url = f"{ARCHIVE if use_archive else FORECAST}?{params}"
    info: dict[str, Any] = {"endpoint": "archive" if use_archive else "forecast",
                            "data_type": (DataType.REANALYSIS if use_archive else DataType.MODEL_ESTIMATE).value}
    if not use_archive and (today - start).days > 92:
        info["error"] = "obdobie je mimo archívu aj prognózy (ERA5 oneskorenie)"
        return None, info
    try:
        body, cached = get(url, 7 * 86400 if use_archive else 900)
        js = json.loads(body)
        h = js["hourly"]
        df = pd.DataFrame({"t": pd.to_datetime(h["time"], utc=True), "rain_mm": h["precipitation"],
                           "temp_c": h["temperature_2m"], "gust_kmh": h["wind_gusts_10m"]})
    except http.HttpError as e:
        info["error"] = f"{e.kind}: {e}"
        return None, info
    except (ValueError, KeyError, TypeError) as e:
        info["error"] = f"neplatná odpoveď: {e}"
        return None, info
    missing = float(df["rain_mm"].isna().mean()) if len(df) else 1.0
    info.update(cached=cached, missing_share=round(missing, 3), rows=len(df))
    if len(df) == 0 or missing > 0.3:
        info["error"] = "príliš veľa chýbajúcich hodnôt"
        return None, info
    df["time"] = df["t"].dt.tz_convert(tz).dt.tz_localize(None).dt.strftime("%Y-%m-%d %H:%M:%S")
    return df[["time", "rain_mm", "temp_c", "gust_kmh"]], info


BUILDERS = {"astral.sun_table": "sun", "open_meteo.hourly": "weather"}


# ----------------------------------------------------------------- dataset binding
def period_of(ds: Dataset) -> tuple[date, date] | None:
    """Date range of the case data (from all time columns)."""
    lo, hi = None, None
    for src in ds.sources.values():
        for table, col in src.time_cols.items():
            df = ds.tables.get(table)
            if df is None or col not in df or df.empty:
                continue
            t = pd.to_datetime(df[col], errors="coerce").dropna()
            if t.empty:
                continue
            lo = t.min() if lo is None else min(lo, t.min())
            hi = t.max() if hi is None else max(hi, t.max())
    return (lo.date(), hi.date()) if lo is not None else None


def bind_external(ds: Dataset, case: dict, lat: float, lon: float, tz: str = LOCAL_TZ, http_get=None,
                  results: list[ProviderResult] | None = None) -> tuple[Dataset, dict]:
    """Return (dataset copy with real external tables, report). The original dataset is untouched."""
    report: dict[str, Any] = {"bound": [], "skipped": [], "context_only": [], "dependency_notes": []}
    bindings = case.get("external_bindings") or []
    out = copy.copy(ds)
    out.tables = dict(ds.tables)
    out.sources = {k: copy.copy(v) for k, v in ds.sources.items()}
    out.meta = dict(ds.meta)
    period = period_of(ds)
    if not bindings or period is None:
        report["skipped"].append({"reason": "prípad nemá väzby na externé dáta" if not bindings else "dataset nemá časové údaje"})
        return out, report
    start, end = period
    for b in bindings:
        src = b["source"]
        if src not in out.sources:
            report["skipped"].append({"source": src, "reason": "zdroj v prípade neexistuje"})
            continue
        new_tables, ok, used = {}, True, []
        for table, builder in b["tables"].items():
            if builder == "astral.sun_table":
                df = sun_table(lat, lon, start, end, tz)
                if df.empty:
                    ok = False
                    report["skipped"].append({"source": src, "table": table, "reason": "Astral: bez východu/západu slnka"})
                else:
                    new_tables[table] = df
                    used.append({"table": table, "provider": "astral", "data_type": "COMPUTED", "rows": len(df)})
            elif builder == "open_meteo.hourly":
                df, info = weather_table(lat, lon, start, end, tz, http_get)
                if df is None:
                    ok = False
                    report["skipped"].append({"source": src, "table": table, "reason": info.get("error"), **info})
                else:
                    new_tables[table] = df
                    used.append({"table": table, "provider": "open_meteo", **info})
            else:
                ok = False
                report["skipped"].append({"source": src, "table": table, "reason": f"neznámy builder {builder}"})
        if not ok:  # all-or-nothing per source: never mix real and synthetic tables silently
            continue
        out.tables.update(new_tables)
        s = out.sources[src]
        s.title = b.get("title", f"{s.title} (externé reálne dáta)")
        s.description = "Reálne externé dáta: " + ", ".join(sorted({u["provider"] for u in used}))
        report["bound"].append({"source": src, "tables": used, "period": [start.isoformat(), end.isoformat()]})
    for r in results or []:
        for e in r.evidence:
            report["context_only"].append({"source_id": r.source_id, "kind": e.kind, "value": e.value, "unit": e.unit,
                                           "dependency_group": e.dependency_group})
    groups: dict[str, set] = {}
    for r in results or []:
        for e in r.evidence:
            groups.setdefault(e.dependency_group, set()).add(r.source_id)
    for g, srcs in groups.items():
        if len(srcs) > 1:
            report["dependency_notes"].append({"dependency_group": g, "sources": sorted(srcs),
                                               "note": "Zdroje opisujú tú istú poveternostnú situáciu; nepovažujú sa za nezávislé potvrdenia."})
    out.meta["external_binding"] = report
    return out, report
