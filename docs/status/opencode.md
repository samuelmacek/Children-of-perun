# OpenCode / NEXUS – stav prác

Aktualizované po každej úlohe. Pracovný priečinok: `~/dr-house/team-web-clean`.

## Úloha 0 – uzavretie rozrobeného jadra

### Čo som zmenil
- `drhouse/core/composite.py` – jediné miesto na výpočet podpory druhého zdroja
  poruchy (`suspicions`). `evaluate` používa aktuálneho vedúceho (`inv.verdict`),
  vyžaduje dve odlišné pozitívne pozorovania na oboch stranách, nezávislosť,
  prírastok pokrytia a jednoznačnosť. Pôvodná heuristika `residual_overlap`
  zostala zachovaná: `independent` znamená dve pozorovania s rôznymi zdrojmi na
  každej strane a práve jedného kandidáta.
- `drhouse/core/overlap.py` – `residual_overlap` deleguje výpočet podpory na
  `composite`, ale vracia pôvodný tvar aj pôvodný význam `independent`.
  Slabá dvojica sa stále vráti s `independent=False`, jediné podozrivé
  pozorovanie druhú príčinu nevytvorí.
- `drhouse/core/status.py` – pokrytie (`coverage`), nevysvetlené príznaky,
  fáza a ďalší krok sú súčasťou stavu. Poistka pokrytia sa vyhodnocuje až po
  dvojici; príznaky, ktoré odporujú vedúcemu, nesmú potlačiť oprávnené
  `MULTIPLE`. Stub engine bez `obs_defs`/`ds` nespadne.
- `drhouse/core/evidence.py` – robustnosť voči zdrojom bez `title`, engine bez
  `ctx`/`obs_defs` a tabuľkám bez `source_of`. Chýbajúca hodnota zostáva
  `None` (nikdy sa nemení na dôkaz neprítomnosti).
- `drhouse/core/openworld.py` – chýbajúci záznam bez `title` nespadne.
- `drhouse/core/report.py` – report obsahuje `quality`, `sensitivity`,
  `composite`; composite dostáva `inv`, takže jeho „single“ sedí s verdiktom.
  Textový report vypisuje fázu, kvalitu dôkazov, citlivosť a composite.
- `drhouse/data/generator/diagnostics.py` – scénáre s vlastnou KB cez
  `ds.meta["kb"]` (`unknown_disease`, `alarm_storm`) majú
  `kb_artificial=True` a `kb_note`; sú to ručne zostavené ukážky, nie dôkaz
  presnosti.
- `tests/test_core_new_modules.py` – 9 nových testov pre coverage, evidence,
  sensitivity, openworld, composite a regresnú kontrolu demo čísel + nových
  kľúčov reportu.

### Porovnanie demo prípadov s hodnotami pred zmenou
Hodnoty sú z `web.api.investigate_situation` (vedúca hypotéza, skóre v %, stav).

| prípad | očakávané | zistené | rozdiel |
|---|---|---|---|
| `a7` | 57 preťaženie, 31 voda, 42 voda, 83 rušenie (DIAGNOSED), 89 | presne tak | žiadny |
| `j5` | 67, 76, 71, 64; všetky UNDETERMINED | presne tak | žiadny |
| `b4` | 73, 90, 95, 96, 96; od kroku 1 DIAGNOSED | presne tak | žiadny |

Nové moduly teda nemenia skóre ani stav žiadneho demo kroku. Test to
zamyká (`test_demo_numbers_and_new_report_contract`).

### Testy
`python -m pytest -q tests` → **560 passed, 9 skipped** (predtým 546 passed,
5 failed, 9 skipped; pôvodných 551 testov + 9 nových). Existujúce testy som
neupravoval.

### Čo nie je overené
- Zobrazenie nových schopností v UI (patrí k úlohe 3 / A).
- Správanie na reálnych dátach; všetko overené len na syntetických scenároch.
- `kb_artificial` je zatiaľ len metadata; žiadna obrazovka ho ešte nezobrazuje.

## Úloha 1 – zrozumiteľné vety o nameraných hodnotách

### Čo som zmenil
- `web/sk.py` – vety v bloku „Namerané hodnoty“ boli surové (kódy stĺpcov,
  jednotky bez kontextu, mätúce poradie). Prepísal som ich na krátke slovenské
  vety s diakritikou: čo bolo namerané, v akej jednotke a aký je to druh dôkazu.
  Význam čísel som overoval v `drhouse/core/primitives.py` (prahy, smery,
  jednotky), nie premenovaním hodnôt.
- `tests/test_sk_evidence_text.py` – testy pre karty, alarmy, nástup oproti
  západu slnka a dážď; test prejde všetky situácie a všetky pozorovania a
  vyžaduje, aby sa reťazec „Namerané hodnoty“ už nikde nevyskytol.
- Pôvodné testy som neupravoval.

## Nové zistenia jadra (opravené pred bodom 1)

### Čo som zmenil
- `drhouse/core/evidence.py` – kontroly hodnôt (zamrznutá/duplicitná/
  nepravdepodobná hodnota) sa teraz spúšťajú aj pre tabuľky bez časového stĺpca.
  Predtým sa také tabuľky ticho obchádzali.
- `drhouse/core/evidence.py` – váhy závislostí a `aggregate_log_likelihood`
  zoraďujú pozorovania nezávisle od testovanej hypotézy (deterministický
  `obs_id` ako rozlíšenie poradia). Poradie už nezvýhodňuje jednu hypotézu.
- Testy: `test_evidence_value_checks_run_without_time_column`,
  `test_dependency_weights_do_not_depend_on_hypothesis`.
- V UI ani dokumentácii netvrdím, že sa tlmenie (damping) uplatňuje: v demo
  dátach nemá žiadna skupina viac ako jedno meranie. `why.quality.dependency_note`
  to hovorí explicitne.

## BOD 1 – Analytika `#analytics`

### Čo som zmenil
- `web/analytics.py` – celý dátový podklad pre obrazovku: časový vývoj príznaku
  a nástup, porovnanie dotknutej a kontrolnej skupiny v rovnakých hodinách,
  rozpad podľa lokality/odvetvia/bunky/DSLAM/karty/ulice/modelu modemu (počet
  a podiel v populácii), súbeh príznaku s alarmami, zmenami, povoleniami,
  počasím a slnkom na jednej osi (výslovne označený ako súbeh, nie dôkaz),
  matica hypotéza × meranie so skóre po krokoch, pokrytie a nevysvetlené
  príznaky, spoľahlivosť a závislosti, kontradikcie a odporúčaný ďalší krok
  z `d.decision` (bez prepočítavania).
- Zdrojové hradlo: používajú sa len zdroje, ktoré sú povolené a už preverené.
  Vypnutý alebo nepreverený zdroj sa v grafoch neobjaví. Prázdny graf je
  nahradený vetou, ktorá vysvetlí, ktoré dáta chýbajú.
- Každý graf, číslo a položka sa dá prekliknúť na zdrojové záznamy
  (`openHistoryRecords`, `openGroup`, `openData`).
- `web/static/analytics.js`, `web/static/analytics.css` – vykreslenie výhradne
  z API podkladu, žiadne `innerHTML` s dátami, bez emoji.
- `web/server.py` – `/api/analytics-report` vráti analytickú správu na stiahnutie
  (`analytics_markdown`).
- `web/sk.py` – `NEXT_ACTIONS`/`next_action()` pre slovenské odporúčanie.
- `tests/test_analytics.py` – 17 testov: úplnosť a JSON bezpečnosť podkladu,
  hradlovanie zdrojov, rozpad proti inventáru, záverečné why/next, slovenský
  markdown a skutočný renderer s falošným DOM pre `a7`, `c9`, `e8`, `j5`
  (každé kliknutie musí otvoriť záznamy).
- `sensitivity.py` neopakuje „Čo by zmenilo záver“ z `decision.py`; počíta
  leave-one-group-out a je vystavená samostatne.

### Pozorované správanie
- `a7`: pokrytie v kroku 0 je 0,69 a na konci 1,0; záverečný ďalší krok je
  „Overené všetkými dostupnými zdrojmi.“
- `c9`/`e8`: matica a rozpad sa menia podľa preverených zdrojov; prázdne
  grafy nahrádza veta o chýbajúcich dátach.
- Node smoke renderer: 9 situácií × kroky 0/2/999, 2960 kliknutí, 426 skupín,
  bez výnimky.

### Testy
- `tests/test_analytics.py` – 17 passed.
- `tests/test_core_new_modules.py` – 11 passed.
- `tests/test_web.py` – 62 passed (v čase bodu 1).

### Čo nie je overené
- Reálne dáta a živé zdroje; všetko je overené na syntetických scenároch.
- Vzhľad na veľmi malých obrazovkách bol overený len v prehliadači s falošným
  DOM, nie na skutočnom zariadení.

**BOD 1 HOTOVÝ**

## BOD 2 – Trasa na mape (B, B2, B3)

### Čo som zmenil
- `web/topology.py` – samostatný, výslovne označený ukážkový súbor topológie
  a polôh. Syntetické dáta nemajú súradnice ani dopravnú topológiu, preto sú
  uzly, trasy, výseče aj počty závislých prvkov ilustračné. Stredy miest
  pochádzajú z offline zoznamu `web/places.py`; nič sa nevydáva za skutočnú
  sieť operátora.
- `hero_dsl`: jadro → ústredňa/DSLAM → linková karta → ulica a dotknuté linky.
- `cell_gps`: dotknuté bunky/sektory → vysielač → prenosová trasa → agregačný
  uzol → jadro. Sektory sú výseče.
- Príčina sa zvýrazní iba pri `DIAGNOSED`; inak je miesto „podozrivé,
  nepotvrdené“. Pred preverením zdrojov sa príčina nezobrazí vôbec.
- Každý úsek má typ (optika/rádio/prístup), názvy oboch koncov, stav a štýl
  čiary; kliknutie ukáže, čo úsekom prechádza. Dotknuté územie vypisuje
  ulice/sektory a počty liniek/buniek z dát incidentu. Tvar pokrytia je
  ukážkový odhad, populáciu ani zákazníkov z dát neodvodzujeme.
- Možné súvislosti: spoločná zaznamenaná zmena/zariadenie (`change_log`,
  `overlap.shared_change_suspicions`), spoločný vyššie položený uzol ukážkovej
  trasy a blízkosť cez `web/clusters.py`. Vždy „možná súvislosť, nepotvrdená“;
  blízkosť sama nemení skóre ani stav a nezávislé poruchy sa nespájajú.
- `web/api.py` – `route_situation()`; `web/server.py` – `/api/route` a
  `/api/map-points` (súradnice oddelené, aby tvar `/api/situations` zostal
  rovnaký).
- `web/static/route-map.js` – vykreslenie trasy, výsečí a markerov nad
  existujúcim `DrMap` (`window.DrMap.tileMap` z `places.js`). Žiadna nová
  mapová knižnica.
- `web/static/route-screen.js` – obrazovka trasy: banner ukážky, legenda,
  stav príčiny, dopad, zoznam úsekov, zasiahnuté územie, možné súvislosti,
  odkazy do incidentu a Analytiky; klik na prvok otvorí jeho záznamy/alarmy.
- `web/static/overview.js` – prehľadová aj celoštátna mapa používajú ten istý
  `DrMap`. Pribudli prepínateľné vrstvy (trasy, zasiahnuté územie, možné
  súvislosti), filter typu, počty incidentov po krajoch, výber incidentu a
  predvolené „len vybraný incident a súvislosti“. Pribudol odkaz na trasu a
  spoločnú úlohu. Pri vybranom incidente sa mapa priblíži na jeho obec.
- `web/static/app.js` – mapa incidentu, analytika a detail oblasti používajú
  spoločnú trasu; odkazy z incidentu, výsledku a tiketu vedú na trasu.
- `web/static/route.css` – responzívna výška máp, legenda, vrstvy; offline
  dlaždice sa nahradia schematickou mapou s vysvetlením, atribúcia
  OpenStreetMap zostáva.
- `tests/test_route.py` – 25 testov: JSON bezpečnosť a ukážkové označenie,
  žiadna príčina pred zdrojmi, podozrivé miesto pri `UNDETERMINED`, hradlovanie
  zdrojov, typy a konce úsekov, výseče a počty z incidentu, súvislosti ako
  nepotvrdené, trasa v reporte, spoločný komponent, falošný DOM legenda
  a zhrnutie, samostatné `/api/map-points`, vrstvy celoštátnej mapy.

### Čo nie je overené
- Skutočná geografia a skutočná sieť operátora: všetky polohy a trasy sú
  ukážkové. OSM stožiare a vedenia sú len podklad.
- Reálne dlaždice a mobilné zariadenia; overené je responzívne CSS a správanie
  s falošným DOM, nie na fyzickom telefóne.
- Súvislosti sú heuristiky; v demo dátach chýba `incident_links`, takže silnejší
  dôvod zatiaľ vychádza zo spoločného `change_log`.

**BOD 2 HOTOVÝ**
