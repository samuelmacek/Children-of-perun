"""Diagnostic sensitivity: which evidence actually holds the conclusion?

Leave-one-group-out.  Groups come from :mod:`evidence`, so removing one source
event (one alarm, one table) removes its whole correlated cluster instead of a
single observation.  The result says whether the ranking is fragile and which
measurement is doing the work.
"""
from __future__ import annotations

from typing import Any, Iterable

from .evidence import dependency_group

FLIP = "flip"
STABLE = "stable"


def _posterior_without(eng: Any, measured: list[Any]) -> dict[str, float]:
    return eng.posterior(measured)


def analyse(eng: Any, measured: Iterable[Any], leader: str | None = None) -> dict[str, Any]:
    measured = list(measured)
    if not measured:
        return {"leader": leader, "fragile": False, "groups": [], "influential": []}

    base = _posterior_without(eng, measured)
    leader = leader or max(base, key=base.get)
    groups: dict[str, list[Any]] = {}
    for m in measured:
        groups.setdefault(dependency_group(eng, m), []).append(m)

    rows = []
    for name, ms in sorted(groups.items()):
        rest = [m for m in measured if m not in ms]
        if not rest:
            rows.append({"group": name, "effect": "sole_evidence", "leader_without": None,
                         "new_leader": None, "flip": False, "share": round(base[leader], 3),
                         "observations": [m.obs_id for m in ms]})
            continue
        post = _posterior_without(eng, rest)
        new_leader = max(post, key=post.get)
        effect = FLIP if new_leader != leader else STABLE
        drop = base[leader] - post.get(leader, 0.0)
        rows.append({
            "group": name,
            "effect": effect,
            "leader_without": round(post.get(leader, 0.0), 3),
            "new_leader": new_leader if effect == FLIP else None,
            "flip": effect == FLIP,
            "drop": round(drop, 3),
            "observations": [m.obs_id for m in ms],
        })

    influential = sorted(
        (r for r in rows if r["effect"] != STABLE),
        key=lambda r: (-abs(r.get("drop", 0)), r["group"]),
    )
    return {
        "leader": leader,
        "confidence": round(base[leader], 3),
        "fragile": any(r["flip"] for r in rows),
        "groups": rows,
        "influential": influential,
        "summary": _summary(leader, rows),
    }


def _summary(leader: str, rows: list[dict[str, Any]]) -> str:
    flips = [r for r in rows if r["flip"]]
    sole = [r for r in rows if r["effect"] == "sole_evidence"]
    if flips:
        return (f"The conclusion '{leader}' is fragile: removing {flips[0]['group']} "
                f"would make '{flips[0]['new_leader']}' the leader.")
    if sole:
        return f"The conclusion rests on a single evidence group ({sole[0]['group']})."
    return f"The conclusion '{leader}' survives removing any single evidence group."
