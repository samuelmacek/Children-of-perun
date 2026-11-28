"""Open‑world abduction.

When the Bayesian engine cannot reach a diagnosis (status != "DIAGNOSED") or
its verdict is “unknown”, we ask the PERUN LLM to suggest new hypotheses that
are not present in the knowledge base.  The deterministic engine then tests
those proposals on the same data; only a hypothesis whose predictions survive
the observations can be adopted.
"""

from __future__ import annotations

import copy
import json
import re
from typing import Any, List

from .engine import Engine
from .llm import chat
from .report import build_report

# module‑level error capture
LAST_ERROR: str | None = None


def _clip(p: float) -> float:
    """Clip probability to the engine’s allowed interval."""
    return max(0.02, min(0.98, p))


def propose(
    eng: Engine,
    inv: Any,
    rep: dict[str, Any],
    n: int = 3,
    model_name: str | None = None,
) -> List[dict]:
    """Ask the LLM for up to *n* new hypotheses.

    The function never raises – on any error it returns an empty list and stores
    the error text in ``LAST_ERROR``.
    """
    global LAST_ERROR
    try:
        # ----- collect data for the prompt ---------------------------------
        title = eng.case.get("title", "")
        symptom_summary = eng.ds.meta.get("symptom_summary", "")

        measured_lines = []
        for oid, m in inv.measured.items():
            if m.result.value is None:
                continue
            answer = "YES" if bool(m.result.value) else "NO"
            q = eng.obs_defs[oid]["question"]
            ev = m.result.evidence or ""
            measured_lines.append(f"- {oid}: {q}\n  Answer: {answer}\n  Evidence: {ev}")

        measured_section = "\n".join(measured_lines) or "None"

        unmeasured_ids = [
            oid
            for oid in eng.obs_defs
            if oid not in inv.measured or inv.measured[oid].result.value is None
        ]
        unmeasured_lines = [
            f"- {oid}: {eng.obs_defs[oid]['question']}" for oid in unmeasured_ids
        ]
        unmeasured_section = "\n".join(unmeasured_lines) or "None"

        existing_hyps = [
            f"{hid}: {h['name']}" for hid, h in eng.hyps.items()
        ]
        existing_section = "\n".join(existing_hyps) or "None"

        # ----- build the prompt --------------------------------------------
        prompt = f"""Problem title: {title}
Symptom summary: {symptom_summary}

Measured observations (with answers and evidence):
{measured_section}

Unmeasured observations (ids and questions):
{unmeasured_section}

Existing hypotheses that were insufficient:
{existing_section}

Propose up to {n} new hypotheses that are NOT in the knowledge base. For each hypothesis output a JSON object with the following fields:
- id: short_snake_case identifier (will be prefixed automatically)
- name: short human readable name
- mechanism: brief description of the causal mechanism
- chain: list of strings describing the causal chain
- action: recommended action
- expects: mapping from observation id to probability that the answer is YES if this cause is true (use ONLY the observation ids listed above; must include all measured observations)

Return a JSON array only (no extra text). Do not invent data; base expectations on the measured answers (YES/NO) and make risky predictions on unmeasured observations. Use probabilities between 0.02 and 0.98."""
        # ----- call the LLM -------------------------------------------------
        raw_out = chat(
            [{"role": "user", "content": prompt}],
            max_tokens=4000,
            temperature=0.4,
            model_name=model_name,
        )

        # ----- extract the first JSON array ---------------------------------
        # decode the first complete JSON array (robust to text after it and to nested lists)
        start = raw_out.find("[")
        if start < 0:
            raise ValueError("No JSON array found in LLM response")
        raw_list, _ = json.JSONDecoder().raw_decode(raw_out[start:])

        proposals: List[dict] = []
        for item in raw_list[:n]:
            if not isinstance(item, dict):
                continue
            expects = item.get("expects", {})
            # keep only known observation ids
            expects = {
                oid: _clip(float(p))
                for oid, p in expects.items()
                if oid in eng.obs_defs
            }
            if not expects:
                continue
            item["expects"] = expects
            raw_id = re.sub(r"\W+", "_", str(item.get("id") or "")).strip("_") or f"auto_{len(proposals)}"
            new_id = f"llm_{raw_id}"
            while new_id in eng.hyps or any(p["id"] == new_id for p in proposals):  # unique, never shadow KB ids
                new_id += "_x"
            item["id"] = new_id
            item["prior"] = 0.06
            item["proposed_by"] = "llm"
            proposals.append(item)

        LAST_ERROR = None
        return proposals
    except Exception as exc:  # pragma: no cover – defensive
        LAST_ERROR = str(exc)
        return []


def _summary(eng: Engine, inv: Any, rep: dict[str, Any]) -> dict:
    """Compact summary used for ``before`` / ``after`` sections."""
    verdict = inv.verdict
    name = eng.hyps.get(verdict, {}).get("name", "")
    status = rep.get("status", "")
    confidence = round(inv.final.posterior.get(verdict, 0.0), 3)
    return {
        "verdict": verdict,
        "verdict_name": name,
        "status": status,
        "confidence": confidence,
    }


def abduce(ds: Any, case: dict | None = None, force: bool = False, n: int = 3) -> dict:
    """Run open‑world abduction.

    Returns a dictionary with keys:
    ``triggered``, ``before``, ``proposals``, ``after``, ``adopted``,
    ``llm_error``.
    """
    global LAST_ERROR

    # ----- initial run ----------------------------------------------------
    eng = Engine(ds, case)
    inv = eng.run()
    rep = build_report(eng, inv)

    # ----- early exit if diagnosis already solid -------------------------
    if not force and rep.get("status") == "DIAGNOSED" and inv.verdict != "unknown":
        return {
            "triggered": False,
            "before": _summary(eng, inv, rep),
        }

    # ----- ask LLM for new hypotheses ------------------------------------
    proposals = propose(eng, inv, rep, n=n)

    # ----- build a new case with the proposals ----------------------------
    case2 = copy.deepcopy(eng.case)
    case2.setdefault("hypotheses", {})
    for p in proposals:
        case2["hypotheses"][p["id"]] = {
            "name": p.get("name", ""),
            "mechanism": p.get("mechanism", ""),
            "chain": p.get("chain", []),
            "action": p.get("action", ""),
            "expects": p.get("expects", {}),
            "prior": p.get("prior", 0.06),
            "proposed_by": p.get("proposed_by", "llm"),
        }

    # ----- re‑run the engine with the extended knowledge base -------------
    eng2 = Engine(ds, case2)
    inv2 = eng2.run()
    rep2 = build_report(eng2, inv2)

    # ----- analyse each proposal -----------------------------------------
    proposal_out = []
    for p in proposals:
        pid = p["id"]
        posterior = round(inv2.final.posterior.get(pid, 0.0), 3)

        confirmed = []
        refuted = []
        for oid, m in inv.measured.items():
            if m.result.value is None:
                continue
            answer_bool = bool(m.result.value)
            answer_str = "YES" if answer_bool else "NO"
            exp = p["expects"].get(oid)
            if exp is None:
                continue
            # failure criteria
            if exp >= 0.65 and not answer_bool:
                refuted.append(
                    {"question": m.question, "answer": answer_str, "evidence": m.result.evidence}
                )
            elif exp <= 0.35 and answer_bool:
                refuted.append(
                    {"question": m.question, "answer": answer_str, "evidence": m.result.evidence}
                )
            # success criteria
            elif (exp >= 0.65 and answer_bool) or (exp <= 0.35 and not answer_bool):
                confirmed.append(
                    {"question": m.question, "answer": answer_str, "evidence": m.result.evidence}
                )
        proposal_out.append(
            {
                "id": pid,
                "name": p.get("name", ""),
                "posterior": posterior,
                "confirmed_by": confirmed,
                "refuted_by": refuted,
            }
        )

    # ----- final summary --------------------------------------------------
    after = _summary(eng2, inv2, rep2)

    # ----- adoption logic -------------------------------------------------
    adopted = None
    proposal_ids = {p["id"] for p in proposals}
    if inv2.verdict in proposal_ids:
        for po in proposal_out:
            if po["id"] == inv2.verdict and not po["refuted_by"]:
                adopted = po["id"]
                break
        if adopted is None:
            # a proposal whose own predictions failed may lead, but must never be claimed as diagnosed
            after = {**after, "status": "UNDETERMINED"}

    return {
        "triggered": True,
        "before": _summary(eng, inv, rep),
        "proposals": proposal_out,
        "after": after,
        "adopted": adopted,
        "llm_error": LAST_ERROR,
    }
