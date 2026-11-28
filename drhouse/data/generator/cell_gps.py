"""Scenario 2: a mobile site degrades every weekday morning.

mode="hidden"  -> a tower crane erected next to the site shadows the GPS timing antenna
                  while it works (weekdays 07-16) -> timing sync loss -> dropped calls.
mode="obvious" -> commuter load: PRB utilisation saturates in the morning rush.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ...core.events import Dataset, Source
from .common import START, drop_random, duplicate_random, fmt, to_utc

DAYS = 42
ONSET_DAY = 15
BIN = 15
SITES = ["BA-012", "BA-013", "BA-020", "BA-031"]


def generate(mode: str = "hidden", noise: float = 0.3, seed: int = 0) -> Dataset:
    rng = np.random.default_rng(seed)
    hidden = mode == "hidden"
    target = "BA-012"

    inv = pd.DataFrame(
        [(f"{s}-{sec}{band}", s, sec, band) for s in SITES for sec in "ABC" for band in ("L8", "L18")],
        columns=["cell_id", "site", "sector", "band"],
    )
    bins = pd.date_range(START, periods=DAYS * 24 * 60 // BIN, freq=f"{BIN}min")
    day_idx = ((bins - START) // pd.Timedelta(days=1)).to_numpy()
    hour = bins.hour.to_numpy() + bins.minute.to_numpy() / 60
    weekday = bins.day_of_week.to_numpy() < 5
    load_curve = 25 + 40 * np.exp(-((hour - 8) ** 2) / 1.5) + 30 * np.exp(-((hour - 17.5) ** 2) / 2) + 15 * np.exp(-((hour - 13) ** 2) / 6)
    load_curve = np.where(weekday, load_curve, load_curve * 0.7)

    crane_work = weekday & (hour >= 7) & (hour < 16) & (day_idx >= ONSET_DAY)
    rush = weekday & (((hour >= 7) & (hour < 9.5)) | ((hour >= 16.5) & (hour < 18.5))) & (day_idx >= ONSET_DAY)

    kpi_rows, load_rows = [], []
    for _, c in inv.iterrows():
        on_target = c.site == target
        drop = rng.gamma(2, 0.25, size=len(bins))  # % dropped calls, baseline ~0.5
        util = load_curve + rng.normal(0, 5, size=len(bins))
        if on_target and hidden:
            # sync loss is intermittent: crane boom swings over the antenna
            swing = crane_work & (rng.random(len(bins)) < 0.55)
            drop += np.where(swing, rng.uniform(3, 8, len(bins)), 0)
        if on_target and not hidden:
            util = np.where(rush, rng.normal(97, 1.5, len(bins)), util + 15)
            drop += np.where(rush, rng.uniform(2.5, 6, len(bins)), 0)
        kpi_rows.append(pd.DataFrame({"time": bins, "cell_id": c.cell_id, "drop_rate_pct": drop.round(2)}))
        load_rows.append(pd.DataFrame({"time": bins, "cell_id": c.cell_id, "prb_util_pct": np.clip(util, 0, 100).round(1)}))
    kpi = pd.concat(kpi_rows, ignore_index=True)
    kpi = drop_random(kpi, 0.1 * noise, rng)
    kpi["time"] = fmt(kpi["time"])
    load = pd.concat(load_rows, ignore_index=True)
    load = drop_random(load, 0.1 * noise, rng)
    load["time"] = fmt(to_utc(load["time"]))
    load = load.dropna()

    # OSS alarms (UTC) – sync alarms only in hidden mode; red herrings in both
    alarms = []
    if hidden:
        for t in bins[crane_work]:
            if rng.random() < 0.08:
                alarms.append((t, target, "GPS_SYNC_LOSS", "Timing reference lost, holdover"))
    alarms.append((START + pd.Timedelta(days=ONSET_DAY - 2, hours=9), target, "VSWR_HIGH", "Sector B antenna VSWR 1.6"))
    alarms.append((START + pd.Timedelta(days=ONSET_DAY - 1, hours=14), target, "VSWR_CLEARED", "Connector re-tightened"))
    for _ in range(int(6 + 14 * noise)):
        alarms.append((START + pd.Timedelta(days=int(rng.integers(0, DAYS)), hours=float(rng.uniform(0, 24))), str(rng.choice(SITES)),
                       str(rng.choice(["DOOR_OPEN", "TEMP_HIGH", "BATTERY_TEST", "LINK_FLAP"])), "auto-cleared"))
    al = pd.DataFrame(alarms, columns=["time", "site", "alarm", "detail"]).sort_values("time")
    al = duplicate_random(al, 0.1 * noise, rng)
    al["time"] = fmt(to_utc(al["time"]))

    # change log – a software upgrade on the target site 3 weeks earlier (red herring)
    changes = [
        (START + pd.Timedelta(days=ONSET_DAY - 21), target, "SW upgrade 23.Q4 -> 24.Q1"),
        (START + pd.Timedelta(days=ONSET_DAY + 3), "BA-020", "Parameter change: A3 offset"),
        (START + pd.Timedelta(days=4), "BA-031", "SW upgrade 23.Q4 -> 24.Q1"),
    ]
    if not hidden:
        changes.append((START + pd.Timedelta(days=ONSET_DAY - 1), target, "New residential block handed over (marketing note)"))
    ch = pd.DataFrame(changes, columns=["time", "site", "change"])
    ch["time"] = fmt(ch["time"])

    # building / crane permits from the city
    permits = [
        (START + pd.Timedelta(days=ONSET_DAY - 1 if hidden else int(rng.integers(0, DAYS))), "BA-012" if hidden else str(rng.choice(SITES)),
         "Postavenie vežového žeriava (Liebherr 280 EC-H), 40 m od objektu"),
        (START + pd.Timedelta(days=3), "BA-031", "Rekonštrukcia fasády - lešenie"),
    ]
    for _ in range(int(4 * noise)):
        permits.append((START + pd.Timedelta(days=int(rng.integers(0, DAYS))), str(rng.choice(SITES)), str(rng.choice(["Rozkopávka - vodovod", "Záber chodníka"]))))
    pm = pd.DataFrame(permits, columns=["date", "site", "description"])
    pm["date"] = pm["date"].dt.strftime("%Y-%m-%d")

    tables = {"kpi": kpi, "cells": inv, "prb_load": load, "oss_alarms": al, "change_log": ch, "permits": pm}
    sources = {
        "kpi": Source("kpi", "Cell KPI dashboard & cell inventory", ["kpi", "cells"], 0.9, time_cols={"kpi": "time"},
                      description="Dropped-call rate per cell, 15-min."),
        "load": Source("load", "Radio load counters (PRB)", ["prb_load"], 0.9, tz="UTC", time_cols={"prb_load": "time"},
                       description="PRB utilisation per cell. Logged in UTC."),
        "oss": Source("oss", "OSS alarms", ["oss_alarms"], 0.85, tz="UTC", time_cols={"oss_alarms": "time"},
                      description="Site alarms incl. timing. Noisy, with duplicates."),
        "changes": Source("changes", "Change management log", ["change_log"], 0.9, time_cols={"change_log": "time"}),
        "permits": Source("permits", "City building permits", ["permits"], 0.75, time_cols={"permits": "date"},
                          description="Open data: construction & crane permits."),
    }
    truth = {"cause": "gps_timing" if hidden else "commuter_load", "mode": mode, "noise": noise, "seed": seed,
             "explanation": "A tower crane next to BA-012 shadows the GPS timing antenna on working days." if hidden
             else "Morning commuter rush saturates BA-012."}
    meta = {
        "title": "Mobile site degrades every weekday morning",
        "symptom_summary": "Dropped calls on site BA-012 spike on weekday mornings. Everyone blames the commuter rush.",
        "symptom_threshold": 2.5,
        "dedup": {"oss_alarms": ["time", "site", "alarm"]},
        "timeline": {
            "oss_alarms": {"time": "time", "entity": "site", "kind": "alarm", "detail": ["detail"]},
            "change_log": {"time": "time", "entity": "site", "kind": "change", "detail": ["change"]},
            "permits": {"time": "date", "entity": "site", "kind": "permit", "detail": ["description"]},
        },
        "signal_plot": {"title": "Dropped calls: affected cells vs. the rest", "table": "kpi", "entity": "cell_id",
                        "value": "drop_rate_pct", "time": "time"},
    }
    return Dataset("cell_gps", "cell_morning_degradation", tables, sources, truth=truth, meta=meta)
