# 2. Architektúra

## Vrstvy

```mermaid
flowchart LR
  subgraph Data
    G[Syntetické generátory<br/>drhouse/data/generator]
    R[Adaptéry reálnych dát<br/>drhouse/data/*.py]
    U[Zjednotený dataset<br/>data/unified_telco_rca.jsonl]
    X[Externé dôkazy<br/>drhouse/external]
  end
  KB[Znalostná báza<br/>drhouse/kb/telco.yaml<br/>alebo naučená KB]
  subgraph Engine[drhouse/core]
    L[loaders.clean] --> C[primitives.build_context]
    C --> E[Engine.run<br/>Bayes + EIG]
    E --> H[house.critique]
    H --> S[status.evaluate_status]
    E --> RP[report.build_report]
    S --> RP
  end
  G --> L
  R --> L
  U --> KB
  X -->|external_bindings| L
  KB --> E
  RP --> W[web/api.py → NEXUS]
  RP --> ST[Streamlit drhouse/app]
  RP --> CLI[drhouse.cli]
  RP --> B[drhouse/eval benchmarky]
  LLM[PERUN LLM<br/>core/llm.py] -.text, návrhy.-> RP
```

1. **Dáta.** Každý prípad je `Dataset`: tabuľky (pandas) zoskupené do zdrojov (`Source`: CRM, NMS, linková diagnostika, mestské dáta, počasie…). Každý zdroj má spoľahlivosť 0–1 a časové pásmo.
2. **Čistenie** (`core/loaders.py: clean`). Zjednotí časové pásma (aj DST), odstráni duplikáty, zapíše medzery a problémy do `Dataset.quality`.
3. **Kontext symptómu** (`core/primitives.py: build_context`). Z tabuľky symptómu (napr. tickety) vyrobí časové okná, dotknuté entity, začiatok problému a väzbu na inventár.
4. **Engine** (`core/engine.py`). Diferenciálna diagnóza nad hypotézami zo znalostnej bázy. Zdroje pridáva po jednom podľa očakávaného informačného zisku.
5. **Kritik a stav** (`core/house.py`, `core/status.py`). V každom kole napadne vedúcu hypotézu a rozhodne, či smieme tvrdiť príčinu.
6. **Report** (`core/report.py`). Čisté fakty pre UI: verdikt, stav, dôkazy za a proti, zamietnuté hypotézy, priebeh kôl, kvalita dát, citlivosť. Pozri [04_report_kontrakt.md](04_report_kontrakt.md).
7. **Prezentácia.** Web NEXUS (`web/`), Streamlit (`drhouse/app/`), CLI (`drhouse/cli.py`) a benchmarky (`drhouse/eval/`) čítajú ten istý report.

Jadro (`drhouse/core/`) je doménovo nezávislé. Doménu tvorí YAML v `drhouse/kb/` a dáta; pridanie domény engine nemení.

## Mapa repozitára

| cesta | obsah | vlastník (podľa `TEAM.md` / histórie) |
|---|---|---|
| `drhouse/core/` | engine, kritik, stav, report, kvalita dôkazov, LLM vrstva | engine prúd (Adam + Claude); `bias.py` Samuel |
| `drhouse/kb/telco.yaml` | ručne písaná znalostná báza (3 prípady) | priory a `expects` nemeniť kvôli číslam |
| `drhouse/data/generator/` | syntetické scenáre so známou príčinou | nemeniť kvôli číslam |
| `drhouse/data/*.py` | adaptéry reálnych datasetov, zjednotený dataset, naučená KB | Adam / Antigravity; `rcaeval.py`, `huawei_alarms.py` Samuel |
| `drhouse/eval/` | benchmarky a baseline | engine prúd; `paired_bench.py` Samuel |
| `drhouse/external/` | počasie, slnko, výstrahy SHMÚ ako dôkazy | |
| `drhouse/ticketing/` | tickety, tasky, väzby, potvrdenie opravy (SQLite) | |
| `drhouse/app/` | Streamlit UI | Patrik |
| `web/` | NEXUS: HTTP server, API adaptér, statický frontend | Patrik |
| `scripts/` | stiahnutie dát, build zjednoteného datasetu, merania, PERUN nástroje | |
| `tests/` | pytest (≈60 súborov) | |
| `data/` | výsledky benchmarkov (CSV), zjednotený dataset, `real_weather/`; `data/external/` je mimo gitu | |
| `docs/` | špecifikácie, statusy, pitch, merania | |

## Kľúčové princípy

- **Deterministické rozhodovanie.** Verdikt a stav počíta len kód nad dátami. LLM (`core/llm.py`) dostáva už zistené fakty a jeho výstup sa neskóruje.
- **Chýbajúce dáta nie sú negatívny dôkaz.** Neotestovateľné pozorovanie má hodnotu `None`, do pravdepodobností nevstupuje a objaví sa v `missing_data`.
- **Radšej „neurčené“ ako zlé.** Stav `DIAGNOSED` vyžaduje, aby verdikt prežil najhorší možný výsledok ešte nezozbieraných dát. Viac v [03_engine.md](03_engine.md).
- **Bez úniku labelov.** Reálne dáta sa vyhodnocujú na chronologických splitoch s embargom; KB sa učí len z `train`.
