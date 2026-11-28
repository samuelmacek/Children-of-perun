# Pre Patrika: sekcia „Externé dôkazy“ v detaile incidentu (`web/static/*`)

Backend je vo vetve `feature/external-intel` (podrobnosti: `docs/external_intelligence.md`). Frontend je tvoj. **Rozhoduje engine, UI iba zobrazuje.** Žiadne vymyslené zmeny pravdepodobností.

## Umiestnenie
V detaile vyšetrovania (situácia `state.id`) pridaj sekciu **„Externé dôkazy“** pod výsledok. Pri načítaní detailu volaj `GET /api/incidents/{id}/external-evidence`. Prázdny výsledok (`results: {}`) zobraz ako „Externé dôkazy zatiaľ neboli získané“.

## Tlačidlá
- **„Získať externé dôkazy“** → `POST /api/incidents/{id}/external-evidence/refresh` s `{}` (LIVE). Ukáž načítavanie (3–15 s).
- Prepínač **„Demo režim (offline)“** so scenármi A/B/C → body `{"mode":"demo","scenario":"B"}`. Pri demo zobraz výrazný štítok **SYNTETICKÉ DEMO DÁTA** a nikdy ich nemiešaj so živými (LIVE výsledok demo neprepíše a naopak).
- Ak LIVE zdroj vráti `UNAVAILABLE`, zobraz chybu a ponúkni prepnutie do demo režimu. **Nikdy neprepínaj automaticky.**

## Tri karty (jedna na zdroj, `results.<id>`)
Spoločné pre každú kartu: názov, odznak **stavu** (`status`), odznak **režimu** (`mode`: LIVE / CACHED / REPLAY / SYNTHETIC), „Získané: `retrieved_at`“ (lokálny čas), interval `coverage`, `warnings`, licencia a odkaz (`attribution`, `source_url`, `license`).

| status | text | farba |
|---|---|---|
| AVAILABLE | Dostupné | neutrálna/zelená |
| NO_RELEVANT_DATA | Nič relevantné nenájdené (to nevylučuje lokálny jav) | šedá |
| PARTIAL | Neúplné údaje | oranžová |
| UNAVAILABLE | Zdroj je nedostupný (neznamená, že sa nič nestalo) | červená |
| OUT_OF_COVERAGE | Mimo pokrytia (napr. archív SHMÚ len ~3 týždne) | šedá |
| INVALID_INPUT | Chýba poloha alebo čas incidentu | oranžová |
| DISABLED | Vypnuté v konfigurácii | šedá |

**Open-Meteo** (`evidence[].kind`): teplota `weather.temp_min/temp_max` (°C), zrážky `weather.precip_sum` (mm), nárazy vetra `weather.wind_gust_max` (km/h, `observed_at`), podmienky `weather.codes` (WMO kódy, napríklad 0–3 jasno/oblačno, 51–67 dážď, 71–77 sneh, 95–99 búrka), typ údajov `data_type` (REANALYSIS = archív, MODEL_ESTIMATE = model). Voliteľne mini graf z `raw_summary.hourly`.
**Astral:** `sun.sunrise`, `sun.sunset`, `sun.dusk` (hodnota je lokálny ISO čas), „Incident nastal X min po západe slnka“ z `sun.minutes_from_sunset`. Ak existujú `sun.repeated.*`: „Analyzovaných N výpadkov, M v okne ±45 min okolo západu, vzor: viazaný na súmrak / pevný čas / nejednoznačné“. Pri `inconclusive` napíš „Z týchto dát sa vzor nedá spoľahlivo určiť.“
**SHMÚ:** pre každú `warning.active`: typ (`value`), závažnosť (`detail.awareness_level`, napr. „2; yellow; Moderate“ → žltá), oblasť (`detail.areaDesc`), platnosť (`detail.onset` až `detail.expires`), odkaz na zdroj. Poznámka: *„Výstraha znamená riziko javu, nie dôkaz, že nastal.“* Výstrahy bez geometrie sú v `raw_summary.ambiguous_context` a zobrazujú sa len ako kontext.

## Vplyv na diagnózu (`engine`)
- Ak `engine === null` alebo `engine.bound` je prázdne: „Externé dáta sú zobrazené ako kontext; tento typ incidentu ich nevyužíva vo výpočte.“
- Ak `engine.changed === false`: **„Externé dáta potvrdili doterajší záver, pravdepodobnosti sa nezmenili.“** Vypíš `observations_changed` (napríklad „Začiatok chýb sleduje západ slnka: áno → áno (reálny západ slnka)“).
- Ak `engine.changed === true`: tabuľka z `posterior_diff` (top 3: hypotéza, pred %, po %, rozdiel) a `verdict_before` → `verdict_after`. Názvy hypotéz prekladaj cez existujúce `sk.NAMES` (rovnaké id ako inde v UI).
- `engine.report.dependency_notes`: upozornenie **„Open-Meteo a SHMÚ opisujú tú istú poveternostnú situáciu, nepočítajú sa ako dve nezávislé potvrdenia.“**
- `context.location_precision`: `city_centroid` → „Poloha: stred mesta (nie presná adresa)“, `demo` → „Demo poloha“.

## Demo pre porotu (60 s)
1. Situácia a7, „Získať externé dôkazy“ (LIVE): reálne počasie v Bratislave a reálny západ slnka. Záver LED sa nemení a UI to otvorene povie.
2. Demo B: dážď a výstraha SHMÚ. Voda v kábli 3 % → 29 %, LED ostáva prvá, zobrazí sa upozornenie na závislosť dôkazov.
3. Demo C: búrka mimo časov sťažností. Žiadna zmena: *„Počasie systém neoklame.“*
