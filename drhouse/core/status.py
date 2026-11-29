"""Status evaluation for a diagnosis.

Implements a rigorous worst‑case log‑LR flip test, open‑set guard,
and provides a helper evaluate_status for the House critic.
"""
from __future__ import annotations

from math import log, isfinite
from typing import Any, Dict, Set, List

# ----- configuration constants -------------------------------------------------
FLIP_SAFETY_BUFFER = 0.25          # required log‑odds margin after worst‑case flips
MIN_LOG_ODDS_MARGIN = 0.40         # minimal raw log‑odds margin between leader and rival
KEY_PREDICTION = 0.75              # probability threshold for a “key” prediction
KEY_PREDICTION_MIN_SHARE = 0.60    # required share of true key predictions
MIN_CONTRADICTION_CONFIDENCE = 0.55
STRONG_EXPECTATION = 0.85
STRONG_CONTRADICTION_LIMIT = 2    # block diagnosis when >= this many strong contradictions


# ----- helper functions ---------------------------------------------------------

def _source_title(eng, source: str) -> str:
    if source in eng.ds.sources:
        return eng.ds.sources[source].title
    return source


def _strongest_rivals(post: dict[str, float], leader: str, limit: int = 3) -> list[str]:
    """Return up to `limit` rivals with posterior ≥ 0.03, always include the best rival
    and, if present, the 'unknown' hypothesis.
    """
    ranked = sorted(post.items(), key=lambda kv: (-kv[1], kv[0]))
    rivals = [h for h, p in ranked if h != leader and p >= 0.03]
    if len(rivals) < limit:
        extra = [h for h, _ in ranked if h != leader and h not in rivals][: limit - len(rivals)]
        rivals.extend(extra)
    if "unknown" in post and "unknown" != leader and "unknown" not in rivals:
        rivals.append("unknown")
    return rivals


def _obs_weight(
    eng,
    obs_def: dict,
    source_counts: Dict[str, int],
) -> float:
    """Placeholder for source‑level tempering weight (currently uniform)."""
    return 1.0


def _worst_shift_for_rival(
    eng,
    leader: str,
    rival: str,
    available_sources: Set[str],
    measured_map: Dict[str, Any],
    source_counts: Dict[str, int],
) -> float:
    """Sum of worst‑case log‑LR shifts over all *unmeasured* or *failed* observations
    whose sources have **not** been collected yet.  Failed observations (value None)
    are treated as unknown information even if their sources are already available.
    """
    total_shift = 0.0
    eps = 1e-15
    for obs_id, obs_def in eng.obs_defs.items():
        # Skip observations that have a concrete measured result.
        m = measured_map.get(obs_id)
        if m is not None and m.result.value is not None:
            continue

        # If the observation is completely unmeasured, consider it only when its
        # sources are not already a subset of the available ones (i.e. still
        # collectible).  Failed observations (value is None) are always considered.
        if m is None and set(obs_def.get("sources", [])) <= available_sources:
            continue

        # reliability of the observation's sources (conservative 0.85 if source was dropped/unavailable)
        obs_sources = obs_def.get("sources", [])
        missing_from_ds = [s for s in obs_sources if s not in eng.ds.sources]
        rel = 0.85 if missing_from_ds else eng.reliability(obs_sources)
        c_max = min(0.95, 0.5 + 0.45 * rel)

        p_l = c_max * eng.expects(leader, obs_id) + (1 - c_max) * (1 - eng.expects(leader, obs_id))
        p_r = c_max * eng.expects(rival, obs_id) + (1 - c_max) * (1 - eng.expects(rival, obs_id))

        shift = max(
            0.0,
            log(p_r / p_l + eps),
            log((1 - p_r) / (1 - p_l) + eps),
        )
        w = _obs_weight(eng, obs_def, source_counts)
        total_shift += w * shift
    return total_shift


def evaluate_status(
    eng,
    post: dict[str, float],
    measured_map: dict[str, Any],
    available_sources: Set[str],
    post_u: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Core status evaluation used by both the engine and the House critic."""
    if not post:
        return {
            "status": "UNDETERMINED",
            "status_reasons": ["No hypotheses are available."],
            "missing_data": [],
            "raw_margin": None,
            "flip_margin": None,
        }

    leader = max(post, key=post.get)
    rivals = _strongest_rivals(post, leader)

    # source counts only from measured observations with concrete values
    source_counts: Dict[str, int] = {}
    for m in measured_map.values():
        if m.result.value is None:
            continue
        for s in m.sources:
            source_counts[s] = source_counts.get(s, 0) + 1

    # ---- raw and flip margins -------------------------------------------------
    raw_margins = []
    flip_margins = []
    worst_shifts = []
    for r in rivals:
        raw = log((post[leader] + 1e-15) / (post[r] + 1e-15))
        raw_margins.append(raw)
        worst_shift = _worst_shift_for_rival(
            eng,
            leader,
            r,
            available_sources,
            measured_map,
            source_counts,
        )
        worst_shifts.append(worst_shift)
        flip_margins.append(raw - worst_shift)

    raw_margin = min(raw_margins) if raw_margins else float("inf")
    flip_margin = min(flip_margins) if flip_margins else float("inf")
    has_uncollected_shift = any(ws > 0.0 for ws in worst_shifts)

    # ---- open‑set guard -------------------------------------------------------
    measured = [m for m in measured_map.values() if m.result.value is not None]

    # positive key predictions (exp >= KEY_PREDICTION)
    pos_defined = any(
        eng.expects(leader, o) >= KEY_PREDICTION for o in eng.obs_defs
    )
    pos_measured = [
        m for m in measured if eng.expects(leader, m.obs_id) >= KEY_PREDICTION
    ]
    true_pos = sum(1 for m in pos_measured if m.result.value)

    open_set_fail = pos_defined and (
        not pos_measured or (true_pos / len(pos_measured) < KEY_PREDICTION_MIN_SHARE)
    )

    # ---- require at least one positive supporting source -----------------------
    has_positive_support = (
        True
        if len(post) <= 1
        else any(eng.log_lr(leader, m, post) > 0.0 for m in measured)
    )
    if not has_positive_support:
        open_set_fail = True

    # ---- base‑rate bias guard -------------------------------------------------
    if post_u is None:
        # compute uniform‑prior posterior on the fly
        post_u = eng.posterior(list(measured_map.values()), uniform=True)

    u_leader = max(post_u, key=post_u.get)
    bias_fail = (
        u_leader != leader and post_u[u_leader] > post_u[leader] + 0.02
    )

    # ---- contradictions -------------------------------------------------------
    contradictions = 0
    for m in measured:
        if m.c < MIN_CONTRADICTION_CONFIDENCE:
            continue
        p = eng.expects(leader, m.obs_id)
        if (m.result.value and p <= 1.0 - STRONG_EXPECTATION) or (
            not m.result.value and p >= STRONG_EXPECTATION
        ):
            contradictions += 1

    # ---- missing data handling (informative only) ----------------------------
    missing_rank: dict[str, dict[str, Any]] = {}
    # Track whether any *failed* observation could affect the leader.
    failed_observation_can_flip = False

    for obs_id, obs_def in eng.obs_defs.items():
        m = measured_map.get(obs_id)
        is_missing = False
        why_missing = "Missing observation that could separate leader from rivals."
        if m is None:
            is_missing = True
        elif m.result.value is None:
            is_missing = True
            why_missing = f"Observation test failed (value missing) for observation {obs_id}."
            # Determine if this failed observation could change the leader‑vs‑rival gap.
            gap = max(
                (abs(eng.expects(leader, obs_id) - eng.expects(r, obs_id)) for r in rivals),
                default=0.0,
            )
            if gap > 0.0:
                failed_observation_can_flip = True

        if not is_missing:
            continue

        # A consulted source can still fail to produce a usable measurement, so a
        # failed observation lists all its sources; an unmeasured one lists only
        # the sources that have not been consulted yet.
        missing_srcs = (list(obs_def.get("sources", [])) if m is not None else
                        [s for s in obs_def.get("sources", []) if s not in available_sources])
        if not missing_srcs:
            continue
        gap = max(
            (abs(eng.expects(leader, obs_id) - eng.expects(r, obs_id)) for r in rivals),
            default=0.0,
        )
        for src in missing_srcs:
            cur = missing_rank.get(src)
            if cur is None or gap > cur["score"]:
                missing_rank[src] = {
                    "score": gap,
                    "why": why_missing,
                }

    missing_data = [
        {
            "source": src,
            "title": _source_title(eng, src),
            "why": info["why"],
        }
        for src, info in sorted(
            missing_rank.items(),
            key=lambda kv: (-float(kv[1]["score"]), kv[0]),
        )
    ]

    # ---- decide final status --------------------------------------------------
    reasons: List[str] = []
    undetermined = False

    if str(leader).lower() == "unknown":
        undetermined = True
        reasons.append("The leading conclusion is an unspecified cause.")

    if has_uncollected_shift and flip_margin <= FLIP_SAFETY_BUFFER:
        undetermined = True
        if any(m.result.value is None for m in measured_map.values()):
            reasons.append("Uncollected or unavailable observations could overturn the leading hypothesis in the worst case.")
        else:
            reasons.append("Uncollected data sources could overturn the leading hypothesis in the worst case.")
    elif raw_margin < MIN_LOG_ODDS_MARGIN:
        undetermined = True
        reasons.append("The evidence margin between the leading hypothesis and its closest rival is too narrow.")

    if open_set_fail:
        undetermined = True
        reasons.append("Open‑set guard failed (key predictions or supporting source).")

    if bias_fail:
        undetermined = True
        reasons.append("Base‑rate bias guard: leader only wins because of prior.")

    if contradictions >= STRONG_CONTRADICTION_LIMIT:
        undetermined = True
        reasons.append(
            f"Strong contradictions detected ({contradictions} ≥ {STRONG_CONTRADICTION_LIMIT})."
        )
    elif contradictions == 1 and true_pos < 2:
        undetermined = True
        reasons.append(
            "One strong contradiction with insufficient confirmed key predictions."
        )

    # New rule: if any failed observation could flip the leader, we must not
    # declare the diagnosis as fully reliable.
    if failed_observation_can_flip:
        undetermined = True
        reasons.append("Failed observation could overturn the leading hypothesis.")

    if undetermined:
        return {
            "status": "UNDETERMINED",
            "status_reasons": reasons,
            "missing_data": missing_data,
            "raw_margin": round(raw_margin, 4) if isfinite(raw_margin) else None,
            "flip_margin": round(flip_margin, 4) if isfinite(flip_margin) else None,
        }

    # diagnosed
    return {
        "status": "DIAGNOSED",
        "status_reasons": ["All checks passed; diagnosis is reliable."],
        "missing_data": missing_data,
        "raw_margin": round(raw_margin, 4) if isfinite(raw_margin) else None,
        "flip_margin": round(flip_margin, 4) if isfinite(flip_margin) else None,
    }


def _single_status(eng, inv) -> dict[str, Any]:
    """Single-hypothesis status (legacy wrapper kept for backward compatibility)."""
    measured_map = {m.obs_id: m for m in inv.measured.values()}
    available_sources = set(inv.final.sources)
    # uniform posterior is already stored in the final round
    post_u = dict(inv.final.posterior_uniform)
    st = evaluate_status(
        eng,
        dict(inv.final.posterior),
        measured_map,
        available_sources,
        post_u=post_u,
    )
    return st


def investigation_status(eng, inv) -> dict[str, Any]:
    """Return the existing status contract plus coverage, phase and residual evidence."""
    from .overlap import residual_overlap
    from .coverage import blocks_acceptance, critical_unexplained, summary as coverage_summary
    from .openworld import next_question, phase as phase_of

    result = _single_status(eng, inv)
    measured = [m for m in inv.measured.values() if m.result.value is not None]
    result["coverage"] = coverage_summary(eng, measured)
    result["unexplained"] = critical_unexplained(eng, measured)

    overlap = residual_overlap(eng, inv)
    independent = False
    if overlap is not None:
        independent = overlap.pop("independent")
        result["second_cause"] = overlap

    # Missing decisive data, open-set guards and other uncertainties still block
    # a pair claim.  The pair is checked before the single-cause coverage guard:
    # symptoms that contradict the leader are exactly what a second cause may
    # explain, so they must not suppress a valid MULTIPLE suspicion.
    blocking = [r for r in result["status_reasons"] if not r.startswith("Multiple strongly contradictory")]
    pair_claimable = bool(
        overlap is not None and independent and not result["missing_data"]
        and (result["status"] == "DIAGNOSED" or not blocking)
    )
    if pair_claimable:
        result["status"] = "MULTIPLE"
        result["status_reasons"] = ["Two hypotheses have distinct, independently sourced positive evidence; the pair is suspected, not confirmed."]
    elif result["status"] == "DIAGNOSED":
        # ---- coverage guard: a single claim must account for the symptoms observed ----
        blockers = blocks_acceptance(eng, measured, inv.verdict)
        if overlap is not None:
            # A named second cause already accounts for what contradicts the leader;
            # only symptoms that no known hypothesis explains still block the claim.
            blockers = [r for r in blockers if r.startswith("Observed symptoms explained by no known")]
        if blockers:
            result["status"] = "UNDETERMINED"
            result["status_reasons"] = [
                r for r in result["status_reasons"] if not r.startswith("All checks passed")
            ] + blockers
        else:
            # Weak residual evidence for a second cause is reported, but it does not revoke the claim.
            result["status_reasons"].append("Possible second cause noted; evidence is insufficient to claim it.")
    else:
        if overlap is not None:
            blocking = [r for r in result["status_reasons"] if not r.startswith("Multiple strongly contradictory")]
            result["status"] = "UNDETERMINED"
            if not blocking or result["status_reasons"] == []:
                result["status_reasons"] = []
            result["status_reasons"].append("Possible second cause; evidence is insufficient to claim two causes.")

    # ---- open-world phase (additive; does not change the claim) --------------
    # Stub engines in unit tests only expose hyps/expects; the phase must stay
    # optional there instead of breaking the existing status contract.
    obs_defs = getattr(eng, "obs_defs", {}) or {}
    sources = getattr(getattr(eng, "ds", None), "sources", {}) or {}
    all_sources = {s for d in obs_defs.values() for s in (d.get("sources") or [])} & set(sources)
    final = getattr(inv, "final", None)
    remaining = len(all_sources - set(getattr(final, "sources", ()) or ()))
    ph = phase_of(result, remaining, getattr(inv, "early_stopped", False))
    result["phase"] = ph
    result["next_action"] = next_question(result, ph)
    return result
