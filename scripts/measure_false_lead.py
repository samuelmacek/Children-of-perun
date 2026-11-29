"""Measure whether a deliberately misleading lead fools the blind trial.

Runs fresh random seeds (never the prepared demo situations) and prints every
failure, not just aggregate accuracy.  Simulation only: the lead is injected
into the generated data, never into the generator or the knowledge base.
"""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from web import simulate


def measure(network: str, lead: str, runs: int, condition: str = 'all') -> dict:
    outcomes: Counter[str] = Counter()
    failures = []
    for _ in range(runs):
        run = simulate.start(network, 'random', condition, lead)
        answer = simulate.reveal(run['token'])
        outcomes[answer['outcome']] += 1
        if answer['fooled'] or answer['changed'] or answer['outcome'] == 'wrong':
            failures.append({
                'seed': run['seed'], 'truth': answer['truth'],
                'outcome': answer['outcome'], 'fooled': answer['fooled'],
                'changed': answer['changed'],
                'baseline': answer['baseline_verdict'],
                'lead_verdict': answer['lead_verdict'],
                'lead_target': answer['lead_target'],
            })
    return {'network': network, 'lead': lead, 'condition': condition, 'runs': runs,
            'outcomes': dict(outcomes), 'failures': failures}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--runs', type=int, default=10)
    parser.add_argument('--conditions', default='all')
    args = parser.parse_args()
    for condition in args.conditions.split(','):
        for network, leads in simulate.LEADS.items():
            for lead in leads:
                if lead == 'none':
                    continue
                result = measure(network, lead, args.runs, condition)
                print(f"{network} · {lead} · {condition}: {result['outcomes']}")
                if result['failures']:
                    for item in result['failures']:
                        print('  FAIL', item)
                else:
                    print('  no failure (no change, no wrong confirmation)')


if __name__ == '__main__':
    main()
