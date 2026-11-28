# Demo scenár: 3 minúty

Bez živého LLM. Všetko beží lokálne z deterministických situácií (`web/api.py`). Záloha: 60 s video + snímky
(`docs/pitch/backup/`, **treba nahrať po zmrazení kódu, ne do 10:00**).

| Čas | Čo ukázať | Čo povedať | Riziko / záloha |
|---|---|---|---|
| 0:00–0:20 | Úvodná obrazovka, problém | Operátor vidí stovky alarmov. Prvý dojem (najhlučnejší alarm) je zvyčajne zlý. | – |
| 0:20–1:20 | **Skrytá príčina na `hero_dsl`** (situácia `a7`, Bratislava, večerné výpadky): kroky vyšetrovania, výber ďalšieho zdroja, flip-test | Engine sa pýta, ktorý zdroj najviac zmení názor (EIG), a príčinu prijme, až keď ju nevyvráti žiadny rival. Prvý dojem tu ukazuje inú príčinu. | Ak web nejde: snímky 1–4. |
| 1:20–1:40 | **Kontrola** (rovnaká situácia s očividnou príčinou, `b4`) | Keď je príčina naozaj očividná, engine sa jej nebráni: nie je to len „vždy proti prvému dojmu“. | – |
| 1:40–2:10 | **Vypnutý zdroj** → stav `UNDETERMINED` + názov chýbajúcich dát | Keď chýbajú dáta, ktoré by rozhodli, engine povie *neviem* a presne, čo treba dodať. Pri chýbajúcom zdroji: 0 % zlých tvrdení (syntetika, n=440). | Kľúčový moment, nacvičiť. |
| 2:10–2:30 | **Jeden graf**: risk-coverage (`scripts/risk_coverage.py --html`) pre Optical | Na reálnych optických dátach: keď tvrdí, má pravdu v 90 % [84–94] prípadov (n=125). Ukážeme aj slabiny. | Statický PNG v slajdoch. |
| 2:30–3:00 | Slajd „čomu veríme a čomu nie“ (`trust_slide.md`) | Syntetika testuje mechanizmus, reálne dáta s n a intervalom. RE2-TT: jednoduchý baseline je o 5,6 b. lepší, vieme prečo (loss). | – |

## Pravidlá pre rečníkov
- Každé číslo s n a intervalom. Nikdy „100 %“ bez „syntetický test vnútornej konzistencie“.
- Nehovoriť „pravdepodobnosť“ o `confidence`: je to skóre na zoradenie.
- Pred demom: `python -m pytest -q tests` na finálnom `main` a otagovaný commit (napr. `demo-2026-11-29`).
