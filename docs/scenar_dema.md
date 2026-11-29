# Scenár dema: systém zmení názor a potom odmietne

**Cieľ:** za 3 minúty ukázať tri veci, ktoré bežný monitoring nevie — prevrátenie prvého dojmu, potvrdenie očividnej príčiny a odmietnutie diagnózy. Všetko z existujúceho enginu, bez zásahu do kódu.

**Kde:** `python web/server.py` → `http://127.0.0.1:8601`, alebo `#simulate` pre skúšku naslepo (`docs/ukazka_pre_porotu.md`).

**Dáta:** syntetické, generátor aj znalostná báza sú náš tím. Čísla nižšie sú z konkrétnych situácií v appke (`web/api.py:25-35`), nie priemery.

---

## 0:00–2:00 — Bratislava, `a7` (skrytá príčina, rušivé záznamy)

Klik: Prehľad siete → **Bratislava · Večerné výpadky internetu** → *Vyšetriť*.

| krok | zdroj | vedúca hypotéza | čo povedať |
|---|---|---|---|
| 0 | Zákaznícke záznamy | Preťaženie prípojky **57 %** | „Prvý dojem: večerná špička. Presne to by povedal operátor.“ |
| 1 | Správa siete | Voda v káblovej spojke **31 %** | „Uplink prekročil 85 % v **0 z 33** okien. Preťaženie práve padlo.“ |
| 2 | Diagnostika liniek DSL | Voda v káblovej spojke **42 %** | „CRC chýb je na dotknutých linkách **x22.1** viac než na ostatných v tých istých hodinách. Fyzická vrstva, nie záťaž.“ |
| 3 | Slnko a počasie | **REIN z LED osvetlenia 83 %** · `DIAGNOSED` | „Začiatok chýb sleduje západ slnka (r = 0.98), dážď nebol. Voda v kábli padá.“ |
| 4 | Kalendár mestských prác | REIN **89 %** | „A na Kvetnej vymenili osvetlenie za LED **0.8 dňa pred začiatkom**.“ |

**Tri vyvrátené diagnózy, ktoré treba pomenovať nahlas:** preťaženie (0/33 okien), porucha karty DSLAM (alarmy 0/33, karta len 29 % dotknutých), voda v kábli (dážď nie). Štvrtá je experimentálne podporená.

**Kľúčová veta pri kroku 1–2:** *„Systém nemá jednu odpoveď. Má poradie podozrivých a pri každom vie, čo ho vyvráti.“*

**Ak chcete ukázať, že sa nebojí nevedieť:** v kroku 1–2 je stav `UNDETERMINED` s dôvodom *„Poistka proti predsudku: vedúca hypotéza vedie len vďaka východiskovej pravdepodobnosti.“* To je zámer, nie chyba.

---

## 2:00–2:30 — Poprad, `j5` (príčina mimo znalostnej bázy)

Klik: **Poprad · Odchod zákazníkov** → *Vyšetriť* → prejsť všetky 3 zdroje.

- Začína na **Zľava konkurencie 67 %**, po všetkých zdrojoch končí **`UNDETERMINED` pri 64 %**.
- Dôvody v appke: *„Zistené silné rozpory (4 ≥ 2)“* a *„Poistka proti predsudku…“*.

**Veta:** *„Keď dáta nesedí, nepotvrdí nič. Radšej povie, že príčinu nevie, než aby poslal technika na nesprávne miesto.“*

---

## 2:30–3:00 — Trnava, `b4` (kontrola: očividná príčina je správna)

Klik: **Trnava · Večerné výpadky internetu**.

- **Preťaženie 73 %** → po *Správe siete* **90 %** a `DIAGNOSED` → 95 % → 96 % → 96 %.

**Veta:** *„Systém nie je skeptický za každú cenu. Keď je očividná príčina správna, potvrdí ju — a ukáže, prečo.“*

---

## Čo nepovedať

- Nie „100 % presnosť“. Syntetické dáta: 48/48 pri skrytej príčine, ale to je náš generátor.
- Nie „prekonali sme baseline“. Vlastná stránka **O overení** hovorí: RCAEval RE2-TT held-out, 90 prípadov — engine AC@1 **80.0 %**, štatistický základ **85.6 %**, prvý dojem 45.6 %; pri packet-loss poruchách 0/15.
- Ak sa porotca opýta na reálne dáta, odpoveď: *„Na syntetických scenároch vieme, čo sme zmerali. Na reálnych dátach sme neprekonali jednoduchý štatistický základ a to máme na stránke O overení.“*

---

## Dve chyby v zobrazení, ktoré treba pred demom opraviť

Nachádzam ich v `web/sk.py:18-40` — chýba čitateľný preklad pre dva primitívy, takže fallback (`web/sk.py:40`) vypíše surové čísla. Vidno to presne pri rozhodujúcich dôkazoch:

| krok | teraz v appke | má byť |
|---|---|---|
| `a7`, krok 3 | `Sleduje začiatok chýb západ slnka? Áno. Namerané hodnoty: 18:30, 16:30, 32, 120, 0.98, 1.05, +23.` | `… Áno. Začiatok chýb sa posunul z 18:30 na 16:30 (120 min), korelácia so západom slnka r = 0.98, medián +23 min.` |
| `a7`, krok 1 | `Zhodujú sa hlásenia karty s ťažkosťami? Nie. Namerané hodnoty: 0/33, 0%, 3, 3, 1.` | `… Nie. Zhoda v 0 z 33 okien (0 %); iné alarmy: PSU_WARN 3, LOGIN_FAIL 3, FAN_FAILURE 1.` |
| `a7`, krok 3 | `Pršalo počas ťažkostí? Nie. Namerané hodnoty: 0.2, 0.1, 0.5.` | `… Nie. Priemer zrážok počas sťažností 0.2 mm (mimo 0.1 mm), hranica 0.5 mm.` |

To isté sa opakuje v paneli *„Prečo nie očividná príčina“*, kde sú tieto vety pri každej zamietnutej hypotéze.

---

## Pred štartom (2 minúty)

1. `python web/server.py`, otvorte `a7` a preklikajte celý priebeh — overte, že kroky sedia s tabuľkou vyššie.
2. Otvorte `j5` a `b4` v nových taboch, aby ste pri otázke nemuseli hľadať.
3. Pripravte si jednu vetu k `TEAM.md`: *„Vieme povedať »neurčené« — a to je jediná obrana proti drahému zásahu na nesprávnom mieste.“*
