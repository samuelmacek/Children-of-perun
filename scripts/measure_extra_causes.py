"""Measure extra variants through the application's full investigation adapter."""
from collections import Counter
from pathlib import Path
from unittest.mock import patch
import argparse
import secrets
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from drhouse.core.loaders import clean
from drhouse.data.generator.extra_causes import CAUSES, generate
from web import api, sk


def measure(cause, noise, seeds):
    counts, reasons, status_reasons = Counter(), Counter(), Counter()
    for seed in seeds:
        ds = clean(generate(cause, noise, seed))
        # investigate's normal loader is substituted only at its boundary. All
        # engine, report, source selection, and UI scoring code remains intact.
        api._investigate_cached.cache_clear()
        with patch.object(api, '_situation_dataset', return_value=ds):
            result = api.investigate(CAUSES[cause], 999, (), 'hidden', seed, 'all')
        leader = result['suspects'][0]['id']
        confirmed = result['report']['status'] == 'DIAGNOSED' and leader != 'unknown'
        category = ('confirmed correct' if leader == cause else 'confirmed WRONG') if confirmed else ('not confirmed, leader correct' if leader == cause else 'not confirmed, leader incorrect')
        counts[category] += 1
        counts['first correct'] += result['report']['anchoring']['first_impression'] == sk.NAMES[cause]
        if category != 'confirmed correct':
            reasons[(category, leader, result['report']['status'])] += 1
            status_reasons.update(set(result['report']['status_reasons']))
    return counts, reasons, status_reasons


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--runs', type=int, default=50)
    args = parser.parse_args()
    for cause in CAUSES:
        for noise in (.3, .9):
            seeds = secrets.SystemRandom().sample(range(10000, 910000), args.runs)
            counts, reasons, status_reasons = measure(cause, noise, seeds)
            print(f'{cause} noise={noise} seeds={seeds}\n  counts={dict(counts)}\n  failure leaders/status={dict(reasons)}\n  failure status reasons={dict(status_reasons)}', flush=True)

if __name__ == '__main__':
    main()
