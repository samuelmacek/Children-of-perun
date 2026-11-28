# NODUS: ako používať tickety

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

1. **Tickety**: zadajte názov a kliknite *Vytvoriť ticket*. Po vyšetrení incidentu môžete na výsledku použiť *Vytvoriť ticket a opravu*.
2. V detaile ticketu pripojte existujúci task alebo použite *Vytvoriť a pripojiť*.
3. Pri oprave zmeňte rolu na **Povinná oprava**. Box *Prečo je ticket otvorený* ukazuje, čo chýba.
4. Otvorte task, vyplňte **Ako bola oprava overená**, skontrolujte náhľad dopadu a kliknite *Potvrdiť úspešnú opravu*. Zobrazí sa, ktoré tickety sa uzavreli a prečo iné ostali otvorené.
5. Uzavretý ticket ukazuje **Riešenie**: dôvod, čas, či sa uzavrel automaticky alebo ručne, a ktorý task ho uzavrel.

## Znovu otvorenie

*Znovu otvoriť* vyžaduje dôvod a vypne automatické uzatváranie tohto ticketu. Tlačidlom *Znovu povoliť automatické uzatváranie* ho zapnete; započítajú sa až opravy potvrdené po tomto kroku (task treba potvrdiť znova).

## Roly (výber v menu)

| rola | čo smie |
|---|---|
| viewer | iba čítať |
| operator | vytvárať tickety a tasky, meniť stav tasku, pripájať ako *Súvisiaci* |
| supervisor | navyše povinné opravy, potvrdenie opravy, ručné zavretie a znovu otvorenie |

Výber roly je **ukážkový**: server verí hlavičkám požiadavky a neoveruje prihlásenie. Server preto nevystavujte do siete.

Každá zmena sa zapisuje do časti **Audit** v detaile. Automatické uzavretia majú pôvod `SYSTEM`.

## Rýchla ukážka (2 minúty)

1. Vytvorte dva tickety a jednu opravu, pripojte ju k obom ako Povinnú opravu.
2. Potvrďte opravu s poznámkou. Uzavrú sa oba tickety.
3. Jeden znovu otvorte s dôvodom. Druhý ostane uzavretý.
4. Tretí ticket dostane dve povinné opravy: po prvej ostane otvorený, po druhej sa uzavrie.
