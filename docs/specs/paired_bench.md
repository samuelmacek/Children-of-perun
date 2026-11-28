# Task: write `drhouse/eval/paired_bench.py` (paired anti-bias benchmark)

Each pair = same scenario, same seed, same noise, two worlds with the SAME salient obvious clue:
- `trap`: `make(sc, "hidden", noise, seed)` - the obvious answer is wrong,
- `control`: `make(sc, "obvious", noise, seed)` - the obvious answer is right.
A system that always contradicts the obvious answer fails the controls; a system that always trusts it fails the traps.

## Imports
`from drhouse.data.generator import GENERATORS, make`, `from drhouse.core.engine import Engine`, `from drhouse.core.status import investigation_status`, `from drhouse.core.bias import anchoring_report`; optional `from drhouse.core import llm` for `--llm`.

## Per case (each world of each pair)
Run `eng = Engine(ds); inv = eng.run(); st = investigation_status(eng, inv); a = anchoring_report(eng, inv)`. truth = `ds.truth["cause"]`.
Predictions of these methods:
- `engine`: `inv.verdict`; also `engine_status` = st["status"]; `engine_claim_ok` = status == "DIAGNOSED" and verdict == truth; `engine_claim_wrong` = status == "DIAGNOSED" and verdict != truth.
- `prior_only`: argmax of hypothesis priors (`eng.hyps[h]["prior"]`, excluding "unknown").
- `first_impression`: argmax of `inv.rounds[0].posterior` excluding "unknown".
- `contrarian`: the 2nd-ranked hypothesis of `inv.rounds[0].posterior` (excluding "unknown") - always rejects the first impression.
- `llm` (only with --llm): `drhouse.core.llm.naive_baseline(ds, eng)` (see context llm.py; returns a hypothesis id, "error" or "unparsed" -> treat error/unparsed as NaN, excluded).
Record also a["ads"], a["anchor_risk"], a["evidence_share"].

## Metrics per method (print a table, one row per method)
- `trap_acc` = accuracy on trap worlds, `control_acc` (= obvious-is-true specificity = "anti-contrarian score") on control worlds,
- `balanced` = (trap_acc + control_acc) / 2,
- `pair_both` = share of pairs where BOTH worlds are correct.
For the engine also: claim precision = correct DIAGNOSED / all DIAGNOSED, abstention rate (status != DIAGNOSED), and mean ADS / share of anchor_risk HIGH in trap vs control worlds.

## Run
scenarios = all GENERATORS; seeds 400..(400+--seeds-1), default 10 (held out, never used for tuning); noise levels from --noise (default "0.3,0.6").
Save rows to `data/paired_results.csv`, print the tables, and a final one-line summary like
`engine balanced X % (trap Y %, control Z %) vs prior-only 50 %, contrarian ..., llm ...`.
CLI: `python -m drhouse.eval.paired_bench [--seeds 10] [--noise 0.3,0.6] [--llm]`. Print progress. Must not crash on LLM errors. Runtime without --llm under 3 minutes.
