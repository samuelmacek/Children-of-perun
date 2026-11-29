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

## Integrácia do `main` (28. 11.): hotové
Do `main` som zlúčil `rca/independent-eval` + `engine/overlap` (obsahuje `engine/undetermined`) + `ui/web-clean`. Merge bol bez konfliktov.
- **Patrik:** 3 testy webu padali až v kombinácii UI a overlap enginu (nepreložené `status_reasons`). Doplnil som 2 preklady do `web/sk.py`.
- Codex review potom našiel a opravil (Codex, overené testami):
  1. pád Streamlitu na kroku Evidence (DuplicateElementId, mapa sa vykreslila 2×),
  2. `second_cause` sa nedostal do web API / app.js / exportov. Teraz sa zobrazuje „Možná druhá príčina“, pri `MULTIPLE` obaja podozriví.
- **Na rozhodnutie Patrika:** redizajn Streamlitu odstránil PERUN tlačidlá (House voice-over, „What else could it be?“ zo starej `streamlit_app.py`). Vrátiť do nového UI?
- Stav `main`: 72 testov zelených (bez lokálnych LANL testov). Naše benchmarky dávajú po zlúčení rovnaké čísla (Huawei top-1 65,4 %, RE2-TT AC@1 80 %).
- Odporúčanie: pokračujte vo svojich vetvách od nového `main` (`git pull --rebase origin main`).

## LANL (bonus, ak zostane čas)
Iba DNS nestačí: útočník C17693 má v celom DNS logu len 132 dotazov, takže zdroj útoku sa medzi kandidátmi neobjavil ani raz (0/301). Kontroly bez útoku sú správne v 98 %. Ďalší krok sú sieťové toky (flows). Sťahovanie beží (server ho prerušuje, pokračuje sa s `-C -`). Kód zatiaľ len lokálne.

## Nové v `main` (commit bd70726): na pitch a „wow“ demo
1. **Abdukcia: „LLM navrhne, dáta rozhodnú“** (`drhouse/core/abduction.py`, API `abduce(ds, case=None)`).
   Ak engine nevie diagnostikovať, PERUN navrhne nové hypotézy aj s predpoveďami. Engine ich otestuje a prijme len tie, ktorých predpovede prežijú.
   - Test so skutočnou príčinou vymazanou z KB (seedy 300–303, 12 prípadov): **8/12 nájdené**, 2/12 čestne „neurčené“, 2/12 zle.
   - Kontroly s plnou KB (24): abdukcia sa **nespustila ani raz**, všetky diagnózy ostali správne.
   - **Demo:** hero_dsl seed 301 bez `rein_led`. Najprv „neurčené“ (voda 28 %), potom PERUN navrhne „LED streetlight interference“, ktorá má 9 potvrdených a 0 vyvrátených predpovedí, výsledok DIAGNOSED.
   - **Patrik/UI:** návrh tlačidla „Objednať nový test“ pri stave UNDETERMINED, ktoré zavolá `abduce` a ukáže `proposals` (`confirmed_by`, `refuted_by`) + `after`.
2. **Efektivita výberu dát** (`drhouse/eval/eig_efficiency.py`, seedy 300–309): skrytú príčinu nájde po **2,67 zdrojoch** (pevný checklist 3,0, náhodné poradie 3,55).
3. `scripts/perun_codegen.py` (PERUN píše súbor podľa `docs/specs/*.md`) a `scripts/perun_review.py` (PERUN review diffu). Obe šetria tokeny.

## Integrácia 2 do `main` (commit 2843a6d, 28. 11. pred 17:00)
Zlúčené: `ui/web-clean` (Patrik, NEXUS UI) + `engine/perun-v2` (Adam, kontrafaktuálny flip test, TelecomTS/Optical) + naše docs. **103 testov zelených.**
- **Adam + Patrik, prosím potvrďte** riešenie konfliktu v `drhouse/core/status.py`: Adamov `evaluate_status` = `_single_status`, nad ním Patrikova vrstva druhej príčiny v `investigation_status`.
- **Patrik:** pri konflikte v `web/static/app.js` som vzal celý tvoj prepis. Blok „Možná druhá príčina“ z našej opravy tam teda chýba. API ho však posiela (`report.second_cause`), stačí ho zobraziť.
- `web/sk.py`: doplnené SK texty pre Adamove nové `status_reasons`.
- Na Windowse treba 3 webové testy spúšťať s `PYTHONUTF8=1` (čítajú súbory bez `encoding='utf-8'`). Padajú aj na samotnej `ui/web-clean`.

## Práve robíme (vetva `rca/anti-bias`): prosím nekolidovať
Podľa výskumu konkurencie (incident.io, Traversal, Grafana, Instana, Ada, DXplain…) sú najobhájiteľnejšie novinky:
1. **Anchoring Meter**: nový súbor `drhouse/core/bias.py`, funkcia `anchoring_report(eng, inv) -> dict`. Pre top hypotézy počíta prior → násobok z dôkazov → posterior, ďalej koľko záveru je z dôkazov a koľko z prioru, posun prvého dojmu (ADS) a anchor risk. Obsahuje aj vetu „prvý dojem → verdikt → prečo sa zmenil“.
2. **Párový anti-bias benchmark**: nový súbor `drhouse/eval/paired_bench.py`. Rovnaký scenár a seed raz s klamlivou stopou (hidden) a raz s pravdivou (obvious). Meria hidden accuracy, „obvious-is-true“ specificity, balanced accuracy a anti-contrarian skóre proti baselinom (prior-only, contrarian, LLM).
- **Na jadro (`engine.py`, `status.py`, `report.py`, `house.py`) ani na UI nesiaham.**
- **Návrh kontraktu (Adam/Patrik, potvrďte):** pridať do `build_report` kľúč `anchoring` = výstup `anchoring_report`. Kým nepotvrdíte, je to iba samostatná funkcia, ktorú si UI môže zavolať.

## Hotové: anti-bias (vetva `rca/anti-bias`, zlúčené do `main`)
**Párový benchmark** (`python -m drhouse.eval.paired_bench --llm`, seedy 400–409 nikdy nepoužité pri ladení, šum 0,3 a 0,6, 60 párov):

| metóda | pasca (zrejmé klame) | kontrola (zrejmé je pravda) | vyvážená | oba svety páru správne |
|---|---|---|---|---|
| **náš engine** | **100 %** | **100 %** | **100 %** | **100 %** |
| PERUN LLM (gpt-oss-120b, naivne „aká je príčina?“) | 65 % | 55 % | 60 % | 22 % |
| zrejmá odpoveď / prvý dojem | 0 % | 100 % | 50 % | 0 % |
| contrarian („vždy odporuj“) | 17 % | 0 % | 8 % | 0 % |

**Anchoring Meter** (`drhouse/core/bias.py`, `anchoring_report(eng, inv)`): riziko kotvy HIGH v 100 % pascí a v 0 % kontrol. Engine nevyhlásil ani jednu nesprávnu diagnózu (claim precision 100 %).

**Známy limit (Codex review):** generátor pri hidden a obvious ťahá trochu iný šum, takže páry majú rovnaký scenár, seed aj šum, ale nie bit po bite identické svety.

**Patrik:** pre UI je pripravené `anchoring_report(eng, inv)["headline"]` (prvý dojem → verdikt → prečo → varovanie) a `ledger` (prior → násobok dôkazov → posterior). **Adam/Patrik:** súhlasíte s kľúčom `anchoring` v `build_report`?

## UI kontrola NEXUS na `main` 961cade (29. 11. ráno): pre Patrika
Prešiel som lokálne (`python web/server.py`, 1280 × 800): prehľad, celé vyšetrovanie a7, výsledok, externé dôkazy, tickety. Hlavný tok funguje: a7 skončí REIN 89 % DIAGNOSED, pás „Ako sa menil názor“ sedí so `docs/scenar_dema.md` a externé dôkazy sa načítajú (počasie, slnko; SHMÚ správne „Mimo pokrytia“).

**Na opravu pred demom:**
1. **Navigácia z výsledku:** na `#result/a7/4` klik na „Tickety“ v ľavom menu zmení adresu na `#tickets`, ale obrazovka ostane na výsledku. Pomôže až znovunačítanie stránky. Zrejme chýba prekreslenie pri `hashchange`.
2. **Prehľad ukazuje 6 z 9 situácií:** chýbajú churn situácie e8 Nitra, f3 Košice, j5 Poprad („Typy príznakov: Internet · Mobil“). Scenár dema ale ide na **j5 Poprad**. Ak sú skryté zámerne, treba k nim cestu z prehľadu, inak ich doplniť.
3. **Prázdne tickety:** „Zatiaľ žiadne tickety“. Pre demo by pomohlo pár ukážkových ticketov (napr. a7 s nutnou opravou), alebo krok v scenári „Vytvoriť ticket a opravu“ z výsledku.

**Drobnosť:** karta počasia má nadpis „Počasie (posledné hodiny)“, ale ukazuje údaje k času incidentu (14. 10.). Návrh: „Počasie v čase incidentu“.
