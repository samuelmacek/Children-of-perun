# Status: Adam (vetva `engine/perun-v2`)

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
