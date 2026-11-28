"""Reproducible overlap benchmark. Default is development seeds; --held-out runs 700-709.

One found means a DIAGNOSED true leader; any incorrect MULTIPLE pair is a
wrong pair. UNDETERMINED is abstained regardless of its ranking/suspicions.
"""
import argparse
from collections import Counter
from ..core.engine import Engine
from ..core.status import investigation_status
from ..core.overlap import shared_change_suspicions
from ..data.generator import make
from ..data.generator.overlap import make_overlap, make_shared_incidents


def run(seeds):
    counts = Counter()
    for seed in seeds:
        for sc in ('hero_dsl', 'cell_gps'):
            ds = make_overlap(sc, seed=seed)
            eng = Engine(ds); inv = eng.run(); status = investigation_status(eng, inv)
            truth = set(ds.truth['causes'])
            if status['status'] == 'MULTIPLE':
                pair = {inv.verdict, status['second_cause']['id']}
                category = 'both' if pair == truth else 'wrong_pair'
            elif status['status'] == 'DIAGNOSED':
                category = 'one' if inv.verdict in truth else 'wrong_single'
            else:
                category = 'abstained'
            counts[category] += 1
            counts['overlap_total'] += 1
            for mode in ('hidden', 'obvious'):
                single = make(sc, mode, seed=seed)
                eng = Engine(single); inv = eng.run()
                counts['false_multiple'] += investigation_status(eng, inv)['status'] == 'MULTIPLE'
                counts['single_total'] += 1
        links = shared_change_suspicions(make_shared_incidents(seed))
        pairs = {tuple(link['incidents']) for link in links}
        counts['true_links'] += (0, 1) in pairs
        counts['false_links'] += len(pairs - {(0, 1)})
        counts['true_link_opportunities'] += 1
        counts['false_link_opportunities'] += 2
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--held-out', action='store_true')
    args = parser.parse_args()
    seeds = range(700, 710) if args.held_out else range(100, 104)
    counts = run(seeds)
    for key in ('overlap_total', 'both', 'one', 'wrong_pair', 'wrong_single', 'abstained', 'false_multiple', 'single_total', 'true_links', 'true_link_opportunities', 'false_links', 'false_link_opportunities'):
        print(f'{key}: {counts[key]}')


if __name__ == '__main__':
    main()
