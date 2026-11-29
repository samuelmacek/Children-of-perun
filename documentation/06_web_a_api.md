# 6. Web NEXUS, API, tickety a externé dôkazy

## 6.1 Web NEXUS (`web/`)

Spustenie: `python web/server.py` → http://127.0.0.1:8601. Frontend je statický (HTML/CSS/JS v `web/static/`, bez buildu), backend je `ThreadingHTTPServer` zo štandardnej knižnice. Texty sú po slovensky (`web/sk.py` prekladá identifikátory enginu; identifikátor sa nikdy nestane popiskom).

Menu:

| obrazovka | čo ukazuje |
|---|---|
| **Prehľad siete** | ukážkové incidenty (situácie `a7`, …), filtre, mapa krajov, denný vývoj |
| **Vyšetrovanie / výsledok** | krok po kroku: preverené zdroje, podozriví, diferenciálna diagnóza, dôkazy, „čo by zmenilo názor“, ďalší zdroj, podklad pre technika |
| **Dáta** | tabuľky preverených zdrojov (vyhľadávanie, triedenie, stránkovanie) |
| **Analýza** | grafy a markdown report incidentu |
| **Mapa** | ľubovoľná obec SR (GeoNames), vrstvy OSM, aktuálne počasie, trasa spojenia |
| **Tickety** | tickety a tasky, potvrdenie opravy, história; rola sa volí v menu (Pozorovateľ / Operátor / Supervízor) |
| **Skúška naslepo** | chyba nasimulovaná na čerstvých náhodných dátach a diagnostikovaná bez prezradenia odpovede (`web/simulate.py`) |

**Pravidlo preverených zdrojov** ([`web/INTERFACE.md`](../web/INTERFACE.md)): `web/api.py` je jediný adaptér webu k enginu. Smie ukázať len riadky a súhrny zo zdrojov, ktoré vyšetrovanie v danom kroku už preverilo. Grafy nesmú odvodzovať údaje zo skrytých zdrojov.

### Moduly backendu

| modul | úloha |
|---|---|
| `api.py` | situácie, krok vyšetrovania, report, abdukcia, trasa; lokalizuje report enginu |
| `data.py` | čítanie tabuliek preverených zdrojov |
| `analytics.py`, `predict.py` | dáta pre obrazovku Analýza; jednokrokové predpovede len z predchádzajúcich pozorovaní |
| `decision_view.py` | lokalizovaný pohľad na `core/decision.py` (náklady sú ilustračné) |
| `discriminators.py` | očakávania modelu pre pozorovania, ktoré ešte nie sú dostupné |
| `briefing.py` | texty pre dispečera a zákazníka (voliteľne cez PERUN s časovým limitom) |
| `fieldwork.py` | počasie pre plánovanie výjazdu, nezávisle od diagnózy |
| `places.py`, `netlayers.py`, `topology.py` | obce, OSM vrstvy, ukážková transportná topológia a trasa |
| `realdata.py`, `realtables.py` | offline reálny kontext k fiktívnym situáciám; **nemení vstup enginu ani skóre** |
| `triage.py`, `priority.py`, `clusters.py` | priorita ticketov s viditeľným dôvodom, návrh spoločnej príčiny pre poruchy z jednej oblasti |
| `simulate.py` | skúška naslepo |
| `ticketing_api.py`, `external_api.py` | JSON endpointy ticketov a externých dôkazov |
| `validate_analyst.py` | konzervatívny allowlist validátor pre nedôveryhodný výstup analytika (LLM) |

## 6.2 HTTP endpointy

Všetky vracajú JSON (ak nie je uvedené inak). Spoločné parametre vyšetrovania: `situation` (napr. `a7`), `step` (kolo), `disabled` (vypnuté zdroje; spolu s `configured`).

| metóda a cesta | čo vráti |
|---|---|
| `GET /api/situations` | zoznam situácií len zo symptómovej tabuľky (bez diagnóz) |
| `GET /api/map-points` | súradnice situácií |
| `GET /api/investigate` | stav vyšetrovania v danom kroku |
| `GET /api/report` | report ako markdown |
| `GET /api/analytics-report` | analytický report ako markdown |
| `GET /api/prediction`, `GET /api/facts` | predpovede; fakty po všetkých kolách bez odporúčaní |
| `GET /api/data`, `GET /api/analyst` | tabuľky preverených zdrojov; pripravený výstup analytika (len keď sú všetky zdroje preverené) |
| `GET /api/abduce?situation=&remove=` | open-world abdukcia (PERUN navrhne, engine overí) |
| `GET /api/route` | trasa spojenia pre mapu |
| `GET /api/briefing`, `GET /api/fieldwork?place=&work=` | podklad pre technika; počasie pre výjazd |
| `GET /api/triage` | priorita a spoločné príčiny ticketov, ktoré volajúci smie vidieť |
| `GET /api/places`, `/api/places/...` | vyhľadávanie obcí, vrstvy, počasie |
| `GET /api/realdata?situation=` | offline reálny kontext |
| `GET /api/simulate/...` | skúška naslepo |
| `GET /api/external-sources/status` | stav externých zdrojov |
| `GET /api/incidents/<id>/external-evidence` | externé dôkazy incidentu |
| `POST /api/incidents/<id>/external-evidence/refresh` | znovu načíta externé dôkazy (telo max. 100 kB) |
| tickety | pozri 6.3 |

## 6.3 Tickety (`drhouse/ticketing/`, `web/ticketing_api.py`)

SQLite databáza (`data/ticketing.db` alebo `DRHOUSE_TICKETING_DB`) s migráciami, transakciami, optimistickým zamykaním (`expected_version`) a auditom.

- **Ticket** = nahlásený problém. **Task** = práca typu *Diagnostika* alebo *Oprava*. **Väzba** ticket ↔ task má rolu *Súvisiaci* alebo *Povinná oprava* (M:N).
- Ticket sa **automaticky uzavrie**, až keď sú potvrdené všetky jeho povinné opravy. Rozhoduje server. Diagnostika ticket neuzavrie. Znovuotvorenie vyžaduje dôvod a vypne automatické uzatváranie.
- Roly: Pozorovateľ (číta), Operátor (vytvára a upravuje), Supervízor (povinné opravy, potvrdenie, ručné zavretie, znovuotvorenie).
- Identita: hlavičky `X-User`, `X-Role`, `X-Project`. V lokálnom deme ich posiela frontend; zdieľané nasadenie potrebuje autentifikačnú vrstvu.

| metóda | cesta |
|---|---|
| `GET` / `POST` | `/api/tickets`, `/api/tasks` |
| `GET` / `PATCH` | `/api/tickets/<id>`, `/api/tasks/<id>` |
| `POST` | `/api/tickets/<id>/reopen`, `/close`, `/auto-close` |
| `POST` | `/api/tasks/<id>/reopen`, `/status`, `/confirm` |
| `POST` / `PATCH` / `DELETE` | `/api/links` (vytvoriť, zmeniť rolu, zrušiť väzbu) |
| `GET` | `/api/audit?entity=&id=` |

Návod pre používateľa: [`docs/navod_tickety.md`](../docs/navod_tickety.md). Požiadavky a implementácia: `docs/specs/ticketing_*.md`.

## 6.4 Externé dôkazy (`drhouse/external/`)

Reálne počasie (Open-Meteo, CC BY 4.0), slnko (Astral, offline) a výstrahy SHMÚ (CAP 1.2, CC BY 4.0) pre miesto a čas incidentu.

- Napojenie bez nového enginu: prípad v KB deklaruje `external_bindings` a adaptér naplní tabuľky existujúceho zdroja (`env`: `sun`, `weather`) reálnymi dátami v rovnakej schéme. Priory ani `expects` sa nemenia.
- **Všetko alebo nič:** ak sa tabuľka nedá naplniť úplne, zdroj ostane pôvodný. Nedostupné dáta nie sú negatívny dôkaz.
- Open-Meteo a SHMÚ majú spoločnú `dependency_group` (`weather:lat,lon:dátum`), do skóre ide najviac jedna väzba.
- HTTP klient (`http.py`): len dôveryhodné hosty, timeout, 1 retry, 429/Retry-After, limit veľkosti, TTL cache.
- DEMO režim (`demo.py`) so scenármi A/B/C je explicitne označený ako SYNTHETIC.

Podrobne: [`docs/external_intelligence.md`](../docs/external_intelligence.md), merania: [`docs/external_results.md`](../docs/external_results.md).

## 6.5 Streamlit (`drhouse/app/`)

`python -m streamlit run drhouse/app/streamlit_app.py` (port 8501). Navigácia: **Incident queue** (`pages/cases.py`), **Incident** (`pages/investigation.py`), **Proof and limits** (`pages/proof.py`). Súbory `pages/evidence.py` a `pages/what_if.py` v navigácii nie sú. Prepínač **Data** vyberá syntetické scenáre, RCAEval alebo Huawei (ak sú stiahnuté). Streamlit je staršie UI; hlavné demo je NEXUS.

## 6.6 Statická ukážka

Vetva `gh-pages` obsahuje statický export webu so snapshotmi odpovedí API (`snapshot/*.json`, `*.md`) a `static-api.js`. Tickety tam nefungujú.
