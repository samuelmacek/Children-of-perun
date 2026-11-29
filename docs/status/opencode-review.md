# Kontrola NEXUS – OpenCode review

Dátum: 2026-11-29, cca 00:10 CET. Pracovný priečinok: `~/dr-house/team-web-clean`.
Stav: druhý proces v tom istom priečinku práve mení `web/`, `drhouse/core/` a testy. Riadky nižšie sú overené k času kontroly; pri ďalších úpravách sa môžu posunúť.

Bez zásahu do kódu, testov, zadania, gitu a `.env`. Servery som nespúšťal ani nezastavoval. Na overenie som použil existujúci interpreter `~/dr-house/team/.venv/bin/python`.

## Čo je v `docs/status/opencode.md` označené ako hotové

Iba **Úloha 0** (rozrobené jadro). Body A, B, B2, B3, 1, 2, 4, 6 ešte nemajú v `opencode.md` stav „HOTOVÝ“. Preto ich nižšie nehodnotím ako hotové, ale tam, kde je to potrebné, uvádzam samostatne „rozrobené“.

## Súhrn overenia

- Cielené nové testy: `tests/test_core_new_modules.py`, `tests/test_sk_evidence_text.py`, `tests/test_analytics.py` → **40 passed**.
- Celá sada `python -m pytest -q tests` → **590 passed, 1 failed, 9 skipped**. Zlyháva existujúci `tests/test_web.py::test_overview_contains_only_symptom_aggregates`; príčinou je rozrobená zmena `situation_list` (pridanie `lat`/`lon`), nie Úloha 0.
- Demo čísla a stavy `a7`, `j5`, `b4` sedia s `opencode.md` (57/31/42/83/89; 67/76/71/64; 73/90/95/96/96).
- Vo všetkých 9 situáciách má kvalitatívna skupina najviac 1 meranie; tvrdenie „tlmenie sa neuplatňuje“ je pre demo pravdivé.
- `innerHTML`, `insertAdjacentHTML` ani `outerHTML` sa v nových JS súboroch nenachádzajú; nové vykresľovanie používa `textContent`/`setAttribute`. XSS cez `innerHTML` som v novom kóde nenašiel.

## Nálezy

### 1. Vysoká – report a Analýza ukazujú kvalitu meraní z ešte nepreverených zdrojov

**Súbory a riadky:** `drhouse/core/report.py:105` (`eng.evidence_quality()`), `drhouse/core/engine.py:209-214`, `web/api.py:292` (quality v reporte), `web/analytics.py:357-385`, `web/static/analytics.js:154-162`.

**Ako zopakovať:**
```python
from web import api
d = api.investigate_situation('a7', 0)
print([s['id'] for s in d['sources'] if s['consulted']])
print([r['obs'] for r in d['report']['quality']['measurements']])
print(d['report']['quality']['summary']['measurements'])
```
**Očakávané:** pri kroku 0 je preverený iba `crm`, preto kvalita obsahuje len 3 merania (`conc_street`, `conc_card`, `conc_cpe`) a summary počet 3.
**Skutočné:** kvalita obsahuje 9 meraní vrátane `util_high`, `card_alarms`, `line_errors`, `onset_sunset`, `rain`, `works_electrical`; summary počet 9. Tie isté záznamy idú do `analytics.why.quality`, kde UI vypíše „Meraní 9“ a skupiny podľa zdrojovej udalosti. Uniká obs ID, tabuľka, zdroj, provenance a prípadné flagy z neskorších krokov; napr. `onset_sunset` a `works_electrical` nepriamo prezrádzajú smer skutočnej príčiny pred preverením.

**Prečo:** `full = eng.run()` v `web/api.py` zmeria celý priebeh; `eng._cache` potom obsahuje aj merania, ktoré do zvoleného kroku `inv.measured` nepatria. `Engine.evidence_quality()` vracia celý `_cache`, nie len `inv.measured`.

**Návrh opravy:** v `build_report` filtrovať `quality_records` na `inv.measured`, napr. `[r for r in eng.evidence_quality() if r['obs'] in inv.measured]`, alebo dať `evidence_quality(ids)` a volať ju s `inv.measured`. Doplniť test, že pri kroku 0 sú v `report['quality']` aj `analytics.why.quality` len preverené merania a že summary počet sedí s `len(inv.measured)`.

### 2. Vysoká – nové dôvody pokrytia nie sú preložené; API pri nich spadne

**Súbory a riadky:** `drhouse/core/coverage.py:162-170` (texty dôvodov), `drhouse/core/status.py:328-333` (pridanie do `status_reasons`), `web/api.py:263` (`sk.reason(x)` pre každý dôvod), `web/sk.py:10-16`.

**Ako zopakovať:**
```python
from types import SimpleNamespace
from drhouse.core.engine import Measured
from drhouse.core.primitives import ObsResult
from drhouse.core import coverage
from web import sk

m = lambda o: Measured(o, o, ['x'], ObsResult(True, 0.95, o), 1.0)
class E:
    hyps = {'a': {'name': 'A'}, 'b': {'name': 'B'}}
    def expects(self, h, o): return 0.1 if h == 'a' else 0.9
    def likelihood(self, h, x): return self.expects(h, x.obs_id)

for r in coverage.blocks_acceptance(E(), [m('c1'), m('c2')], 'a'):
    print(r)
    sk.reason(r)
```
**Očakávané:** dôvod sa preloží do slovenčiny a `/api/investigate` vráti odpoveď.
**Skutočné:** `ValueError: Untranslated status: 2 critical observations contradict 'A' while it explains 0 of 2.` Rovnako zlyhá aj druhý text `Observed symptoms explained by no known hypothesis: ...`. `web/api.py` prekladá všetky `status_reasons`, takže každý prípad, v ktorom nová poistka pokrytia zmení stav, skončí chybou 500. Na 9 demo situáciách a ich vypnutých kombináciách sa to nespustilo (skúsil som všetky podmnožiny zdrojov, 0 výpadkov), takže ide o latentnú chybu, nie o aktuálne demo.

**Návrh opravy:** doplniť oba tvary do `sk.REASONS`/`sk.reason`, vrátane prekladu názvu hypotézy podľa ID (nie anglického `cov['name']`), alebo nechať jadro vracať kód dôvodu a prekladať až vo web vrstve. Pridať regresný test, ktorý preženie reálny `status_reasons` z coverage cez `sk.reason` a cez `investigate_situation`.

### 3. Stredná – `openworld.phase` označí záver ako VERIFIED, aj keď zostávajú nepreverené zdroje

**Súbor a riadok:** `drhouse/core/openworld.py:37-41`.

**Ako zopakovať:**
```python
from drhouse.core import openworld
openworld.phase({'status': 'DIAGNOSED', 'missing_data': []},
                remaining_sources=2, early_stopped=True)
```
**Očakávané:** `INVESTIGATING` alebo aspoň `PROVISIONAL_DIAGNOSIS`; „overené“ nemá byť pri dvoch nepreverených zdrojoch.
**Skutočné:** `VERIFIED`. Vetva `remaining_sources > 0 and not early_stopped` sa pri `early_stopped=True` preskočí a stav sa vyhlási za overený. V aktuálnom webe sa `early_stop` nepoužíva (predvolene `False`), takže je to latentné, ale modul je súčasťou Úlohy 0 a test to nekryje.

**Návrh opravy:** najprv vyhodnotiť `remaining_sources > 0`; `VERIFIED` vrátiť iba pri `remaining_sources == 0` a bez chýbajúcich dát. Pri `early_stopped` a zvyšných zdrojoch vrátiť `INVESTIGATING`/`PROVISIONAL_DIAGNOSIS`. Doplniť test pre `early_stopped=True`.

### 4. Stredná (rozrobené B) – trasa mobilnej siete spadne, ak evidencia nemá vyplnené stanovištia

**Súbor a riadok:** `web/topology.py:180` (guard len na prázdny `inventory`) a `web/topology.py:203` (`max(sites.items(), ...)`).

**Ako zopakovať:**
```python
from web import topology
state = {'title': 'Žilina · Zhoršenie mobilnej siete', 'case': 'cell_gps',
         'records': [], 'inventory_key': 'cell_id', 'unit': 'bunky',
         'inventory': [{'site': '', 'sector': 'A', 'cell_id': 'x'}]}
topology._mobile_route(state, False, None)
```
**Očakávané:** trasa sa zobrazí ako schéma s vysvetlením, že stanovište v dátach chýba.
**Skutočné:** `ValueError: max() iterable argument is empty`. Pri DSL prázdne polia nespadnú, pri mobile áno.

**Návrh opravy:** po naplnení `sites` ošetriť `if not sites:` a vrátiť placeholder/poznámku namiesto `max`; pridať test s prázdnym a s čiastočne prázdnym `inventory`. Bod B ešte nie je označený ako hotový, preto to nepočítam medzi chyby hotového bodu.

### 5. Stredná (rozrobené B/B2) – súvisiace výpadky čítajú `change_log` aj z neprevereného zdroja

**Súbor a riadky:** `web/topology.py:352-399`, hlavne `_situation_dataset` a `own.tables.get('change_log')`.

**Ako zopakovať:**
```python
from web import api
d = api.investigate_situation('c9', 0)
print([s['id'] for s in d['sources'] if s['consulted']])   # ['kpi']
print(api.route_situation('c9', 0)['related'])
```
**Očakávané:** pri kroku 0 sa neukazujú údaje zo zdroja `changes`, ktorý ešte nebol preverený; alebo sú výslovne označené ako nepreverená medzisituačná informácia.
**Skutočné:** `related` obsahuje silnú väzbu `spoločná zaznamenaná zmena alebo zariadenie: BA-012 · SW upgrade 23.Q4 -> 24.Q1`, hoci `changes` ani `permits` neboli preverené. Rovnaké údaje sa čítajú pre druhý incident priamo z plného datasetu, mimo `active`.

**Návrh opravy:** použiť iba datasety/zdroje preverené v danom kroku, alebo `drhouse.core.overlap.shared_change_suspicions` na už preverených dátach; ak má ísť o globálny prehľad, výslovne ho označiť ako nepreverený a nesprevádzať ho s aktuálnou diagnózou. Bod B2 ešte nie je hotový.

### 6. Stredná (rozrobené A) – v slovenskom UI sa zobrazuje anglický dôvod composite

**Súbory a riadky:** `web/static/analytics.js:169`, `web/analytics.py:425-428`, text z `drhouse/core/composite.py:190-201`.

**Ako zopakovať:** otvoriť Analýzu pre `a7`, `j5` alebo `b4` v ľubovoľnom kroku a pozrieť sekciu „Podozrenie na viac porúch“.
**Očakávané:** slovenská veta.
**Skutočné:** napr. `No second cause brings independent positive evidence and extra coverage; one cause is retained.` `_composite` preberá `reason` z jadra bez prekladu a `analytics.js` ho vypíše priamo. Rovnako `EFFECT_TEXT` v `web/analytics.py` neobsahuje `sole_evidence`, takže pri jedinej skupine by sa zobrazil surový kľúč. Testy to nechytia, lebo `FORBIDDEN` v `test_analytics.py` kontroluje iba `next_action`.

**Návrh opravy:** prekladať `composite.reason` podľa kódu/vzoru v `web/sk.py` (a doplniť `sole_evidence`), alebo vracať z jadra kód a text skladať vo web vrstve. Doplniť test zákazu anglických viet v celom `analytics` payloadе, nielen v `next_action`.

### 7. Stredná – testy, ktoré prejdú aj pri pokazenom kóde

Overené čítaním testov a ich assertionov; nejde o spustenie s úmyselne pokazeným kódom (ten by som musel meniť, čo je zakázané).

- `tests/test_core_new_modules.py:208-221` – `test_demo_numbers_and_new_report_contract` kontroluje iba existenciu kľúčov `coverage`, `unexplained`, `quality`, `sensitivity`, `composite`, `phase`, `next_action`. Prejde aj vtedy, keby všetky mali prázdnu hodnotu `{}` alebo `[]`. **Návrh:** overiť obsah – neprázdne `coverage`, `sensitivity['leader']`, počet quality meraní rovný `len(inv.measured)`, `composite['single']['cause'] == report['verdict']`.
- `tests/test_sk_evidence_text.py:76-98` – `test_all_situations_have_no_numeric_fallback` hľadá iba reťazec `Namerané hodnoty`, ktorý už v kóde neexistuje. Prejde aj keby každé meranie skončilo generickou vetou „Meranie je dostupné; podrobnosti sú v zdrojovom zázname.“ **Návrh:** pre demo situácie zakázať aj túto generickú vetu alebo vyžadovať konkrétny fragment pre každé meranie.
- `tests/test_analytics.py:29-44` – `test_only_consulted_sources_appear` nekontroluje `analytics.why.quality`, takže nález 1 prejde. **Návrh:** doplniť, že v `why.quality.measurements` nie je žiadne obs z neprevereného zdroja a že summary počet sedí s `timing.records`/`matrix` pre daný krok.
- `tests/test_core_new_modules.py:171-178` – `test_openworld_phase_is_additive` netestuje `early_stopped`, takže nález 3 prejde. **Návrh:** pridať prípad s `remaining_sources > 0, early_stopped=True`.
- `tests/test_analytics.py:18-26` – `FORBIDDEN` sa aplikuje len na `next_action`; anglický `composite.reason` (nález 6) prejde. **Návrh:** kontrolovať všetky viditeľné texty.
- `tests/test_analytics.py:86-114` – renderer test overuje hlavne pád a zopár zakázaných reťazcov; statický render s jedným `open` a jedným `group` by prešiel. **Návrh:** overiť aspoň jednu konkrétnu hodnotu z payloadu v texte (napr. počet záznamov alebo názov vedúcej hypotézy).

### 8. Nízka (rozrobené B3) – existujúci test padá na nové `lat`/`lon`

**Súbory a riadky:** `web/api.py:60-62`, `tests/test_web.py:186`.

**Ako zopakovať:** `python -m pytest -q tests/test_web.py::test_overview_contains_only_symptom_aggregates`
**Očakávané:** test prejde.
**Skutočné:** `AssertionError` – test očakáva presne pôvodnú množinu kľúčov, ale `situation_list` pridáva `lat` a `lon`. Celá sada je preto 590 passed, 1 failed, 9 skipped. Keďže ide o rozrobenú zmenu pre B3, nehlásim to ako chybu hotového bodu, ale pred označením B3 za hotový to treba vyriešiť: buď test vedome rozšíriť (s odôvodnením, nie len „aby prešiel“), alebo súradnice nedávať do payloadu prehľadu a odvodiť ich inde.

## Čo som neoveril

- Reálne vykreslenie v prehliadači, mobilnú šírku, offline dlaždice a prekreslenie máp pri prepnutí obrazoviek – servery som nespúšťal a prehliadač nepoužil.
- Celý nový B3 kód (`route-screen.js`, `overview.js`, `router.js`, `tickets.js`) do hĺbky; kontroloval som hlavne `analytics.js`, `route-map.js`, `places.js`, `topology.py` a `analytics.py`.
- Správanie na iných než syntetických dátach.
- Všetky budúce anglické texty z jadra, ktoré sa môžu dostať do UI; overený je konkrétne `composite.reason` a `sole_evidence`.
- Dynamické XSS testy; záver „bez `innerHTML`“ je z grepu a z kontroly nových rendererov, nie z penetračného testu.
- Preklad nových dôvodov z coverage je overený len priamo cez `sk.reason`; nenašiel som demo vstup, ktorý by poistku naozaj spustil.
