"""Pre-demo check: every demo situation must end exactly as docs/demo_final.md says.

Run:  python scripts/demo_check.py          (Windows: set PYTHONUTF8=1 first if output is garbled)
Exit code 0 = demo is safe to present, 1 = something changed; read the FAIL lines.

The data is synthetic and seeded (web/api.py SITUATIONS), so the same code always gives the
same numbers. A FAIL means the engine, the knowledge base or a situation seed changed since the
demo script was written, and the script must be updated before presenting.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from web.api import investigate_situation  # noqa: E402

TOL = 3  # percentage points

# (label, situation, disabled sources or None for the UI default, expected final leader id,
#  expected status, expected final score %, expected trajectory of leader scores)
CASES = [
    ("1 Skrytá príčina (internet)", "a7", None, "rein_led", "DIAGNOSED", 89, [57, 31, 42, 83, 89]),
    ("2 Zrejmá príčina platí (internet)", "b4", None, "congestion", "DIAGNOSED", 96, [73, 90, 95, 96, 96]),
    ("3 Chýbajúci rozhodujúci dôkaz", "a7", ("env",), "rein_led", "UNDETERMINED", 47, None),
    ("4 Chýba zdroj, ostatné stačia", "g6", None, "rein_led", "DIAGNOSED", 82, [55, 31, 41, 82]),
    ("5 Iná doména (mobil, skrytá)", "c9", None, None, "DIAGNOSED", 58, [24, 32, 41, 44, 58]),
    ("6 Iná doména (mobil, zrejmá)", "d2", None, None, "DIAGNOSED", 89, [62, 82, 84, 89, 89]),
    ("7 Viac šumu (mobil)", "h1", None, None, "DIAGNOSED", 56, [24, 30, 39, 43, 56]),
]


def run(case):
    label, sid, disabled, leader, status, score, traj = case
    r = investigate_situation(sid, step=99, disabled=disabled)
    rep = r["report"]
    hist = r["history"]
    got_traj = [h["leader"]["score"] for h in hist]
    got_leader = hist[-1]["leader"]["id"] if hist else None
    got_score = round(rep["confidence"] * 100)
    problems = []
    if rep["status"] != status:
        problems.append(f"stav {rep['status']} (čakal {status})")
    if leader and got_leader != leader:
        problems.append(f"vedúca {got_leader} (čakal {leader})")
    if abs(got_score - score) > TOL:
        problems.append(f"skóre {got_score} % (čakal {score} %)")
    if traj is not None and (len(traj) != len(got_traj) or any(abs(a - b) > TOL for a, b in zip(traj, got_traj))):
        problems.append(f"priebeh {got_traj} (čakal {traj})")
    path = " → ".join(f"{h['leader']['score']} % {h['leader']['name']}" for h in hist)
    return label, sid, disabled, rep, path, problems


def main() -> int:
    failed = 0
    for case in CASES:
        label, sid, disabled, rep, path, problems = run(case)
        mark = "OK  " if not problems else "FAIL"
        failed += bool(problems)
        off = f" (vypnuté: {', '.join(disabled)})" if disabled else ""
        print(f"{mark} {label}: {sid}{off}")
        print(f"     {rep['status']} · {rep['verdict_name']} {round(rep['confidence'] * 100)} %")
        print(f"     {path}")
        for p in problems:
            print(f"     ! {p}")
    print()
    print("Demo je pripravené." if not failed else f"{failed} situácií sa líši od scenára. Uprav docs/demo_final.md alebo zisti, čo sa zmenilo.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
