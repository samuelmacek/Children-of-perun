"""Scenario registry: synthetic telco cases with known ground truth."""
from __future__ import annotations

from ...core.events import Dataset
from ...core.loaders import clean
from . import cell_gps, churn_sms, hero_dsl

GENERATORS = {
    "hero_dsl": hero_dsl.generate,
    "cell_gps": cell_gps.generate,
    "churn_sms": churn_sms.generate,
}

SCENARIO_TITLES = {
    "hero_dsl": "Evening DSL outages in one neighbourhood",
    "cell_gps": "Mobile site degrades every weekday morning",
    "churn_sms": "Sudden churn spike among residential customers",
}


def make(scenario: str, mode: str = "hidden", noise: float = 0.3, seed: int = 0) -> Dataset:
    """Generate a raw scenario and clean it (tz normalisation, dedup) for analysis."""
    return clean(GENERATORS[scenario](mode=mode, noise=noise, seed=seed))


def make_raw(scenario: str, mode: str = "hidden", noise: float = 0.3, seed: int = 0) -> Dataset:
    return GENERATORS[scenario](mode=mode, noise=noise, seed=seed)
