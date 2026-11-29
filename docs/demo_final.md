# Demo NEXUS: finálny scenár (29. 11. 2026)

Nahrádza `docs/scenar_dema.md`. Skúška naslepo je z UI odstránená a situácie „Odchod zákazníkov“ (Nitra, Košice, Poprad j5) UI zámerne neukazuje. Preto moment „systém povie neviem“ teraz ukazujeme **vypnutím zdroja v Bratislave**.

Všetky čísla nižšie sú overené na `main` a729a9b cez API aj v prehliadači. Sú zo syntetických dát nášho generátora.

**Dĺžka:** jadro 3 minúty (body 1–4), s rozšíreniami 5 minút.

**Tri veci, ktoré má porota odniesť:**
1. Systém zvráti prvý dojem dôkazmi.
2. Keď je zrejmá príčina správna, potvrdí ju.
3. Keď mu chýba dôkaz, povie „neviem“.

---

## Pred štartom (5 minút pred vystúpením)

1. Spustiť server nanovo: `python web/server.py` → `http://127.0.0.1:8601`.
2. Otvoriť **súkromné okno** prehliadača. Stav vyšetrení sa ukladá v prehliadači a čistý štart ukáže „Vyšetrené situácie 0“.
3. Overiť internet, ak ukazujeme externé dôkazy. Ak nejde, použiť „Spustiť demo (offline)“ (pozri bod 6).
4. V Bratislave skontrolovať, že všetky zdroje sú zapnuté: Podrobnosti → Zdroje, všade „Vypnúť“.
5. Navigovať **tlačidlami v aplikácii**, nie písaním adresy. Ak sa obrazovka po kliknutí v menu nezmení, stlačiť F5.

---

## 1. Prehľad siete (0:00–0:20)

Obrazovka: **Prehľad siete**. Šesť incidentov (3× internet, 3× mobil), mapa Slovenska a mriežka sťažností podľa dní.

> „Operátor ráno vidí sťažnosti a alarmy. Nevidí príčiny. A prvé vysvetlenie, ktoré ho napadne, býva zlé.“

Klik: **Bratislava · Večerné výpadky internetu** → *Vyšetriť* → *Vyšetriť*. Vyšetrovanie beží samo, tlačidlom *Pauza* sa dá zastaviť.

---

## 2. Bratislava a7: zvrátenie prvého dojmu (0:20–1:50)

| krok | pridaný zdroj | vedúca hypotéza | stav | čo povedať |
|---|---|---|---|---|
| 0 | Zákaznícke záznamy | Preťaženie prípojky **57 %** | UNDETERMINED | „Prvý dojem: večerná špička. Presne toto by povedal každý. Systém to ale ešte nevyhlási: nezozbierané zdroje by ho mohli prevrátiť.“ |
| 1 | Správa siete | Voda v káblovej spojke **31 %** | UNDETERMINED | „Uplink prekročil 85 % v **0 z 33** okien. Preťaženie práve padlo.“ |
| 2 | Diagnostika liniek DSL | Voda v káblovej spojke **42 %** | UNDETERMINED | „Na dotknutých linkách sú CRC chyby: fyzická vrstva, nie záťaž. Teraz podozrieva vodu v kábli.“ |
| 3 | Slnko a počasie | **REIN z LED osvetlenia 83 %** | **DIAGNOSED** | „Začiatok chýb sa posúva so západom slnka z 18:30 na 16:30, korelácia r = 0,98. A nepršalo, takže voda padá.“ |
| 4 | Kalendár mestských prác | REIN **89 %** | DIAGNOSED | „A na Kvetnej vymenili osvetlenie za LED 0,8 dňa pred prvou sťažnosťou.“ |

**Pri kroku 0 alebo 1 ukázať** pravý panel s ulicami (Kvetná 16 z 20 liniek) a odkaz **„Ako model vybral zdroj“**. Systém vyberá ďalší zdroj podľa toho, ktorý najviac rozlíši hypotézy. V kroku 0 je Správa siete 0,239, Diagnostika liniek 0,227 a Slnko 0,103.

> „Systém nemá jednu odpoveď. Má poradie podozrivých a pri každom vie, čo ho vyvráti.“

---

## 3. Výsledok: prečo práve toto (1:50–2:30)

Obrazovka sa po poslednom kroku sama prepne na výsledok.

- **Príčina:** Elektrické impulzné rušenie z nového pouličného osvetlenia.
- **Ako sa menil názor:** 57 % preťaženie → 31 % voda (*Zmena názoru*) → 42 % → 83 % REIN (*Zmena názoru*) → 89 %.
- **Diferenciálna diagnóza:** tabuľka pre každú príčinu obsahuje stĺpce *Podporuje*, *Odporuje* a *Čo ju oslabilo*. Ukázať riadok **Voda v káblovej spojke**: „Po zdroji Slnko a počasie: 42 % → 5 %“.
- **Odporúčaný krok:** zapnúť ochranu pred impulzným rušením na dotknutých linkách a oznámiť rušenie mestu.

> „Nehovoríme ‚verte nám‘. Ku každej zamietnutej príčine ukážeme konkrétny fakt, ktorý ju zabil.“

---

## 4. Moment „neviem“ (2:30–3:10)

Klik: **Podrobnosti** → **Zdroje** → pri *Slnko a počasie* **Vypnúť** → *← Späť na vyšetrovanie*.

Čo sa stane:
- Nadpis sa zmení z „Príčina:“ na **„Najlepšie podporená hypotéza podľa modelu“**.
- REIN klesne na **47 %**, stav je **UNDETERMINED**.
- Objaví sa ružový box **„Obmedzenia dostupných zdrojov a údajov“**: vypnutý zdroj Slnko a počasie, chýba pozorovanie, ktoré by vedúcu hypotézu odlíšilo od rivalov.

> „Bez rozhodujúceho dôkazu systém nič nepotvrdí. Radšej povie, že nevie, a povie aj čo mu chýba. Nepošle technika na nesprávne miesto.“

**Potom zdroj vrátiť:** Podrobnosti → Zdroje → *Zapnúť*. Výsledok sa vráti na 89 % DIAGNOSED.

---

## 5. Trnava b4: kontrola, zrejmá príčina platí (3:10–3:40)

Klik: späť na **Prehľad siete** → **Trnava · Večerné výpadky internetu** → *Vyšetriť*.

- Preťaženie **73 %** → po Správe siete **90 %** → 95 % → 96 % → 96 %, **DIAGNOSED**.
- Riziko ukotvenia na prvom dojme je tu nízke, kým v Bratislave bolo vysoké.

> „Systém nie je skeptický za každú cenu. Keď je zrejmá príčina správna, potvrdí ju a ukáže prečo.“

---

## 6. Rozšírenie: reálny kontext (podľa času, 30 s)

Na výsledku Bratislavy: sekcia **Externé dôkazy** → *Získať externé dôkazy* (trvá 5 až 15 s).

- Počasie (Open-Meteo): 0 mm zrážok, najsilnejší náraz vetra 20,2 km/h.
- Slnko (Astral): západ 18:04.
- Výstrahy SHMÚ: „Mimo pokrytia“, lebo archív na október už nesiaha. To je správne: chýbajúci údaj nie je dôkaz.
- Záver: „Externé dáta potvrdili doterajší záver, pravdepodobnosti sa nezmenili.“

**Bez internetu:** vybrať „Demo A: porucha po západe slnka“ → *Spustiť demo (offline)*.

> „Engine vie zobrať aj verejné dáta o počasí a slnku. Keď ich nevie získať, povie ‚nedostupné‘, nie ‚nič sa nestalo‘.“

## 7. Rozšírenie: mobilná sieť Žilina c9 (podľa času, 30 s)

- Aktualizácia programu **24 %** → strata časovania GPS **32 %** → 41 % → 44 % → po stavebných povoleniach **58 %**, DIAGNOSED.
- Príčina: stavebný žeriav tieni GPS anténu.

> „Ten istý engine, iná doména. Nový typ poruchy je nový YAML, nie nový kód.“

## 8. Rozšírenie: od diagnózy k oprave (neoverené, preklikať pred demom)

Na výsledku: *Vytvoriť ticket a opravu* → **Tickety**. Oprava sa pripojí ako povinná a po potvrdení opravy sa ticket zavrie sám. **Tento tok som dnes neprešiel**, pred demom ho raz preklikať (rola Supervízor).

---

## Čísla na slajd (smú sa povedať)

| čo | výsledok | poznámka |
|---|---|---|
| Párový test: pasca vs kontrola (60 párov, odložené seedy) | engine **100 % / 100 %** | PERUN LLM 65 / 55 %, prvý dojem 50 % |
| Riziko ukotvenia | vysoké v **100 %** pascí, v **0 %** kontrol | |
| Odolnosť (100 prípadov na riadok) | **0 nesprávnych potvrdení**, ani pri 80 % chýbajúcich dát | pri 80 % chýbajúcich dát 50 správne, 50 „nepotvrdené“ |
| RCAEval RE2-TT (mikroslužby, nie telekom) | engine 80 %, štatistický základ **85,6 %**, prvý dojem 45,6 % | **základ sme neprekonali**, uvádzať len s porovnaním |

Všetko okrem RCAEval je na dátach nášho generátora. Ukazuje to, že engine sa nedá oklamať a vie povedať „neviem“, **nie presnosť v reálnej sieti**.

## Čo nepovedať

- Nie „100 % presnosť“ bez dovetku „na našich simulovaných dátach“.
- Nie „prekonali sme baseline“ na reálnych dátach.
- Neuvádzať presnosť na optických dátach, TelecomTS ani Huawei (`docs/external_results.md`).
- Nespomínať skúšku naslepo ani situácie „Odchod zákazníkov“, v UI nie sú.

**Ak sa porota opýta na reálne dáta:**
> „Na reálnych dátach sme neprekonali jednoduchý štatistický základ a máme to na stránke O overení. Naša sila je, že systém nepotvrdí zlú príčinu a povie, čo mu chýba.“

## Ak sa niečo pokazí

| problém | riešenie |
|---|---|
| Obrazovka sa po kliknutí v menu nezmenila | F5 |
| Externé dôkazy hlásia chybu | *Spustiť demo (offline)* |
| Bratislava nekončí na 89 % | v Zdrojoch je niektorý zdroj vypnutý → *Zapnúť* |
| Prehľad ukazuje staré „Vyšetrené situácie“ | nové súkromné okno |
