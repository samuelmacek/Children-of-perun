# Task: write `drhouse/core/bias.py` ("Anchoring Meter" + prior/evidence ledger)

Pure, deterministic function over a finished investigation. No LLM. No changes to other files.

```python
def anchoring_report(eng, inv, top: int = 3) -> dict
```
Engine facts (see context engine.py): `eng.hyps[h]["prior"]` (raw prior, not normalized), `eng.hyps[h]["name"]`, optional `eng.hyps[h]["obvious"]`; `eng.likelihood(h, m)` = P(measured value | h) for a `Measured` m; `inv.measured` dict obs_id -> Measured (`m.result.value` None = untested, `m.question`, `m.result.evidence`, `m.obs_id`); `inv.rounds[i].posterior` dict; `inv.rounds[0]` = after the initial data only; `inv.final.posterior`; `inv.verdict` = final leader. Ignore hypothesis id "unknown" in rankings but keep it in normalisation.

Compute (natural logs):
- `prior_norm[h] = prior[h] / sum(prior)`.
- `prior_leader` = argmax prior_norm (what you'd guess before any data); `first_impression` = argmax of `inv.rounds[0].posterior`; `final` = inv.verdict.
- For each hypothesis h: `log_evidence[h] = sum(log(eng.likelihood(h, m)) for measured m with value not None)`; `evidence_multiplier[h] = exp(log_evidence[h] - mean_h log_evidence)` (how much evidence pushed h up/down relative to the average hypothesis).
- Evidence dominance for the final leader vs its strongest rival r (2nd by final posterior): `prior_part = log(prior_norm[final]/prior_norm[r])`, `evidence_part = log_evidence[final] - log_evidence[r]`; `evidence_share = |evidence_part| / (|evidence_part| + |prior_part| + 1e-9)` (0..1; share of the final decision that came from data rather than base rate).
- Same for the first impression vs the final leader at round 0: `first_prior_share` = share of the first impression's lead at round 0 that came from the prior (use only observations measured in round 0, i.e. `inv.rounds[0].new_obs`).
- `ads` (Anchoring Displacement Score, percentage points) = `100 * (inv.rounds[0].posterior[first_impression] - inv.final.posterior[first_impression])`.
- `anchor_risk`: "HIGH" if first_impression != final and first_prior_share >= 0.5; "MEDIUM" if first_impression != final; "LOW" otherwise.
- `why_changed`: up to 3 measured observations with the largest `log(likelihood(final, m)) - log(likelihood(first_impression, m))`, each `{obs, question, answer: "YES"/"NO", evidence, weight: round(value, 2)}` (empty if first_impression == final).
- `ledger`: for the `top` hypotheses by final posterior (excluding "unknown"): `{id, name, obvious: bool, prior: round(100*prior_norm,1), evidence_multiplier: round(x, 2), first: round(100*round0 posterior,1), posterior: round(100*final posterior,1), support: [question of up to 2 obs with log LR vs mean > 0.2], against: [question of up to 2 obs with log LR vs mean < -0.2]}`.
- `headline`: dict with Slovak-free English strings:
  - `first_impression`: f"{name} ({p:.0f} %)" using round-0 posterior,
  - `final_verdict`: f"{name} ({p:.0f} %)" using final posterior,
  - `why`: f"{k} discriminating observations contradicted the initial anchor" if changed else "The first impression survived every discriminating test",
  - `bias_warning`: "Initial leader was driven mainly by prior/base rate" if anchor_risk == "HIGH" else ("" if LOW else "Initial leader was overturned by evidence").
Return dict with keys: prior_leader, first_impression, final, changed (bool), ads, anchor_risk, evidence_share, first_prior_share, why_changed, ledger, headline. All floats rounded (3 decimals for shares). Must never raise for any valid investigation (guard divisions/logs: clip likelihoods to >= 1e-12; if only "unknown" hypotheses, return empty ledger).
Module docstring (5 lines): what the Anchoring Meter shows and that it is an interpretable UI metric, not a new statistical theory.
