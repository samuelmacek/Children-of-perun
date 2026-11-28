"""Pure preparation helpers for the Investigation Room."""
from __future__ import annotations


def source_title(ds, source):
    return ds.sources[source].title if source in ds.sources else source


def available_observations(inv, round_index):
    """Only observations introduced by the selected round, in arrival order."""
    return [inv.measured[o] for rnd in inv.rounds[:round_index + 1]
            for o in rnd.new_obs if o in inv.measured]


def evidence_for_round(eng, inv, round_index):
    rnd = inv.rounds[round_index]
    leader = max(rnd.posterior, key=rnd.posterior.get)
    support, against = [], []
    for measured in available_observations(inv, round_index):
        if measured.result.value is None:
            continue
        weight = eng.log_lr(leader, measured, rnd.posterior)
        item = (measured, weight)
        if weight > 0.1:
            support.append(item)
        elif weight < -0.1:
            against.append(item)
    return leader, sorted(support, key=lambda x: -x[1]), sorted(against, key=lambda x: x[1])


def lead_changes(inv, round_index):
    """Return observed lead changes with new measured facts, without claiming causation."""
    changes = []
    for i in range(1, round_index + 1):
        previous, current = inv.rounds[i - 1], inv.rounds[i]
        old = max(previous.posterior, key=previous.posterior.get)
        new = max(current.posterior, key=current.posterior.get)
        facts = [inv.measured[o] for o in current.new_obs
                 if o in inv.measured and inv.measured[o].result.value is not None]
        if old != new and facts:
            changes.append((i, old, new, facts))
    return changes


def untested_observations(eng, inv, round_index):
    measured = {m.obs_id: m for m in available_observations(inv, round_index)}
    return [(obs, definition) for obs, definition in eng.obs_defs.items()
            if obs not in measured or measured[obs].result.value is None]
