"""Symptom coverage and predictive (negative) evidence.

For every hypothesis we ask what the evidence *should* look like and compare it
with what was actually measured.  Four states per symptom:

``EXPLAINED``      the hypothesis predicted this observation
``UNEXPLAINED``    the hypothesis makes no prediction either way
``CONTRADICTED``   the hypothesis predicted the opposite
``UNKNOWN``        not measurable (missing telemetry is not absence)

A hypothesis is never accepted merely because it explains the majority while
one critical contradiction is ignored: :func:`blocks_acceptance` enforces that.

Weights are spec-free and deterministic: a symptom is more severe the more
distinctive it is, i.e. the larger the gap between what the leader predicts and
what the average hypothesis predicts.  This avoids inventing domain severities.
"""
from __future__ import annotations

import math
from typing import Any, Iterable

EXPLAINED = "EXPLAINED"
UNEXPLAINED = "UNEXPLAINED"
CONTRADICTED = "CONTRADICTED"
UNKNOWN = "UNKNOWN"

RELIABLE = 0.55      # below this the measurement does not move the diagnosis
STRONG = 0.85        # prediction / contradiction threshold
MIN_RIVAL_GAP = 0.2  # gap needed for a symptom to count as diagnostics-relevant


def classify(p: float, value: bool | None) -> str:
    if value is None:
        return UNKNOWN
    fit = p if value else 1.0 - p
    miss = 1.0 - fit
    if fit >= 0.6:
        return EXPLAINED
    if miss >= STRONG:
        return CONTRADICTED
    return UNEXPLAINED


def _severity(eng: Any, obs_id: str) -> float:
    """How much this observation can distinguish hypotheses (0..1)."""
    ps = [eng.expects(h, obs_id) for h in eng.hyps if h.lower() != "unknown"]
    if len(ps) < 2:
        return 0.5
    spread = max(ps) - min(ps)
    return round(min(1.0, max(0.1, spread)), 3)


def hypothesise(eng: Any, measured: Iterable[Any], h: str) -> dict[str, Any]:
    """Coverage of one hypothesis over all currently measured observations."""
    explained, unexplained, contradicted, unknown = [], [], [], []
    weight_total = weight_explained = 0.0
    for m in measured:
        value = m.result.value
        sev = _severity(eng, m.obs_id)
        p = eng.expects(h, m.obs_id)
        state = classify(p, value)
        item = {
            "obs": m.obs_id,
            "question": m.question,
            "answer": None if value is None else ("YES" if value else "NO"),
            "expected": round(p, 3),
            "confidence": round(float(m.c), 3),
            "severity": sev,
        }
        if value is None:
            # distinguish "would have been decisive but is unmeasurable"
            if p >= 0.75 or p <= 0.25:
                item["missing_decisive"] = True
            unknown.append(item)
            continue
        weight_total += sev
        if state == EXPLAINED:
            weight_explained += sev
            explained.append(item)
        elif state == CONTRADICTED:
            contradicted.append(item)
        else:
            unexplained.append(item)

    coverage = weight_explained / weight_total if weight_total else 0.0
    # Severity-aware penalty: a contradiction costs more than silence.
    penalty = sum(i["severity"] * i["confidence"] for i in contradicted)
    penalty += 0.5 * sum(i["severity"] for i in unexplained if i["answer"] == "YES")
    return {
        "hypothesis": h,
        "name": eng.hyps[h].get("name", h),
        "coverage": round(coverage, 3),
        "penalty": round(penalty, 3),
        "explained": explained,
        "unexplained": unexplained,
        "contradicted": contradicted,
        "unknown": unknown,
        "counts": {
            EXPLAINED: len(explained),
            UNEXPLAINED: len(unexplained),
            CONTRADICTED: len(contradicted),
            UNKNOWN: len(unknown),
        },
    }


def table(eng: Any, measured: Iterable[Any]) -> dict[str, dict[str, Any]]:
    measured = list(measured)
    return {h: hypothesise(eng, measured, h) for h in eng.hyps}


def summary(eng: Any, measured: Iterable[Any]) -> dict[str, dict[str, Any]]:
    """Compact coverage table for the status contract (no evidence payload)."""
    measured = list(measured)
    out = {}
    for h in eng.hyps:
        cov = hypothesise(eng, measured, h)
        out[h] = {
            "name": cov["name"],
            "coverage": cov["coverage"],
            "penalty": cov["penalty"],
            "counts": cov["counts"],
            "contradicted": [i["obs"] for i in cov["contradicted"]],
            "unexplained": [i["obs"] for i in cov["unexplained"]],
            "unknown": [i["obs"] for i in cov["unknown"]],
        }
    return out


def critical_unexplained(eng: Any, measured: Iterable[Any]) -> list[dict[str, Any]]:
    """Observed symptoms that no known hypothesis explains.

    These are the open-world trigger: the real cause may be outside the
    knowledge base, so a confident diagnosis is not allowed.
    """
    known = [h for h in eng.hyps if h.lower() != "unknown"]
    out = []
    for m in measured:
        if m.result.value is not True or m.c < RELIABLE:
            continue
        best = max((eng.expects(h, m.obs_id) for h in known), default=0.5)
        if best < 0.6 and _severity(eng, m.obs_id) >= MIN_RIVAL_GAP:
            out.append({
                "obs": m.obs_id,
                "question": m.question,
                "best_expectation": round(best, 3),
                "confidence": round(float(m.c), 3),
            })
    return out


def blocks_acceptance(eng: Any, measured: Iterable[Any], leader: str) -> list[str]:
    """Reasons why the leader must not be accepted, from coverage alone."""
    measured = list(measured)
    cov = hypothesise(eng, measured, leader)
    reasons = []
    strong = [
        c for c in cov["contradicted"]
        if c["confidence"] >= RELIABLE and c["severity"] >= MIN_RIVAL_GAP
    ]
    if len(strong) >= 2:
        reasons.append(
            f"{len(strong)} critical observations contradict '{cov['name']}' "
            f"while it explains {cov['counts'][EXPLAINED]} of {sum(cov['counts'].values())}."
        )
    critical = critical_unexplained(eng, measured)
    if critical:
        names = "; ".join(c["question"] for c in critical[:2])
        reasons.append(f"Observed symptoms explained by no known hypothesis: {names}.")
    return reasons


def negative_evidence(eng: Any, measured: Iterable[Any], h: str) -> dict[str, list[dict[str, Any]]]:
    """Split expected-but-absent from expected-but-unmeasurable.

    Absence only counts when the measurement is reliable (``c >= RELIABLE``);
    otherwise it is reported as unmeasured, never as a refutation.
    """
    absent, unmeasurable, confirmed = [], [], []
    for m in measured:
        p = eng.expects(h, m.obs_id)
        if p < 0.7:
            continue
        item = {
            "obs": m.obs_id,
            "question": m.question,
            "expected": round(p, 3),
            "confidence": round(float(m.c), 3) if m.result.value is not None else None,
            "evidence": m.result.evidence,
        }
        if m.result.value is None:
            unmeasurable.append(item)
        elif m.result.value:
            confirmed.append(item)
        elif m.c >= RELIABLE:
            absent.append(item)
        else:
            unmeasurable.append(item)
    return {"expected_and_observed": confirmed, "expected_but_absent": absent,
            "expected_but_unmeasurable": unmeasurable}


def divergence(eng: Any, measured: Iterable[Any], leader: str) -> float:
    """KL-style distance between what the leader predicts and what we measured.

    Used by surprise detection: a large value means the data does not behave
    like the chosen explanation says it should.
    """
    total = 0.0
    for m in measured:
        if m.result.value is None:
            continue
        p = eng.expects(leader, m.obs_id)
        q = 1.0 if m.result.value else 0.0
        p = min(0.98, max(0.02, p))
        total += abs(q - p) * _severity(eng, m.obs_id)
    return round(total, 3)
