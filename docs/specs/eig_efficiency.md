# Task: write `drhouse/eval/eig_efficiency.py`

Measure whether choosing the next data source by expected information gain (EIG) reaches the true root cause with FEWER data sources than other orderings. Do not modify the engine; only monkeypatch inside this module.

## Engine facts (see context `engine.py`)
- `Engine(ds)` (synthetic) or `Engine(ds, kb)` (real). `inv = eng.run()` returns `Investigation` with `inv.rounds`: each `Round` has `.index`, `.sources` (sorted list of sources available in that round), `.posterior` (dict hypothesis -> prob).
- In `Engine.run`, after each round the next source is `max(eig, key=eig.get)` where `eig[s] = self.expected_info_gain(post, measured, cand, s)`. So the ORDER of sources is controlled by the method `expected_info_gain(self, current, measured, new_obs, source)`.
- Ordering strategies (implement as a context manager / function that patches `Engine.expected_info_gain` on the instance via `types.MethodType` before `run()`):
  - `eig`: unchanged (default engine).
  - `random`: return `rng.random()` (seeded per case+repeat) so the next source is uniformly random.
  - `fixed`: return `-order.index(source)` where `order` = the source names in the order of `ds.sources` (dict insertion order), i.e. a fixed "checklist" order.
- Synthetic data: `from drhouse.data.generator import GENERATORS, make`; `ds = make(scenario, mode, noise, seed)`; ground truth `ds.truth["cause"]` (a hypothesis id).

## Metric per case and strategy
- `rounds_to_truth`: the smallest round index r such that the leader `max(posterior)` equals the truth in round r AND in every later round. If never, use `len(rounds)` (= failure).
- `sources_to_truth`: `len(inv.rounds[r].sources)` for that r (or total sources + 1 on failure).
- `solved`: leader of the final round == truth.

## Run
- scenarios: all in `GENERATORS`; modes `hidden` and `obvious`; noise 0.3; seeds 300..309 (held out, never used for tuning).
- strategies: eig (1 run), fixed (1 run), random (5 repeats per case, average).
- Save rows to `data/eig_efficiency.csv` (columns: scenario, mode, seed, strategy, rounds_to_truth, sources_to_truth, solved, n_sources_total).
- Print a table: mean `sources_to_truth` and `solved` rate per strategy, overall and for mode=hidden only; plus "% of cases where eig needs fewer sources than random (mean over repeats)".
- CLI: `python -m drhouse.eval.eig_efficiency [--seeds 10]`. Must run in < 3 minutes. Module docstring explains the metric in 3 lines.
