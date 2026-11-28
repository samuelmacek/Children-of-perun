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
3. V detaile je v ružovom boxe **Prečo je ticket otvorený** a nižšie práce. Cez *+ Pridať prácu* pridáte novú alebo pripojíte existujúcu. Zaškrtnutie **Povinná oprava** znamená, že bez nej sa ticket neuzavrie.
4. Priamo na tickete kliknite **Potvrdiť, že oprava pomohla**, napíšte, ako bola overená, skontrolujte *Čo sa stane po potvrdení* a potvrďte. Zobrazí sa skutočný výsledok zo servera.
5. Uzavretý ticket ukazuje **Riešenie**: popis, čas, či sa uzavrel automaticky alebo ručne, a ktorá oprava ho uzavrela. Vpravo je história.

## Znovu otvorenie

*Problém pretrváva? Znovu otvoriť* vyžaduje dôvod a vypne automatické uzatváranie tohto ticketu. Tlačidlom *Znovu povoliť automatické uzatváranie* ho zapnete. Započítajú sa až opravy potvrdené po tomto kroku, opravu teda treba potvrdiť znova.

## Roly (výber v menu)

| rola | čo smie |
|---|---|
| Pozorovateľ | iba čítať |
| Operátor | vytvárať tickety a tasky, meniť stav tasku, pripájať ako *Súvisiaci* |
| Supervízor | navyše povinné opravy, potvrdenie opravy, ručné zavretie a znovu otvorenie |

Výber roly je **ukážkový**: server verí hlavičkám požiadavky a neoveruje prihlásenie. Server preto nevystavujte do siete.

Každá zmena sa zapisuje do časti **Audit** v detaile. Automatické uzavretia majú pôvod `SYSTEM`.

## Rýchla ukážka (2 minúty)

1. Vytvorte dva tickety a jednu opravu, pripojte ju k obom ako Povinnú opravu.
2. Potvrďte opravu s poznámkou. Uzavrú sa oba tickety.
3. Jeden znovu otvorte s dôvodom. Druhý ostane uzavretý.
4. Tretí ticket dostane dve povinné opravy: po prvej ostane otvorený, po druhej sa uzavrie.
