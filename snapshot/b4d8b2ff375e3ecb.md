# Analytická správa – Košice · Odchod zákazníkov

Krok 0 z 3. Všetky situácie a hodnoty sú ukážkové.

## Čo sa stalo a kedy
Začiatok: 2026-10-21 00:00:00.
Záznamy príznaku: 153 (odchody); dotknuté entity: 153.
Kontrolná skupina: Pri odchodoch zákazníkov neexistuje prirodzená kontrolná skupina v tých istých hodinách; porovnanie by nemalo oporu v dátach, preto ho nezobrazujeme.

## Koho to zasiahlo
### Segment
- price_sensitive: 134 z 745 (18 %), podiel na dotknutých 88 %, populácia 25 %.
- standard: 12 z 1482 (1 %), podiel na dotknutých 8 %, populácia 49 %.
- family: 7 z 773 (1 %), podiel na dotknutých 5 %, populácia 26 %.
### Fakturačný cyklus
- C3: 45 z 756 (6 %), podiel na dotknutých 29 %, populácia 25 %.
- C2: 39 z 757 (5 %), podiel na dotknutých 26 %, populácia 25 %.
- C4: 37 z 742 (5 %), podiel na dotknutých 24 %, populácia 25 %.
- C1: 32 z 745 (4 %), podiel na dotknutých 21 %, populácia 25 %.
### Región
- Bratislava: 65 z 1191 (6 %), podiel na dotknutých 42 %, populácia 40 %.
- Žilina: 40 z 577 (7 %), podiel na dotknutých 26 %, populácia 19 %.
- Nitra: 28 z 614 (5 %), podiel na dotknutých 18 %, populácia 20 %.
- Trnava: 20 z 618 (3 %), podiel na dotknutých 13 %, populácia 21 %.

## Súbeh udalostí
Súbeh v čase nie je dôkaz príčiny; ukazuje len to, čo sa dialo súčasne.
Súbeh nie je dostupný.

## Prečo
Vedúca hypotéza: Zľava konkurencie (75 %).
Matica hypotéza × meranie:
- Uvádzajú odchádzajúci zákazníci cenu? (YES): Zľava konkurencie: ·, Reakcia na zvýšenie vlastnej ceny: ·, Problém kvality siete v regióne: ·, Chybná SMS o pozastavení služby: ·, Príčina mimo znalostnej bázy: ·
- Sú odchádzajúci zákazníci citliví na cenu? (YES): Zľava konkurencie: ✅, Reakcia na zvýšenie vlastnej ceny: ·, Problém kvality siete v regióne: ❌, Chybná SMS o pozastavení služby: ❌, Príčina mimo znalostnej bázy: ·
- Sú odchádzajúci v jednom fakturačnom cykle? (NO): Zľava konkurencie: ✅, Reakcia na zvýšenie vlastnej ceny: ✅, Problém kvality siete v regióne: ✅, Chybná SMS o pozastavení služby: ❌, Príčina mimo znalostnej bázy: ·
- Zvýšila sa cena tarify pre odchádzajúcich? (NO): Zľava konkurencie: ·, Reakcia na zvýšenie vlastnej ceny: ❌, Problém kvality siete v regióne: ·, Chybná SMS o pozastavení služby: ·, Príčina mimo znalostnej bázy: ·
- Sú odchádzajúci v jednom regióne? (NO): Zľava konkurencie: ✅, Reakcia na zvýšenie vlastnej ceny: ✅, Problém kvality siete v regióne: ❌, Chybná SMS o pozastavení služby: ✅, Príčina mimo znalostnej bázy: ·
Pokrytie vedúcej príčiny: 100 %.
Citlivosť: Stabilné: žiadna jedna skupina sama neprevráti vedúci záver.

## Trasa spojenia (ukážková)
Ukážková trasa, nie skutočná sieť operátora. Polohy, topológia aj výseče sú ilustračné.
Dotknuté: 153 odchody; mesto Košice.

## Čo ďalej
Fáza: Prebieha vyšetrovanie.
Odporúčanie: Pred záverom preverte zostávajúce zdroje..
Opraviť alebo overiť: najprv overiť (záver ešte nie je potvrdený), pravdepodobnosť 75%.
