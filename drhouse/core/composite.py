"""Bounded composite (multi-fault) hypotheses.

It evaluates combinations of two causes and keeps a pair only when the second
cause has its own **distinctive, independent positive evidence** and the pair
covers more of the observed symptoms than the best single explanation.  Extra
complexity never wins on coverage alone.

This module is the single place where a multi-fault suspicion is computed:
:func:`drhouse.core.overlap.residual_overlap` delegates to it.  It is a
conservative heuristic; no joint probability is estimated and no number here is
presented as calibrated.
"""
from __future__ import annotations

from itertools import combinations
from typing import Any, Iterable

from .coverage import critical_unexplained

COMPLEXITY_PENALTY = 0.10  # coverage charged per extra cause (reported, not a gate)
MIN_COVERAGE_GAIN = 0.02   # the pair must explain strictly more than the best single
TOP_K = 3
MAX_CAUSES = 2
RELIABLE = 0.65
STRONG = 0.70
WEAK = 0.35


def _explains(eng: Any, h: str, m: Any) -> bool:
    if m.result.value is None:
        return False
    p = eng.expects(h, m.obs_id)
    return (p if m.result.value else 1.0 - p) >= 0.6


def _severity(eng: Any, obs_id: str) -> float:
    ps = [eng.expects(h, obs_id) for h in eng.hyps if h.lower() != "unknown"]
    if len(ps) < 2:
        return 0.5
    return min(1.0, max(0.1, max(ps) - min(ps)))


def distinctive(eng: Any, measured: list[Any], h: str, other: str) -> list[Any]:
    """Positive evidence that supports ``h`` and argues against ``other``."""
    return [
        m for m in measured
        if m.result.value is True and m.c >= RELIABLE
        and eng.expects(h, m.obs_id) >= STRONG
        and eng.expects(other, m.obs_id) <= WEAK
    ]


def _pairwise_disjoint_sources(items: list[Any]) -> bool:
    # Two distinct observations from distinct sources are required before a
    # second cause is treated as independently supported.
    if len(items) < 2:
        return False
    return any(set(a.sources).isdisjoint(b.sources) for a, b in combinations(items, 2))


def _independent(a: list[Any], b: list[Any]) -> bool:
    if not a or not b:
        return False
    if not (_pairwise_disjoint_sources(a) and _pairwise_disjoint_sources(b)):
        return False
    return any(set(x.sources).isdisjoint(y.sources) for x in a for y in b)


def _coverage(eng: Any, measured: list[Any], causes: tuple[str, ...]) -> float:
    total = explained = 0.0
    for m in measured:
        if m.result.value is None:
            continue
        weight = _severity(eng, m.obs_id)
        total += weight
        if any(_explains(eng, c, m) for c in causes):
            explained += weight
    return explained / total if total else 0.0


def suspicions(
    eng: Any,
    measured: Iterable[Any],
    leader: str,
) -> list[dict[str, Any]]:
    """Possible second causes *relative to the current leader*.

    A row is kept when the rival has at least two distinctive positive
    observations (the leader may have none yet).  Independence, coverage gain
    and ambiguity are reported but not decided here: a weak finding is still a
    suspicion, it simply may not become a status claim.  This is the single
    place where multi-fault support is computed; the legacy status adapter and
    the report both read from it.  Ordering preserves the original
    ``residual_overlap`` contract: strongest rival support first, then ID.
    """
    measured = [m for m in measured if m.result.value is not None]
    known = [h for h in eng.hyps if h.lower() != "unknown"]
    if leader not in known or len(known) < 2:
        return []
    singles = {h: _coverage(eng, measured, (h,)) for h in known}
    rows: list[dict[str, Any]] = []
    for other in known:
        if other == leader:
            continue
        leader_support = distinctive(eng, measured, leader, other)
        other_support = distinctive(eng, measured, other, leader)
        if len(other_support) < 2:
            continue
        causes = (leader, other)
        coverage = _coverage(eng, measured, causes)
        rows.append({
            "causes": list(causes),
            "other": other,
            "coverage": round(coverage, 3),
            "adjusted": round(coverage - COMPLEXITY_PENALTY, 3),
            "coverage_gain": round(coverage - max(singles[leader], singles[other]), 3),
            "independent": _independent(leader_support, other_support),
            "support": {
                h: [
                    {"obs": m.obs_id, "question": m.question, "evidence": m.result.evidence,
                     "sources": list(m.sources), "confidence": round(float(m.c), 3)}
                    for m in items
                ]
                for h, items in ((leader, leader_support), (other, other_support))
            },
        })
    rows.sort(key=lambda s: (-len(s["support"][s["other"]]), s["other"]))
    return rows


def evaluate(
    eng: Any,
    measured: Iterable[Any],
    inv: Any | None = None,
    max_causes: int = MAX_CAUSES,
) -> dict[str, Any]:
    """Evaluate bounded composite hypotheses against the single-cause leader."""
    measured = [m for m in measured if m.result.value is not None]
    if not measured or not getattr(eng, "hyps", None):
        return {"single": None, "best_composite": None, "claimable": False,
                "evaluated": 0, "reason": "No evidence or no hypotheses available."}

    known = [h for h in eng.hyps if h.lower() != "unknown"]
    singles = {h: _coverage(eng, measured, (h,)) for h in known}
    ranked = sorted(known, key=lambda h: -singles[h])
    leader = getattr(inv, "verdict", None) or ranked[0]
    if leader not in known:
        leader = ranked[0]
    single = {
        "cause": leader,
        "name": eng.hyps[leader].get("name", leader),
        "coverage": round(singles.get(leader, 0.0), 3),
    }
    if max_causes < 2:
        return {"single": single, "best_composite": None, "claimable": False,
                "evaluated": 0, "unexplained": critical_unexplained(eng, measured),
                "reason": "Composite causes are disabled."}

    candidates = [
        row for row in suspicions(eng, measured, leader)
        if len(row["support"][row["other"]]) >= 2
        and len(row["support"][leader]) >= 2
        and row["independent"]
        and row["coverage_gain"] >= MIN_COVERAGE_GAIN
    ]
    candidates.sort(key=lambda s: (-s["coverage"], -s["coverage_gain"], s["causes"]))
    best = candidates[0] if candidates else None
    ambiguous = len({tuple(sorted(c["causes"])) for c in candidates}) > 1
    critical = critical_unexplained(eng, measured)
    claimable = bool(best and not ambiguous and not critical)
    return {
        "single": single,
        "best_composite": best,
        "claimable": claimable,
        "ambiguous": ambiguous,
        "evaluated": len(candidates),
        "unexplained": critical,
        "reason": _reason(single, best, claimable, ambiguous),
    }


def _reason(
    single: dict[str, Any] | None,
    best: dict[str, Any] | None,
    ok: bool,
    ambiguous: bool,
) -> str:
    if single is None:
        return "No single cause is available."
    if best is None:
        return ("No second cause brings independent positive evidence and extra coverage; "
                "one cause is retained.")
    pair = " + ".join(best["causes"])
    if ambiguous:
        return (f"Several pairs ({pair}, ...) fit the evidence; none is singled out, "
                "so the pair is not claimed.")
    if not ok:
        return ("Two causes explain more, but observed symptoms remain unexplained by the "
                "knowledge base; one cause is retained.")
    return (f"Two causes ({pair}) explain {best['coverage']:.0%} of the weighted evidence "
            f"with independent positive evidence on both sides; the pair is suspected, not confirmed.")
