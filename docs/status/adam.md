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
