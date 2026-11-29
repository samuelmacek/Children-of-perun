"""Slovak briefing texts for the dispatcher and the customer.

The template is built first and always works offline.  PERUN is only an optional
improvement: one call, a hard total budget of at most 12 seconds, no retries.
Anything suspicious in the answer (bad JSON, invented numbers, a cause revealed
to the customer before it is confirmed, an error string) falls back to the
template.  Errors and credentials never leave this module.
"""
from __future__ import annotations

import json
import os
import re
import threading
import unicodedata
from typing import Any

from drhouse.core import llm
from web.api import investigate_situation

MAX_BUDGET = 12.0
DEFAULT_BUDGET = 12.0
CUSTOMER_MAX = 320
DISPATCHER_MAX = 900

# Words that must not appear in a customer SMS: technical jargon and promises
# of a deadline.  The template avoids all of them.
_TECH = re.compile(
    r"\b(?:dsl|dslam|gps|sms|modem|router|linka|linky|kabel|kablov|"
    r"synchroniz|impulz|rusen|vlan|olt|bts|kpi|api|server|port|protokol|"
    r"firmver|firmware|softver|hardver|anten|vysielac|signal|prenos|"
    r"technolog)\w*",
    re.I,
)
_DEADLINE = re.compile(
    r"\b(?:dnes|zajtra|pozajtra|najneskor|najskor|termin|garant|coskoro|"
    r"do\s+\d|do\s+(?:dnes|zajtra|hodin|hodiny|minut|tyzdna|konca|vecera|rana)|"
    r"o\s+\d+|v\s+priebehu)\b",
    re.I,
)
_LEAK = re.compile(r"traceback|exception|api[_\s-]?key|perun_|error", re.I)
_STOP = {
    "toto", "tato", "tieto", "ktory", "ktora", "ktore", "podla", "preto",
    "alebo", "ktoré", "ktorý", "ktorá", "ktorí", "bola", "bolo", "boli",
    "jeho", "jej", "sme", "nie", "bez", "pri", "ako", "tak", "vsetky",
    "všetky", "dalsi", "ďalší", "dalsia", "ďalšia", "nove", "nové",
}
_HEAD = re.compile(r"^[A-ZÁÄČĎÉÍĹĽŇÓÔŔŠŤÚÝŽ]")


def _budget() -> float:
    """Per-call budget, configurable so tests need not wait the whole 12 s."""
    try:
        value = float(os.environ.get("PERUN_BRIEFING_BUDGET", DEFAULT_BUDGET))
    except (TypeError, ValueError):
        value = DEFAULT_BUDGET
    return min(MAX_BUDGET, max(0.1, value))


def _clean(value: Any) -> str:
    return " ".join(str(value or "").split())


def _first_sentence(value: Any, limit: int = 240) -> str:
    text = _clean(value)
    if not text:
        return ""
    # Split only at a real sentence boundary (uppercase after punctuation), so
    # dates such as 14. 10. 2026 stay in one sentence.
    match = re.search(r"[.!?]\s+(?=[A-ZÁÄČĎÉÍĹĽŇÓÔŔŠŤÚÝŽ])", text)
    if match:
        text = text[: match.start() + 1]
    if len(text) > limit:
        text = text[:limit].rstrip().rsplit(" ", 1)[0].rstrip(" ,;:")
        if text and text[-1] not in ".!?":
            text += "…"
    if text and text[-1] not in ".!?":
        text += "."
    return text


def _evidence_snippet(value: Any, limit: int = 200) -> str:
    """Keep a finding's question and its yes/no answer, drop the long detail."""
    text = _clean(value)
    match = re.match(r"(.+?\?\s*(?:Áno|Nie)\.)", text)
    if match:
        text = match.group(1)
    else:
        text = _first_sentence(text, limit)
    return text


def _lower_first(value: str) -> str:
    if len(value) > 1 and value[0].isupper() and value[1].islower():
        return value[0].lower() + value[1:]
    return value


def _facts(situation: str, step: Any, disabled: Any) -> dict[str, Any]:
    state = investigate_situation(situation, step, disabled)
    report = state.get("report") or {}
    title = _clean(state.get("title"))
    place = title.split(" · ", 1)[0].strip() if title else ""
    status = _clean(report.get("status"))
    cause = _clean(report.get("verdict_name"))
    # Only question + yes/no: with detailed figures the model has misread them
    # (a ratio retold as a value), which no number check can catch.
    evidence = [
        _evidence_snippet(item.get("text"))
        for item in (report.get("support") or [])
        if isinstance(item, dict) and item.get("text")
    ][:3]
    action = _clean(state.get("action"))
    if not action:
        source = _clean(state.get("next_source"))
        action = f"Preveriť ďalší zdroj: {source}" if source else _clean(report.get("next_action"))
    return {
        "miesto": place,
        "stav": status,
        "pričina": cause,
        "dôkazy": evidence,
        "odporúčaný_krok": action,
        "potvrdené": status == "DIAGNOSED",
    }


def _template(facts: dict[str, Any]) -> tuple[str, str]:
    place = facts["miesto"]
    where = f"V lokalite {place}" if place else "V danej lokalite"
    where_in = f"v lokalite {place}" if place else "v danej lokalite"
    cause = facts["pričina"].rstrip(".")
    evidence = facts["dôkazy"]
    action = facts["odporúčaný_krok"] or "doplniť chýbajúce údaje a príčinu znovu overiť"

    if facts["potvrdené"]:
        dispatcher = f"{where} je príčina potvrdená: {cause}." if cause else f"{where} je príčina potvrdená."
        if evidence:
            dispatcher += " Najsilnejší dôkaz: " + _evidence_snippet(evidence[0])
        dispatcher += " Odporúčaný krok: " + _first_sentence(action)
        customer = (
            f"Dobrý deň, {where_in} sme zistili príčinu problému. "
            "Na náprave pracujeme. Ďakujeme za trpezlivosť."
        )
        return dispatcher, customer

    dispatcher = f"{where} príčina nie je potvrdená."
    if cause:
        suspicion = f"Vedúce podozrenie je {_lower_first(cause)}"
        if evidence:
            suspicion += "; dostupný dôkaz: " + _evidence_snippet(evidence[0]).rstrip(".")
        dispatcher += " " + suspicion + ", ale na potvrdenie to nestačí."
    dispatcher += " Odporúčaný krok: " + _first_sentence(action)
    customer = (
        f"Dobrý deň, {where_in} preverujeme príčinu problému. "
        "Zatiaľ ju nemáme potvrdenú. Ďakujeme za trpezlivosť."
    )
    return dispatcher, customer


def _prompt(facts: dict[str, Any]) -> list[dict[str, str]]:
    system = (
        "Si asistent dispečingu telekomunikačnej siete. Navrhuješ texty, ktoré "
        "človek pred odoslaním skontroluje. Používaj IBA fakty z používateľskej "
        "správy. Nepridávaj čísla, dátumy, mená, príčiny, udalosti ani prísľuby, "
        "ktoré vo faktoch nie sú. Nič neodosielaj. Odpovedz iba ako JSON objekt "
        "s kľúčmi dispatcher a customer_message, bez markdownu a bez ďalšieho textu. "
        "dispatcher sú 2 až 4 vety pre dispečera; môže obsahovať odborné údaje, "
        "ale nepíš žiadne čísla. customer_message je krátka SMS pre zákazníka: bez "
        "odborných slov, bez percent, bez čísel, bez sľúbených termínov. Ak stav "
        "nie je DIAGNOSED, oba texty musia povedať, že príčina nie je potvrdená; "
        "customer_message nesmie menovať žiadnu príčinu ani tvrdiť potvrdenie. "
        "Oba texty píš výhradne po slovensky. V customer_message nepíš slová ako "
        "rušenie, DSL, kábel, linka, modem ani signál. Ak stav nie je DIAGNOSED, "
        "do oboch textov vlož presne vetu: Príčina zatiaľ nie je potvrdená."
    )
    user = "Fakty z vyšetrovania:\n" + json.dumps(facts, ensure_ascii=False, indent=2)
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def _ask_perun(facts: dict[str, Any], budget: float) -> Any:
    """One LLM call in a daemon thread, so the whole briefing has a hard limit."""
    box: dict[str, Any] = {}

    def work() -> None:
        try:
            box["out"] = llm.chat(
                _prompt(facts),
                max_tokens=1500,
                temperature=0.2,
                timeout=max(0.1, budget - 0.1),
                retries=0,
            )
        except Exception as exc:  # never expose this to the caller
            box["error"] = exc

    worker = threading.Thread(target=work, name="perun-briefing", daemon=True)
    worker.start()
    worker.join(budget)
    if worker.is_alive() or "error" in box:
        return None
    return box.get("out")


def _ascii(value: Any) -> str:
    return unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode().lower()


def _numbers(value: Any) -> set[str]:
    return {match.group(0).replace(",", ".") for match in re.finditer(r"\d+(?:[.,]\d+)?", str(value or ""))}


def _sentences(value: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+(?=[A-ZÁÄČĎÉÍĹĽŇÓÔŔŠŤÚÝŽ])", _clean(value))
    return [part for part in parts if part]


def _says_unconfirmed(value: str) -> bool:
    text = _ascii(value)
    return bool(
        re.search(
            r"nepotvrd|nie je potvrden|nema(?:me)? (?:ju )?potvrden|"
            r"bez potvrden|zatial (?:ju )?(?:nemame|nevieme)",
            text,
        )
    )


def _claims_confirmed(value: str) -> bool:
    text = _ascii(value)
    text = re.sub(r"nie je potvrden\w*|nepotvrd\w*|nema(?:me)? (?:ju )?potvrden\w*|bez potvrden\w*", " ", text)
    return bool(re.search(r"\b(?:je|sme|bol|bola|bolo)\s+potvrd|potvrdili sme|podarilo sa potvrd", text))


def _mentions_cause(value: str, cause: str) -> bool:
    words = {word for word in re.findall(r"[a-z0-9]{4,}", _ascii(cause)) if word not in _STOP}
    if not words:
        return False
    customer = set(re.findall(r"[a-z0-9]{4,}", _ascii(value)))
    return bool(words & customer)


def _valid(candidate: Any, facts: dict[str, Any]) -> bool:
    if not isinstance(candidate, dict):
        return False
    dispatcher = candidate.get("dispatcher")
    customer = candidate.get("customer_message")
    if not isinstance(dispatcher, str) or not isinstance(customer, str):
        return False
    dispatcher, customer = _clean(dispatcher), _clean(customer)
    if len(dispatcher) < 20 or len(dispatcher) > DISPATCHER_MAX:
        return False
    if len(customer) < 15 or len(customer) > CUSTOMER_MAX:
        return False
    if not 2 <= len(_sentences(dispatcher)) <= 4:
        return False
    if _LEAK.search(dispatcher) or _LEAK.search(customer):
        return False
    if re.search(r"\d", customer) or "%" in customer or "percent" in _ascii(customer):
        return False
    if _TECH.search(_ascii(customer)) or _DEADLINE.search(_ascii(customer)):
        return False

    facts_text = json.dumps(facts, ensure_ascii=False)
    if _numbers(dispatcher) - _numbers(facts_text):
        return False

    if facts["potvrdené"]:
        return bool(re.search(r"potvrd|zistil|diagnost", _ascii(dispatcher)))
    if not _says_unconfirmed(dispatcher) or not _says_unconfirmed(customer):
        return False
    if _claims_confirmed(dispatcher) or _claims_confirmed(customer):
        return False
    if _mentions_cause(customer, facts["pričina"]):
        return False
    return True


def _parse(raw: Any) -> Any:
    if not isinstance(raw, str):
        return None
    start = raw.find("{")
    if start < 0:
        return None
    try:
        data, _ = json.JSONDecoder().raw_decode(raw[start:])
    except (json.JSONDecodeError, ValueError):
        return None
    return data


def briefing(situation: str, step: Any, disabled: Any = None) -> dict[str, str]:
    """Return ``{'source', 'dispatcher', 'customer_message'}`` for one incident."""
    facts = _facts(situation, step, disabled)
    dispatcher, customer = _template(facts)
    result = {"source": "template", "dispatcher": dispatcher, "customer_message": customer}

    budget = _budget()
    candidate = _parse(_ask_perun(facts, budget))
    if _valid(candidate, facts):
        return {
            "source": "perun",
            "dispatcher": _clean(candidate["dispatcher"]),
            # The SMS always stays the fixed template: live answers invented an
            # address and told the customer to change settings.
            "customer_message": customer,
        }
    return result
