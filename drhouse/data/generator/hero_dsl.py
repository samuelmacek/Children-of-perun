"""Hero scenario: evening home-internet outages in one neighbourhood.

mode="hidden"  -> real cause: new LED street lights switching on at dusk inject
                  impulse noise (REIN) into copper lines on one street.
mode="obvious" -> real cause: DSLAM uplink congestion in the evening peak
                  (control case: the obvious answer IS correct).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ...core.events import Dataset, Source
from .common import START, blank_random, drop_random, duplicate_random, fmt, sunrise_local, sunset_local, to_utc

STREETS = ["Kvetná", "Lipová", "Hlavná", "Školská", "Záhradná", "Mlynská"]
DAYS = 45
ONSET_DAY = 13
BIN = 30  # minutes

TICKET_TEXT = {
    "vypadok": ["Večer mi padá internet", "Internet vypadáva každý večer", "Modem sa reštartuje, nejde net", "Výpadky pripojenia"],
    "pomaly": ["Internet je večer strašne pomalý", "Netflix sa seká", "Pomalé pripojenie po 18:00"],
    "fakturacia": ["Nesedí mi faktúra", "Dvakrát strhnutá platba"],
    "zmena_tarify": ["Chcem vyššiu rýchlosť", "Zmena tarify"],
}


def generate(mode: str = "hidden", noise: float = 0.3, seed: int = 0) -> Dataset:
    rng = np.random.default_rng(seed)
    hidden = mode == "hidden"

    # ---- inventory -------------------------------------------------------
    n_lines = 120
    street = np.repeat(STREETS, n_lines // len(STREETS))
    dslam = np.where(np.isin(street, STREETS[:3]), "DSLAM-A", "DSLAM-B")
    card = np.array([f"{d}/card{rng.integers(1, 5)}" for d in dslam])
    cpe = rng.choice(["FritzBox 7530", "Huawei HG659", "ZTE H267"], size=n_lines, p=[0.5, 0.3, 0.2])
    inventory = pd.DataFrame(
        {
            "line_id": [f"L{i:04d}" for i in range(n_lines)],
            "customer_id": [f"C{10000 + i}" for i in range(n_lines)],
            "street": street,
            "dslam": dslam,
            "card": card,
            "cpe_model": cpe,
        }
    )
    target_street = STREETS[0] if hidden else rng.choice(STREETS)
    if hidden:
        on_street = inventory.index[inventory.street == target_street].to_numpy()
        affected = rng.choice(on_street, size=int(len(on_street) * 0.8), replace=False)
    else:
        affected = inventory.index[inventory.dslam == "DSLAM-A"].to_numpy()
    severity = np.zeros(n_lines)
    severity[affected] = rng.uniform(0.6, 1.4, size=len(affected))

    # ---- time grid & sun --------------------------------------------------
    bins = pd.date_range(START, periods=DAYS * 24 * 60 // BIN, freq=f"{BIN}min")
    day_idx = ((bins - START) // pd.Timedelta(days=1)).to_numpy()
    sunsets = [sunset_local(d) for d in range(DAYS)]
    sunrises = [sunrise_local(d) for d in range(DAYS)]
    sun = pd.DataFrame(
        {
            "date": [s.strftime("%Y-%m-%d") for s in sunsets],
            "sunset": [s.strftime("%H:%M") for s in sunsets],
            "sunrise": [s.strftime("%H:%M") for s in sunrises],
        }
    )
    ss = np.array([sunsets[d] for d in day_idx], dtype="datetime64[ns]")
    sr_next = np.array([sunrises[min(d + 1, DAYS - 1)] for d in day_idx], dtype="datetime64[ns]")
    sr_same = np.array([sunrises[d] for d in day_idx], dtype="datetime64[ns]")
    b = bins.to_numpy()
    lights_on = ((b >= ss + np.timedelta64(8, "m")) | (b < sr_same)) & (day_idx >= ONSET_DAY)
    # the night right after install day: lights from install evening only
    lights_on &= ~((day_idx == ONSET_DAY) & (b < sr_same))
    _ = sr_next
    hour = bins.hour.to_numpy() + bins.minute.to_numpy() / 60

    # ---- line stats (30-min bins, per line) ------------------------------
    n_b = len(bins)
    base_crc = rng.poisson(2, size=(n_lines, n_b)).astype(float)
    snr = 11 + rng.normal(0, 0.6, size=(n_lines, n_b))
    if hidden:
        hit = np.outer(severity, lights_on.astype(float))
        base_crc += rng.poisson(55 * hit)
        snr -= 6 * hit
    resync = (rng.random((n_lines, n_b)) < 0.002 + 0.06 * (base_crc > 40)).astype(int)
    line_stats = pd.DataFrame(
        {
            "time": np.tile(bins, n_lines),
            "line_id": np.repeat(inventory.line_id.to_numpy(), n_b),
            "crc_errors": base_crc.ravel().astype(int),
            "snr_db": snr.ravel().round(1),
            "resyncs": resync.ravel(),
        }
    )
    line_stats = drop_random(line_stats, 0.15 * noise, rng)
    line_stats = blank_random(line_stats, ["crc_errors"], 0.05 * noise, rng)
    line_stats["time"] = fmt(line_stats["time"])

    # ---- NMS uplink utilisation (logged in UTC!) -------------------------
    diurnal = 22 + 45 * np.exp(-((hour - 21) ** 2) / 8) + 10 * np.exp(-((hour - 13) ** 2) / 10)
    nms_rows = []
    for d_name in ["DSLAM-A", "DSLAM-B"]:
        util = diurnal + rng.normal(0, 4, size=n_b)
        if not hidden and d_name == "DSLAM-A":
            peak = (hour >= 19) & (hour < 23) & (day_idx >= ONSET_DAY)
            util = np.where(peak, rng.normal(95, 2, size=n_b), util)
        nms_rows.append(pd.DataFrame({"time": bins, "dslam": d_name, "uplink_util_pct": np.clip(util, 0, 100).round(1)}))
    nms = pd.concat(nms_rows, ignore_index=True)
    nms = drop_random(nms, 0.1 * noise, rng)
    nms["time"] = fmt(to_utc(nms["time"]))
    nms = nms.dropna()

    # ---- NMS alarms (UTC) – includes a red herring ----------------------
    alarms = [
        (START + pd.Timedelta(days=ONSET_DAY - 1, hours=16), "DSLAM-A", "FAN_FAILURE", "Fan tray 2 failure"),
        (START + pd.Timedelta(days=ONSET_DAY, hours=10), "DSLAM-A", "FAN_REPLACED", "Fan tray replaced by field tech"),
    ]
    for _ in range(int(4 + 10 * noise)):
        alarms.append(
            (
                START + pd.Timedelta(days=int(rng.integers(0, DAYS)), hours=int(rng.integers(0, 24))),
                str(rng.choice(["DSLAM-A", "DSLAM-B"])),
                str(rng.choice(["TEMP_HIGH", "PSU_WARN", "LOGIN_FAIL"])),
                "auto-cleared",
            )
        )
    alarm_df = pd.DataFrame(alarms, columns=["time", "dslam", "alarm", "detail"])
    alarm_df["time"] = fmt(to_utc(alarm_df["time"]))

    # ---- CRM tickets -----------------------------------------------------
    tickets = []
    for d in range(ONSET_DAY, DAYS):
        day = START + pd.Timedelta(days=d)
        n = rng.poisson(6 if hidden else 8)
        for _ in range(n):
            li = int(rng.choice(affected))
            if hidden:
                t0 = max(sunsets[d] + pd.Timedelta(minutes=15), day + pd.Timedelta(hours=17))
                t = t0 + pd.Timedelta(minutes=float(rng.uniform(0, (day + pd.Timedelta(hours=22, minutes=30) - t0).total_seconds() / 60)))
            else:
                t = day + pd.Timedelta(hours=float(rng.uniform(19, 23)))
            cat = "vypadok" if rng.random() < 0.6 else "pomaly"
            tickets.append((t, inventory.line_id[li], cat, str(rng.choice(TICKET_TEXT[cat]))))
    for d in range(DAYS):  # background noise tickets
        day = START + pd.Timedelta(days=d)
        for _ in range(rng.poisson(1 + 4 * noise)):
            cat = str(rng.choice(list(TICKET_TEXT), p=[0.25, 0.15, 0.35, 0.25]))
            tickets.append(
                (day + pd.Timedelta(hours=float(rng.uniform(8, 21))), inventory.line_id[int(rng.integers(n_lines))], cat, str(rng.choice(TICKET_TEXT[cat])))
            )
    tk = pd.DataFrame(tickets, columns=["time", "line_id", "category", "text"]).sort_values("time").reset_index(drop=True)
    tk.insert(0, "ticket_id", [f"T{50000 + i}" for i in range(len(tk))])
    tk = duplicate_random(tk, 0.08 * noise, rng)
    tk["time"] = fmt(tk["time"])

    # ---- municipal works calendar ---------------------------------------
    led_street = target_street if hidden else str(rng.choice([s for s in STREETS]))
    led_day = ONSET_DAY if hidden else int(rng.integers(0, DAYS))
    works = [
        (START + pd.Timedelta(days=led_day), led_street, "Výmena verejného osvetlenia za LED svietidlá"),
        (START + pd.Timedelta(days=5), "Lipová", "Oprava vozovky"),
        (START + pd.Timedelta(days=20), "Hlavná", "Výkopové práce - plynovod"),
        (START - pd.Timedelta(days=10), "Školská", "Orez stromov"),
    ]
    for _ in range(int(6 * noise)):
        works.append(
            (
                START + pd.Timedelta(days=int(rng.integers(0, DAYS))),
                str(rng.choice(STREETS)),
                str(rng.choice(["Oprava chodníka", "Čistenie kanalizácie", "Výsadba stromov", "Oprava dopravného značenia"])),
            )
        )
    works_df = pd.DataFrame(works, columns=["date", "street", "description"])
    works_df["date"] = works_df["date"].dt.strftime("%Y-%m-%d")

    # ---- weather (hourly) -------------------------------------------------
    hours = pd.date_range(START, periods=DAYS * 24, freq="1h")
    rain = np.zeros(len(hours))
    for _ in range(9):
        s = int(rng.integers(0, len(hours) - 12))
        rain[s : s + int(rng.integers(2, 10))] += rng.uniform(0.5, 4)
    weather = pd.DataFrame(
        {"time": fmt(pd.Series(hours)), "rain_mm": rain.round(1), "temp_c": (12 - np.arange(len(hours)) / len(hours) * 8 + rng.normal(0, 2, len(hours))).round(1)}
    )

    tables = {
        "tickets": tk,
        "inventory": inventory,
        "line_stats": line_stats,
        "nms_util": nms,
        "nms_alarms": alarm_df,
        "city_works": works_df,
        "sun": sun,
        "weather": weather,
    }
    sources = {
        "crm": Source("crm", "CRM tickets & customer inventory", ["tickets", "inventory"], 0.75, time_cols={"tickets": "time"},
                      description="Customer complaints; free text, duplicates, unrelated tickets."),
        "nms": Source("nms", "Network management (NMS)", ["nms_util", "nms_alarms"], 0.9, tz="UTC",
                      time_cols={"nms_util": "time", "nms_alarms": "time"}, description="DSLAM uplink utilisation and alarms. Logs in UTC."),
        "line": Source("line", "DSL line diagnostics", ["line_stats"], 0.95, time_cols={"line_stats": "time"},
                       description="Per-line CRC errors, SNR, resyncs in 30-min bins."),
        "city": Source("city", "Municipal works calendar", ["city_works"], 0.8, time_cols={"city_works": "date"},
                       description="Public open-data calendar of street works."),
        "env": Source("env", "Sun & weather", ["sun", "weather"], 0.98, time_cols={"weather": "time"},
                      description="Sunset/sunrise times and hourly weather."),
    }
    truth = {
        "cause": "rein_led" if hidden else "congestion",
        "mode": mode,
        "noise": noise,
        "seed": seed,
        "explanation": (
            f"LED street lights installed on {target_street} switch on at dusk and inject impulse noise into copper pairs."
            if hidden
            else "DSLAM-A uplink saturates every evening 19-23h."
        ),
    }
    meta = {
        "title": "Evening home-internet outages in one neighbourhood",
        "symptom_summary": "Customers in one neighbourhood complain that their DSL internet drops or crawls every evening.",
        "dedup": {"tickets": ["ticket_id"]},
        "signal_plot": {"title": "CRC errors: affected lines vs. the rest", "table": "line_stats", "entity": "line_id",
                        "value": "crc_errors", "time": "time"},
        "timeline": {
            "tickets": {"time": "time", "entity": "line_id", "kind": "category", "detail": ["text"]},
            "nms_alarms": {"time": "time", "entity": "dslam", "kind": "alarm", "detail": ["detail"]},
            "city_works": {"time": "date", "entity": "street", "kind": "city works", "detail": ["description"]},
        },
    }
    ds = Dataset("hero_dsl", "dsl_evening_outage", tables, sources, truth=truth, meta=meta)
    return ds  # raw; call loaders.clean() before analysis
