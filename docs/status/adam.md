# Status: Adam (vetva `engine/accuracy-v3`, z `main` ec616ba)

## Teraz: engine nad datasetom v2.2 (28. 11. ~20:00)
- **Kritériá zadania K1-K4 (PERUN audit + PERUN kód, 29. 11.):** report má pri každom kole `info_gain` a `contributions` (ktorý dôkaz posunul ktorú hypotézu, log-LR) a riadok „strongest evidence“ (K4); nový kľúč `source_sensitivity` + sekcia „SOURCE CHECK“: či verdikt stojí na jednom zdroji a či zdroj protirečí ostatným (K3). Verdikty/status nezmenené (syntetický sweep 0 zmien). Guard, ktorý by pri klamúcom zdroji blokoval DIAGNOSED, neprešiel bránou (benchmark „zdroj klame“: 36 prípadov, 2 zlé diagnózy ostali) – nezaradený.
- **Presnosť naučenej KB, fázy 1+2 (PERUN, 28. 11. ~23:30):** fáza 1 = kontroly s prahmi zo splitov plytkého CART stromu (train) + oprava `osnr` -> zdroj `qot`; fáza 2 = pre každý zdroj RandomForest (train) ako dôkaz: jeho pravdepodobnosti sú odvodené KPI s `table_flag` kontrolami, `expects` z out-of-fold predikcií (StratifiedKFold). Engine/status nezmenené. Nová závislosť `scikit-learn`.
  Test split (fit train+val, jeden beh): macro top1 80,5 % -> **86,2 %**, diag_wrong 9,6 % -> **1,0 %**, false_alarm 4,8 % -> **0,1 %**, diag_ok 78,3 % -> 78,0 %. Optical top1 71,2 -> 86,5 %, wrong 9,6 -> 0 %; TelecomTS top1 70,7 -> 78,4 %, wrong 8,6 -> 4,0 %. Na val TelecomTS wrong stúpol na 10,1 % – rozdiel val/test sledovať. Horný odhad (čistý RF): optical 100 %, telecomts 78 % na teste.
- **Pred-freeze opravy z PDF (PERUN, gated, 28. 11. ~22:00):** 1+1b zlyhané pozorovanie = nezistené (do `missing_data`, `ds.quality`, worst-case flip, nikdy „All checks passed“); 2 prázdna/NaN kontrola v `metric_in_windows` -> `None`; 3 DST/offset v `loaders.clean`; 4 `house.accept/verdict` z finálneho statusu, veta o bežnosti, `ACCEPT_POSTERIOR` preč; 6 `confidence_vs_rival` (zapísané v `TEAM.md`); regresné testy `tests/test_engine_regressions.py`. Brána: testy bez nových pádov a bez úbytku testov, syntetický sweep 0 zmien, reálne val: undet/diag_wrong bez zmeny. PERUN dvakrát zmazal celé testovacie súbory – obnovené (`ac5b275`). `web/sk.py` (Patrik): doplnené preklady nových dôvodov.
- **Nové:** `drhouse/data/unified_kb.py` – KB naučená len z `train` splitu (KPI prahy cez informačný zisk, `expects` = vyhladené P(kontrola | trieda), priory stiahnuté k uniformnému). `drhouse/eval/unified_bench.py` – benchmark po splitoch s baseline majority / prior-only / first impression. `tests/test_unified_kb.py`. `drhouse/kb/` ani priory nemenené.
- **Zmena kontraktu `investigation_status` (Patrik, prosím pozri):** platná jednopríčinová diagnóza už nie je zhodená na `UNDETERMINED`, keď je druhá príčina iba podozrivá (nezávislosť nesplnená); `second_cause` sa priloží, status ostane `DIAGNOSED`. Huawei (n=211): diag_ok 10,9 % → 29,9 %, diag_wrong 2,4 % bez zmeny. Overlap bench `--held-out`: bez zmeny (0 wrong_single, 0 false_multiple). Test `tests/test_overlap.py` upravený.
- **Čísla, `unified_bench`, test split (fit train+val, jeden beh, neladené na teste):**

| doména | n | top1 | diag_ok | diag_wrong | first_imp | majority |
|---|---|---|---|---|---|---|
| telecomts (13 tried) | 324 | 70,7 % | 65,7 % | 8,6 % | 54,0 % | 40,7 % |
| optical | 52 | 71,2 % | 67,3 % | 9,6 % | 40,4 % | 50,0 % |
| optical_soft | 29 | 100 % | 100 % | 0 % | 69,0 % | 48,3 % |
| cisco_telemetry | 5 | 80 % | 80 % | 20 % | 80 % | 20 % |
| **macro** | 410 | **80,5 %** | 78,3 % | 9,6 % | 60,8 % | 39,8 % |

- Na `val` (fit train): macro top1 85,9 %, diag_wrong 1,6 %. Test je horší hlavne v diag_wrong (optical false alarm 19 %).
- **Známe limity:** syntetické triedy TelecomTS (buffer_overflow, doppler, faulty_handover, resource_allocation_bug) ~0 %; viac kontrol na triedu (grid na val) zvýšilo zlé diagnózy kvôli korelovaným príznakom (naive Bayes). TelecomTS RSRP je skratka miesta merania (pozri nižšie) – rf_jamming 100 % z nej ťaží. Cisco test má len 5 prípadov.
- Testy: 435 passed, 4 skipped; 5 × `test_web.py` padá len na chýbajúci Node.js na mojom PC.

## Hotové
- **Engine v2** (`drhouse/core/engine.py`, `house.py`, `status.py`, `report.py`): kontrafaktuálny flip-test, jediný zdroj pravdy `house` ↔ `status`, falsifier-safe `early_stop`. Čísla: `docs/engine_perun_eval.md`.
- **Reálne adaptéry + benchmarky**: `drhouse/data/telecomts.py`, `optical_failure.py`, `drhouse/eval/telecomts_bench.py`, `optical_bench.py`.
- **Zjednotený dataset** `data/unified_telco_rca.jsonl` (1 059 incidentov, bez úniku labelov), manifest, data card `data/UNIFIED_DATASET.md`, loader `drhouse/data/unified.py`, build `scripts/build_unified_dataset.py`.
- **Testy** (PERUN, hermetické, bez zásahu do `sys.modules`): `tests/test_core_*_full.py`, `test_data_*_full.py`, `test_eval_benchmarks_full.py`, `test_scripts_full.py`, `test_script_build_unified_full.py`, `test_streamlit_app_full.py`, `test_unified_dataset.py`. Pokrytie `drhouse/` + `scripts/` bolo 100 % pred zlúčením s `main`.
- **Zlúčené s `origin/main`** (bd70726): zachované `overlap.py` / `MULTIPLE` (Patrik) aj abdukcia (Samuel).

- **Integrácia 3 (28. 11. večer)** do `engine/perun-v2`: `origin/main` (Samuelov anti-bias: `bias.py`, `paired_bench.py`), `ui/web-clean` (Patrikov dashboard, 2 commity nad main), `rca/independent-eval` (docs). Konflikt len v `docs/status/samuel-rca.md`, ponechané obe časti. Testy: 404 zelených; 2 testy v `test_web.py` potrebujú Node.js (na mojom PC chýba), `test_scripts_full.py` potrebuje `huggingface_hub` (nie je v `requirements.txt`).
- `ui/design` (Streamlit redesign z 13:41, „not visually verified“) **nezlúčené**: Patrik, je ešte aktuálne?

## Ďalej
- Zefektívnenie enginu (`engine.py`, `primitives.py`) pri zachovaní kontraktu engine → UI.
- Kľúč `anchoring` v `build_report` (návrh Samuela): zatiaľ nepridaný, čaká na súhlas Patrika.

## Teraz: vetva `data/unified-v3` (dataset v2.1, bez úniku)
- Súbory: `scripts/build_unified_dataset.py`, `data/unified_telco_rca.jsonl`, manifest, `data/UNIFIED_DATASET.md` (sekcia 6). Engine, `kb/` ani adaptéry nemenené.
- Opravené: TelecomTS `affected_kpis` (anotácia anomálie, 100 % únik) presunuté do labelov; absolútny čas preč z pozorovaní (TelecomTS normal = rok 2036, 100 % skratka); chronologický split s embargom (predtým 217 časovo prekrytých okien medzi splitmi); optical normal okná s rovnakou dĺžkou ako poruchy (`row_count` skratka 0,87 → preč).
- **Pozor pre engine/pitch:** TelecomTS RSRP oddelí triedy na 100 % (jamming nahrávané pri −73…−81 dBm, normal pri −98…−105 dBm). Je to rozdiel miesta merania, nie príznak jammingu; `rf_phy|strong_rsrp` z neho ťaží.
- Nové splity: train 740 / val 153 / test 156 / embargo 10. Čísla z v2.0 splitov už neplatia.

## Dotknuté cudzie súbory (prosím skontrolovať)
- `drhouse/core/status.py`: náš `evaluate_status` + `_single_status`; Patrikov wrapper `investigation_status` s `second_cause`/`MULTIPLE` ostal.
- `drhouse/core/report.py`: naše pole `raw_margin`, `flip_margin`, `early_stopped` + Patrikov text pre `MULTIPLE`.
- `web/sk.py` (Patrik): doplnené slovenské preklady nových `status_reasons` (inak `test_web` padal na `Untranslated status`).

## Poznámky
- Nové dôvody stavu sú v kontrakte stále anglické texty v `status_reasons`; kľúče kontraktu sa nezmenili.
- **Vetva `data/unified-v3` (Antigravity, 28. 11. večer):** integrované nové reálne open datasety do `unified_telco_rca.jsonl` v2.2 (**3 267 záznamov, 5 domén, 23 kategórií, 0 time-overlaps**):
  - `cisco_telemetry` (Cisco IOS-XR Big-DAMA'18, CDLA-Permissive-1.0) + adaptér `drhouse/data/cisco_telemetry.py` + `cisco_bench.py` (**93,8 % sel_prec**, 68,2 % diag_ok, 4,5 % wrong vs 0 % first_imp)
  - `optical_soft` (Khan et al. JOCN 2023, 5 tried soft failures) + adaptér `drhouse/data/optical_soft.py` + `optical_soft_bench.py` (**100,0 % sel_prec**, 79,4 % diag_ok, 0,0 % wrong vs 39,2 % first_imp)
  - `telecomts` rozšírený cez `--extended` (16 JSONL, 2 471 záznamov, 11 fault tried + 2 normálne)
  - `telco_5g_faults` a TeleLogs **vyradené z unified** (podľa README syntetické dáta), downloadery ostali
  - `sleeping_cell` (ACM TOSN 2022, unsupervised stress-test adaptér `drhouse/data/sleeping_cell.py`)
