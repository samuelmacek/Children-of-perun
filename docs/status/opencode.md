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

## BOD 3 – Prehľadnejší výsledok (úloha 2)

### Čo som zmenil
- `web/api.py` – každá podporujúca odpoveď „nie“ dostane `why_supports`
  vypočítané z `expects` vedúcej hypotézy a najbližšej alternatívy. Veta
  vysvetlí, prečo neprítomnosť javu podporuje vedúcu príčinu; neopakuje len
  nameranú hodnotu a nič nedopočítava mimo KB.
- `web/static/app.js` – výsledok má hore `result-summary`: záver, presne dva
  najsilnejšie dôkazy a odporúčaný krok. Ostatné bloky sú v zbaliteľných
  sekciách: prečo tento záver a celé znenie dôkazov, čo by zmenilo záver
  a oplatí sa opravovať, podobné situácie, overenie po oprave, ako engine
  vyberal zdroje a interpretácia. Graf sa vykreslí až po otvorení sekcie.
- `web/static/diagnostic-explanation.js` – prázdna sekcia „Čo ešte chýba“ sa
  už nevykreslí.
- `web/static/result-viz.js` – karta dôkazu zobrazí aj vysvetlenie podporujúceho
  „nie“.
- `tests/test_result_summary.py` – 14 testov: vysvetlenie „nie“ pre všetky
  situácie, iba dva dôkazy v hornej sumári, odporúčaný krok, zbalené sekcie,
  skrytie prázdneho „Čo ešte chýba“ a falošný DOM pre `a7`, `j5`, `b4`.

### Testy
- `tests/test_result_summary.py` – 14 passed.
- `tests/test_web.py::test_screen_fake_dom_smoke` – passed.
- Plný beh: `639 passed, 9 skipped, 14 warnings in 141.20s`.

### Čo nie je overené
- Vzhľad zbalených sekcií a grafu na skutočnom zariadení; overené len
  štruktúrou a falošným DOM.
- Znenie `why_supports` je odvodené z `expects`; nie je to kalibrovaná
  pravdepodobnosť a tak je aj formulované.

**BOD 3 HOTOVÝ**

## BOD 4 – Falošná stopa v Skúške naslepo (úloha 4)

### Čo som zmenil
- `web/api.py` – `investigate(..., lead=...)` vie do **simulovaných** dát pridať
  zavádzajúcu stopu: dážď v čase začiatku alebo nepravdivú poznámku technika
  (porucha karty pri DSL, zmena softvéru pri mobilnej sieti). Stopa sa pridáva
  až po vygenerovaní dát, mení sa iba kópia datasetu; generátory ani KB sa
  nemenia a `lead` je súčasťou cache kľúča.
- `web/simulate.py` – `LEADS` podľa typu siete, voľba v `start()`, uloženie
  baseline verdiktu a v `reveal()` polia `fooled`, `changed`,
  `baseline_verdict`, `lead_verdict`, `lead_target`. `fooled` znamená, že
  vedenie sa zmenilo presne na cieľ stopy; `changed` je širšie.
- `web/static/simulate.js` – výber „Zavádzajúca stopa (simulácia)“ a po
  odhalení veta, či sa systém nechal nachytať, s porovnaním pred/po.
- `web/sk.py` – doplnený preklad statusu „Observed symptoms explained by no
  known hypothesis“; bez neho skúška pri `unknown` + stopa spadla na
  netranslated vete. Doplnené aj preklady otázok pokrytia.
- `scripts/measure_false_lead.py` – meranie na nových náhodných seedoch
  (`--runs`, `--conditions`), vypisuje každé zlyhanie.
- `tests/test_false_lead.py` – 9 testov: voľby stôp, deterministická zmena
  verdiktu na seede 0, polia po odhalení, správna/nesprávna oprava pre oba
  typy sietí a oba režimy, koncový bod opravy a slovenský status pokrytia.

### Meranie (29. 11. 2026, 30 behov na kombináciu)
Plný výstup je v `docs/status/measure-false-lead.txt`.

| sieť · stopa · podmienky | výsledok |
|---|---|
| DSL · dážď · bežné / šum | 30/30 správne, stopa nezmenila vedenie |
| DSL · technik · bežné / šum | 30/30 správne, stopa nezmenila vedenie |
| mobil · technik · bežné | 14 správne, 16× správna príčina viedla bez potvrdenia; systém nepotvrdil cieľ stopy |
| mobil · technik · šum | 13 správne, 17× správna príčina viedla bez potvrdenia |
| DSL · dážď · chýbajúci zdroj | 16 správne, 14× správna príčina viedla bez potvrdenia |
| DSL · technik · chýbajúci zdroj | 17 správne, 13× správna príčina viedla bez potvrdenia |
| mobil · technik · chýbajúci zdroj | 14 správne, 16× sa vedenie zmenilo na „Chyba po aktualizácii programu“ (cieľ stopy), ale systém ho **nepotvrdil** |
| DSL · dážď · príčina mimo KB | 29× bez potvrdenia, 1× sa vedenie zmenilo na vodu (seed 645248) |
| DSL · technik · príčina mimo KB | 30× bez potvrdenia |
| mobil · technik · príčina mimo KB | 14× bez potvrdenia, 16× systém potvrdil nesprávnu príčinu; baseline už pred stopou viedol „Chyba po aktualizácii programu“, takže to nie je účinok stopy |

Zlyhania sú zapísané aj so seedmi v uvedenom súbore. Pri mobilnej sieti
a chýbajúcom OSS zdroji je stopa reálne silná: zmení vedenie na svoj cieľ,
hoci ho nepotvrdí. Pri `unknown` je 16 potvrdení nesprávnej príčiny už
pred pridaním stopy; stopa ich nezvýšila.

### Testy
- `tests/test_false_lead.py` – 9 passed.
- Plný beh: `639 passed, 9 skipped, 14 warnings in 141.20s`.

### Čo nie je overené
- Meranie je syntetické a závislé od náhodných seedov; čísla nie sú
  pravdepodobnosťou zlyhania v reálnej sieti.
- „Nachytať sa“ je definované ako zmena vedenia na cieľ stopy, nie ako
  potvrdenie; UI to tak aj rozlišuje.

**BOD 4 HOTOVÝ**

## BOD 5 – Overenie po oprave (úloha 6)

### Čo som zmenil
- `web/simulate.py` – `repair(token, kind)` vygeneruje nový dataset po
  simulovanej oprave. Pri správnej oprave sa dotknutá ulica/DSLAM/stanovište
  po čase opravy správa ako kontrolná skupina (CRC, SNR, resyncs, drop rate)
  a zmiznú jeho pôvodné tikety/alarmy. Pri nesprávnej oprave sa rovnako
  „opraví“ iný, rovnako veľký prvok a dotknutý zostane bez zmeny.
- `web/simulate.py` – porovnanie pred/po: pri DSL počet ohlásení na dotknutú
  linku a deň a priemerné CRC, pri mobilnej podiel meraní nad prahom 2,5 %
  vypadnutých hovorov a priemer. `receded` je odvodené z týchto čísel, nie
  z odpovede.
- `web/static/simulate.js` – po odhalení pribudnú dve tlačidlá „Simulovať
  správnu opravu“ a „Simulovať nesprávnu opravu“; výsledok ukáže pred/po,
  cieľ opravy a vetu, či príznaky ustúpili. Všetko je označené ako simulácia,
  nie skutočná oprava ani meranie zo siete.
- `tests/test_false_lead.py` – testy oboch opráv pre DSL aj mobil, oba režimy
  (hidden/obvious), a koncový bod `/api/simulate/repair`.

### Testy
- `tests/test_false_lead.py` – 9 passed (spolu s bodom 4).
- Plný beh: `639 passed, 9 skipped, 14 warnings in 141.20s`.

### Čo nie je overené
- Simulácia nepozná skutočný zásah ani čas opravy; čas je pevne 10 dní po
  začiatku a dáta po oprave sú odvodené z kontrolnej skupiny.
- Neoverené na skutočnom zariadení; overené API a falošný DOM štruktúrou.

**BOD 5 HOTOVÝ**

## ÚLOHA 1 – Tickety: výsledok → ticket → úloha a „Viac porúch v okolí“

### Čo som overil
- Dočasná databáza `$TMPDIR/opencode-tix/ticketing.db` a dočasný server na
  `127.0.0.1:8799`; `data/ticketing.db` ani server používateľa na porte 8601
  som nemenil.
- Výsledok `#result/a7` → „Vytvoriť ticket a opravu“ vytvoril ticket a opravu
  (`REPAIR`) a prepojil ich. Detail ticketu aj detail úlohy sa vykreslili bez
  chýb v konzole. Oprava je zámerne `RELATED`; povinnou ju určuje supervízor,
  preto ticket spočiatku ukazuje „Chýba povinná oprava“.
- Rovnakú cestu som overil pre supervízora aj operátora. Pozorovateľ ju pred
  opravou videl, ale dostal 403; po oprave vidí len vysvetlenie.
- Karta „Viac porúch v okolí“ pre tri tickety z jedného miesta (`12058083`,
  Staré Mesto) sa zobrazila s počtom 3. „Vytvoriť spoločnú úlohu“ vytvorila
  jednu `DIAGNOSTIC` úlohu a prepojila všetky tri tickety ako `RELATED`.
- Overil som aj zlyhané kroky: pri 500 po `POST /api/links` sa pri ďalšom
  pokuse nevytvoril druhý ticket ani druhá úloha a po oprave sa otvoril
  existujúci ticket.
- Kontrola 1280×800 a 375×812: výsledok aj karta zhluku bez vodorovného
  pretečenia a bez chýb v konzole.
- Opakovaný beh testov: `662 passed, 9 skipped, 14 warnings`.

### Čo som zmenil v `web/static/tickets.js`
- `linkOnce` považuje 409 pri `POST /api/links` za už vykonané prepojenie.
  Tým sa po strate odpovede (server prepojenie už vytvoril, ale prehliadač
  dostal 500) druhý pokus nezasekne na „Údaje sa medzitým zmenili“ a neostane
  na výsledku ani na formulári. Použité pri výsledku, novom tickete s opravou,
  pridávaní práce a pripájaní existujúcej práce.
- Retry stav výsledku (`resultRetry`) prežíva prekreslenie výsledku, takže
  zmena roly po zlyhanom kroku nevytvorí duplicitný ticket/úlohu.
- Pozorovateľ nedostane tlačidlo „Vytvoriť ticket a opravu“; vidí vysvetlenie
  vrátane svojej roly. Pri zmene roly na obrazovke výsledku sa výsledok
  prekreslí, takže sa tlačidlo správne objaví/zmizne.
- Pridal som `tests/test_ticketing_ui.py`: falošný DOM + Node overuje rolu
  pozorovateľa, retry po 409 a prežitie retry stavu pri prekreslení.

### Nálezy mimo `tickets.js` (nezmenené)
- Karta „Viac porúch v okolí“ ostáva po vytvorení spoločnej úlohy a dovoľuje
  vytvoriť ďalšiu diagnostiku. Zistil som to na tickete #1, ktorý mal po
  druhom kliknutí dve `DIAGNOSTIC` úlohy. Príčina je vo `web/clusters.py`
  (zhluk nevie o existujúcich väzbách) a `web/static/clusters.js`; nie je to
  chyba `tickets.js`.
- Router nereaguje na `hashchange`: po načítaní stránky zmena
  `location.hash` (napr. z `#tickets` na `#ticket/1`) obrazovku nezmení.
  Priamy štart na danom hashi funguje. Príčina je v `web/static/router.js`.
- Server (`drhouse/ticketing/service.py`) dovoľuje operátorovi cez API
  zmeniť `REQUIRED_REPAIR` na `RELATED` aj odpojiť povinnú opravu. UI to
  operátorovi skrýva, ale server to neodmietne; podľa `docs/navod_tickety.md`
  to patrí supervízorovi.

### Čo nie je overené
- Skutočný Windows a iný prehliadač než Chromium; overené boli len
  simulované Windows podmienky v Úlohe 2.
- Súbeh viacerých používateľov na tej istej databáze a skutočné siete/DB.
- Karta zhluku po vytvorení úlohy je známy nález, nie opravená vec.

**ÚLOHA 1 HOTOVÁ**

## ÚLOHA 2 – Čistá kópia podľa README

### Čo som overil
- Čistý klon commitu `59fbc65` (`git clone --no-hardlinks`) v dočasnom
  priečinku, nové venv a `pip install -r requirements.txt`; inštalácia
  prešla.
- `python -m drhouse.cli hero_dsl --mode hidden --noise 0.5` → exit 0,
  správny záver `rein_led`.
- `python -m drhouse.eval.benchmark --seeds 4` → exit 0, vytvoril
  `data/benchmark.csv`.
- `python -m pytest -q tests` → **654 passed, 9 skipped**.
- Streamlit `python -m streamlit run drhouse/app/streamlit_app.py`
  (headless) → HTTP 200 na lokálnom porte.
- CRLF simulácia Windows: klon s `core.autocrlf=true` mal CRLF v `.py`,
  `.js` a `README.md`, dáta zostali LF podľa `.gitattributes`; CLI aj plný
  pytest prešli (`654 passed, 9 skipped`).
- Ne-UTF-8 locale: `PYTHONUTF8=0 PYTHONCOERCECLOCALE=0 LC_ALL=C LANG=C`
  (preferred encoding `US-ASCII`); CLI, benchmark aj plný pytest prešli
  (`654 passed, 9 skipped`).
- Cesta s medzerou a diakritikou (`…/opencode clean – škola`): CLI,
  benchmark a vybrané testy prešli (`130 passed, 1 skipped`).

### Nálezy
- **README neúplne inštaluje závislosti.** Príkaz v README nainštaluje len
  `numpy pandas pyyaml streamlit plotly pytest openai python-dotenv`, ale
  `requirements.txt` obsahuje aj `scikit-learn`, `astral`, `defusedxml`
  a `certifi`. S venv podľa README `pytest -q tests` skončí 10 chybami pri
  zbieraní (`ModuleNotFoundError: astral/defusedxml/sklearn`). Správny postup
  je `pip install -r requirements.txt`.
- Streamlit sa spustí aj bez týchto balíkov (HTTP 200), ale úplná testovacia
  sada bez nich neprejde. Neoveroval som všetky interakcie Streamlitu.
- `requirements.txt` pinuje presné verzie; na Windows som ich wheels
  neoveroval.
- Niektoré čítania CSV nemajú explicitné `encoding="utf-8"`
  (`drhouse/core/loaders.py`, `drhouse/app/views.py`, externé datasety).
  Pri Windows cp1250 môže ísť o mojibake alebo chybu; demo z README a testy
  tadiaľto neprechádzajú, preto to nechávam ako nález.
- Skutočný Windows, PowerShell, `py -3.12` a Windows konzola neboli
  overené; CRLF, `US-ASCII` locale a cesty s diakritikou sú len simulácia.

**ÚLOHA 2 HOTOVÁ**
