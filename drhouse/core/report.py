"""Generate a pure‑facts report from an Investigation."""
from __future__ import annotations

from typing import Any

from .engine import Engine, Investigation
from .status import investigation_status


def evidence_matrix(eng: Engine, inv: Investigation) -> list[dict[str, Any]]:
    """One row per observation, one cell per hypothesis."""
    rows = []
    for o, d in eng.obs_defs.items():
        m = inv.measured.get(o)
        row: dict[str, Any] = {
            "obs": o,
            "question": d["question"],
            "sources": d["sources"],
        }
        if m is None or m.result.value is None:
            row["answer"] = "untested"
            row["evidence"] = m.result.evidence if m else ""
            for h in eng.hyps:
                row[h] = "∅"
        else:
            row["answer"] = "YES" if m.result.value else "NO"
            row["evidence"] = m.result.evidence
            row["confidence"] = round(m.c, 2)
            for h in eng.hyps:
                lik = eng.likelihood(h, m)
                row[h] = "✅" if lik > 0.62 else ("❌" if lik < 0.38 else "·")
        rows.append(row)
    return rows


def build_report(eng: Engine, inv: Investigation) -> dict[str, Any]:
    final = inv.final
    post = final.posterior
    win = inv.verdict
    wh = eng.hyps[win]
    measured = [m for m in inv.measured.values() if m.result.value is not None]

    support, against = [], []
    for m in measured:
        llr = eng.log_lr(win, m, post)
        item = {
            "obs": m.obs_id,
            "question": m.question,
            "answer": "YES" if m.result.value else "NO",
            "evidence": m.result.evidence,
            "llr": round(llr, 2),
            "sources": m.sources,
        }
        (support if llr > 0.1 else against if llr < -0.1 else []).append(item)
    support.sort(key=lambda x: -x["llr"])

    rejected = []
    for h, hd in eng.hyps.items():
        if h == win or h == "unknown":
            continue
        killers = []
        for m in measured:
            lik = eng.likelihood(h, m)
            lik_w = eng.likelihood(win, m)
            if lik < 0.4 and lik_w > lik:
                killers.append(
                    {
                        "question": m.question,
                        "answer": "YES" if m.result.value else "NO",
                        "expected": "YES"
                        if eng.expects(h, m.obs_id) >= 0.5
                        else "NO",
                        "evidence": m.result.evidence,
                    }
                )
        rejected.append(
            {
                "id": h,
                "name": hd["name"],
                "obvious": bool(hd.get("obvious")),
                "prior": hd["prior"],
                "posterior": post[h],
                "peak": max(r.posterior[h] for r in inv.rounds),
                "killers": killers,
            }
        )
    rejected.sort(key=lambda x: (-x["obvious"], -x["peak"]))

    trajectory = [
        {
            "round": r.index,
            "added": r.added_source,
            **{h: round(p, 4) for h, p in r.posterior.items()},
        }
        for r in inv.rounds
    ]
    first_leader = max(inv.rounds[0].posterior, key=inv.rounds[0].posterior.get)

    status_dict = investigation_status(eng, inv)

    from .composite import evaluate as composite_evaluate
    from .evidence import summary as quality_summary
    from .sensitivity import analyse as sensitivity_analyse

    # The engine also evaluates observations while planning the next source;
    # only measurements from consulted sources may appear in the report.
    quality_records = [r for r in eng.evidence_quality() if r["obs"] in inv.measured]
    sensitivity = sensitivity_analyse(eng, measured, win)
    composite = composite_evaluate(eng, measured, inv)

    return {
        **status_dict,
        "case": inv.case.get("title"),
        "verdict": win,
        "verdict_name": wh["name"],
        "confidence": post[win],
        "mechanism": wh["mechanism"],
        "chain": wh["chain"],
        "action": wh["action"],
        "first_impression": first_leader,
        "first_impression_name": eng.hyps[first_leader]["name"],
        "overturned": first_leader != win,
        "support": support,
        "against": against,
        "rejected": rejected,
        "trajectory": trajectory,
        "stop_round": inv.stop_round(),
        "house": inv.final.critique,
        "data_quality": eng.ds.quality,
        "quality": {
            "summary": quality_summary(quality_records),
            "measurements": quality_records,
        },
        "sensitivity": sensitivity,
        "composite": composite,
        "onset": str(eng.ctx.onset) if eng.ctx.onset is not None else None,
        "affected": eng.ctx.affected,
        "windows": len(eng.ctx.windows),
        "early_stopped": getattr(inv, "early_stopped", False),
        # flip_margin and raw_margin are already present in status_dict
    }


def render_text(rep: dict[str, Any], inv: Investigation, eng: Engine) -> str:
    L = []
    L.append(f"CASE: {rep['case']}")
    L.append(
        f"Symptom windows: {rep['windows']}, affected entities: {len(rep['affected'])}, onset: {rep['onset']}"
    )
    L.append("")
    for r in inv.rounds:
        top = sorted(r.posterior.items(), key=lambda x: -x[1])[:3]
        add = (
            f" +{eng.ds.sources[r.added_source].title}"
            if r.added_source
            else " (initial data)"
        )
        L.append(f"Round {r.index}{add}")
        for o in r.new_obs:
            m = inv.measured[o]
            ans = "untested" if m.result.value is None else ("YES" if m.result.value else "NO")
            L.append(f"   ? {m.question}\n     -> {ans} (c={m.c:.2f}) {m.result.evidence}")
        L.append("   ranking: " + ", ".join(f"{eng.hyps[h]['name']} {p:.0%}" for h, p in top))
        L.append(f"   HOUSE: {r.critique['verdict']}")
        for p in r.critique["points"][:4]:
            L.append(f"     - [{p['kind']}] {p['text']}")
        if r.next_source:
            L.append(
                f"   next data: {eng.ds.sources[r.next_source].title} (expected info gain {r.eig[r.next_source]:.2f} bits)"
            )
        L.append("")
    diagnosed = rep["status"] == "DIAGNOSED"
    head = "VERDICT" if diagnosed else ("MULTIPLE - suspected causes" if rep["status"] == "MULTIPLE" else "UNDETERMINED - leading suspect only")
    L.append(f"{head}: {rep['verdict_name']} (score {rep['confidence']:.0%})")
    if rep.get("second_cause"):
        second = rep["second_cause"]
        L.append(f"   possible second cause: {second['name']}")
        for label, key in (("leader", "leader_evidence"), ("second", "second_evidence")):
            L += [f"   + {label}: {item['evidence']}" for item in second[key]]
    if not diagnosed:
        L += [f"   ! {r}" for r in rep["status_reasons"]]
        L += [f"   missing: {m['title']} - {m['why']}" for m in rep["missing_data"]]
    L.append("   chain: " + " -> ".join(rep["chain"]))
    L.append(
        f"   first impression was: {rep['first_impression_name']}"
        + (" - OVERTURNED" if rep["overturned"] else " - confirmed")
    )
    for s in rep["support"][:5]:
        L.append(f"   + {s['evidence']}")
    L.append("WHY NOT:")
    for rj in rep["rejected"][:3]:
        L.append(f"   {rj['name']} (peak {rj['peak']:.0%} -> {rj['posterior']:.1%})")
        for k in rj["killers"][:2]:
            L.append(
                f"      expected {k['expected']} for \"{k['question']}\", got {k['answer']}: {k['evidence']}"
            )
    L.append(f"ACTION: {rep['action']}" if diagnosed else "ACTION: investigate the suspected causes and collect additional evidence.")
    L.append(f"PHASE: {rep.get('phase')} - {rep.get('next_action')}")
    q = rep.get("quality") or {}
    qs = q.get("summary") or {}
    if qs.get("flagged"):
        L.append(f"EVIDENCE QUALITY: {qs['flagged']}/{qs['measurements']} measurements flagged {qs['by_flag']}")
        for rec in q.get("measurements", []):
            if rec["flags"] and "not_measurable" not in rec["flags"]:
                L.append(f"   - {rec['obs']}: {', '.join(rec['flags'])} (factor {rec['factor']})")
    sens = rep.get("sensitivity") or {}
    if sens.get("summary"):
        L.append(f"SENSITIVITY: {sens['summary']}")
    comp = rep.get("composite") or {}
    if comp.get("claimable"):
        L.append(f"COMPOSITE: {comp['reason']}")
    if rep["data_quality"]:
        L.append("DATA QUALITY:")
        L += [f"   - {q}" for q in rep["data_quality"]]
    return "\n".join(L)
