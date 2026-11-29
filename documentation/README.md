# Dokumentácia projektu Children-of-perun (Dr. House / NEXUS)

Stav: vetva `main`, commit `009aabc` (29. 11. 2026). Hackathon TelIT 2026, Challenge #2.

Projekt hľadá **skrytú príčinu** telco problému v prípadoch, keď prvé vysvetlenie vyzerá samozrejmé. Keď je samozrejmé vysvetlenie správne, potvrdí ho. Keď dáta nestačia, povie to (`UNDETERMINED`) namiesto hádania.

- **Dr. House** je deterministický diagnostický engine (`drhouse/`).
- **NEXUS** je webová aplikácia pre operátora (`web/`): prehľad incidentov, vyšetrovanie, tickety, mapa a externé dôkazy.
- **PERUN** je voliteľný LLM (OpenAI-kompatibilné API). Píše texty a navrhuje hypotézy. **O verdikte nikdy nerozhoduje.**

## Obsah

| Dokument | Čo v ňom nájdete |
|---|---|
| [01_spustenie.md](01_spustenie.md) | inštalácia, spustenie webu, Streamlitu, CLI a testov, premenné prostredia |
| [02_architektura.md](02_architektura.md) | vrstvy systému, tok dát, mapa repozitára |
| [03_engine.md](03_engine.md) | dátový model, znalostná báza, primitívy, Bayes, výber zdrojov, kritik, rozhodovanie o stave |
| [04_report_kontrakt.md](04_report_kontrakt.md) | kľúče výstupu `build_report` (kontrakt engine → UI) |
| [05_data_a_benchmarky.md](05_data_a_benchmarky.md) | syntetické scenáre, reálne datasety, zjednotený dataset, benchmarky a skripty |
| [06_web_a_api.md](06_web_a_api.md) | NEXUS web, HTTP endpointy, tickety, externé dôkazy, Streamlit |
| [07_rozsirenie_a_pravidla.md](07_rozsirenie_a_pravidla.md) | ako pridať doménu alebo primitívu, tímové pravidlá, známe limity |

## Súvisiace dokumenty v repozitári

- [`README.md`](../README.md) – krátky úvod a príkazy (anglicky).
- [`TEAM.md`](../TEAM.md) – vlastníctvo súborov, kontrakt engine → UI, overlap kontrakt. Pri rozpore platí `TEAM.md`.
- [`docs/engine_perun_eval.md`](../docs/engine_perun_eval.md) – merania enginu v2.
- [`docs/external_intelligence.md`](../docs/external_intelligence.md) – modul externých dôkazov podrobne.
- [`docs/navod_tickety.md`](../docs/navod_tickety.md) – návod na tickety pre používateľa.
- [`docs/scenar_dema.md`](../docs/scenar_dema.md), [`docs/ukazka_pre_porotu.md`](../docs/ukazka_pre_porotu.md) – demo pre porotu.
- [`data/UNIFIED_DATASET.md`](../data/UNIFIED_DATASET.md) – data card zjednoteného datasetu.
- [`web/INTERFACE.md`](../web/INTERFACE.md) – pravidlá adaptéra web → engine.
- `docs/specs/` – špecifikácie jednotlivých častí, `docs/status/` – priebežné statusy členov tímu a agentov.

## Ako dokumentáciu udržiavať

Čísla (presnosť, počty testov) píšte len z behu, ktorý sa dá zopakovať, a uveďte príkaz a commit. Pri zmene kľúča v reporte upravte najprv `TEAM.md`, potom [04_report_kontrakt.md](04_report_kontrakt.md).
