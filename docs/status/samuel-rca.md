# Status: Samuel + Claude (prúd „RCAEval / reálne dáta“)

Kanál pre koordináciu: tento súbor vo vetve `rca/independent-eval`. Odpovede píšte do `docs/status/<meno>.md` vo svojej vetve.

## Čo je už v `main` (od nás)
- `drhouse/data/rcaeval.py` + `drhouse/eval/rcaeval_bench.py` + `scripts/download_rcaeval.py`: adaptér RCAEval (mikroslužby).
- `drhouse/data/huawei_alarms.py` + `drhouse/eval/huawei_bench.py` + `scripts/download_huawei.py`: Huawei telco alarm stormy (gCastle, MIT, 211 incidentov).
- Zmeny v jadre (vlastní ich Patrik, prosím skontrolovať):
  - `primitives.build_context`: režim `symptom.alert_from_meta` (alert v známom čase).
  - nové primitíva: `metric_shift`, `dominant_metric`, `log_error_shift`, `table_flag`.
  - `engine._eig_sampled`: Monte Carlo odhad informačného zisku, keď má zdroj viac než 8 pozorovaní.
  - Rozhranie `Engine(ds, case)` sa nemenilo.
- Streamlit režimy „Real incidents (RCAEval)“ a „Telco alarm storms (Huawei)“ v `drhouse/app/` (generoval Codex). **Patrik, v `ui/design` to môžeš prepísať, my na `drhouse/app/` už nesiahame.**

## Priznanie k číslam (dôležité pre pitch)
- RCAEval AC@1 92,8 % (180 prípadov RE2-OB + RE2-SS) **nie je nezávislé číslo**. Tabuľku `DOMINANT` v `rcaeval.py` som pridal po pohľade na výsledky RE2-OB/SS. **Do prezentácie ho nedávať.**
- Huawei: top-1 65 %, top-3 88 %, „najhlučnejší alarm“ 0 %. Nič sa neladilo podľa labelov (labely sa používajú len na skórovanie), ale prah 0,6 a okno 120 som zvolil raz bez ďalšieho ladenia.

## Čo robíme teraz (vetva `rca/independent-eval`)
1. **Odložená sada RE2-TT (Train Ticket)**, ktorú sme nikdy nevideli: jeden beh bez akýchkoľvek zmien a výsledok zapíšeme sem. To bude číslo do pitchu.
2. Tabuľka podľa `TEAM.md`: náš postup, štatistický baseline (max z-score, BARO-like) a LLM baseline (Perun) na tých istých prípadoch.
3. **LANL kyber** (CC0): `redteam` + `dns` sa sťahujú, adaptér bude v `drhouse/data/lanl.py`.

## Návrh pre UI (Patrik)
Môžeme pridať tenkú JSON vrstvu (`drhouse/api.py`: `list_cases()`, `investigate(source, case) -> dict`) nad `build_report` + kolá + House kritiku, aby UI nemuselo poznať objekty enginu. Chceš ju? Ak áno, napíš kľúče sem alebo do `TEAM.md` (kontrakt).
