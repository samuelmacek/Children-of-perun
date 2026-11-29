"""
Decision utilities for the DRHouse engine.

Only the standard library (typing, math) is used.
All functions are pure – they never modify their inputs.
"""

from __future__ import annotations
from typing import Dict, List, Set, Tuple, Any

# ----------------------------------------------------------------------
# 1.  Overturn – generate hypotheses‑flipping scenarios
# ----------------------------------------------------------------------


def _normalize(posterior: Dict[str, float]) -> Dict[str, float]:
    """Return a normalized copy of *posterior* (sum = 1).  Handles zero sum."""
    total = sum(posterior.values())
    if total == 0.0:
        # fallback – keep original distribution (avoid division by zero)
        return posterior.copy()
    return {h: v / total for h, v in posterior.items()}


def overturn(
    eng: Any,
    post: Dict[str, float],
    measured: Dict[str, Any],
    consulted: Set[str],
    limit: int = 5,
) -> Dict[str, Any]:
    """
    Produce scenarios that could overturn the current leader.

    Returns a dictionary:
        {
            "leader":   <hyp_id | None>,
            "runner_up":<hyp_id | None>,
            "scenarios": [scenario,…]            # at most *limit* items
            "any_flip":  <bool>
        }

    A *scenario* has the keys described in the specification.
    """

    # ------------------------------------------------------------------
    # basic leader / runner_up
    # ------------------------------------------------------------------
    if not post:
        return {"leader": None, "runner_up": None, "scenarios": [], "any_flip": False}

    # sort hypotheses by posterior descending
    sorted_h = sorted(post.items(), key=lambda kv: kv[1], reverse=True)
    leader_id, leader_val = sorted_h[0]
    runner_up_id = sorted_h[1][0] if len(sorted_h) > 1 else None

    # ------------------------------------------------------------------
    # generate candidate scenarios per observation
    # ------------------------------------------------------------------
    all_scenarios: List[Dict[str, Any]] = []

    for obs_id, obs_def in eng.obs_defs.items():
        sources: List[str] = obs_def.get("sources", [])
        # --------------------------------------------------------------
        # helper: reliability factor 'c'
        # --------------------------------------------------------------
        def reliability_factor() -> float:
            # if any source missing in the engine data‑source list → 0.85
            if any(s not in eng.ds.sources for s in sources):
                rel = 0.85
                disabled = True
            else:
                rel = eng.reliability(sources)
                disabled = False
            c = min(0.95, 0.5 + 0.45 * rel)
            return c, disabled

        # --------------------------------------------------------------
        # 1) pending scenarios – observation not measured or value is None
        # --------------------------------------------------------------
        measured_m = measured.get(obs_id)
        missing_or_none = measured_m is None or getattr(
            getattr(measured_m, "result", None), "value", None
        ) is None

        if missing_or_none:
            # compute reliability factor once – used for both True/False values
            c, disabled = reliability_factor()
            # status logic
            if disabled:
                status = "disabled"
            elif (obs_id in measured and getattr(
                getattr(measured[obs_id], "result", None), "value", None
            ) is None) or all(s in consulted for s in sources):
                status = "unavailable"
            else:
                status = "pending"

            for hypo_val in (True, False):
                # compute new posterior
                new_post: Dict[str, float] = {}
                for h, prior in post.items():
                    e = eng.expects(h, obs_id)          # P(obs=True | h)
                    p_true = c * e + (1 - c) * (1 - e)   # probability that measurement would be True
                    p = p_true if hypo_val else (1 - p_true)
                    new_post[h] = prior * p
                new_post = _normalize(new_post)

                new_leader = max(new_post, key=new_post.get)
                leader_before = post[leader_id]
                leader_after = new_post[leader_id]
                flips = new_leader != leader_id

                scenario = {
                    "obs": obs_id,
                    "kind": "pending",
                    "status": status,
                    "value": hypo_val,
                    "sources": sources.copy(),
                    "leader_before": leader_before,
                    "leader_after": leader_after,
                    "new_leader": new_leader,
                    "flips": flips,
                }
                # keep only if leader drops by at least 0.01
                if leader_after < leader_before - 0.01:
                    all_scenarios.append(scenario)

        # --------------------------------------------------------------
        # 2) reversed scenario – measured, try opposite value
        # --------------------------------------------------------------
        elif measured_m is not None:
            # measurement exists and has a concrete boolean value
            m_val = getattr(measured_m.result, "value", None)
            if m_val is not None:
                # opposite value
                opposite = not m_val
                # compute new posterior
                new_post: Dict[str, float] = {}
                for h, prior in post.items():
                    lik_orig = eng.likelihood(h, measured_m)  # uses m.result.value internally
                    lik_alt = eng.likelihood(h, measured_m, value=opposite)
                    # protect division by zero
                    if lik_orig == 0.0:
                        factor = 0.0
                    else:
                        factor = lik_alt / lik_orig
                    new_post[h] = prior * factor
                new_post = _normalize(new_post)

                new_leader = max(new_post, key=new_post.get)
                leader_before = post[leader_id]
                leader_after = new_post[leader_id]
                flips = new_leader != leader_id

                scenario = {
                    "obs": obs_id,
                    "kind": "reversed",
                    "status": "measured",
                    "value": opposite,
                    "sources": sources.copy(),
                    "leader_before": leader_before,
                    "leader_after": leader_after,
                    "new_leader": new_leader,
                    "flips": flips,
                }
                if leader_after < leader_before - 0.01:
                    all_scenarios.append(scenario)

    # ------------------------------------------------------------------
    # keep the *worst* scenario per observation (largest drop)
    # ------------------------------------------------------------------
    worst_by_obs: Dict[str, Dict[str, Any]] = {}
    for sc in all_scenarios:
        obs = sc["obs"]
        drop = sc["leader_before"] - sc["leader_after"]
        prev = worst_by_obs.get(obs)
        if prev is None or drop > (prev["leader_before"] - prev["leader_after"]):
            worst_by_obs[obs] = sc
    candidates = list(worst_by_obs.values())

    # ------------------------------------------------------------------
    # final ordering
    # ------------------------------------------------------------------
    candidates.sort(
        key=lambda s: (
            not s["flips"],                # flips first (True → 0, False → 1)
            s["leader_after"],            # smaller leader_after first
            s["obs"],                     # then by observation id
        )
    )

    selected = candidates[:limit]
    any_flip = any(s["flips"] for s in selected)

    return {
        "leader": leader_id,
        "runner_up": runner_up_id,
        "scenarios": selected,
        "any_flip": any_flip,
    }


# ----------------------------------------------------------------------
# 2.  Evidence cost – rank sources by expected information gain / price
# ----------------------------------------------------------------------


SOURCE_COST: Dict[str, Tuple[int, int]] = {
    "crm": (2, 0),
    "nms": (3, 0),
    "line": (10, 5),
    "city": (120, 10),
    "env": (2, 0),
    "kpi": (3, 0),
    "changes": (5, 0),
    "oss": (3, 0),
    "load": (3, 0),
    "permits": (240, 20),
    "market": (60, 15),
    "billing": (15, 5),
    "sms": (10, 5),
}
DEFAULT_COST: Tuple[int, int] = (30, 10)


def evidence_cost(
    eig: Dict[str, float], available_sources: Set[str]
) -> Dict[str, Any]:
    """
    Rank the expected‑information-gain (eig) sources that are available.

    Returns::
        {
            "options": [ {source, gain, minutes, eur, value}, … ],
            "best_value": <source_id|None>,
            "best_gain":  <source_id|None>
        }
    """
    options: List[Dict[str, Any]] = []

    for src, gain in eig.items():
        if src not in available_sources:
            continue
        minutes, eur = SOURCE_COST.get(src, DEFAULT_COST)
        # value = gain / (1 + eur/10 + minutes/30)
        denom = 1.0 + eur / 10.0 + minutes / 30.0
        value = gain / denom if denom != 0.0 else 0.0
        options.append(
            {
                "source": src,
                "gain": gain,
                "minutes": minutes,
                "eur": eur,
                "value": value,
            }
        )

    options.sort(key=lambda d: (-d["value"], d["source"]))

    best_value = options[0]["source"] if options else None
    # source with maximal raw gain
    best_gain = (
        max(options, key=lambda d: d["gain"])["source"] if options else None
    )

    return {"options": options, "best_value": best_value, "best_gain": best_gain}


# ----------------------------------------------------------------------
# 3.  Act‑or‑verify – cost/benefit decision for a hypothesised fault
# ----------------------------------------------------------------------


FIX_COST: Dict[str, Tuple[int, int]] = {
    "congestion": (2000, 8),
    "card_fault": (600, 4),
    "cpe_firmware": (300, 6),
    "water_ingress": (900, 12),
    "rein_led": (500, 24),
    "commuter_load": (5000, 48),
    "hw_fault": (1500, 8),
    "sw_regression": (200, 2),
    "interference": (800, 48),
    "gps_timing": (700, 24),
    "competitor_price": (3000, 72),
    "tariff_backlash": (4000, 72),
    "network_quality": (5000, 72),
    "false_suspension": (100, 2),
}

HARM_PER_HOUR: Dict[str, float] = {
    "line": 1.0,
    "cell": 80.0,
    "customer": 0.5,
}


VERIFY_EUR = 120
VERIFY_HOURS = 6


def act_or_verify(
    leader: str,
    confidence: float,
    diagnosed: bool,
    affected: float,
    unit: str,
) -> Dict[str, Any]:
    """
    Choose between acting immediately or verifying first.

    Returns a dictionary with the calculated costs and the recommendation.
    """
    if leader not in FIX_COST:
        return {"available": False}

    # clamp probability
    p = max(0.0, min(1.0, confidence))

    fix_eur, fix_hours = FIX_COST[leader]

    harm_per_hour = HARM_PER_HOUR.get(unit, 1.0)
    harm_h = affected * harm_per_hour

    # extra costs (including verification cost, which always occurs)
    extra_act = (1 - p) * (
        fix_eur
        + fix_hours * harm_h
        + VERIFY_EUR
        + VERIFY_HOURS * harm_h
    )
    extra_verify = VERIFY_EUR + VERIFY_HOURS * harm_h

    # recommendation logic
    if not diagnosed:
        recommendation = "verify"
        reason = "not_confirmed"
    else:
        if extra_act < extra_verify:
            recommendation = "act"
            reason = "cheaper"
        else:
            recommendation = "verify"
            reason = "cheaper"

    # break‑even probability: solve (1‑p)*C = V  →  p = 1 - V/C
    C = fix_eur + fix_hours * harm_h + VERIFY_EUR + VERIFY_HOURS * harm_h
    V = VERIFY_EUR + VERIFY_HOURS * harm_h
    if C == 0.0:
        break_even = 1.0
    else:
        break_even = 1.0 - V / C
        break_even = max(0.0, min(1.0, break_even))

    return {
        "available": True,
        "recommendation": recommendation,
        "reason": reason,
        "probability": p,
        "break_even": break_even,
        "extra_act_eur": round(extra_act, 2),
        "extra_verify_eur": round(extra_verify, 2),
        "fix_eur": fix_eur,
        "fix_hours": fix_hours,
        "verify_eur": VERIFY_EUR,
        "verify_hours": VERIFY_HOURS,
        "harm_per_hour": harm_per_hour,
        "affected": affected,
    }
