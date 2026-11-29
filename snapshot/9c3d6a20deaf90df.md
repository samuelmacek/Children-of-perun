# Analytická správa – Poprad · Odchod zákazníkov

Krok 0 z 3. Všetky situácie a hodnoty sú ukážkové.

## Čo sa stalo a kedy
Začiatok: 2026-10-21 00:00:00.
Záznamy príznaku: 170 (odchody); dotknuté entity: 170.
Kontrolná skupina: Pri odchodoch zákazníkov neexistuje prirodzená kontrolná skupina v tých istých hodinách; porovnanie by nemalo oporu v dátach, preto ho nezobrazujeme.

## Koho to zasiahlo
### Segment
- standard: 92 z 1506 (6 %), podiel na dotknutých 54 %, populácia 50 %.
- price_sensitive: 47 z 762 (6 %), podiel na dotknutých 28 %, populácia 25 %.
- family: 31 z 732 (4 %), podiel na dotknutých 18 %, populácia 24 %.
### Fakturačný cyklus
- C3: 166 z 729 (23 %), podiel na dotknutých 98 %, populácia 24 %.
- C4: 3 z 762 (0 %), podiel na dotknutých 2 %, populácia 25 %.
- C2: 1 z 739 (0 %), podiel na dotknutých 1 %, populácia 25 %.
### Región
- Bratislava: 78 z 1224 (6 %), podiel na dotknutých 46 %, populácia 41 %.
- Žilina: 32 z 602 (5 %), podiel na dotknutých 19 %, populácia 20 %.
- Nitra: 31 z 576 (5 %), podiel na dotknutých 18 %, populácia 19 %.
- Trnava: 29 z 598 (5 %), podiel na dotknutých 17 %, populácia 20 %.

## Súbeh udalostí
Súbeh v čase nie je dôkaz príčiny; ukazuje len to, čo sa dialo súčasne.
Súbeh nie je dostupný.

## Prečo
Vedúca hypotéza: Zľava konkurencie (67 %).
Matica hypotéza × meranie:
- Uvádzajú odchádzajúci zákazníci cenu? (YES): Zľava konkurencie: ✅, Reakcia na zvýšenie vlastnej ceny: ✅, Problém kvality siete v regióne: ·, Príčina mimo znalostnej bázy: ·
- Sú odchádzajúci zákazníci citliví na cenu? (NO): Zľava konkurencie: ·, Reakcia na zvýšenie vlastnej ceny: ·, Problém kvality siete v regióne: ·, Príčina mimo znalostnej bázy: ·
- Sú odchádzajúci v jednom fakturačnom cykle? (YES): Zľava konkurencie: ❌, Reakcia na zvýšenie vlastnej ceny: ❌, Problém kvality siete v regióne: ❌, Príčina mimo znalostnej bázy: ·
- Zvýšila sa cena tarify pre odchádzajúcich? (NO): Zľava konkurencie: ·, Reakcia na zvýšenie vlastnej ceny: ❌, Problém kvality siete v regióne: ✅, Príčina mimo znalostnej bázy: ·
- Sú odchádzajúci v jednom regióne? (NO): Zľava konkurencie: ✅, Reakcia na zvýšenie vlastnej ceny: ✅, Problém kvality siete v regióne: ❌, Príčina mimo znalostnej bázy: ·
Pokrytie vedúcej príčiny: 71 %.
Odporujúce: Sú odchádzajúci zákazníci citliví na cenu?, Sú odchádzajúci v jednom fakturačnom cykle?.
Citlivosť: Stabilné: žiadna jedna skupina sama neprevráti vedúci záver.

## Trasa spojenia (ukážková)
Ukážková trasa, nie skutočná sieť operátora. Polohy, topológia aj výseče sú ilustračné.
Dotknuté: 170 odchody; mesto Poprad.

## Čo ďalej
Fáza: Prebieha vyšetrovanie.
Odporúčanie: Pred záverom preverte zostávajúce zdroje..
- Záver by zmenilo: Zvýšila sa cena tarify pre odchádzajúcich? → Reakcia na zvýšenie vlastnej ceny.
Opraviť alebo overiť: najprv overiť (záver ešte nie je potvrdený), pravdepodobnosť 67%.
