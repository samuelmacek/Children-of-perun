import json

import pytest

from drhouse.data.generator import make, GENERATORS
from drhouse.core.engine import Engine
from drhouse.core.report import build_report, render_text


@pytest.fixture(scope="module")
def synthetic_report():
    # Use the first generator (deterministic enough for the test)
    gen_name = list(GENERATORS)[0]
    ds = make(gen_name, "hidden", 0.0, 100)
    eng = Engine(ds)
    inv = eng.run()
    rep = build_report(eng, inv)
    return eng, inv, rep


def test_trajectory_fields_and_sorting(synthetic_report):
    eng, inv, rep = synthetic_report

    # each round must have info_gain and contributions
    for i, traj in enumerate(rep["trajectory"]):
        # info_gain
        if i == 0:
            assert traj["info_gain"] is None
        else:
            prev = inv.rounds[i - 1]
            expected = prev.eig.get(inv.rounds[i].added_source)
            assert traj["info_gain"] == expected

        # contributions list
        contribs = traj["contributions"]
        # contributions only for observations with a concrete value
        expected_len = sum(
            1
            for oid in inv.rounds[i].new_obs
            if inv.measured[oid].result.value is not None
        )
        assert len(contribs) == expected_len

        # sorted by absolute log_lr descending
        abs_vals = [abs(c["log_lr"] or 0) for c in contribs]
        assert abs_vals == sorted(abs_vals, reverse=True)

    # JSON dump must not contain NaN/inf
    json_str = json.dumps(rep, allow_nan=False)
    assert isinstance(json_str, str)


def test_render_text_contains_strongest_evidence(synthetic_report):
    eng, inv, rep = synthetic_report
    txt = render_text(rep, inv, eng)

    # there should be at least one line with the required prefix
    lines = [l for l in txt.splitlines() if l.startswith("  strongest evidence:")]
    assert lines, "No strongest evidence line found in rendered text"

    # check format of the first such line
    sample = lines[0]
    # pattern: strongest evidence: <question> -> <ANO/NIE> (log-LR <+x.xx> for <leader name>)
    parts = sample.split(": ", 1)[1]
    assert " -> " in parts and "(log-LR " in parts and " for " in parts
