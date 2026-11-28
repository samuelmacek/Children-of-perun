"""Unified data model: sources, datasets and a cross-source event timeline."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pandas as pd

LOCAL_TZ = "Europe/Bratislava"


@dataclass
class Source:
    """One data source (a system of record). A source may own several tables."""

    name: str
    title: str
    tables: list[str]
    reliability: float = 0.9  # prior trust in the source (0..1)
    tz: str = LOCAL_TZ  # timezone the raw timestamps are written in
    time_cols: dict[str, str] = field(default_factory=dict)  # table -> time column
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


@dataclass
class Dataset:
    """A scenario: raw tables grouped into sources, plus optional ground truth."""

    scenario: str
    case: str  # id of the knowledge-base case (symptom class)
    tables: dict[str, pd.DataFrame]
    sources: dict[str, Source]
    truth: dict[str, Any] | None = None
    quality: list[str] = field(default_factory=list)  # data-quality notes from loading
    meta: dict[str, Any] = field(default_factory=dict)

    def source_of(self, table: str) -> Source | None:
        for s in self.sources.values():
            if table in s.tables:
                return s
        return None


@dataclass
class Event:
    time: pd.Timestamp
    source: str
    table: str
    entity: str
    kind: str
    detail: str


# How each table is rendered on the unified timeline: (entity col, kind col or literal, detail cols)
def timeline(ds: Dataset, tables: list[str] | None = None, limit_per_table: int = 400) -> pd.DataFrame:
    """Flatten discrete event-like tables into one timeline DataFrame."""
    spec: dict[str, dict] = ds.meta.get("timeline", {})
    rows = []
    for table, cfg in spec.items():
        if tables is not None and table not in tables:
            continue
        df = ds.tables.get(table)
        if df is None or df.empty:
            continue
        src = ds.source_of(table)
        tcol = cfg["time"]
        sub = df.dropna(subset=[tcol]).head(limit_per_table)
        for _, r in sub.iterrows():
            rows.append(
                {
                    "time": pd.Timestamp(r[tcol]),
                    "source": src.title if src else table,
                    "table": table,
                    "entity": str(r.get(cfg.get("entity", ""), "")),
                    "kind": str(r.get(cfg["kind"], cfg["kind"])) if cfg.get("kind") in df.columns else cfg.get("kind", table),
                    "detail": " | ".join(str(r[c]) for c in cfg.get("detail", []) if c in df.columns),
                }
            )
    out = pd.DataFrame(rows)
    if not out.empty:
        out = out.sort_values("time").reset_index(drop=True)
    return out
