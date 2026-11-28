"""Optional LLM layer (PERUN, OpenAI-compatible endpoint).

The LLM never decides the verdict or the scores. It is used for:
  * naive_baseline   - the "just ask the LLM" baseline for the benchmark
  * house_narrative  - Dr. House voice-over of facts the engine already established
  * brainstorm       - extra hypotheses outside the knowledge base (shown, not scored)
Config: perun.env / .env with PERUN_BASE_URL, PERUN_API_KEY, optional PERUN_MODEL.
"""
from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODEL = "gpt-oss-120b"


def _load_env() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    for f in ("perun.env", ".env"):
        if (ROOT / f).exists():
            load_dotenv(ROOT / f, override=False)


@lru_cache(maxsize=1)
def client():
    _load_env()
    if not os.environ.get("PERUN_BASE_URL") or not os.environ.get("PERUN_API_KEY"):
        return None
    from openai import OpenAI

    return OpenAI(base_url=os.environ["PERUN_BASE_URL"], api_key=os.environ["PERUN_API_KEY"], timeout=90)


def available() -> bool:
    return client() is not None


def model() -> str:
    _load_env()
    return os.environ.get("PERUN_MODEL", DEFAULT_MODEL)


def chat(messages: list[dict[str, str]], max_tokens: int = 1200, temperature: float = 0.2, model_name: str | None = None) -> str:
    c = client()
    if c is None:
        raise RuntimeError("LLM not configured (perun.env missing)")
    r = c.chat.completions.create(model=model_name or model(), messages=messages, max_tokens=max_tokens, temperature=temperature)
    return (r.choices[0].message.content or "").strip()


# --------------------------------------------------------------------------- baseline
def data_dump(ds, rows_per_table: int = 12) -> str:
    """What a hurried analyst pastes into a chatbot: symptom + a sample of every table."""
    parts = [f"PROBLEM: {ds.meta.get('symptom_summary', '')}"]
    for name, df in ds.tables.items():
        src = ds.source_of(name)
        sample = df.sample(min(rows_per_table, len(df)), random_state=0) if len(df) > rows_per_table else df
        parts.append(f"\n## {name} ({src.title if src else ''}, {len(df)} rows)\n{sample.to_csv(index=False)}")
    return "\n".join(parts)[:24000]


def naive_baseline(ds, eng, model_name: str | None = None) -> str:
    """Ask the LLM directly for the root cause, choosing from the same candidate list as the engine."""
    cands = "\n".join(f"- {h}: {d['name']}" for h, d in eng.hyps.items())
    prompt = (
        f"{data_dump(ds)}\n\nYou are a telco operations analyst. What is the most likely root cause of the problem?\n"
        f"Candidates:\n{cands}\n\nAnswer with JSON only: {{\"cause\": \"<candidate id>\", \"reason\": \"<one sentence>\"}}"
    )
    try:
        out = chat([{"role": "user", "content": prompt}], max_tokens=1500, model_name=model_name)
    except Exception:
        return "error"
    m = re.search(r"\{.*\}", out, re.S)
    if m:
        try:
            cid = json.loads(m.group(0)).get("cause", "")
            if cid in eng.hyps:
                return cid
        except json.JSONDecodeError:
            pass
    for h in eng.hyps:  # fallback: first id mentioned
        if h in out:
            return h
    return "unparsed"


# --------------------------------------------------------------------------- narrative
def _facts(rep: dict[str, Any]) -> str:
    lines = [f"Verdict: {rep['verdict_name']} (posterior {rep['confidence']:.0%})",
             f"First impression: {rep['first_impression_name']} ({'overturned' if rep['overturned'] else 'confirmed'})",
             "Causal chain: " + " -> ".join(rep["chain"]), "Supporting facts:"]
    lines += [f"- {s['question']} {s['answer']}: {s['evidence']}" for s in rep["support"][:6]]
    lines.append("Rejected explanations:")
    for rj in rep["rejected"][:3]:
        lines.append(f"- {rj['name']}: " + "; ".join(f"expected {k['expected']} for '{k['question']}', got {k['answer']}" for k in rj["killers"][:2]))
    lines.append(f"Recommended action: {rep['action']}")
    return "\n".join(lines)


def house_narrative(rep: dict[str, Any], lang: str = "English") -> str:
    sys = ("You are Dr. Gregory House presenting a differential diagnosis to the team - sarcastic, sharp, but strictly factual. "
           "Use ONLY the facts given. Do not invent numbers, events or causes. Max 170 words. Language: " + lang)
    return chat([{"role": "system", "content": sys}, {"role": "user", "content": _facts(rep)}], max_tokens=1500, temperature=0.6)


def brainstorm(rep: dict[str, Any], case_title: str, known: list[str]) -> str:
    prompt = (f"Problem: {case_title}\nEstablished facts:\n{_facts(rep)}\n\nKnown hypotheses already tested: {', '.join(known)}.\n"
              "List up to 3 OTHER plausible root causes a senior telco engineer might consider, each with the one data check that "
              "would confirm or kill it. Short bullet points.")
    return chat([{"role": "user", "content": prompt}], max_tokens=1500, temperature=0.5)
