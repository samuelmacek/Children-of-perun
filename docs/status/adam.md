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

## Dotknuté cudzie súbory (prosím skontrolovať)
- `drhouse/core/status.py`: náš `evaluate_status` + `_single_status`; Patrikov wrapper `investigation_status` s `second_cause`/`MULTIPLE` ostal.
- `drhouse/core/report.py`: naše pole `raw_margin`, `flip_margin`, `early_stopped` + Patrikov text pre `MULTIPLE`.
- `web/sk.py` (Patrik): doplnené slovenské preklady nových `status_reasons` (inak `test_web` padal na `Untranslated status`).

## Poznámky
- Nové dôvody stavu sú v kontrakte stále anglické texty v `status_reasons`; kľúče kontraktu sa nezmenili.
