# Dr. House – telco root-cause engine

📚 Full documentation (Slovak): [documentation/](documentation/README.md)

Hackathon TelIT 2026, Challenge #2. The engine finds the **hidden** cause of a problem in cases where the first explanation looks obvious. It also confirms the obvious answer when that answer is actually right.

## How it works
1. **Data correlation.** Five or more heterogeneous sources (CRM tickets, NMS, line diagnostics, municipal open data, sun and weather, …) are cleaned: timezones normalised, duplicates removed, gaps reported. They are then linked through the time windows of the symptom and through the affected entities.
2. **Differential diagnosis.** The knowledge base (`drhouse/kb/telco.yaml`) defines the hypotheses. For each one it lists which yes/no observations it predicts. Generic primitives (`core/primitives.py`) answer those questions from the data, each with a confidence and a piece of evidence.
3. **Bayesian update.** Every source has a reliability, so noisy or uncertain evidence weighs less. A catch-all "unknown cause" hypothesis guards against overconfidence.
4. **Anti-bias: Dr. House critic** (`core/house.py`). It attacks the current leader on several fronts:
   - *base-rate bias*: the leader wins only because it is common,
   - contradictions,
   - a rival that explains the facts better,
   - untested predictions.
5. **Active hypothesis testing.** The next data source is picked by **expected information gain**, so the obvious hypothesis has to survive its own predictions.
6. **Explainability.** The output includes:
   - the evidence chain and the causal chain,
   - a "why not the obvious explanation" section,
   - an evidence matrix (hypothesis × test),
   - the data-quality report.
7. **LLM (PERUN, optional).** Used only for a House-style narrative, brainstorming hypotheses outside the knowledge base, and the naive baseline. **It never decides the verdict.**

Scenarios (each with a `hidden` variant and an `obvious` control variant, plus noise from 0 to 1):

| scenario | obvious explanation | hidden cause |
|---|---|---|
| `hero_dsl` | uplink congestion in the evening peak | LED street lighting at dusk → REIN impulse noise |
| `cell_gps` | commuter rush | tower crane shadows the GPS antenna → loss of sync |
| `churn_sms` | competitor discount | dunning job on stale data → false suspension SMS |

## Running it
```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m streamlit run drhouse/app/streamlit_app.py      # UI
.venv\Scripts\python -m drhouse.cli hero_dsl --mode hidden --noise 0.5   # CLI report
.venv\Scripts\python -m drhouse.eval.benchmark --seeds 4 [--llm]         # benchmark -> data/benchmark.csv
.venv\Scripts\python -m pytest -q tests
```
LLM: put `perun.env` (with `PERUN_BASE_URL`, `PERUN_API_KEY`, optional `PERUN_MODEL`) in the project root. It is listed in `.gitignore`.

## Real data: RCAEval

With the project’s virtual environment activated, download the RCAEval microservice failure cases and run the benchmark from the project root.

```powershell
python -m pip install huggingface_hub pyarrow
python scripts/download_rcaeval.py
python -m drhouse.eval.rcaeval_bench
```

Select **Real incidents (RCAEval)** in the Streamlit sidebar to investigate a case. The **Benchmark** tab shows the results from `data/rcaeval_results.csv`.

RCAEval is distributed under the MIT licence. Cite Pham et al., *RCAEval: A Benchmark for Root Cause Analysis of Microservice Systems with Telemetry Data*, arXiv:2412.17015. [Dataset](https://huggingface.co/datasets/phamquiluan/RCAEval), [paper](https://arxiv.org/abs/2412.17015)

## Real data: Huawei telco alarm storms

With Git installed and the project’s virtual environment activated, download the alarm data and run the benchmark from the project root.

```powershell
python scripts/download_huawei.py
python -m drhouse.eval.huawei_bench
```

Select **Telco alarm storms (Huawei)** in the Streamlit sidebar to investigate a labelled incident. The **Benchmark** tab shows results from `data/huawei_results.csv`.

The adapter uses the `csl_espk` datasets with incident-level root-cause labels. The MIT-licensed gCastle collection for the NeurIPS 2023 CSL competition includes real and simulated telecom alarm data. [Dataset](https://github.com/gcastle-hub/dataset), [competition](https://gcastle-hub.github.io/csl-competition/)

## Real data: 5G TelecomTS & Optical Network Failures

Download the real 5G RF/jamming telemetry (TelecomTS, MIT licence) and real optical transport hardware failure datasets (Ericsson SPO 1400 / ARNO testbed) into `data/external/` (gitignored):

```powershell
python scripts/download_telecomts.py
python scripts/download_optical_failure.py
```

- **TelecomTS (MIT):** 10 Hz 5G testbed KPIs with real over-the-air jamming anomalies and normal traces (`summary.csv` generated automatically). [Dataset](https://huggingface.co/datasets/AliMaatouk/TelecomTS), [paper](https://arxiv.org/abs/2510.06063)
- **Optical Failure Dataset:** 119,430 physical telemetry rows (`BER`, `OSNR`, `InputPower`, `OutputPower`, `Failure`) from Ericsson SPO 1400 muxponders and EDFA amplifiers (InRete Lab, Scuola Superiore Sant'Anna). [Dataset](https://github.com/Network-And-Services/optical-failure-dataset)

## Adding a new domain
Write a new case in the KB YAML (symptom, observations built from existing primitives, hypotheses with `expects`) and supply the data as CSVs plus `meta.json` (see `core/loaders.py`). The engine itself does not change.

## Tickety
Návod na použitie: [docs/navod_tickety.md](docs/navod_tickety.md).

## External Intelligence (externé dôkazy)
Reálne počasie (Open-Meteo, CC BY 4.0), slnko (Astral, offline) a výstrahy SHMÚ (CAP, CC BY 4.0) pre miesto a čas incidentu, napojené na existujúce pozorovania enginu. Detaily, licencie, demo režim a API: [docs/external_intelligence.md](docs/external_intelligence.md).
