"""Second-phase code review by the PERUN LLM (cheap alternative to Codex review).

python scripts/perun_review.py [git-diff-args...]      e.g.  --cached   or   main..HEAD
Prints a verdict (OK / NOT OK) and concrete findings. Treat it as a draft opinion.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from drhouse.core import llm  # noqa: E402


def main() -> None:
    args = sys.argv[1:] or ["--cached"]
    diff = subprocess.run(["git", "diff", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8").stdout
    if not diff.strip():
        sys.exit("empty diff")
    prompt = ("Review this git diff of a Python hackathon project (root-cause engine). Find ONLY real bugs: crashes, wrong logic, "
              "wrong metrics, data leakage of ground truth into decisions, secrets. No style comments.\n"
              "Answer: first line 'OK' or 'NOT OK', then a numbered list 'file:line - problem - fix'.\n\n" + diff[:60000])
    sys.stdout.reconfigure(encoding="utf-8")
    print(llm.chat([{"role": "user", "content": prompt}], max_tokens=6000, temperature=0))


if __name__ == "__main__":
    main()
