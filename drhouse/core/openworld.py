"""Open-world diagnostic phases.

The status contract (``DIAGNOSED`` / ``UNDETERMINED`` / ``MULTIPLE``) answers
*whether we may claim a cause*.  The phase answers *where in the investigation
we are*, which is what an operator needs in order to decide whether to wait,
order another test, or escalate.

Phases are derived deterministically from the status, the missing data and
whether collectible sources remain.  They are additive: the old keys keep
their exact meaning.
"""
from __future__ import annotations

from typing import Any

INVESTIGATING = "INVESTIGATING"
INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
INCONCLUSIVE = "INCONCLUSIVE"
PROVISIONAL_DIAGNOSIS = "PROVISIONAL_DIAGNOSIS"
VERIFIED = "VERIFIED"

PHASES = (INVESTIGATING, INSUFFICIENT_EVIDENCE, INCONCLUSIVE, PROVISIONAL_DIAGNOSIS, VERIFIED)


def phase(status: dict[str, Any], remaining_sources: int = 0, early_stopped: bool = False) -> str:
    """Map a status result to a diagnostic phase.

    * remaining collectible sources -> we are still INVESTIGATING;
    * a claim with nothing left to collect -> VERIFIED (complete observable
      evidence, not proof of the causal mechanism);
    * a claim while decisive data is missing -> PROVISIONAL_DIAGNOSIS;
    * no claim and missing data -> INSUFFICIENT_EVIDENCE;
    * no claim with all data -> INCONCLUSIVE.
    """
    st = status.get("status")
    missing = status.get("missing_data") or []
    if remaining_sources > 0 and not early_stopped:
        return INVESTIGATING
    if st in ("DIAGNOSED", "MULTIPLE"):
        return PROVISIONAL_DIAGNOSIS if missing else VERIFIED
    return INSUFFICIENT_EVIDENCE if missing else INCONCLUSIVE


def next_question(status: dict[str, Any], phase_name: str) -> str | None:
    """One sentence an operator can act on, derived only from existing keys."""
    if phase_name == INVESTIGATING:
        return "Collect the remaining sources before acting on the conclusion."
    if phase_name == INSUFFICIENT_EVIDENCE:
        missing = status.get("missing_data") or []
        if missing:
            title = missing[0].get("title") or missing[0].get("source") or "measurements"
            return f"Order the missing measurement: {title}."
        return "No decisive measurement is available; escalate for expert review."
    if phase_name == INCONCLUSIVE:
        return "All available sources were used and no hypothesis is confirmed; escalate."
    if phase_name == PROVISIONAL_DIAGNOSIS:
        return "The conclusion is provisional; confirm it with the missing measurement."
    return "Verified against all available sources."
