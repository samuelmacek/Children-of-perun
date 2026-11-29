# 3. Engine Dr. House (`drhouse/core/`)

## 3.1 Dátový model (`events.py`, `loaders.py`)

| trieda | polia | význam |
|---|---|---|
| `Source` | `name`, `title`, `tables`, `reliability` (0–1, predvolene 0,9), `tz`, `time_cols` | jeden systém (CRM, NMS…); môže vlastniť viac tabuliek |
| `Dataset` | `scenario`, `case`, `tables`, `sources`, `truth`, `quality`, `meta` | jeden prípad. `case` je id prípadu v KB. `truth` je skutočná príčina (len syntetika a benchmarky). `meta["kb"]` môže niesť vlastnú (naučenú) KB. |

- `save_dataset` / `load_dataset(path, with_truth=False)` ukladajú dataset ako CSV tabuľky + `meta.json`. Pravdu načítajú, len keď o to požiadate.
- `clean(ds)` prevedie časy do `Europe/Bratislava` (vrátane DST a offsetov), odstráni duplikáty a každý krok zapíše do `ds.quality`.
- `timeline(ds)` zloží udalosti zo všetkých tabuliek do jednej časovej osi (pre UI).

## 3.2 Znalostná báza (`drhouse/kb/telco.yaml`)

KB obsahuje **prípady** (`cases`). Prípad je trieda symptómu:

```yaml
cases:
  dsl_evening_outage:
    title: Evening DSL outages in one neighbourhood
    symptom: {source: crm, table: tickets, time: time, entity: line_id,
              filter: {category: [vypadok, pomaly]}, bin: 2h, min_count: 2, pad: 1h}
    inventory: {table: inventory, key: line_id}
    initial_sources: [crm]          # čo vidí operátor na začiatku
    external_bindings: [...]        # voliteľné: reálne externé dáta do existujúceho zdroja
    observations:
      util_high:
        question: Is the DSLAM uplink saturated (>85 %) while customers complain?
        primitive: metric_in_windows
        sources: [nms]
        params: {table: nms_util, value: uplink_util_pct, op: ">", threshold: 85, ...}
    hypotheses:
      congestion:
        name: ...
        obvious: true               # "samozrejmá" odpoveď, kritik ju preveruje prísnejšie
        prior: 0.45
        mechanism: ...
        chain: [...]                # kauzálny reťazec pre report
        action: ...                 # odporúčaný zásah
        expects: {util_high: 0.9, line_errors: 0.2, ...}   # P(pozorovanie = ÁNO | hypotéza)
```

- Nevymenované `expects` sú neutrálne (0,5). Engine ich orezáva na interval 0,02–0,98.
- Každý prípad má hypotézu `unknown` (neznáma príčina) ako poistku proti prílišnej istote.
- Pozorovanie môže mať `group`. Pozorovania s rovnakou skupinou alebo s id v tvare `ENTITA|kontrola` sa považujú za jednu udalosť (pozri 3.5).

Prípady v `main`:

| prípad | scenár | počiatočný zdroj | hypotézy (prior) |
|---|---|---|---|
| `dsl_evening_outage` | `hero_dsl` | `crm` | congestion 0,45 ★, card_fault 0,20 ★, cpe_firmware 0,10, water_ingress 0,08, rein_led 0,04, unknown 0,05 |
| `cell_morning_degradation` | `cell_gps` | `kpi` | commuter_load 0,45 ★, hw_fault 0,20 ★, sw_regression 0,15, interference 0,10, gps_timing 0,04, unknown 0,06 |
| `churn_spike` | `churn_sms` | `crm` | competitor_price 0,45 ★, tariff_backlash 0,25 ★, network_quality 0,12, false_suspension 0,04, unknown 0,05 |

★ = `obvious`. Skryté príčiny (rein_led, gps_timing, false_suspension) majú zámerne nízky prior.

Pre reálne datasety sa KB **učí** z `train` splitu (`drhouse/data/unified_kb.py`) alebo ju zostaví adaptér; pozri [05_data_a_benchmarky.md](05_data_a_benchmarky.md).

## 3.3 Kontext a primitívy (`primitives.py`)

`build_context(ds, case)` z tabuľky symptómu vyrobí:
- **časové okná**: časové koše (`bin`) s aspoň `min_count` záznamami, rozšírené o `pad` a zlúčené,
- **začiatok (`onset`)**: prvý „horúci“ deň, po ktorom nasledujú ďalšie do 3 dní (inak prvé okno),
- **dotknuté entity**: entity s aspoň `min_entity_count` záznamami v oknách,
- väzbu na inventár.

Prípady typu monitoring (`alert_from_meta`, napr. RCAEval) berú okno priamo z `meta.alert_time` / `meta.end_time`.

Primitívy sú generické otázky ÁNO/NIE. Každá vráti `ObsResult(value, confidence, evidence, details)`; `value=None` znamená „nedá sa otestovať“.

| primitíva | otázka |
|---|---|
| `concentration` | sú dotknuté entity sústredené na jednu hodnotu atribútu z inventára (ulica, karta, model modemu)? |
| `metric_in_windows` | prekračuje metrika prah v oknách symptómu (podiel okien alebo porovnanie s kontrolnou skupinou)? |
| `onset_tracks_reference` | sleduje denný začiatok chýb referenčný čas (napr. západ slnka) lepšie ako pevný čas? |
| `event_near_onset` | stala sa udalosť (stavebné práce, zmena SW, ponuka konkurencie) tesne pred začiatkom? |
| `alarm_overlap` | prekrývajú sa alarmy daného typu s oknami symptómu? |
| `entity_event_precedes` | predchádza udalosť (napr. SMS) symptómu u tej istej entity? |
| `time_of_day_share` | aký podiel symptómov padá do zvoleného pásma dňa? |
| `symptom_value_share` | aký podiel záznamov má danú hodnotu (napr. dôvod odchodu)? |
| `metric_shift` | posunula sa metrika po alerte robustne (medián/MAD)? |
| `dominant_metric` | je daný typ metriky najsilnejšou anomáliou služby? |
| `log_error_shift` | začala služba po alerte logovať chyby? |
| `table_flag` | generická kontrola predpočítanej štatistiky entity (používa naučená KB) |

## 3.4 Bayesovská aktualizácia (`engine.py`)

Pre každé zmerané pozorovanie `m`:

- efektívna istota `c = 0.5 + (confidence − 0.5) · reliability`, ďalej zmenšená faktorom kvality (`quality_factor`); vždy v intervale 0,5–0,99. Pre `value=None` je `c = 0.5`.
- vierohodnosť `P(m | h) = c·p + (1−c)·(1−p)` pre ÁNO (doplnok pre NIE), kde `p = expects[h][m]`.
- posterior = prior × súčin vierohodností, normalizovaný. Spoľahlivosť viacerých zdrojov jedného pozorovania je ich minimum.

Engine počíta aj **posterior s rovnomerným priorom** (`posterior_uniform`). Ten ukazuje, čo hovoria samotné dôkazy bez vplyvu bežnosti príčiny.

## 3.5 Kvalita a závislosť dôkazov (`evidence.py`)

- `assess_measurement` označí podozrivú telemetriu (zamrznutá séria, staré dáta, duplikáty, nezmyselné hodnoty, neúplné stĺpce) a vráti `factor`, ktorý zníži váhu merania. Meranie sa nikdy neprevráti na opak a `None` sa nikdy nezmení na „nie je“.
- `aggregate_log_likelihood` (zapnuté parametrom `temper=True`, predvolene áno): pozorovania z jednej skupiny (rovnaký `group` alebo rovnaká entita pred `|`) nie sú nezávislé potvrdenia. Najsilnejšie má váhu 1, k-te ďalšie `1/√(k+1)`. Je to konzervatívna heuristika, nie kalibrovaná pravdepodobnosť.

## 3.6 Aktívne testovanie hypotéz (`Engine.run`)

```
dostupné = initial_sources
opakuj:
    zmeraj všetky pozorovania, ktorých zdroje sú dostupné
    spočítaj posterior a posterior_uniform
    pre každý zostávajúci zdroj spočítaj očakávaný informačný zisk (EIG)
    kritik (house.critique) + stav (status.evaluate_status)
    zapíš kolo (Round)
    ak early_stop a stav DIAGNOSED a žiadny zostávajúci zdroj nemá netestovaný silný falsifikátor vodcu: skonči
    ak nezostal zdroj: skonči
    pridaj zdroj s najvyšším EIG
```

- **EIG** = entropia aktuálneho posteriora − očakávaná entropia po výsledkoch nových pozorovaní. Pre ≤ 8 nových pozorovaní sa počíta presne cez všetky kombinácie, inak Monte Carlo (150 vzoriek, pevný seed). Istota zdroja pri plánovaní je `min(0.95, 0.5 + 0.4·reliability)`.
- **Early stop** (`Engine(ds, early_stop=True)`, predvolene vypnuté) skončí, iba ak žiadny zostávajúci zdroj nemá pozorovanie s `expects` vodcu ≥ 0,80 alebo ≤ 0,20.
- Výsledok je `Investigation` s kolami (`rounds`), meraniami (`measured`), verdiktom (`verdict` = argmax posteriora v poslednom kole) a `early_stopped`.

## 3.7 Kritik Dr. House (`house.py`)

V každom kole napadne vedúcu hypotézu a vráti body na vysvetlenie (`points`):

| druh | kedy |
|---|---|
| `bias` | vodca vedie len vďaka vysokému prioru (s rovnomerným priorom by vyhrala iná hypotéza), alebo je „samozrejmý“ a žiadny zmeraný fakt ho nepodporuje |
| `rival` | rival vysvetľuje konkrétne pozorovanie výrazne lepšie (rozdiel > 0,4) |
| `untested` | existuje nezmerané pozorovanie, kde sa predpoveď vodcu líši od priemeru ostatných o > 0,3; uvedie zdroj, ktorý ho otestuje |
| `contradiction` | silné rozpory s predpoveďami vodcu |

O prijatí (`accept`) kritik nerozhoduje sám. Deleguje to na `status.evaluate_status`, takže kritik a report si nikdy neprotirečia.

## 3.8 Rozhodnutie o stave (`status.py`)

`evaluate_status` vráti `DIAGNOSED`, alebo `UNDETERMINED` so zoznamom dôvodov. `DIAGNOSED` nastane, iba ak neplatí žiadna z poistiek:

| poistka | podmienka pre `UNDETERMINED` | konštanta |
|---|---|---|
| neznáma príčina | vodca je `unknown` | |
| **flip test** (najhorší prípad) | pre niektorého rivala: `raw_margin − worst_shift ≤ 0,25`, kde `worst_shift` je súčet najhorších možných log-LR posunov zo všetkých nezozbieraných alebo zlyhaných pozorovaní | `FLIP_SAFETY_BUFFER` |
| úzky náskok | log-odds vodca vs. najbližší rival < 0,40 | `MIN_LOG_ODDS_MARGIN` |
| open-set | z kľúčových predpovedí vodcu (`expects` ≥ 0,75) sa splnilo < 60 %, alebo žiadna nebola zmeraná, alebo žiadne meranie vodcu nepodporuje | `KEY_PREDICTION`, `KEY_PREDICTION_MIN_SHARE` |
| base-rate | s rovnomerným priorom vedie iná hypotéza o > 2 p. b. | |
| rozpory | ≥ 2 silné rozpory (meranie proti `expects` ≥ 0,85), alebo 1 rozpor a < 2 splnené kľúčové predpovede | `STRONG_EXPECTATION`, `STRONG_CONTRADICTION_LIMIT` |
| zlyhané meranie | pozorovanie s `value=None` by mohlo zmeniť rozdiel medzi vodcom a rivalom | |

Rivali sú hypotézy s posteriorom ≥ 3 % (aspoň 3) a vždy `unknown`. `missing_data` zoradí chýbajúce zdroje podľa toho, ako veľmi by oddelili vodcu od rivalov.

`investigation_status(eng, inv)` k tomu pridá:
- **pokrytie symptómov** (`coverage.py`): každý symptóm je `EXPLAINED`, `UNEXPLAINED`, `CONTRADICTED` alebo `UNKNOWN`. Diagnózu zablokuje kritický symptóm, ktorý vodca nevysvetľuje (`blocks_acceptance`).
- **druhú príčinu** (`overlap.residual_overlap` → `composite.py`): ak má rival aspoň dve vlastné pozitívne pozorovania, priloží `second_cause`. Stav `MULTIPLE` nastane, len keď obe strany majú ≥ 2 pozitívne pozorovania z disjunktných zdrojov, nič nechýba a žiadna poistka neblokuje. Iba podozrivá druhá príčina už platnú diagnózu nezhodí, len doplní dôvod „Possible second cause noted…“.
- **fázu** (`openworld.py`) a jednu vetu „čo ďalej“ (`next_action`):

| fáza | kedy |
|---|---|
| `INVESTIGATING` | ostávajú nezozbierané zdroje (a nebol early stop) |
| `VERIFIED` | tvrdenie a nič nechýba (úplné pozorovateľné dôkazy, nie dôkaz mechanizmu) |
| `PROVISIONAL_DIAGNOSIS` | tvrdenie, ale chýbajú rozhodujúce dáta |
| `INSUFFICIENT_EVIDENCE` | bez tvrdenia, chýbajú dáta |
| `INCONCLUSIVE` | bez tvrdenia, všetky dáta použité → eskalovať |

## 3.9 Doplnkové analýzy

| modul | čo robí |
|---|---|
| `sensitivity.py` | leave-one-group-out: odstráni jednu skupinu dôkazov a zistí, či sa verdikt prevráti (`fragile`, `influential`) |
| `report.source_sensitivity` | to isté po zdrojoch: závisí verdikt od jedného zdroja? protirečí zdroj ostatným? |
| `composite.py` | ohraničené dvojice príčin; pár sa ponechá, len ak druhá príčina má vlastné nezávislé dôkazy a pár pokryje viac symptómov |
| `decision.py` | čisté funkcie pre UI: `overturn` (čo by prevrátilo verdikt), `evidence_cost`, `act_or_verify` (konať, alebo ešte overiť) |
| `bias.py` | Anchoring Meter: nakoľko bol prvý odhad daný priorom a nakoľko dôkazmi (Samuel) |
| `abduction.py` | open-world abdukcia: keď stav nie je `DIAGNOSED`, PERUN navrhne nové hypotézy mimo KB; engine ich deterministicky otestuje na tých istých dátach a prijme len tie, ktorých predpovede prežijú |
| `overlap.shared_change_suspicions` | podozrivé väzby medzi incidentmi cez rovnakú zmenu na rovnakom zariadení pred začiatkom (tabuľka `incident_links`) |
| `llm.py` | PERUN: `naive_baseline` (baseline „spýtaj sa LLM“), `house_narrative` (text v štýle House z hotových faktov), `brainstorm` (hypotézy mimo KB, neskórujú sa) |

## 3.10 Minimálne použitie z Pythonu

```python
from drhouse.core.engine import Engine
from drhouse.core.report import build_report, render_text
from drhouse.data.generator import make

ds = make("hero_dsl", mode="hidden", noise=0.3, seed=0)   # vyčistený syntetický prípad
eng = Engine(ds)            # KB prípad sa nájde podľa ds.case
inv = eng.run()
rep = build_report(eng, inv)
print(rep["status"], rep["verdict"], rep["phase"])
print(render_text(rep, inv, eng))
```
