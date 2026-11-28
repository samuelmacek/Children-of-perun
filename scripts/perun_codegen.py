"""Generate a Python file with the PERUN LLM from a spec (saves Claude/Codex tokens).

python scripts/perun_codegen.py SPEC.md OUT.py [--context file1.py file2.py ...] [--model gpt-oss-120b]

The spec + context files are sent to PERUN; the first ```python block of the answer
is written to OUT.py. Always review / test the result - it is a draft.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from drhouse.core import llm  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("out")
    ap.add_argument("--context", nargs="*", default=[])
    ap.add_argument("--model", default=None)
    a = ap.parse_args()
    ctx = "\n\n".join(f"### File: {p}\n```python\n{Path(p).read_text(encoding='utf-8')}\n```" for p in a.context)
    prompt = (Path(a.spec).read_text(encoding="utf-8") + "\n\n# Context (existing code, read-only)\n" + ctx +
              "\n\nReturn the COMPLETE content of the requested file in ONE ```python code block. No explanations outside it.")
    out = llm.chat([{"role": "system", "content": "You are a senior Python engineer. Write correct, runnable, concise code."},
                    {"role": "user", "content": prompt}], max_tokens=12000, temperature=0.1, model_name=a.model)
    m = re.search(r"```python\n(.*?)\n```[ \t]*(?:\n|$)", out, re.S)  # first block; closing fence on its own line
    if not m:
        sys.exit("No python block in PERUN answer:\n" + out[:2000])
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(m.group(1), encoding="utf-8")
    print(f"wrote {a.out} ({len(m.group(1).splitlines())} lines)")


if __name__ == "__main__":
    main()
