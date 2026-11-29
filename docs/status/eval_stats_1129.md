# Štatistiky engine – 29. 11. 2026 (main `da20816`)

Všetko je spustené na aktuálnom `main` vo worktree `eval-wt` (vetva `eval/stats-1129`). Dáta sú len verejné externé datasety stiahnuté projektovými skriptmi (`scripts/download_*.py`) plus syntetické scenáre z `drhouse/data/generator/`. Nič nie je ručne vymyslené ani upravené. Surové výstupy sú v `data/eval_1129/`.

CI95 = Wilsonov 95 % interval. „diag_wrong" = engine povedal DIAGNOSED/MULTIPLE a mýlil sa (hlavná bezpečnostná metrika).

## 1. Unit testy

`python -m pytest -q tests` → **713 passed, 2 skipped** (15:52 min, PYTHONUTF8=1).

## 2. Reálne dáta – engine

### Zjednotený dataset v2.2 (TelecomTS, Optical ARNO, Optical Soft JOCN, Cisco IE)

| split (KB učená na) | n | top1 micro | top1 macro | diag_wrong | sel_prec | undet | first_imp (macro) | majority (macro) |
|---|---|---|---|---|---|---|---|---|
| test (train+val) | 410 | 83,9 % [80,0–87,1] | 88,0 % | **1,0 %** (4/410) [0,4–2,5] | 98,5 % (266/270) | 37,4 % | 85,4 % | 39,8 % |
| val (train) | 418 | 82,3 % [78,3–85,7] | 91,3 % | 4,3 % (18/418) [2,7–6,7] | 91,2 % (187/205) | 33,7 % | 84,1 % | 45,6 % |

Podľa domény (test): optical_soft 100 % top1 / 0 zlých, optical 90,4 % / 0 zlých, telecomts 81,5 % / 1,2 % zlých, cisco 80 % (n=5, malé). Na val tvorí takmer všetky zlé diagnózy TelecomTS (5,5 %).

### Samostatné benchmarky reálnych datasetov

| dataset | n | top1 | diag_ok | diag_wrong | undet | sel_prec | first impression |
|---|---|---|---|---|---|---|---|
| TelecomTS 5G | 494 | 100 % | 73,1 % | 0,0 % | 26,9 % | 100 % | 81,2 % |
| Optical Soft (JOCN 2023) | 97 | 79,4 % | 79,4 % | 0,0 % | 20,6 % | 100 % | 39,2 % |
| Cisco IE telemetry | 22 | 68,2 % | 68,2 % | 4,5 % | 27,3 % | 93,8 % | 0 % |
| Optical Failure (ARNO) | 177 | 63,3 % | 37,3 % | 7,9 % | 54,8 % | 82,5 % | 0 % |
| Huawei alarm storms (gCastle) | 211 | 68,7 % [62,2–74,6], top3 84,8 % | 0,9 % | 0,0 % | **99,1 %** | – | 0 % (loudest 0 %, random 4,8 %) |
| RCAEval RE2-OB + RE2-SS (mikroslužby) | 180 | služba 90,0 % [84,7–93,6], top3 98,9 %; služba+typ 36,1 % | – | – | – | – | 71,7 % |

**Nález – Huawei:** na aktuálnom `main` engine na Huawei takmer vždy abstinuje (209/211 UNDETERMINED), hoci správny vodca je na 1. mieste v 68,7 %. Číslo v `documentation/05_data_a_benchmarky.md` (diag_ok 29,9 %, diag_wrong 2,4 %) už neplatí. Je to následok prísnejšej status poistky. Bezpečné (0 zlých), ale pre porotu treba povedať „top1 69 %, engine sa neodváži tvrdiť". Status som dopočítal vlastným skriptom `scripts/eval_huawei_status.py`, lebo `huawei_bench.py` status nevypisuje.

**Nález – RCAEval:** typ poruchy (cpu/mem/loss…) trafí len v 36,1 %. Najslabšie je to pri loss (3,3 %) a mem (6,7 %), kde lokalizácia služby funguje dobre.

## 3. Engine vs. PERUN vs. Claude na rovnakých slepých prípadoch

Skript `scripts/eval_llm_unified.py`. Vzorka zo **test** splitu, stratifikovaná: do 10 prípadov na (doména, trieda), seed 1129, spolu 166 prípadov. Labely sa odstránia (`unified.strip_labels`) skôr, než prípad niekto vidí. Všetci dostanú ten istý vstup `llm.data_dump(ds)` a ten istý zoznam kandidátov. PERUN = `gpt-oss-120b` cez `llm.naive_baseline` (rovnaký prompt ako v ostatných benchmarkoch). Claude (Claude Code, Opus 5.5) odpovedal na podmnožinu 70 prípadov (do 3 na triedu) zo súboru `judge_blind.md` predtým, než videl pravdu aj verdikty engine. Odpovede sú v `claude_answers.json`.

| metóda | n | top1 micro | top1 macro | poznámka |
|---|---|---|---|---|
| **engine** | 166 | **69,9 %** [62,5–76,3] | 81,0 % | diag_wrong 1,8 % (3/166), undet 51,8 % |
| first impression engine | 166 | 53,6 % | 76,2 % | |
| PERUN gpt-oss-120b | 166 | 16,9 % [11,9–23,3] | 28,3 % | 0 chýb parsovania; v 40 % odpovedí „antenna_failure" |
| engine (podmnožina 70) | 70 | **67,1 %** [55,5–77,0] | 76,3 % | |
| Claude (podmnožina 70) | 70 | 57,1 % [45,5–68,1] | 76,0 % | |
| PERUN (podmnožina 70) | 70 | 17,1 % [10,1–27,6] | 25,8 % | |

Párový McNemar test:
- Engine vs. PERUN (166 prípadov): 88 prípadov správne len engine, 0 len PERUN, p ≈ 6·10⁻²⁷.
- Engine vs. Claude (70 prípadov): 11 vs. 4, p = 0,12, čiže rozdiel nie je štatisticky preukázaný.

Podľa domény (podmnožina 70; engine / Claude / PERUN):

| doména | engine | Claude | PERUN |
|---|---|---|---|
| TelecomTS | 47 % | 26 % | 0 % |
| Optical | 78 % | 78 % | 44 % |
| Optical soft | 100 % | 100 % | 39 % |
| Cisco | 80 % | 100 % | 20 % |

**Férovosť (treba povedať nahlas):**
- `data_dump` obsahuje aj riadky `model_*_p_k`, teda pravdepodobnosti RandomForestu naučeného na train. Claude ich vedome použil (index triedy = abecedné poradie), PERUN zrejme nie. Na optical/cisco je teda Claude čiastočne „čítačka" naučeného modelu, nie nezávislý expert.
- Vzorka je vyvážená podľa tried, preto je top1 engine na TelecomTS nižšie (58,7 %) ako na celom teste (81,5 %), kde prevláda trieda normal_congestion.
- Pri RCAEval je PERUN pri lokalizácii služby porovnateľný s engine (91,7 % vs. 90,0 %, McNemar 7 vs. 10, p = 0,63). LLM teda nie je slabé všade: slabé je pri jemných KPI triedach v TelecomTS a optike.

## 4. Syntetické a robustnostné merania (vlastné generátory, nie externé dáta)

- `benchmark --seeds 4` (n=96): engine 100 %, prior_only a first impression 50 % (na hidden 0 %). Pri chýbajúcom zdroji engine 82,3 %, z toho správne DIAGNOSED 54,2 %.
- `paired_bench` (60 párov): engine 100 % trap aj control, prior_only/first_impression 50 %, contrarian 8,3 %.
- `overlap_bench --held-out`: 20 dvojíc príčin → 10× nájdená jedna, 10× abstencia, 0 zlých párov, 0 falošných MULTIPLE.
- `eig_efficiency`: priemerne 1,83 zdroja (EIG) vs. 2,0 (fixné poradie) vs. 2,27 (náhodne), vždy vyriešené.
- `abduction_bench` (vymazaná príčina): 66,7 % obnovené, 22,2 % úprimná abstencia, **11,1 % zlé tvrdenie**. Kontrola: 0 % falošných spustení.
- `measure_robustness`: poškodenie KB 0,1–0,3 a strata dát 30–80 % → 0 zlých tvrdení, rastie len počet nepotvrdených (pri strate 80 % je to 50 %).
- `measure_external` (reálne počasie Open-Meteo, 6 SK miest): hidden/obvious 50/50 správne, lure scenáre 20/20. Scenár water_ingress je slabý: z 50 prípadov len 1× správne v oboch vetvách a 12 zlých odpovedí.
- `measure_false_lead`: 0 zlých potvrdení.

## 5. Čo z toho plynie

1. Najsilnejší dôkaz pre porotu: na reálnych slepých prípadoch je engine 4× presnejší ako PERUN (70 % vs. 17 %, p < 10⁻²⁶) a pri tvrdení sa mýli len v 1–2 %.
2. Treba aktualizovať čísla Huawei v `documentation/` a v pitchi (abstencia 99 %).
3. Slabiny: Optical ARNO (7,9 % zlých diagnóz), typ poruchy v RCAEval (36 %), water_ingress s reálnym počasím a 11 % zlých tvrdení v abdukcii.

## Reprodukcia

```
python scripts/download_rcaeval.py                       # 180 prípadov RE2-OB/SS, 145 MB
python -m pytest -q tests
python -m drhouse.eval.unified_bench --split test --fit-splits train val --out data/eval_1129/unified_test
python -m drhouse.eval.{telecomts,optical,optical_soft,cisco}_bench --out data/eval_1129/<x>_results.csv
python scripts/eval_huawei_status.py
python -m drhouse.eval.rcaeval_bench --llm --out data/eval_1129/rcaeval_results.csv
python scripts/eval_llm_unified.py sample && python scripts/eval_llm_unified.py engine && python scripts/eval_llm_unified.py perun
python scripts/eval_llm_unified.py score --judge data/eval_1129/claude_answers.json
```
