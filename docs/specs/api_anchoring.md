# Task (Codex): expose Anchoring Meter + abduction in the web API (backend only)

Branch `ui/api-anchoring` (already checked out). Edit ONLY: `web/api.py`, `web/server.py`, `web/sk.py` (only to ADD translations), new `tests/test_api_anchoring.py`. Do NOT touch `web/static/*` (Patrik owns the frontend and is editing it), nor `drhouse/core/*`. Do not commit.

## 1. `anchoring` in the investigate response
In `web/api.py` `investigate(...)` there is `full = eng.run()` and a truncated `inv` for the current step. Add `result['report']['anchoring']` (inside the existing `report` dict that is returned) computed with `drhouse.core.bias.anchoring_report(eng, inv)` for the CURRENT step's investigation `inv`. Translate for the Slovak UI:
- hypothesis ids -> names via `sk.NAMES` (fallback to engine name),
- `why_changed[*].question` -> `sk.QUESTIONS[obs]` when available, `evidence` -> `sk.evidence(obs, measured)` when available (same pattern already used for `second_cause` in this file),
- `headline` -> Slovak sentences built from the numbers (do not machine-translate the English text): e.g. `first_impression`: "Prvý dojem: <name> (<p> %)", `final_verdict`: "Záver: <name> (<p> %)", `why`: "<k> rozhodujúce zistenia vyvrátili prvý dojem" / "Prvý dojem obstál vo všetkých rozhodujúcich testoch", `bias_warning`: "Prvý dojem stál najmä na tom, že je táto príčina bežná" (HIGH), "Prvý dojem vyvrátili dôkazy" (MEDIUM), "" (LOW).
- keep numeric fields: ads, anchor_risk, evidence_share, first_prior_share, ledger (prior/evidence_multiplier/first/posterior + translated names; support/against questions translated when possible).
- Before the first step (step < 0 / no measured data) return `anchoring: null`.
Must be JSON-safe (`allow_nan=False` in server): replace NaN/inf with null.

## 2. `/api/abduce` endpoint (open-world: "House orders a new test")
`GET /api/abduce?situation=<id>[&remove=<hypothesis_id>]` in `web/server.py`, implemented in `web/api.py` as `abduce_situation(identifier, remove=None)`:
- build the same dataset as `investigate_situation` (case/seed/variant/noise from SITUATIONS / `dataset(...)`),
- `case = copy.deepcopy(find_case(ds.case))`; if `remove` is given (demo: delete the true cause from the knowledge base), `case["hypotheses"].pop(remove)` (400 if unknown id),
- `res = drhouse.core.abduction.abduce(ds, case, force=False)`; if PERUN is unavailable abduce still returns safely,
- return JSON: `triggered`, `before` {verdict_name (sk), status, confidence}, `after` {...}, `adopted`, `proposals`: [{name, posterior, confirmed_by: [question/evidence texts, translated where possible], refuted_by: [...]}], `llm_error`. Cache results per (situation, remove) with lru_cache (LLM calls are slow).
- Look at `SITUATIONS` in api.py: if there is already a situation that models an unknown cause (e.g. situation type 'unknown'), mention it in your report.

## 3. Tests `tests/test_api_anchoring.py`
- investigate response for a trap situation at the last step contains `report.anchoring` with `anchor_risk` in {HIGH, MEDIUM} and Slovak `headline`; a control (obvious) situation has LOW; step before first -> null; `json.dumps(..., allow_nan=False)` works.
- `/api/abduce` logic: monkeypatch `drhouse.core.abduction.chat` to return a fixed JSON proposal (see tests/test_abduction.py for a GOOD proposal) and check `adopted` and translated output; unknown `remove` id -> ValueError.
Run all web tests with `PYTHONUTF8=1` and the venv packages; report results and the exact new JSON keys (example output for one situation).
