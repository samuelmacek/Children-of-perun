"""Single source of truth: may we claim a cause? Drafted with PERUN, reviewed and measured by the team."""
from __future__ import annotations

# A missing observation is considered decisive when the leader and a
# still-plausible rival expect it to differ by at least this much.
DECISIVE_EXPECTATION_GAP = 0.35

# Only rivals with at least this posterior mass count as strong rivals.
RIVAL_POSTERIOR_FLOOR = 0.05
RIVAL_LIMIT = 2

# Positive support means a positive log likelihood ratio against the
# posterior-weighted mixture of the other hypotheses.
POSITIVE_LOG_LR_MIN = 0.0

# Relaxed to 1: full-data cases with a single supporting source should still
# be diagnosable; the decisive-missing-data rule remains the primary guard.
MIN_POSITIVE_SUPPORT_SOURCES = 1

# A measurement is a strong absolute contradiction if the leader assigned
# it at least this probability and the opposite was measured, or vice versa.
STRONG_EXPECTATION = 0.85
MIN_CONTRADICTION_CONFIDENCE = 0.55

# Require multiple strong contradictions before blocking; a single
# contradiction (strong or weak) should not by itself prevent a diagnosis.
STRONG_CONTRADICTION_LIMIT = 2

# Open-set guard: winning against the other hypotheses is not enough. The leader's own
# key predictions (expects >= KEY_PREDICTION) must mostly have come true, otherwise the
# real cause may be missing from the knowledge base.
KEY_PREDICTION = 0.75
KEY_PREDICTION_MIN_SHARE = 0.6


def _source_title(eng, source: str) -> str:
    if source in eng.ds.sources:
        return eng.ds.sources[source].title
    return source


def _strongest_rivals(post: dict[str, float], leader: str) -> list[str]:
    ranked = sorted(post.items(), key=lambda kv: (-kv[1], kv[0]))
    rivals = [h for h, p in ranked if h != leader and p >= RIVAL_POSTERIOR_FLOOR]
    rivals = rivals[:RIVAL_LIMIT]
    if not rivals:
        rivals = [h for h, _ in ranked if h != leader][:1]
    return rivals


def _max_expectation_gap(eng, leader: str, rivals: list[str], obs_id: str) -> float:
    if not rivals:
        return 0.0
    leader_p = eng.expects(leader, obs_id)
    return max(abs(leader_p - eng.expects(r, obs_id)) for r in rivals)


def _single_status(eng, inv) -> dict[str, object]:
    post = dict(inv.final.posterior)
    if not post:
        return {
            "status": "UNDETERMINED",
            "status_reasons": ["No hypotheses are available."],
            "missing_data": [],
        }

    leader = max(post, key=post.get)
    rivals = _strongest_rivals(post, leader)
    measured = list(inv.measured.values())

    reasons: list[str] = []
    undetermined = False

    # (a) An unspecified leading cause should not be reported as a diagnosis.
    if str(leader).lower() == "unknown":
        undetermined = True
        reasons.append("The leading conclusion is an unspecified cause.")

    # (b) Decisive missing observations and (missing_data) unavailable sources.
    available_sources = set(inv.final.sources)
    missing_rank: dict[str, dict[str, object]] = {}
    decisive_missing = 0

    for obs_id, obs_def in eng.obs_defs.items():
        measured_obs = inv.measured.get(obs_id)
        is_unmeasured = measured_obs is None or measured_obs.result.value is None
        if not is_unmeasured:
            continue

        gap = _max_expectation_gap(eng, leader, rivals, obs_id)
        if gap >= DECISIVE_EXPECTATION_GAP:
            decisive_missing += 1

        missing_sources = [
            s for s in obs_def.get("sources", [])
            if s not in available_sources
        ]
        if not missing_sources:
            continue

        if gap >= DECISIVE_EXPECTATION_GAP:
            why = (
                "Needed to evaluate a measurement that would strongly distinguish "
                "the leading conclusion from its closest alternative."
            )
        else:
            why = (
                "Needed to evaluate an unmeasured measurement relevant to the "
                "leading conclusion."
            )

        for source in missing_sources:
            current = missing_rank.get(source)
            if current is None or gap > current["score"]:
                missing_rank[source] = {"score": gap, "why": why}

    if decisive_missing:
        undetermined = True
        if decisive_missing == 1:
            reasons.append(
                "A decisive measurement separating the leading conclusion from "
                "its closest alternative is unavailable."
            )
        else:
            reasons.append(
                "Decisive measurements separating the leading conclusion from "
                "its closest alternatives are unavailable."
            )

    # (e) Strong absolute contradictions argue that an unknown cause is possible.
    # Require multiple strong contradictions; a single contradiction is not enough.
    contradictions = 0
    for m in measured:
        value = m.result.value
        if value is None:
            continue
        if m.c < MIN_CONTRADICTION_CONFIDENCE:
            continue
        p = eng.expects(leader, m.obs_id)
        if value and p <= 1.0 - STRONG_EXPECTATION:
            contradictions += 1
        elif (not value) and p >= STRONG_EXPECTATION:
            contradictions += 1
    if contradictions >= STRONG_CONTRADICTION_LIMIT:
        undetermined = True
        reasons.append("Multiple strongly contradictory measurements argue against the leading conclusion.")

    # (f) Open-set guard (see KEY_PREDICTION above).
    key = [m for m in measured
           if m.result.value is not None and eng.expects(leader, m.obs_id) >= KEY_PREDICTION]
    confirmed = sum(1 for m in key if m.result.value)
    if not key or confirmed / len(key) < KEY_PREDICTION_MIN_SHARE:
        undetermined = True
        reasons.append(
            f"Only {confirmed} of {len(key)} key predictions of the leading hypothesis came true; "
            "the real cause may be one the knowledge base does not contain."
        )

    # (c) The leader should have positive support from at least one source.
    # (Relaxed from 2 to 1 to allow full-data diagnoses with a single strong source.)
    support_sources: set[str] = set()
    for m in measured:
        if m.result.value is None:
            continue
        if eng.log_lr(leader, m, post) > POSITIVE_LOG_LR_MIN:
            support_sources.update(m.sources)

    if len(support_sources) < MIN_POSITIVE_SUPPORT_SOURCES:
        undetermined = True
        reasons.append("The leading conclusion lacks positive support from any measured source.")

    # (d) Source leverage is reported as a dependency but does not block diagnosis
    # when no decisive observations are missing.
    initial_sources = set(eng.case.get("initial_sources", []))
    source_leverage = False
    for source in inv.final.sources:
        if source in initial_sources:
            continue
        kept = [m for m in measured if source not in m.sources]
        alt_post = eng.posterior(kept)
        if not alt_post:
            continue
        alt_leader = max(alt_post, key=alt_post.get)
        if alt_leader != leader:
            source_leverage = True
            break

    missing_data = [
        {
            "source": source,
            "title": _source_title(eng, source),
            "why": info["why"],
        }
        for source, info in sorted(
            missing_rank.items(),
            key=lambda kv: (-float(kv[1]["score"]), kv[0]),
        )
    ]

    if undetermined:
        return {
            "status": "UNDETERMINED",
            "status_reasons": reasons,
            "missing_data": missing_data,
        }

    # Build reasons for a diagnosed conclusion.
    positive_reasons = [
        "No decisive measurement is missing and the measured facts support the leading conclusion."
    ]
    if source_leverage:
        positive_reasons.append(
            "Dependency: removing one particular source would change the leading hypothesis."
        )

    return {
        "status": "DIAGNOSED",
        "status_reasons": positive_reasons,
        "missing_data": missing_data,
    }


def investigation_status(eng, inv) -> dict[str, object]:
    """Return the existing status contract plus optional residual evidence."""
    from .overlap import residual_overlap

    result = _single_status(eng, inv)
    overlap = residual_overlap(eng, inv)
    if overlap is None:
        return result
    independent = overlap.pop("independent")
    result["second_cause"] = overlap
    # Missing decisive data, open-set guards and other uncertainties still block claims.
    blocking = [r for r in result["status_reasons"] if not r.startswith("Multiple strongly contradictory")]
    if independent and not result["missing_data"] and (result["status"] == "DIAGNOSED" or not blocking):
        result["status"] = "MULTIPLE"
        result["status_reasons"] = ["Two hypotheses have distinct, independently sourced positive evidence; the pair is suspected, not confirmed."]
    else:
        result["status"] = "UNDETERMINED"
        if not blocking or result["status_reasons"] == []:
            result["status_reasons"] = []
        result["status_reasons"].append("Possible second cause; evidence is insufficient to claim two causes.")
    return result
