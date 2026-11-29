# Demo NEXUS: päť typov situácií

Demo ukazuje päť typov situácií. Každú otvára jeden odkaz a výsledok je vždy rovnaký, lebo dáta sú syntetické a pevne nasemienkované (`web/api.py`, `SITUATIONS`). Ktokoľvek z tímu ho zopakuje podľa tohto návodu bez prípravy navyše.

Overené na `main` 29. 11. 2026. Skúška naslepo je z UI odstránená a situácie „Odchod zákazníkov“ UI neukazuje, preto v deme nie sú.

---

## Príprava (2 minúty, vždy rovnako)

```powershell
git pull
```

```powershell
$env:PYTHONUTF8=1; .venv\Scripts\python.exe scripts\demo_check.py
```

Kontrola beží asi 5 sekúnd a musí skončiť vetou **„Demo je pripravené.“** Ak niektorý riadok hlási FAIL, kód sa zmenil a čísla v tomto návode už neplatia.

```powershell
.venv\Scripts\python.exe web\server.py
```

Potom otvoriť **nové súkromné okno** prehliadača. Stav vyšetrení a vypnuté zdroje sa ukladajú v prehliadači, súkromné okno začína vždy načisto.

**Pravidlá počas dema:**
- Každú situáciu otvárať **odkazom z tabuľky nižšie v novej karte**. Odkaz funguje len pri načítaní stránky, nie prepísaním adresy v otvorenej karte.
- **Pokračovať** spustí automatický priebeh, ktorý pridáva jeden zdroj za druhým. **Pauza** ho zastaví pri kroku, o ktorom práve hovoríte, a ďalšie **Pokračovať** ho rozbehne znova.
- Ak sa obrazovka nezmení, stlačiť F5.

## Odkazy

| typ | situácia | vyšetrovanie od začiatku | rovno výsledok |
|---|---|---|---|
| A. Skrytá príčina | Bratislava a7 | http://127.0.0.1:8601/#investigation/a7/0 | http://127.0.0.1:8601/#result/a7 |
| B. Zrejmá príčina platí | Trnava b4 | http://127.0.0.1:8601/#investigation/b4/0 | http://127.0.0.1:8601/#result/b4 |
| C. Chýba rozhodujúci dôkaz | Bratislava a7 + vypnutý zdroj | — | http://127.0.0.1:8601/#detail/sources-button/a7/4 |
| D. Chýba zdroj, ostatné stačia | Prešov g6 | http://127.0.0.1:8601/#investigation/g6/0 | http://127.0.0.1:8601/#result/g6 |
| E. Iná doména | Žilina c9 | http://127.0.0.1:8601/#investigation/c9/0 | http://127.0.0.1:8601/#result/c9 |

Odkazy otvoriť v kartách dopredu v tomto poradí, počas dema sa len prepína medzi kartami.

---

## A. Skrytá príčina: Bratislava a7 (1:30)

**Čo ukazuje:** zrejmé vysvetlenie je zlé a systém ho dôkazmi zvráti.

Otvoriť kartu A a kliknúť **Pokračovať**. Pri krokoch 1 a 3 dať **Pauza** a povedať vetu z tabuľky.

| krok | pridaný zdroj | vedúca hypotéza | stav | čo povedať |
|---|---|---|---|---|
| 0 | Zákaznícke záznamy | Preťaženie prípojky **57 %** | neurčené | „Prvý dojem: večerná špička. Systém to ešte nevyhlási, chýbajúce zdroje by to mohli prevrátiť.“ |
| 1 | Správa siete | Voda v káblovej spojke **31 %** | neurčené | „Uplink prekročil 85 % v **0 z 33** okien. Preťaženie padlo.“ |
| 2 | Diagnostika liniek DSL | Voda v káblovej spojke **42 %** | neurčené | „Na dotknutých linkách sú CRC chyby: fyzická vrstva, nie záťaž.“ |
| 3 | Slnko a počasie | **REIN z LED osvetlenia 83 %** | **potvrdené** | „Chyby začínajú so západom slnka, korelácia r = 0,98. A nepršalo, takže voda padá.“ |
| 4 | Kalendár mestských prác | REIN **89 %** | potvrdené | „Na Kvetnej vymenili osvetlenie za LED 0,8 dňa pred prvou sťažnosťou.“ |

Na obrazovke výsledku ukázať:
- pás **Ako sa menil názor** (dve značky *Zmena názoru*),
- tabuľku **Diferenciálna diagnóza**, riadok Voda v káblovej spojke: „Po zdroji Slnko a počasie: 42 % → 5 %“.

> „Ku každej zamietnutej príčine ukážeme konkrétny fakt, ktorý ju vyvrátil.“

## B. Zrejmá príčina platí: Trnava b4 (0:30)

**Čo ukazuje:** systém nie je skeptický za každú cenu.

Karta B, **Pokračovať** a nechať dobehnúť: preťaženie **73 % → 90 % → 95 % → 96 % → 96 %**, potvrdené.

> „Rovnaký symptóm ako v Bratislave. Tu je zrejmá príčina správna, a systém ju potvrdí aj s dôkazmi.“

## C. Chýba rozhodujúci dôkaz: systém povie „neviem“ (0:40)

**Čo ukazuje:** bez dôkazu nič nepotvrdí a povie, čo mu chýba.

Karta C otvorí zoznam zdrojov Bratislavy. Pri **Slnko a počasie** kliknúť **Vypnúť**, potom *← Späť na vyšetrovanie*:
- nadpis „Príčina:“ sa zmení na **„Najlepšie podporená hypotéza podľa modelu“**,
- REIN klesne z 89 % na **47 %**, stav je **neurčené**,
- ružový box **Obmedzenia dostupných zdrojov a údajov** napíše, ktorý zdroj chýba.

> „Radšej povie, že nevie, než aby poslal technika na nesprávne miesto.“

**Potom zdroj vrátiť:** v karte C kliknúť **Zapnúť**. Ak demo pokračuje v novom súkromnom okne, netreba nič.

## D. Chýba zdroj, ostatné stačia: Prešov g6 (0:30)

**Čo ukazuje:** chýbajúci zdroj nie je automaticky „neviem“. Keď ostatné dôkazy stačia, systém potvrdí a otvorene povie, bez čoho.

Karta D, rovno výsledok: REIN **82 %**, potvrdené. Box **„Potvrdené bez týchto zdrojov a údajov“**: vypnutý Kalendár mestských prác.

Porovnanie s C:
- V Bratislave chýbalo slnko a záver padol.
- V Prešove chýba kalendár a záver stojí.

> „Systém rozlišuje, ktorý dôkaz je rozhodujúci a ktorý len dopĺňa.“

## E. Iná doména: mobilná sieť Žilina c9 (0:30)

**Čo ukazuje:** ten istý engine funguje na inom type poruchy bez nového kódu.

Karta E, **Pokračovať** a nechať dobehnúť:
- aktualizácia programu **24 %** → strata časovania GPS **32 %** → 41 % → 44 % → po stavebných povoleniach **58 %**, potvrdené,
- príčina: stavebný žeriav tieni GPS anténu.

> „Nový typ poruchy je nový popis v znalostnej báze, nie nový kód.“

**Ak je čas:**
- Banská Bystrica d2 je mobilná kontrola (preťaženie ranou špičkou 62 % → 89 %).
- Trenčín h1 je ten istý mobilný prípad s viac šumom (56 %).

Obe kontroluje aj `demo_check.py`.

---

## Prehľad pre porotu (na slajd)

| typ situácie | príklad | výsledok |
|---|---|---|
| skrytá príčina | Bratislava | prvý dojem 57 % vyvrátený, REIN 89 % |
| zrejmá príčina platí | Trnava | preťaženie potvrdené 96 % |
| chýba rozhodujúci dôkaz | Bratislava bez slnka | „neviem“, 47 %, povie čo chýba |
| chýba vedľajší zdroj | Prešov | potvrdené 82 %, povie bez čoho |
| iná doména | Žilina (mobil) | žeriav a GPS 58 % |

## Čísla, ktoré sa smú povedať

| čo | výsledok | poznámka |
|---|---|---|
| Párový test pasca vs kontrola (60 párov) | engine **100 % / 100 %** | PERUN LLM 65 / 55 %, prvý dojem 50 % |
| Odolnosť (100 prípadov na riadok) | **0 nesprávnych potvrdení**, ani pri 80 % chýbajúcich dát | vtedy 50 % ostane „nepotvrdené“ |
| RCAEval RE2-TT (mikroslužby, nie telekom) | engine 80 %, štatistický základ **85,6 %** | základ sme neprekonali |

Všetko okrem RCAEval pochádza z nášho generátora. Ukazuje to, že systém sa nedá ľahko oklamať a vie povedať „neviem“. **Neukazuje to presnosť v reálnej sieti.**

Nehovoriť:
- „100 % presnosť“ bez dovetku „na simulovaných dátach“,
- „prekonali sme baseline“,
- nič o skúške naslepo ani o situáciách „Odchod zákazníkov“.

## Ak sa niečo pokazí

| problém | riešenie |
|---|---|
| `demo_check.py` hlási FAIL | povedať tímu, kto čo menil; čísla v návode neplatia |
| obrazovka sa nezmenila | F5 |
| Bratislava nekončí na 89 % | v karte C je vypnutý zdroj → *Zapnúť*, alebo nové súkromné okno |
| odkaz otvoril prehľad namiesto situácie | otvoriť odkaz v **novej** karte, nie prepísaním adresy |
