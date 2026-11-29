# Demo NEXUS za 3 minúty

Skrátená verzia [demo_final.md](demo_final.md) na prezentáciu: päť situácií, každá na jeden odkaz, spolu presne 3:00. Dáta sú syntetické a pevne nasemienkované (`web/api.py`, `SITUATIONS`), takže čísla vyjdú vždy rovnako. Ktokoľvek z tímu to zopakuje podľa tohto listu.

Overené na `main` 29. 11. 2026 (`demo_check.py`: 7 × OK, odkazy preklikané v UI).

---

## Príprava (pred prezentáciou, ~2 min)

```powershell
git pull
```

```powershell
$env:PYTHONUTF8=1; .venv\Scripts\python.exe scripts\demo_check.py
```

Musí skončiť vetou **„Demo je pripravené.“** Ak nejaký riadok hlási FAIL, čísla nižšie neplatia.

```powershell
.venv\Scripts\python.exe web\server.py
```

Otvoriť **nové súkromné okno** a v ňom tieto 4 karty **v tomto poradí**, každý odkaz v samostatnej karte, aby sa počas dema dalo len prepínať bez písania adries:

| karta | odkaz |
|---|---|
| 1 Bratislava – vyšetrovanie | http://127.0.0.1:8601/#investigation/a7/0 |
| 2 Trnava – výsledok | http://127.0.0.1:8601/#result/b4 |
| 3 Prešov – výsledok | http://127.0.0.1:8601/#result/g6 |
| 4 Žilina – výsledok | http://127.0.0.1:8601/#result/c9 |

Počas dema sa len prepína medzi kartami (Ctrl+Tab). Ak sa obrazovka nezmení, F5.

---

## Scenár

### 0:00–0:15 · Úvod

> „Keď zákazníkom večer padá internet, prvý dojem operátora je preťaženie. Často je zlý, a technik ide na nesprávne miesto. NEXUS postupuje ako lekár: má zoznam podozrivých a každého potvrdí alebo vyvráti dôkazom.“

### 0:15–1:20 · Karta 1 · Skrytá príčina a „zatiaľ neviem“ (Bratislava)

Kliknúť **Pokračovať**. Pri krokoch 0 a 3 dať **Pauza**, povedať vetu a znova **Pokračovať**. Nič iné sa tu nenastavuje.

| krok | zdroj | na obrazovke | povedať |
|---|---|---|---|
| 0 | Zákaznícke záznamy | Preťaženie **57 %**, stav **neurčené** | „Prvý dojem je večerná špička. Systém ju však nevyhlási, kým nemá dôkaz. Kým dôkaz chýba, povie ‚neviem‘.“ |
| 1 | Správa siete | Voda v spojke **31 %** | „Uplink prekročil 85 % v **0 z 33** okien. Preťaženie padlo.“ |
| 2 | Diagnostika DSL | Voda v spojke 42 %, stále neurčené | (nechať bežať) |
| 3 | Slnko a počasie | **REIN z LED osvetlenia 83 %, potvrdené** | „Až teraz má rozhodujúci dôkaz: chyby začínajú so západom slnka, r = 0,98. A nepršalo, takže voda padá.“ |
| 4 | Kalendár prác | REIN **89 %** | „Na Kvetnej vymenili osvetlenie za LED deň pred prvou sťažnosťou.“ |

Na výsledku ukázať riadok **Voda v káblovej spojke: „42 % → 5 %“**:

> „Ku každej zamietnutej príčine vieme ukázať fakt, ktorý ju vyvrátil.“

### 1:20–1:40 · Karta 2 · Zrejmá príčina platí (Trnava)

Výsledok: **Preťaženie 96 %, potvrdené**.

> „Ten istý symptóm, ale tu je prvý dojem správny a systém ho potvrdí. Nie je skeptický za každú cenu.“

### 1:40–2:15 · Karta 3 · Chýbajúci zdroj (Prešov)

Len ukázať, nič neklikať. Prešov má jeden zdroj vypnutý už v základnom nastavení.
- Výsledok: **REIN 82 %, potvrdené**.
- Box **„Potvrdené bez týchto zdrojov a údajov“**: chýba Kalendár mestských prác.

> „Reálne dáta sú vždy neúplné. Systém otvorene povie, bez čoho rozhodol. Keď chýba len doplnkový zdroj, záver stojí. Keby chýbal rozhodujúci dôkaz, napríklad počasie v Bratislave, povie ‚neviem‘ a čo mu chýba.“

### 2:15–2:40 · Karta 4 · Iná doména (mobilná sieť Žilina)

Výsledok: **Strata časovania GPS, stavebný žeriav tieni anténu, 58 %, potvrdené** (začínalo na „chyba po aktualizácii“ 24 %).

> „Úplne iný typ siete a poruchy, ten istý engine. Nový typ poruchy je nový záznam v znalostnej báze, nie nový kód.“

### 2:40–3:00 · Záver

> „Na 60 pároch pasca/kontrola engine 100 % správne, samotný jazykový model 65 a 55 %. Pri 80 % chýbajúcich dát nula nesprávnych potvrdení. Všetko na simulovaných dátach. Ukazuje to, že systém sa nedá ľahko oklamať a vie povedať ‚neviem‘.“

---

## Záloha na otázky

| otázka | odpoveď / ukážka |
|---|---|
| „Ukážte, že naozaj povie neviem.“ | Len ak je čas a istota: http://127.0.0.1:8601/#detail/sources-button/a7/4, v poslednom riadku „Slnko a počasie“ kliknúť malé **Vypnúť**, potom hore **← Späť na vyšetrovanie**. Výsledok: 47 %, neurčené, ružový box s chýbajúcim zdrojom. Inak stačí odkázať na krok 0–2 v Bratislave. |
| „Funguje to na reálnych dátach?“ | „Na RCAEval (mikroslužby, nie telekom) má engine 80 %, štatistický základ 85,6 %. Ten sme neprekonali a hovoríme to otvorene.“ |
| „Čo keď je viac šumu?“ | Trenčín h1: ten istý mobilný prípad, 56 %, potvrdené. |

**Nehovoriť:** „100 % presnosť“ bez „na simulovaných dátach“, „prekonali sme baseline“, nič o skúške naslepo ani o „Odchode zákazníkov“.

## Ak sa niečo pokazí

| problém | riešenie |
|---|---|
| obrazovka sa nezmenila | F5 |
| Bratislava v karte 1 nekončí na 89 % | niekto v tomto okne vypol zdroj: otvoriť nové súkromné okno |
| odkaz otvoril prehľad namiesto situácie | počkať chvíľu, kým sa načítajú dáta, potom F5 |
| port 8601 je obsadený | starý server ešte beží: zavrieť jeho okno, alebo použiť ten |
| chýba čas | vynechať kartu 4, záver povedať hneď po karte 3 |
