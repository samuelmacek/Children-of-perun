# Výsledky na dátach, ktoré nevytvoril náš generátor

**Stav 29. 11. ráno: uložené telekomunikačné výsledky NEPOUŽÍVAŤ ako dôkaz presnosti (ani na stránke, ani v prezentácii).**

## Optický test zopakovaný na aktuálnom kóde
Dáta stiahnuté z github.com/Network-And-Services/optical-failure-dataset (laboratórne zariadenie), 177 epizód, `docs/status/optical_rerun_1129.csv`. Stiahnuté dáta sú v ~/dr-house/stiahnute-data/.

| | uložený beh (28. 11.) | aktuálny kód (29. 11.) |
|---|---|---|
| správna príčina na 1. mieste | 74,0 % | **58,8 %** |
| nesprávne potvrdené | 6,8 % | **11,3 %** |
| nepotvrdené | – | 54,2 % |
| prvý dojem | 55,4 % | 0,0 % |

Dataset má v našom adaptéri len 2 triedy a pravdivá trieda sa určuje podľa toho, z ktorého súboru epizóda pochádza. **Vždy hádať častejšiu triedu dá 74,0 %**, teda viac než náš postup (58,8 %). Tento test preto kvalitu nepreukazuje.

## Ostatné
- Optical soft a Cisco: uložené behy z 28. 11., **na aktuálnom kóde nezopakované**. Neuvádzať.
- RCAEval RE2-TT (mikroslužby, nie telekom; 90 prípadov; beh z 28. 11., nezopakovaný): náš postup 80,0 %, jednoduchý štatistický základ **85,6 %**, prvý dojem 45,6 %. Smie sa uviesť len s týmto porovnaním a dátumom: základ sme neprekonali.
- RCAEval RE2-TT, kontrola z 29. 11. na kóde 5a15bf9: iba 30 prípadov (prvé opakovanie každej kombinácie služby a poruchy). Služba na 1. mieste: nový kód 26/30, starý kód 25/30, jednoduchý základ 24/30. Presná dvojica služba a porucha: 10/30, predtým 12/30. Rozdiel je príliš malý na tvrdenie, že sme základ prekonali; všetkých 90 sa nezopakovalo.
- TelecomTS: neuvádzať (skratka v sile signálu). Huawei csl_espk: neuvádzať ako reálne dáta (1 reálny a 5 simulovaných datasetov).
- **Presnosť na dátach zo siete operátora nepoznáme.**

## Odolnosť na našich simulovaných dátach (29. 11., `scripts/measure_robustness.py`)
100 čerstvých prípadov v každom riadku (2 typy siete, skrytá a očividná príčina). Výstup: `docs/status/measure-robustness.txt`.

| poškodenie | správne potvrdené | nepotvrdené | nesprávne potvrdené |
|---|---|---|---|
| žiadne | 100 | 0 | 0 |
| všetky čísla v znalostiach náhodne posunuté o ±0,1 | 100 | 0 | 0 |
| posunuté o ±0,2 | 89 | 11 | 0 |
| posunuté o ±0,3 | 80 | 20 | 0 |
| chýba 30 % riadkov dát | 99 | 1 | 0 |
| chýba 60 % riadkov | 99 | 1 | 0 |
| chýba 80 % riadkov | 50 | 50 | 0 |

Prvý dojem trafil približne 50 zo 100. Dáta aj tak pochádzajú z nášho generátora: test ukazuje, že výsledok nestojí na presnom doladení čísel, **nie presnosť v reálnej sieti**.
