# 5. Dáta a benchmarky

## 5.1 Syntetické scenáre (`drhouse/data/generator/`)

Každý scenár má variant `hidden` (skutočná je skrytá príčina) a kontrolný variant `obvious` (samozrejmé vysvetlenie je správne) a šum 0–1. Systém, ktorý vždy volí „čudnú“ odpoveď, na kontrolách zlyhá.

| scenár | prípad v KB | samozrejmé vysvetlenie | skrytá príčina |
|---|---|---|---|
| `hero_dsl` | `dsl_evening_outage` | preťažený uplink vo večernej špičke | LED pouličné osvetlenie po západe slnka → impulzný šum REIN |
| `cell_gps` | `cell_morning_degradation` | ranná špička dochádzajúcich | žeriav tieni GPS anténu → strata synchronizácie |
| `churn_sms` | `churn_spike` | zľava konkurencie | upomienkový job nad starými dátami → falošné SMS o pozastavení |

```python
from drhouse.data.generator import make, make_raw
ds = make("cell_gps", mode="obvious", noise=0.6, seed=3)   # make = vygeneruj + clean()
```

Ďalšie generátory: `overlap.py` (dve súčasné príčiny pre overlap benchmark), `extra_causes.py` (ďalšie varianty príčin), `diagnostics.py`, `common.py` (spoločné pomôcky).

**Seedy:** vývoj na seedoch 100–103 / 200–205, odložená sada 700–709. Čísla do prezentácie len z odložených seedov.

## 5.2 Reálne datasety

Sťahujú sa skriptmi do `data/external/` (mimo gitu). Adaptér prevedie dáta na `Dataset` a prípad KB.

| dataset | licencia | skript | adaptér | benchmark |
|---|---|---|---|---|
| Huawei alarm storms (gCastle, NeurIPS 2023 CSL) | MIT | `download_huawei.py` | `data/huawei_alarms.py` | `eval/huawei_bench.py` |
| TelecomTS 5G (jamming, interferencia, preťaženie…) | MIT | `download_telecomts.py` | `data/telecomts.py` | `eval/telecomts_bench.py` |
| Optical Failure (Ericsson SPO 1400, ARNO testbed) | výskumná, InRete Lab | `download_optical_failure.py` | `data/optical_failure.py` | `eval/optical_bench.py` |
| Optical Soft Failure (Khan et al., JOCN 2023) | výskumná | `download_optical_soft.py` | `data/optical_soft.py` | `eval/optical_soft_bench.py` |
| Cisco IE Streaming Telemetry (BGP clear, port flap) | CDLA-Permissive-1.0 | `download_cisco_telemetry.py` | `data/cisco_telemetry.py` | `eval/cisco_bench.py` |
| RCAEval (mikroslužby; Pham et al., arXiv:2412.17015) | MIT | `download_rcaeval.py` | `data/rcaeval.py` | `eval/rcaeval_bench.py` |
| Sleeping Cell LTE KPI (ACM TOSN 2022) | výskumná | `download_sleeping_cell.py` | `data/sleeping_cell.py` | len stress-test (bez labelov) |
| Telco 5G Faults, TeleLogs | Apache-2.0 / MIT | `download_telco_5g_faults.py`, `download_telelogs.py` | – | vyradené zo zjednoteného datasetu (syntetické podľa README) |

## 5.3 Zjednotený dataset (`data/unified_telco_rca.jsonl`, v2.2)

- 3 267 incidentov, 5 domén: telecomts 2 471, optical 354, huawei 211, optical_soft 194, cisco_telemetry 37.
- Splity: train 2 274 / val 448 / test 444 / embargo 101. Optical a TelecomTS chronologicky 70/15/15 s embargom proti časovému prekryvu; Huawei náhodne so seedom po sieťach.
- Pozorovateľné polia (`incident_id`, `domain`, `symptom_summary`, `kpi_summary`, `evidence`, `split`, …) sú oddelené od labelov (`ground_truth`, `provenance`). Audit úniku: 0 prekryvov medzi splitmi, žiadny absolútny čas v pozorovaniach.
- Data card: [`data/UNIFIED_DATASET.md`](../data/UNIFIED_DATASET.md), manifest s SHA-256: `data/unified_telco_rca_manifest.json`.
- Build: `python scripts/build_unified_dataset.py` (`--validate` overí prekryvy).

```python
from drhouse.data import unified
for rec in unified.iter_unified(split="val", include_labels=False):   # predvolene include_labels=True!
    ...
clean = unified.strip_labels(rec)         # kópia bez ground_truth a provenance
unified.verify_integrity()                # True, ak SHA-256 a počet riadkov sedia s manifestom
```

**Pozor:** RSRP v TelecomTS oddelí jamming od normálu na 100 %, ale je to rozdiel miesta merania, nie príznak jammingu. Pri interpretácii výsledkov TelecomTS to treba spomenúť.

## 5.4 Naučená znalostná báza (`drhouse/data/unified_kb.py`)

Pre každú doménu sa KB učí **iba z `train` splitu**:
- pozorovania = binárne KPI kontroly `kpi ≥ t` / `kpi ≤ t`; prahy z deliacich bodov plytkého CART stromu,
- pre každý zdroj RandomForest, ktorého pravdepodobnosti sú ďalšie kontroly; `expects` z out-of-fold predikcií (StratifiedKFold),
- `expects` = vyhladené P(kontrola | trieda), priory = frekvencie stiahnuté k rovnomernému rozdeleniu, aby base-rate poistka mala zmysel,
- KPI sú zoskupené do zdrojov (RF/PHY, MAC, prevádzka, optický výkon, …), takže engine stále vyšetruje zdroj po zdroji.

```python
from drhouse.data import unified, unified_kb
from drhouse.core.engine import Engine
model = unified_kb.fit("telecomts")             # učí sa na split == "train"
ds, kb = unified_kb.load_record(record, model)  # record z unified.load_unified()
inv = Engine(ds, kb).run()
```

## 5.5 Benchmarky (`drhouse/eval/`)

| príkaz | čo meria | výstup |
|---|---|---|
| `python -m drhouse.eval.benchmark --seeds 4 [--llm]` | syntetické scenáre × hidden/obvious × šum; baseline `prior_only`, `first_impression`, voliteľne `llm_naive` | `data/benchmark.csv` |
| `python -m drhouse.eval.unified_bench --split val` | zjednotený dataset; KB učená na train. Pre test: `--split test --fit-splits train val`. Baseline majority, prior-only, first impression | `data/out/` |
| `python -m drhouse.eval.huawei_bench` / `telecomts_bench` / `optical_bench` / `optical_soft_bench` / `cisco_bench` / `rcaeval_bench` | jednotlivé reálne datasety | `data/<názov>_results.csv` |
| `python -m drhouse.eval.overlap_bench [--held-out]` | dve súčasné príčiny (`MULTIPLE`) | stdout |
| `python -m drhouse.eval.paired_bench` | párové porovnanie engine vs. LLM baseline (Samuel) | `data/paired_results.csv` |
| `python -m drhouse.eval.abduction_bench` | open-world abdukcia (hypotézy mimo KB) | `data/abduction_results.csv` |
| `python -m drhouse.eval.eig_efficiency` | koľko kôl ušetrí výber zdrojov podľa EIG | `data/eig_efficiency.csv` |

Metriky: `top1` (správny vodca), `diag_ok` (`DIAGNOSED` a správne), `diag_wrong` (`DIAGNOSED` a zle – hlavná metrika bezpečnosti), `undetermined`, `sel_prec` (presnosť medzi diagnostikovanými), `false_alarm`.

Merania cez celú webovú cestu (`web.api.investigate`): `scripts/measure_external.py`, `measure_extra_causes.py`, `measure_false_lead.py`, `measure_robustness.py`. Výstupy v `docs/status/measure-*.txt`.

## 5.6 Posledné zverejnené čísla

Prevzaté z `docs/status/adam.md` a `docs/engine_perun_eval.md`; pred použitím v prezentácii ich treba znovu spustiť na aktuálnom `main`.

- Syntetika, odložené seedy 700–709, plné dáta: hidden 100 % správne / 0 % zle; obvious 97,5 % / 0 %. Open-set (vymazaná skutočná príčina): 0 % zlých tvrdení.
- Zjednotený dataset v2.2, test split (KB na train+val): macro top1 86,2 %, diag_wrong 1,0 %, false_alarm 0,1 %. Na val (KB na train) macro top1 91,3 % (handoff 29. 11.).
- Huawei (n = 211): diag_ok 29,9 %, diag_wrong 2,4 %.
