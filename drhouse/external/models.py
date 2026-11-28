"""External Intelligence: shared data model (provider-agnostic).

Providers fetch real external context (weather, sun, official warnings) for an
incident's place and time and return a normalised ProviderResult. Nothing here
invents data: failures are explicit statuses, never empty "negative" evidence.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Protocol

LOCAL_TZ = "Europe/Bratislava"


class Status(str, Enum):
    AVAILABLE = "AVAILABLE"
    NO_RELEVANT_DATA = "NO_RELEVANT_DATA"  # coverage verified, nothing relevant found
    PARTIAL = "PARTIAL"
    UNAVAILABLE = "UNAVAILABLE"  # provider/network failure - NEVER means "did not happen"
    INVALID_INPUT = "INVALID_INPUT"
    OUT_OF_COVERAGE = "OUT_OF_COVERAGE"  # e.g. SHMU history older than the archive
    DISABLED = "DISABLED"


class Mode(str, Enum):
    LIVE = "LIVE"
    CACHED = "CACHED"
    REPLAY = "REPLAY"
    SYNTHETIC = "SYNTHETIC"


class DataType(str, Enum):
    MODEL_ESTIMATE = "MODEL_ESTIMATE"
    FORECAST = "FORECAST"
    REANALYSIS = "REANALYSIS"
    OFFICIAL_WARNING = "OFFICIAL_WARNING"
    COMPUTED = "COMPUTED"


@dataclass(frozen=True)
class IncidentContext:
    """Only place + time leave the system (no customer data)."""

    incident_id: str
    latitude: float | None
    longitude: float | None
    incident_start: datetime | None  # timezone-aware
    incident_end: datetime | None = None
    location_name: str | None = None
    district: str | None = None
    incident_type: str | None = None
    tz: str = LOCAL_TZ
    repeated_starts: tuple[datetime, ...] = ()  # tz-aware onsets of repeated outages
    location_precision: str = "exact"  # "exact" | "city_centroid" | "demo"
    lookback_hours: int = 6

    def missing_inputs(self) -> list[str]:
        miss = []
        if self.latitude is None or self.longitude is None:
            miss.append("coordinates")
        elif not (-90 <= self.latitude <= 90 and -180 <= self.longitude <= 180):
            miss.append("valid_coordinates")
        if self.incident_start is None:
            miss.append("incident_start")
        elif self.incident_start.tzinfo is None:
            miss.append("timezone_aware_incident_start")
        return miss


@dataclass
class Evidence:
    kind: str  # e.g. "weather.wind_gust_max", "sun.minutes_from_sunset", "warning.active"
    value: Any
    unit: str | None
    observed_at: str | None  # ISO-8601 UTC
    data_type: DataType
    source_id: str
    dependency_group: str  # evidence describing the same real-world event shares a group
    source_url: str
    license: str
    origin_event_id: str = ""  # stable id of the underlying event (dedup / dependency)
    detail: dict[str, Any] = field(default_factory=dict)

    @property
    def key(self) -> str:
        """Deduplication key: same source + kind + event + value -> same evidence."""
        raw = json.dumps([self.source_id, self.kind, self.origin_event_id, self.observed_at, self.value], default=str)
        return hashlib.sha1(raw.encode()).hexdigest()[:16]


@dataclass
class ProviderResult:
    source_id: str
    source_name: str
    status: Status
    mode: Mode
    retrieved_at: str
    coverage: dict[str, Any]
    evidence: list[Evidence] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    attribution: str = ""
    source_url: str = ""
    license: str = ""
    raw_summary: dict[str, Any] = field(default_factory=dict)  # small normalised tables for the engine/UI

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        for e in d["evidence"]:
            e["data_type"] = e["data_type"].value if isinstance(e["data_type"], Enum) else e["data_type"]
        d["status"] = self.status.value
        d["mode"] = self.mode.value
        return d


class ExternalDataProvider(Protocol):
    source_id: str
    source_name: str

    def fetch(self, context: IncidentContext) -> ProviderResult: ...


def now_utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def result(provider, status: Status, mode: Mode, coverage: dict | None = None, **kw) -> ProviderResult:
    """Convenience constructor used by all providers."""
    return ProviderResult(provider.source_id, provider.source_name, status, mode, now_utc_iso(), coverage or {}, **kw)
