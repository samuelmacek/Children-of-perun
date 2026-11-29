"""Anchoring Meter.

Shows how much the initial hypothesis guess (anchor) was driven by priors
versus evidence, and provides an interpretable ledger of the top
hypotheses.  The metric is a UI aid, not a new statistical theory.
"""

from __future__ import annotations

import math
from typing import List, Dict, Any

from .evidence import aggregate_log_likelihood

def anchoring_report(eng, inv, top: int = 3) -> dict:
    """Generate an anchoring‑meter report for a finished investigation.

    Parameters
    ----------
    eng : Engine
        The differential‑diagnosis engine (provides priors, likelihoods, etc.).
    inv : Investigation
        The completed investigation (contains measured observations and posteriors).
    top : int, optional
        Number of top hypotheses to include in the ledger (default 3).

    Returns
    -------
    dict
        Structured report as described in the task specification.
    """
    # ------------------------------------------------------------------ priors
    raw_priors: Dict[str, float] = {h: eng.hyps[h].get("prior", 0.0) for h in eng.hyps}
    prior_sum = sum(raw_priors.values()) or 1.0
    prior_norm = {h: raw_priors[h] / prior_sum for h in raw_priors}

    # ------------------------------------------------------------------ leaders
    def argmax_excluding_unknown(d: Dict[str, float]) -> str:
        candidates = {k: v for k, v in d.items() if k != "unknown"}
        return max(candidates, key=candidates.get) if candidates else "unknown"

    prior_leader = argmax_excluding_unknown(prior_norm)
    first_impression = argmax_excluding_unknown(inv.rounds[0].posterior)
    final = inv.verdict
    changed = first_impression != final

    # ------------------------------------------------------------------ evidence logs
    measured_all: List[Any] = [
        m for m in inv.measured.values() if m.result.value is not None
    ]

    def log_likelihood(h: str, m) -> float:
        lik = eng.likelihood(h, m)
        lik = max(lik, 1e-12)
        return math.log(lik)

    log_evidence: Dict[str, float] = {}
    for h in eng.hyps:
        # same correlated-evidence tempering as the posterior, so both numbers agree
        log_evidence[h] = (aggregate_log_likelihood(eng, h, measured_all) if eng.temper
                           else sum(log_likelihood(h, m) for m in measured_all))

    # evidence multiplier
    mean_log_evidence = (
        sum(log_evidence.values()) / len(log_evidence) if log_evidence else 0.0
    )
    evidence_multiplier = {
        h: math.exp(max(-50.0, min(50.0, log_evidence[h] - mean_log_evidence))) for h in log_evidence
    }

    # ------------------------------------------------------------------ evidence share (final vs runner‑up)
    final_post = inv.final.posterior
    sorted_final = sorted(
        [(h, p) for h, p in final_post.items() if h not in ("unknown", final)],
        key=lambda x: x[1],
        reverse=True,
    )
    if sorted_final:  # strongest known rival of the final verdict (verdict itself excluded)
        r = sorted_final[0][0]
        prior_part = math.log(prior_norm.get(final, 1e-12) / prior_norm.get(r, 1e-12))
        evidence_part = log_evidence.get(final, 0.0) - log_evidence.get(r, 0.0)
        evidence_share = abs(evidence_part) / (
            abs(evidence_part) + abs(prior_part) + 1e-9
        )
    else:
        evidence_share = 0.0

    # ------------------------------------------------------------------ first‑prior‑share (round 0 only)
    round0_obs_ids = set(inv.rounds[0].new_obs)
    round0_measured = [
        m for oid, m in inv.measured.items() if oid in round0_obs_ids and m.result.value is not None
    ]

    log_evidence0: Dict[str, float] = {}
    for h in eng.hyps:
        log_evidence0[h] = (aggregate_log_likelihood(eng, h, round0_measured) if eng.temper
                            else sum(log_likelihood(h, m) for m in round0_measured))

    if final != first_impression:
        prior_part0 = math.log(
            prior_norm.get(first_impression, 1e-12) / prior_norm.get(final, 1e-12)
        )
        evidence_part0 = (
            log_evidence0.get(first_impression, 0.0) - log_evidence0.get(final, 0.0)
        )
        first_prior_share = abs(prior_part0) / (
            abs(prior_part0) + abs(evidence_part0) + 1e-9
        )
    else:
        first_prior_share = 0.0

    # ------------------------------------------------------------------ ADS
    ads = 100.0 * (
        inv.rounds[0].posterior.get(first_impression, 0.0)
        - inv.final.posterior.get(first_impression, 0.0)
    )

    # ------------------------------------------------------------------ anchor risk
    if changed and first_prior_share >= 0.5:
        anchor_risk = "HIGH"
    elif changed:
        anchor_risk = "MEDIUM"
    else:
        anchor_risk = "LOW"

    # ------------------------------------------------------------------ why_changed
    why_changed: List[Dict[str, Any]] = []
    if changed:
        diffs = []
        for m in measured_all:
            diff = log_likelihood(final, m) - log_likelihood(first_impression, m)
            diffs.append((diff, m))
        diffs.sort(key=lambda x: x[0], reverse=True)
        for diff, m in diffs[:3]:
            why_changed.append(
                {
                    "obs": m.obs_id,
                    "question": m.question,
                    "answer": "YES" if m.result.value else "NO",
                    "evidence": m.result.evidence,
                    "weight": round(diff, 2),
                }
            )

    # ------------------------------------------------------------------ ledger
    ledger: List[Dict[str, Any]] = []
    # top hypotheses by final posterior (exclude unknown)
    top_hyps = [
        h for h, _ in sorted(
            [(h, p) for h, p in final_post.items() if h not in ("unknown", final)],
            key=lambda x: x[1],
            reverse=True,
        )[:top]
    ]

    # pre‑compute per‑observation log‑likelihoods and mean logs
    obs_log_by_h: Dict[str, Dict[str, float]] = {}
    for m in measured_all:
        obs_log_by_h[m.obs_id] = {}
        for h in eng.hyps:
            obs_log_by_h[m.obs_id][h] = log_likelihood(h, m)

    mean_log_by_obs = {
        oid: sum(logs.values()) / len(logs) if logs else 0.0
        for oid, logs in obs_log_by_h.items()
    }

    for h in top_hyps:
        # support / against observations
        support_q: List[str] = []
        against_q: List[str] = []
        for oid, m in inv.measured.items():
            if m.result.value is None:
                continue
            log_h = obs_log_by_h.get(oid, {}).get(h, 0.0)
            mean_log = mean_log_by_obs.get(oid, 0.0)
            diff = log_h - mean_log
            if diff > 0.2 and len(support_q) < 2:
                support_q.append(m.question)
            elif diff < -0.2 and len(against_q) < 2:
                against_q.append(m.question)

        ledger.append(
            {
                "id": h,
                "name": eng.hyps[h].get("name", ""),
                "obvious": bool(eng.hyps[h].get("obvious", False)),
                "prior": round(100.0 * prior_norm.get(h, 0.0), 1),
                "evidence_multiplier": round(evidence_multiplier.get(h, 1.0), 2),
                "first": round(100.0 * inv.rounds[0].posterior.get(h, 0.0), 1),
                "posterior": round(100.0 * final_post.get(h, 0.0), 1),
                "support": support_q,
                "against": against_q,
            }
        )

    # ------------------------------------------------------------------ headline
    first_name = eng.hyps.get(first_impression, {}).get("name", "")
    final_name = eng.hyps.get(final, {}).get("name", "")
    headline = {
        "first_impression": f"{first_name} ({round(100.0 * inv.rounds[0].posterior.get(first_impression,0.0)):.0f} %)",
        "final_verdict": f"{final_name} ({round(100.0 * final_post.get(final,0.0)):.0f} %)",
        "why": (
            f"{len(why_changed)} discriminating observations contradicted the initial anchor"
            if changed
            else "The first impression stayed in the lead; that alone does not confirm it"
        ),
        "bias_warning": (
            "Initial leader was driven mainly by prior/base rate"
            if anchor_risk == "HIGH"
            else ("Initial leader was overturned by evidence" if anchor_risk == "MEDIUM" else "")
        ),
    }

    # ------------------------------------------------------------------ assemble result
    return {
        "prior_leader": prior_leader,
        "first_impression": first_impression,
        "final": final,
        "changed": changed,
        "ads": round(ads, 3),
        "anchor_risk": anchor_risk,
        "evidence_share": round(evidence_share, 3),
        "first_prior_share": round(first_prior_share, 3),
        "why_changed": why_changed,
        "ledger": ledger,
        "headline": headline,
    }
