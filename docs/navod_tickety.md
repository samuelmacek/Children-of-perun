# NEXUS: ako používať tickety

## Spustenie

```
python web/server.py
```

(vo Windows `.venv\Scripts\python web/server.py`). Otvorte http://127.0.0.1:8601 a v menu zvoľte **Tickety**.
Údaje sa ukladajú do `data/ticketing.db` (inú cestu určuje `DRHOUSE_TICKETING_DB`). Databáza sa do gitu nenahráva.

Tickety potrebujú bežiaci server. Statická verzia (GitHub Pages) ich nevie ukladať.

## Pojmy

- **Ticket** je nahlásený problém.
- **Task** je práca: *Diagnostika* alebo *Oprava*.
- **Väzba** spája ticket a task. Rola je *Súvisiaci* alebo *Povinná oprava*.
- Ticket sa sám uzavrie, až keď sú potvrdené **všetky** jeho povinné opravy. Rozhoduje server. Diagnostika ticket neuzavrie.

## Bežný postup

1. **Tickety**: kliknite *+ Nový ticket*, napíšte problém a prípadne rovno aj opravu, ktorá ho má vyriešiť. Po vyšetrení incidentu môžete na výsledku použiť *Vytvoriť ticket a opravu*.
2. Zoznam ukazuje, čo ktorý ticket potrebuje. Filtre: *Otvorené*, *Vyžadujú zásah*, *Čakajú na opravu*, *Vyriešené*.
3. V detaile časť **Prečo je ticket otvorený** vysvetľuje ďalší krok; nižšie sú práce. Cez *+ Pridať prácu* pridáte novú alebo pripojíte existujúcu. Zaškrtnutie **Povinná oprava** znamená, že bez nej sa ticket neuzavrie.
4. Priamo na tickete kliknite **Potvrdiť, že oprava pomohla**, napíšte, ako bola overená, skontrolujte *Čo sa stane po potvrdení* a potvrďte. Zobrazí sa skutočný výsledok zo servera.
5. Uzavretý ticket ukazuje **Riešenie**: popis, čas, či sa uzavrel automaticky alebo ručne, a ktorá oprava ho uzavrela. Zmeny nájdete v rozbaliteľnej časti **História**.

## Znovu otvorenie

*Problém pretrváva? Znovu otvoriť* vyžaduje dôvod a vypne automatické uzatváranie tohto ticketu. Tlačidlom *Znovu povoliť automatické uzatváranie* ho zapnete. Započítajú sa až opravy potvrdené po tomto kroku, opravu teda treba potvrdiť znova.

## Roly (výber v menu)

| rola | čo smie |
|---|---|
| Pozorovateľ | iba čítať |
| Operátor | vytvárať a upravovať tickety a tasky, meniť bežné stavy, pripájať ako *Súvisiaci* |
| Supervízor | navyše povinné opravy, potvrdenie opravy, ručné zavretie a znovu otvorenie |

Výber roly je **ukážkový**: server verí hlavičkám požiadavky a neoveruje prihlásenie. Server preto nevystavujte do siete.

Zaznamenané udalosti sú v časti **História** v detaile. Automatické uzavretia majú pôvod `SYSTEM`.

## Rýchla ukážka (2 minúty)

1. Vytvorte dva tickety a jednu opravu, pripojte ju k obom ako Povinnú opravu.
2. Potvrďte opravu s poznámkou. Uzavrú sa oba tickety.
3. Jeden znovu otvorte s dôvodom. Druhý ostane uzavretý.
4. Tretí ticket dostane dve povinné opravy: po prvej ostane otvorený, po druhej sa uzavrie.

## Mapa obcí

V menu zvoľte **Mapa**. Zobrazí sa celé Slovensko: mapu ťahajte, približujte kolieskom, prstami alebo tlačidlami + a − a kliknite na obec. Pri priblížení pribúdajú menšie obce. Do vyhľadávania môžete napísať obec, mesto alebo mestskú časť (diakritika nie je potrebná). Rovnaké názvy rozlíšite podľa okresu. Zobrazí sa mapa, menšie časti v okolí, aktuálne počasie, slnko a výstrahy SHMÚ a tickety pre dané miesto. Tlačidlom **Zapísať poruchu** vytvoríte ticket s miestom; ak predtým kliknete na časť, zapíše sa aj tá.

- Zoznam obcí: GeoNames (CC BY 4.0), uložený v `web/places_sk.json`; obnoví ho `python scripts/build_places.py SK.zip`.
- Mapa: dlaždice OpenStreetMap sa zobrazia hneď (treba internet). Obrys miesta sa dotiahne zo služby Nominatim a uloží sa do `data/places_cache/`.
- Počasie: Open-Meteo (modelové hodnoty, bezplatne len na nekomerčné použitie). Výstrahy: SHMÚ OpenData. Slnko: Astral.
- Do služieb sa posiela iba názov miesta, súradnice a dátum.
- Ukážkové diagnostické dáta sa pre nové miesta nevytvárajú.

Po stiahnutí novej verzie spustite `pip install -r requirements.txt` (pribudli `astral`, `defusedxml`, `certifi`).

## Externé dôkazy v tickete

V detaile ticketu v časti **Externé dôkazy k poruche** skontrolujte *Začiatok poruchy* a kliknite *Získať externé dôkazy*. Zobrazí sa počasie za 24 hodín pred začiatkom, slnko a výstrahy SHMÚ s označením, či platili v čase poruchy (archív výstrah siaha len asi 3 týždne dozadu). Ak ticket nemá miesto, najprv ho vyberte; uloží sa do popisu. Získané údaje sa neukladajú a ticket nemenia.

## Stožiare a napájanie v okolí

Na mape obce kliknite v tejto časti na *Zobraziť na mape*. Zobrazia sa komunikačné stožiare, trafostanice a elektrické vedenia z OpenStreetMap v okruhu 3 km. Prvé stiahnutie trvá aj pol minúty a server občas neodpovedá, preto si **miesta na ukážku otvorte vopred**. Údaje sú neúplné, nehovoria o stave zariadení ani o tom, čo koho napája, a do diagnózy nevstupujú.

## Úprava a prehľad

Nad zoznamom sú počty podľa toho, čo treba riešiť; kliknutím sa zoznam vyfiltruje. Zoznam možno tiež vyhľadať a zoradiť podľa dátumu, poslednej úpravy alebo názvu; pri ticketoch aj podľa závažnosti. V detaile cez *Upraviť ticket* zmeníte názov, popis alebo stav; cez *Upraviť task* názov, typ a výsledok. Odchod zo stavu čakania na schválenie môže vykonať iba supervízor. Uzavretie ticketu je samostatná akcia s dôvodom. Ďalšie akcie práce sú pod *Viac*. Pri konflikte sa načíta aktuálny stav a rozpísané údaje zostanú dostupné na opravu alebo skopírovanie.

## Poradie podľa závažnosti

Zoznam ticketov je predvolene zoradený podľa závažnosti (*Kritická, Vysoká, Stredná, Nízka*). Pri každom je dôvod. Body: ručné zadanie (70 / 45 / 25 / 5), citlivé miesto alebo služba v popise +30, úplný výpadok +15, ďalšie poruchy v okolí +8 za každú (najviac 32), vek +1 za každé 4 hodiny (najviac 20), znovu otvorený ticket +15. Od 70 bodov kritická, od 45 vysoká, od 25 stredná. Ručné zadanie je spodná hranica. **Váhy sú návrh na ukážku, nie overené pravidlo operátora.**

## Viac porúch v okolí

Ak sú aspoň 3 otvorené tickety s miestom v okruhu 3 km a vznikli v rozpätí 24 hodín (nie staršie ako 7 dní), nad zoznamom sa zobrazí návrh spoločnej príčiny. Tlačidlo vytvorí jednu diagnostickú úlohu a pripojí ju ku všetkým. Je to návrh podľa miesta a času, nie dôkaz.

## Obnovenie stránky

Adresa si pamätá obrazovku (napr. `#ticket/3`, `#place/123`, `#result/a7`), po obnovení na nej ostanete. Rozpísaný text vo formulároch sa pri obnovení neuchováva.

Hranice krajov, okresov (od väčšieho priblíženia) a obcí (pri detailnom priblížení) kreslí služba ÚGKK SR (ZBGIS, CC BY 4.0). Tlačidlo ▦ ich skryje.

## Mapa sietí

Na prehľade Slovenska prepnite na **Mapa sietí: vysielače a vedenia** a vyberte vrstvy. Údaje sú z OpenStreetMap, stiahnu sa raz (aj dve minúty na vrstvu) a uložia sa do `data/places_cache/`; **pred ukážkou ich otvorte vopred**. Sú neúplné, nehovoria o stave zariadení a neobsahujú dátové spoje medzi vysielačmi.
