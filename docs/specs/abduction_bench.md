# Task: write `drhouse/eval/abduction_bench.py`

Benchmark for `drhouse/core/abduction.py` (context): can the system recover a root cause that is MISSING from the knowledge base?

## Cases
- `from drhouse.data.generator import GENERATORS, make`; `from drhouse.core.engine import find_case`; `from drhouse.core import abduction, llm`.
- scenarios = all GENERATORS; seeds = 300..(300+--seeds-1) (default 3); noise 0.3.
- **ablation**: mode "hidden": `ds = make(sc, "hidden", 0.3, seed)`; `truth = ds.truth["cause"]`; `case = deepcopy(find_case(ds.case))`; `removed = case["hypotheses"].pop(truth)`; `res = abduction.abduce(ds, case)`.
- **control**: same seeds, KB intact, mode "hidden" and "obvious": `res = abduction.abduce(ds)` (no force). Records whether abduction was triggered and whether the final verdict is still the truth (an LLM proposal must not displace a correct diagnosis).

## Judging (ablation only)
If `res["adopted"]` is not None, ask PERUN via `llm.chat` (temperature 0) whether the adopted proposal (name + mechanism) describes the SAME root cause as the removed hypothesis (name + mechanism). Answer must be JSON {"same": true|false, "why": "..."}; parse robustly; on failure treat as false. Also judge the best proposal by posterior even if not adopted (field `best_same`).

## Output
Rows -> `data/abduction_results.csv` with: kind (ablation/control), scenario, mode, seed, truth, triggered, before_verdict, before_status, after_verdict, after_status, adopted, adopted_name, same (ablation), best_same, final_correct (control: after verdict == truth, or before verdict == truth if not triggered), n_proposals, llm_error.
Print:
- ablation: recovered rate = mean(same), "honest abstention" rate = share where nothing adopted AND after_status != "DIAGNOSED", wrong-claim rate = share where status DIAGNOSED with a wrong (not same) cause.
- control: trigger rate, final_correct rate.
CLI `python -m drhouse.eval.abduction_bench [--seeds 3]`. Print progress per case. Never crash on LLM errors.
