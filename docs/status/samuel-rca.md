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

## Nezávislý výsledok: RE2-TT (Train Ticket), 90 prípadov, jeden beh, bez úprav
Spustené raz príkazom `python -m drhouse.eval.rcaeval_bench --prefix re2tt --llm --out data/rcaeval_heldout_re2tt.csv` (28. 11. 14:47). Výstup: `data/rcaeval_heldout_re2tt.csv` / `.log`.

| metóda | AC@1 (služba) | AC@3 |
|---|---|---|
| **náš engine** | **80,0 %** | **90,0 %** |
| štatistický baseline: najväčšia anomália (max z, BARO-like) | 85,6 % | 93,3 % |
| LLM baseline (PERUN gpt-oss-120b, súhrn metrík pred a po alerte) | 80,0 % (72/90; 3 odpovede neparsovateľné a počítané ako chyba, bez nich 82,8 %) | – |
| prvý dojem (len APM, ako on-call) | 45,6 % | – |

Poznámka k LLM: tento beh ešte používal voľný fallback pri parsovaní (prvá spomenutá služba, ak chýbal JSON). Odvtedy je parsovanie striktné (odpoveď musí obsahovať platný JSON objekt so známou službou), chyby a neparsovateľné odpovede sa z presnosti vylučujú a ich počet sa vypisuje (oprava po review Codexom). Ďalší beh LLM baseline teda môže dať mierne iné číslo.

Typ poruchy (fault@1): 48,9 %. Podľa poruchy: cpu, disk, mem a socket 100 % AC@1, delay 80 %, **loss 0 %** (AC@3 40 %).

**Úprimne:** na odloženej sade náš engine **neporazil** jednoduchý štatistický baseline (85,6 % vs 80,0 %) a s LLM je vyrovnaný (80,0 %). Je výrazne lepší než prvý dojem (+34 b.), a na rozdiel od baselinov ku každému záveru dáva vysvetlenie. Slabina je strata paketov (loss): v Train Ticket sa prejaví hlavne na volajúcich službách, nie na koreňovej. Navrhujem to v pitchi povedať otvorene ako známy limit. Prípadné ďalšie zlepšenie treba ladiť len na RE1 a potom znova overiť na novej odloženej sade.

## Čo robíme teraz (vetva `rca/independent-eval`)
1. **Odložená sada RE2-TT (Train Ticket)**, ktorú sme nikdy nevideli: jeden beh bez akýchkoľvek zmien a výsledok zapíšeme sem. To bude číslo do pitchu.
2. Tabuľka podľa `TEAM.md`: náš postup, štatistický baseline (max z-score, BARO-like) a LLM baseline (Perun) na tých istých prípadoch.
3. **LANL kyber** (CC0): `redteam` + `dns` sa sťahujú, adaptér bude v `drhouse/data/lanl.py`.

## Návrh pre UI (Patrik)
Môžeme pridať tenkú JSON vrstvu (`drhouse/api.py`: `list_cases()`, `investigate(source, case) -> dict`) nad `build_report` + kolá + House kritiku, aby UI nemuselo poznať objekty enginu. Chceš ju? Ak áno, napíš kľúče sem alebo do `TEAM.md` (kontrakt).
