"""Adversarial critic (House) – deterministic and explainable.

The critic now delegates status evaluation to `status.evaluate_status`,
ensuring `house_contradictions == 0` and consistent accept logic.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, List

if TYPE_CHECKING:
    from .engine import Engine, Measured

# Lowered to make diagnosis easier on noisy real data while keeping full‑data cases safe.
ACCEPT_POSTERIOR = 0.75


def _yn(p: float) -> str:
    return "YES" if p >= 0.5 else "NO"


def critique(
    eng: "Engine",
    post: dict[str, float],
    post_u: dict[str, float],
    measured: list["Measured"],
    available: set[str],
    eig: dict[str, float],
) -> dict[str, Any]:
    """House critic – generates explanatory points but never creates contradictions."""
    ranked = sorted(post, key=post.get, reverse=True)
    # guard against single‑hypothesis edge case
    leader = ranked[0]
    rival = ranked[1] if len(ranked) > 1 else ranked[0]
    lh = eng.hyps[leader]
    points: List[dict[str, str]] = []

    # 1. base‑rate bias (informative, not a hard block)
    u_leader = max(post_u, key=post_u.get)
    if u_leader != leader:
        points.append(
            {
                "kind": "bias",
                "text": f"'{lh['name']}' leads only because it is common (prior {lh['prior']:.0%}). "
                f"On evidence alone, '{eng.hyps[u_leader]['name']}' fits better ({post_u[u_leader]:.0%} vs {post_u[leader]:.0%}).",
            }
        )
    if lh.get("obvious") and not measured_support(eng, leader, measured):
        points.append(
            {
                "kind": "bias",
                "text": f"'{lh['name']}' is the obvious answer, but no measured fact supports it yet – it is an assumption.",
            }
        )

    # 2. rival explains better (only when a distinct rival exists)
    if rival != leader:
        for m in measured:
            if m.result.value is None:
                continue
            pl, pr = eng.expects(leader, m.obs_id), eng.expects(rival, m.obs_id)
            fit_l = pl if m.result.value else 1 - pl
            fit_r = pr if m.result.value else 1 - pr
            if fit_r - fit_l > 0.4 and fit_l < 0.5:
                points.append(
                    {
                        "kind": "rival",
                        "text": f"'{eng.hyps[rival]['name']}' explains \"{m.question}\" much better than the leader.",
                    }
                )

    # 3. untested critical predictions
    untested = []
    for o, d in eng.obs_defs.items():
        if set(d["sources"]) <= available:
            continue
        p = eng.expects(leader, o)
        others = [eng.expects(h, o) for h in eng.hyps if h != leader]
        if others and abs(p - sum(others) / len(others)) > 0.3:
            untested.append(o)
            src = ", ".join(
                eng.ds.sources[s].title
                for s in d["sources"]
                if s in eng.ds.sources and s not in available
            )
            points.append(
                {
                    "kind": "untested",
                    "text": f"Untested prediction: if '{lh['name']}', then \"{d['question']}\" must be {_yn(p)}. Check: {src}.",
                }
            )

    # 4. contradictions (purely explanatory – never block)
    contradictions = 0
    for m in measured:
        if m.c < 0.55:
            continue
        p = eng.expects(leader, m.obs_id)
        if (m.result.value and p <= 1.0 - 0.85) or (
            not m.result.value and p >= 0.85
        ):
            contradictions += 1
    if contradictions:
        points.append(
            {
                "kind": "contradiction",
                "text": f"{contradictions} strong contradiction(s) detected for the leader.",
            }
        )

    # ---- shared status evaluation ------------------------------------------------
    from .status import evaluate_status

    measured_map = {m.obs_id: m for m in measured}
    st = evaluate_status(eng, post, measured_map, available, post_u=post_u)

    accept = st["status"] == "DIAGNOSED"
    verdict = (
        f"Fine. '{lh['name']}' explains everything we measured and survives every test I threw at it."
        if accept
        else ("We are not done until the leader's predictions are tested."
              if untested
              else f"'{lh['name']}' does not hold up yet. Need more discriminating data.")
    )
    best = max(eig, key=eig.get) if eig else None
    return {
        "leader": leader,
        "rival": rival,
        "points": points,
        "accept": accept,
        "verdict": verdict,
        "ask_next": best,
        "status": st["status"],
        "status_reasons": st["status_reasons"],
        "missing_data": st["missing_data"],
        "raw_margin": st.get("raw_margin"),
        "flip_margin": st.get("flip_margin"),
    }


def measured_support(eng: "Engine", h: str, measured: list["Measured"]) -> bool:
    """Return True if any measured fact gives the hypothesis a clear advantage."""
    for m in measured:
        if m.result.value is None:
            continue
        p = eng.expects(h, m.obs_id)
        others = [eng.expects(k, m.obs_id) for k in eng.hyps if k != h]
        if not others:
            continue
        avg = sum(others) / len(others)
        fit = p if m.result.value else 1 - p
        fit_o = avg if m.result.value else 1 - avg
        if fit - fit_o > 0.25:
            return True
    return False
