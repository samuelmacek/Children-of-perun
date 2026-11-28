# Task: write `drhouse/core/abduction.py`  ("House orders a new test": LLM proposes, data decides)

When the engine cannot diagnose (status != "DIAGNOSED") or its verdict is "unknown", ask the PERUN LLM to propose NEW hypotheses that are not in the knowledge base, then let the deterministic engine test them on the same data. The LLM never decides; the Bayesian engine does.

## API to implement
```python
def propose(eng, inv, rep, n: int = 3, model_name: str | None = None) -> list[dict]
def abduce(ds, case: dict | None = None, force: bool = False, n: int = 3) -> dict
```
### propose
- Build a prompt with: `eng.case["title"]`, `eng.ds.meta.get("symptom_summary")`, every MEASURED observation (`inv.measured[o]` with `result.value is not None`): id, question (`eng.obs_defs[o]["question"]`), answer YES/NO, evidence text (`result.evidence`); also the list of UNMEASURED observation ids+questions; and the names of existing hypotheses (all were found insufficient).
- Ask for JSON only: a list of up to n objects `{"id": "short_snake_case", "name": str, "mechanism": str, "chain": [str,...], "action": str, "expects": {obs_id: probability_that_answer_is_YES_if_this_cause_is_true}}`. `expects` must use ONLY existing observation ids (measured or not) and should cover all measured ones. Tell the model: use domain knowledge, do not invent data, a good hypothesis explains the YES answers AND the NO answers, and makes risky predictions on unmeasured observations.
- Call `drhouse.core.llm.chat(...)` (temperature 0.4, max_tokens 4000). Parse the first JSON array in the answer (tolerate ```json fences). Validate: drop unknown obs ids, clip probabilities to [0.02, 0.98], skip items without expects; prefix ids with `llm_`; add `"prior": 0.06`, `"proposed_by": "llm"`. Return the list (possibly empty). Never raise on LLM/parse errors: return [] and keep the error text in a module-level `LAST_ERROR`.
### abduce
1. `from drhouse.core.engine import Engine`, `from drhouse.core.report import build_report`. `eng = Engine(ds, case)` (if case None, Engine finds it), `inv = eng.run()`, `rep = build_report(eng, inv)`.
2. If not force and rep["status"] == "DIAGNOSED" and inv.verdict != "unknown": return `{"triggered": False, "before": summary}`.
3. proposals = propose(...). New case = `copy.deepcopy(eng.case)`; add proposals into `case2["hypotheses"]`. Re-run `eng2 = Engine(ds, case2)`, `inv2 = eng2.run()`, `rep2 = build_report(eng2, inv2)`.
4. For every proposal report: final posterior, and the House-style test result: list of measured observations where the proposal's expectation clearly failed (expects >= 0.65 but answer NO, or <= 0.35 but answer YES) -> "refuted_by", and where it held -> "confirmed_by" (question + evidence text).
5. Return dict: `triggered`, `before` {verdict, verdict_name, status, confidence}, `proposals` (with posterior, confirmed_by, refuted_by), `after` {verdict, verdict_name, status, confidence}, `adopted` (proposal id if `inv2.verdict` is a proposal and its refuted_by is empty, else None), `llm_error` (LAST_ERROR or None).
Summary helper: verdict = inv.verdict, verdict_name = eng.hyps[inv.verdict]["name"], status = rep["status"], confidence = round(inv.final.posterior[inv.verdict], 3).

Module docstring: 4 lines explaining the idea (open-world abduction; LLM proposes, Bayesian engine tests; nothing is adopted unless its own predictions survive the data).
