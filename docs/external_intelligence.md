# External Intelligence (Externé dôkazy)

Modul automaticky získa **reálny externý kontext** (počasie, slnko, oficiálne výstrahy) pre miesto a čas incidentu a odovzdá ho **existujúcemu** diagnostickému enginu. Nevzniká paralelný engine a nevymýšľajú sa pravdepodobnosti.

## Architektúra
```
drhouse/external/
  models.py            IncidentContext, Evidence, ProviderResult, Status/Mode/DataType
  http.py              bezpečný HTTP klient: dôveryhodné hosty, timeout, 1 retry, 429/Retry-After, limit veľkosti, TTL cache
  providers/open_meteo.py      Open-Meteo (forecast / archív ERA5)
  providers/astral_provider.py Astral (offline: východ, západ, súmrak, opakované výpadky vs. západ slnka)
  providers/shmu_alerts.py     SHMÚ CAP 1.2 výstrahy (defusedxml, polygón lat,lon, update/cancel)
  registry.py          metadáta zdrojov (merania, pokrytie, licencie, limity)
  evidence_adapter.py  napojenie na engine cez `external_bindings` v znalostnej báze
  service.py           paralelný beh providerov, izolácia chýb, deduplikácia, porovnanie enginu pred/po
  demo.py              explicitný DEMO režim, scenáre A/B/C (SYNTHETIC)
web/external_api.py    handlery API;  web/server.py  routy
```

**Napojenie na engine (žiadne vymyslené likelihoods):** prípad v `drhouse/kb/telco.yaml` deklaruje
```yaml
external_bindings:
  - source: env
    tables: {sun: astral.sun_table, weather: open_meteo.hourly}
```
Adaptér naplní tieto tabuľky existujúceho zdroja **reálnymi dátami v rovnakej schéme**. Existujúce pozorovania (`onset_sunset`, `rain`), ich očakávania aj výber zdrojov podľa informačného zisku (EIG) potom pracujú s reálnymi dátami. Jadro sa nemení.
- **Všetko alebo nič:** ak sa tabuľka nedá naplniť úplne (výpadok API, mimo pokrytia), zdroj ostane pôvodný. Nedostupné dáta sa nikdy nepoužijú ako negatívny dôkaz.
- **Ostatné údaje sú iba kontext:** nárazy vetra a výstrahy SHMÚ nemajú v báze pozorovanie, preto sa neskórujú.
- **Závislosť dôkazov:** Open-Meteo aj SHMÚ majú rovnakú `dependency_group` (`weather:lat,lon:dátum`). Report to označí (`dependency_notes`) a do skóre ide najviac jedna väzba.
- **Prepojenie s ticketingom:** získanie externých dát nikdy neuzatvára opravné tasky ani tickety.

## API
| metóda | cesta | popis |
|---|---|---|
| GET | `/api/external-sources/status` | zdroje, merania, pokrytie, licencie, limity, `enabled`, posledný stav |
| POST | `/api/incidents/{situation}/external-evidence/refresh` | body `{}` = LIVE; `{"mode":"demo","scenario":"A"\|"B"\|"C"}` = DEMO; voliteľne `latitude`, `longitude`, `incident_start` (ISO s časovou zónou) |
| GET | `/api/incidents/{situation}/external-evidence` | uložené výsledky (deduplikované) |

Odpoveď refresh: `mode` (LIVE/SYNTHETIC), `context` (súradnice, presnosť `city_centroid`/`demo`, čas incidentu, počet opakovaných výpadkov), `results.{open_meteo,astral,shmu_alerts}` (`status`, `mode`, `retrieved_at`, `coverage`, `evidence[]` s `kind/value/unit/observed_at/data_type/dependency_group/source_url/license/detail`, `warnings`, `attribution`), `new_evidence`, `total_evidence`, `engine` (`changed`, `verdict_before/after`, `posterior_diff[]`, `observations_changed[]`, `report.bound/skipped/dependency_notes`).
Stavy: AVAILABLE, NO_RELEVANT_DATA, PARTIAL, UNAVAILABLE, INVALID_INPUT, OUT_OF_COVERAGE, DISABLED. **UNAVAILABLE ani NO_RELEVANT_DATA neznamenajú, že sa jav nestal.**

## Zdroje, licencie, obmedzenia
| zdroj | licencia dát | prístup | obmedzenia |
|---|---|---|---|
| Open-Meteo | CC BY 4.0 | bezplatné hostované API **iba nekomerčne**; limity 600/min, 5 000/h, 10 000/deň ([terms](https://open-meteo.com/en/terms)) | modelové/reanalyzačné hodnoty, nie meranie na mieste; vonkajšia teplota ≠ teplota zariadenia; archív ERA5 má oneskorenie ~5 dní a nenahrádza sa aktuálnym počasím |
| Astral | Apache-2.0 (knižnica), hodnoty vypočítané | offline | zhoda so súmrakom je iba podporný dôkaz; z jedného incidentu sa nerobia silné závery (vzor vyžaduje ≥ 7 dní) |
| SHMÚ OpenData výstrahy | **CC BY 4.0, potvrdené** v https://opendata.shmu.sk/README.txt | HTTPS bez registrácie; SHMÚ uchováva IP 30 dní | archív CAP siaha len **cca 3 týždne** (staršie incidenty: OUT_OF_COVERAGE); výstraha = riziko javu, nie dôkaz, že nastal; výstraha bez geometrie = iba kontext |

Povinné uvedenie v UI: „Meteorologické údaje: Open-Meteo, CC BY 4.0“, „Astronomické údaje: vypočítané pomocou Astral“, „Výstrahy: SHMÚ OpenData, CC BY 4.0“ a pri každom zdroji poznámka „upravené: časovo orezané a agregované“.
Do externých služieb sa posielajú **iba súradnice a dátumy**, žiadne údaje o zákazníkoch.

## Overené naživo (28. 11. 2026)
- **Open-Meteo:** archív aj forecast HTTP 200. Bratislava 14. 10. 2026 (6 h pred incidentom): nárazy vetra max 20,2 km/h, zrážky 0 mm.
- **Astral:** západ slnka v Bratislave 14. 10. 2026 o 18:04.
- **SHMÚ:** index, README a metadáta HTTP 200, štruktúra `cap/RRRRMMDD/HHMM/sk.shmu.meteo.alert.NNNNN.cap.xml` potvrdená. Reálna výstraha pred snehovými závejmi pre Kysucké Nové Mesto správne priradená, Bratislava a Piešťany nie. Reálny CAP je v `tests/fixtures/external/`.
- **Engine s reálnymi dátami (situácia a7):** verdikt sa nezmenil (LED/REIN), pozorovanie `onset_sunset` platí aj so skutočným západom slnka a v časoch sťažností nepršalo.

## Demo režim (offline, SYNTHETIC)
`POST /api/incidents/a7/external-evidence/refresh {"mode":"demo","scenario":"…"}`. Súradnice sú Košice, explicitne označené ako demo. LIVE režim nikdy potichu neprepne na demo.
- **A, porucha po západe slnka:** bez výstrahy (overené pokrytie, NO_RELEVANT_DATA), Astral súmrak, engine bez zmeny.
- **B, meteorologická príčina?:** dážď počas sťažností + syntetická výstraha „pred dažďom“. Engine: voda v kábli **3 % → 29 %**, LED 88 % → 60 % ostáva prvá. Zobrazí sa upozornenie na závislosť Open-Meteo a SHMÚ.
- **C, zavádzajúce počasie:** búrka a výstraha „pred búrkami“, ale mimo časov sťažností. Engine **bez zmeny**, počasie systém neoklame.

## Konfigurácia
`DRHOUSE_EXT_TIMEOUT` (s, predvolene 8), `DRHOUSE_EXT_MAX_BYTES` (5 MB), `DRHOUSE_SHMU_ENABLED=0` (vypne SHMÚ). API kľúč netreba. Prechod na platené Open-Meteo alebo vlastnú inštanciu: zmeniť URL konštanty v provideri alebo adaptéri, engine sa nemení.

## Testy
```
PYTHONUTF8=1 python -m pytest -q tests/test_ext_*.py                   # offline, mock HTTP
DRHOUSE_LIVE_TESTS=1 python -m pytest -q tests/test_ext_integration.py -k live   # živý smoke test
```

## Nový provider
1. Trieda s `source_id`, `source_name`, `fetch(ctx) -> ProviderResult`, bez vymýšľania dát pri chybe.
2. Zápis do `registry.SOURCES` a `live_providers()`.
3. Ak má napĺňať existujúcu tabuľku enginu, builder v `evidence_adapter.py` a väzba `external_bindings` v znalostnej báze.
