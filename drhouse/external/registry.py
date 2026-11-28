"""Provider registry with metadata for the UI / source selection.

No fake EIG: external sources only enter the engine's information-gain loop when a
knowledge-base case binds them to an existing data source (see evidence_adapter).
"""
from __future__ import annotations

import os

from .providers.astral_provider import AstralSolarProvider
from .providers.open_meteo import OpenMeteoProvider
from .providers.shmu_alerts import ShmuAlertsProvider

SOURCES = {
    "open_meteo": {
        "name": "Open-Meteo",
        "measurements": ["temperature_2m", "relative_humidity_2m", "precipitation", "rain", "snowfall",
                         "wind_speed_10m", "wind_gusts_10m", "weather_code", "cloud_cover"],
        "data_types": ["MODEL_ESTIMATE (forecast API)", "REANALYSIS (archive API, ~5 day lag)"],
        "est_latency_s": 1.0,
        "coverage": "celosvetovo; archív od 1940, prognóza + 92 dní dozadu",
        "method": "HTTPS JSON API (bez kľúča)",
        "limits": "bezplatné API iba nekomerčne; 600/min, 5 000/h, 10 000/deň",
        "license": "CC BY 4.0 (dáta); podmienky API: https://open-meteo.com/en/terms",
        "attribution": "Meteorologické údaje: Open-Meteo, CC BY 4.0",
        "url": "https://open-meteo.com/",
    },
    "astral": {
        "name": "Astral",
        "measurements": ["sunrise", "sunset", "dawn", "dusk", "solar_elevation", "daylight_duration",
                         "minutes_from_sunrise", "minutes_from_sunset", "repeated_outage_sunset_pattern"],
        "data_types": ["COMPUTED"],
        "est_latency_s": 0.0,
        "coverage": "ľubovoľná poloha a dátum (offline výpočet)",
        "method": "knižnica astral 3.2, bez siete",
        "limits": "polárny deň/noc: východ/západ nemusí nastať",
        "license": "Apache-2.0 (knižnica)",
        "attribution": "Astronomické údaje: vypočítané pomocou Astral",
        "url": "https://sffjunkie.github.io/astral/",
    },
    "shmu_alerts": {
        "name": "SHMÚ výstrahy",
        "measurements": ["warning.active (CAP 1.2: event, severity, awareness level/type, area, validity)"],
        "data_types": ["OFFICIAL_WARNING"],
        "est_latency_s": 3.0,
        "coverage": "Slovensko; archív OpenData len cca posledné 3 týždne",
        "method": "HTTPS index CAP súborov na opendata.shmu.sk (iba dôveryhodný host)",
        "limits": "výstraha = riziko javu, nie dôkaz, že nastal; staršie incidenty mimo pokrytia",
        "license": "CC BY 4.0 (potvrdené v https://opendata.shmu.sk/README.txt)",
        "attribution": "Výstrahy: SHMÚ OpenData, CC BY 4.0",
        "url": "https://opendata.shmu.sk/meteorology/weather/alerts/cap/",
    },
}


def live_providers() -> dict:
    """Live providers; SHMU can be switched off with DRHOUSE_SHMU_ENABLED=0."""
    shmu_on = os.environ.get("DRHOUSE_SHMU_ENABLED", "1") != "0"
    return {"open_meteo": OpenMeteoProvider(), "astral": AstralSolarProvider(),
            "shmu_alerts": ShmuAlertsProvider(enabled=shmu_on)}
