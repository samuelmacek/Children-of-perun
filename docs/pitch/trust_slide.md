# Slajd: čomu veríme a čomu nie

Čísla sú z commitnutých `data/*.csv` (stav `origin/main` ec616ba, `early_stop=False`), prepočítané cez
`python scripts/risk_coverage.py`. Formát: odhad [Wilson 95 % CI] (k/n). **Po zmrazení enginu treba CSV
pregenerovať a tabuľku prepočítať** (pozri „Otvorené“ nižšie).

## Čomu veríme

| Čo | Číslo | Poznámka |
|---|---|---|
| Syntetika (seedy 700–709) | 100 % ok / 0 % zle pri plných dátach | **Test vnútornej konzistencie mechanizmu**, nie presnosť v teréne. Nikdy nehovoriť „100 %“ bez tohto dodatku. |
| Pri chýbajúcich dátach engine radšej mlčí | skrytá príčina, chýba 1 zdroj: 0 % zle (n=440) | Cena: veľa UNDETERMINED (26,4 % ok). |
| Optical Failure SPO 1400 (reálne) | Top-1 74,0 % [67,1–79,9] (131/177); keď tvrdí: 90,4 % [84,0–94,4] (113/125); zlé tvrdenia 6,8 % [3,9–11,5] (12/177) | Prvý dojem 55,4 %. |
| Optical soft (JOCN 2023) | keď tvrdí: 100 % [95,2–100] (77/77), pokrytie 79,4 % | n=97. |
| Cisco telemetria | keď tvrdí: 93,8 % [71,7–98,9] (15/16) | **Malé n=22**, interval je široký. |
| RCAEval RE2-OB/SS (n=180) | AC@1 92,8 % [88,0–95,7] | |

## Čomu neveríme / slabé miesta (povedať nahlas)

| Slabina | Číslo |
|---|---|
| Huawei net6 | Top-1 17,4 % (4/23) vs. 65,4 % celkovo (138/211) |
| Optical hard poruchy | 11/131 zlých tvrdení (8,4 %); soft 1/46 |
| Cisco `port_flap_or_transceiver` | Top-1 0/6 |
| RCAEval RE2-TT (odložená sada) `loss` | AC@1 0/15; max-z baseline 8/15 |
| RE2-TT celkovo | engine 80,0 % [70,6–87,0] (72/90) **vs. jednoduchý max-z baseline 85,6 %**: baseline sme neporazili |
| TelecomTS 100 % Top-1 (n=494) | Pravdepodobne skratka: RSRP oddelí triedy podľa miesta merania, nie príznaku jammingu. Neprezentovať ako úspech. |
| Kalibrácia `confidence` (RCAEval) | Brier 0,37 / ECE 0,54 (RE2-OB/SS), 0,53 / 0,63 (RE2-TT): `confidence` je **skóre na zoradenie**, nie pravdepodobnosť. |

## Otvorené pred prezentáciou

1. **Huawei nesúhlasí s dokumentáciou.** `data/huawei_results.csv` nemá stĺpec `status`: pri 0 % abstencii dáva 34,6 % zlých
   (73/211). `docs/engine_perun_eval.md` uvádza 29,9 % ok / 2,4 % zle. Kým CSV nepregenerujeme zo zmrazeného enginu
   (so `status` a git hashom), Huawei číslo o abstencii **nepoužívať**.
2. Huawei a RCAEval benchmark zatiaľ neukladajú posterior vedúcej hypotézy, preto pre Huawei chýba risk-coverage krivka
   (treba doplniť dump v `huawei_bench.py` / `rca/`, vlastník Samuel).
3. Kritériá TelIT 2026 Challenge #2 sme online nenašli; „25 % za bias“ je len v `docs/specs/ui_frontend_for_patrik.md`.
   Overiť u organizátorov.
