# 1. Spustenie

## Požiadavky

- Python 3.12 (projekt sa vyvíja na Windows, beží aj na macOS/Linux).
- Závislosti v [`requirements.txt`](../requirements.txt): numpy, pandas, PyYAML, scikit-learn, streamlit, plotly, openai, python-dotenv, astral, defusedxml, certifi, huggingface_hub, pytest.
- Node.js je potrebný len pre niekoľko testov v `tests/test_web.py`. Bez neho sa tieto testy preskočia.

## Inštalácia

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

## Webová aplikácia NEXUS (hlavné demo)

```powershell
.venv\Scripts\python web/server.py
```

Otvorte http://127.0.0.1:8601. Server počúva len na `127.0.0.1` a používa iba štandardnú knižnicu (`ThreadingHTTPServer`). Tickety sa ukladajú do `data/ticketing.db` (mimo gitu).

Statická verzia bez servera je na vetve `gh-pages` (bez ukladania ticketov).

## Streamlit (pôvodné vyšetrovacie UI)

```powershell
.venv\Scripts\python -m streamlit run drhouse/app/streamlit_app.py
```

Beží na porte 8501 (pozri `.claude/launch.json`). V bočnom paneli sa dajú vybrať aj reálne dáta (RCAEval, Huawei), ak sú stiahnuté.

## CLI

```powershell
.venv\Scripts\python -m drhouse.cli hero_dsl --mode hidden --noise 0.5 --seed 0
.venv\Scripts\python -m drhouse.cli <priecinok_s_datasetom>
```

Vypíše textový report. Pri syntetickom scenári na konci porovná verdikt so skutočnou príčinou (`GROUND TRUTH: ... -> CORRECT/WRONG`).

## Testy

```powershell
.venv\Scripts\python -m pytest -q tests
```

`main` musí byť po každom zlúčení zelená. Testy nesmú zapisovať do `data/` (benchmarky majú parameter `--out`).

## Premenné prostredia

| premenná | význam |
|---|---|
| `PERUN_BASE_URL`, `PERUN_API_KEY`, `PERUN_MODEL` | LLM PERUN; čítajú sa z `perun.env` alebo `.env` v koreni repozitára (oba sú v `.gitignore`). Predvolený model `gpt-oss-120b`. |
| `PERUN_BRIEFING_BUDGET` | časový limit pre LLM text v podklade pre technika (`web/briefing.py`) |
| `DRHOUSE_TICKETING_DB` | cesta k SQLite databáze ticketov (predvolene `data/ticketing.db`) |
| `DRHOUSE_SHMU_ENABLED` | zapína zdroj výstrah SHMÚ |
| `DRHOUSE_EXT_TIMEOUT`, `DRHOUSE_EXT_MAX_BYTES`, `DRHOUSE_EXT_OFFLINE_COOLDOWN` | limity HTTP klienta externých dôkazov (`drhouse/external/http.py`) |

Bez PERUN-u funguje všetko okrem LLM textov, abdukcie a LLM baseline. Nikdy necommitujte `perun.env`, `.env` ani stiahnuté dáta (`data/external/`).

## Stiahnutie reálnych dát

Všetko ide do `data/external/` (ignorované gitom). Pozri [05_data_a_benchmarky.md](05_data_a_benchmarky.md).

```powershell
python scripts/download_huawei.py
python scripts/download_telecomts.py
python scripts/download_optical_failure.py
python scripts/download_rcaeval.py
```
