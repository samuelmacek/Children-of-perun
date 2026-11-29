"""Do the results depend on hand-tuned knowledge-base numbers or on clean data?

    python scripts/measure_robustness.py

Nothing in drhouse/ is changed or tuned. Fresh seeds, both simulated network types,
hidden and obvious cause. Two kinds of damage:
  kb    - every prior and every expectation is randomly shifted before diagnosing
  loss  - a random share of rows is removed from every data table (inventory kept)
Limits: the data still come from the team's own generator.
"""
import sys
from copy import copy, deepcopy
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from drhouse.core.engine import Engine, find_case  # noqa: E402
from drhouse.core.report import build_report  # noqa: E402
from drhouse.data.generator import make  # noqa: E402

NETWORKS, MODES, SEEDS = ('hero_dsl', 'cell_gps'), ('hidden', 'obvious'), range(20_000, 20_025)


def shake_kb(case, d, rng):
    case = deepcopy(case)
    hyps = case['hypotheses']
    for hyp in hyps.values():
        hyp['prior'] = hyp['prior'] * float(np.exp(rng.normal(0, 2 * d)))
        hyp['expects'] = {k: float(np.clip(v + rng.uniform(-d, d), 0.02, 0.98)) for k, v in hyp.get('expects', {}).items()}
    total = sum(h['prior'] for h in hyps.values())
    for hyp in hyps.values():
        hyp['prior'] /= total
    return case


def lose_rows(ds, case, share, rng):
    ds = copy(ds)
    keep = case.get('inventory', {}).get('table')
    ds.tables = {name: (t if name == keep else t[rng.random(len(t)) >= share].reset_index(drop=True))
                 for name, t in ds.tables.items()}
    return ds


def run(kind, level):
    n = ok = wrong = unsure = first_ok = errors = 0
    for network in NETWORKS:
        for mode in MODES:
            for seed in SEEDS:
                rng = np.random.default_rng([seed, int(level * 100), len(network), len(mode)])
                ds = make(network, mode=mode, seed=seed, noise=0.3)
                truth = ds.truth['cause']
                case = find_case(ds.case)
                if kind == 'loss':
                    ds = lose_rows(ds, case, level, rng)
                if kind == 'kb':
                    case = shake_kb(case, level, rng)
                n += 1
                try:
                    eng = Engine(ds, case)
                    inv = eng.run()
                    status = build_report(eng, inv)['status']
                except Exception:  # counted and printed, never hidden
                    errors += 1
                    continue
                first = max(inv.rounds[0].posterior, key=inv.rounds[0].posterior.get)
                first_ok += first == truth
                if status == 'DIAGNOSED' and inv.verdict != 'unknown':
                    ok += inv.verdict == truth
                    wrong += inv.verdict != truth
                else:
                    unsure += 1
    claimed = ok + wrong
    print(f'{kind:5} {level:4.2f} | n={n} correct={ok} wrong={wrong} unconfirmed={unsure} errors={errors} '
          f'| precision_of_claims={ok / claimed if claimed else float("nan"):.1%} | first_impression={first_ok}/{n}', flush=True)


if __name__ == '__main__':
    run('clean', 0)
    for level in (0.1, 0.2, 0.3):
        run('kb', level)
    for level in (0.3, 0.6, 0.8):
        run('loss', level)
