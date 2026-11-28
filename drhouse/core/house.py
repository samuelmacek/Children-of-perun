"""Dr. House: an adversarial critic that attacks the current leading hypothesis.

Rule-based (deterministic, explainable). An optional LLM can rephrase the
critique, but never changes it.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .engine import Engine, Measured

ACCEPT_POSTERIOR = 0.9


def _yn(p: float) -> str:
    return "YES" if p >= 0.5 else "NO"


def critique(
    eng: "Engine", post: dict[str, float], post_u: dict[str, float], measured: list["Measured"],
    available: set[str], eig: dict[str, float],
) -> dict[str, Any]:
    ranked = sorted(post, key=post.get, reverse=True)
    leader, rival = ranked[0], ranked[1]
    lh = eng.hyps[leader]
    points: list[dict[str, str]] = []

    # 1. base-rate bias: is the leader winning only because of its prior?
    u_leader = max(post_u, key=post_u.get)
    if u_leader != leader:
        points.append({
            "kind": "bias",
            "text": f"'{lh['name']}' leads only because it is common (prior {lh['prior']:.0%}). "
                    f"On the evidence alone, '{eng.hyps[u_leader]['name']}' fits better ({post_u[u_leader]:.0%} vs {post_u[leader]:.0%}).",
        })
    if lh.get("obvious") and not measured_support(eng, leader, measured):
        points.append({"kind": "bias", "text": f"'{lh['name']}' is the obvious answer, but no measured fact supports it yet - it is an assumption."})

    # 2. contradictions: facts the leader predicts wrongly
    for m in measured:
        if m.result.value is None:
            continue
        p = eng.expects(leader, m.obs_id)
        if (m.result.value and p < 0.35) or (not m.result.value and p > 0.65):
            points.append({
                "kind": "contradiction",
                "text": f"If it were '{lh['name']}', the answer to \"{m.question}\" should be {_yn(p)}. Data says "
                        f"{'YES' if m.result.value else 'NO'}: {m.result.evidence}",
            })

    # 3. unexplained findings that the rival explains
    for m in measured:
        if m.result.value is None:
            continue
        pl, pr = eng.expects(leader, m.obs_id), eng.expects(rival, m.obs_id)
        fit_l = pl if m.result.value else 1 - pl
        fit_r = pr if m.result.value else 1 - pr
        if fit_r - fit_l > 0.4 and fit_l < 0.5:
            points.append({"kind": "rival", "text": f"'{eng.hyps[rival]['name']}' explains \"{m.question}\" much better than the leader."})

    # 4. untested critical predictions of the leader
    untested = []
    for o, d in eng.obs_defs.items():
        if set(d["sources"]) <= available:
            continue
        p = eng.expects(leader, o)
        others = [eng.expects(h, o) for h in eng.hyps if h != leader]
        if abs(p - sum(others) / len(others)) > 0.3:
            untested.append(o)
            src = ", ".join(eng.ds.sources[s].title for s in d["sources"] if s in eng.ds.sources and s not in available)
            points.append({
                "kind": "untested",
                "text": f"Untested prediction: if '{lh['name']}', then \"{d['question']}\" must be {_yn(p)}. Check: {src}.",
            })

    hard = [p for p in points if p["kind"] in ("contradiction", "bias")]
    accept = post[leader] >= ACCEPT_POSTERIOR and not hard and not untested
    if accept:
        verdict = f"Fine. '{lh['name']}' explains everything we measured and survives every test I threw at it."
    elif untested:
        verdict = "Everybody lies - including the first impression. We are not done until the leader's predictions are tested."
    elif hard:
        verdict = f"'{lh['name']}' does not hold up. Look at the contradictions."
    else:
        verdict = f"Not convinced yet ({post[leader]:.0%}). Need more discriminating data."
    best = max(eig, key=eig.get) if eig else None
    return {
        "leader": leader,
        "rival": rival,
        "points": points,
        "accept": accept,
        "verdict": verdict,
        "ask_next": best,
    }


def measured_support(eng: "Engine", h: str, measured: list["Measured"]) -> bool:
    for m in measured:
        if m.result.value is None:
            continue
        p = eng.expects(h, m.obs_id)
        others = [eng.expects(k, m.obs_id) for k in eng.hyps if k != h]
        avg = sum(others) / len(others)
        fit = p if m.result.value else 1 - p
        fit_o = avg if m.result.value else 1 - avg
        if fit - fit_o > 0.25:
            return True
    return False
