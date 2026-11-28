# Dr. House Engine v2 (PERUN `gpt-oss-120b` Iterative Upgrade)

Vetva `engine/perun-v2` vylepšuje jadro `drhouse/core/` cez 4 merané iterácie + adversariálny audit v **PERUN (`gpt-oss-120b`)**, bez akýchkoľvek zásahov do `drhouse/kb/` alebo generátorov (žiadny data leakage; iterácie prebiehali na dev seedoch `200–205`, finálne čísla nižšie sú z nedotknutých odložených seedov `700–709` a 211 reálnych Huawei incidentov).

## Kľúčové vylepšenia jadra (`drhouse/core/`)

1. **Jediný zdroj pravdy (`status.py` ↔ `house.py`):** `house.critique()` deleguje rozhodnutie `accept` priamo na `status.evaluate_status(...)` nad aktuálnymi dostupnými zdrojmi a `post_u`. Eliminuje to 100 % rozporov medzi kritikom a reportom (`455 → 0`).
2. **Presný kontrafaktuálny worst-case log-LR flip test (`status.py`):** Namiesto slepého odmietnutia pri akomkoľvek chýbajúcom zdroji počíta pre každého rivala aj pre `unknown` maximálny možný log-LR posun zo všetkých nezozbieraných zdrojov (`flip_margin = raw_margin - worst_shift`). Diagnostikuje vtedy a len vtedy, keď ani najhorší možný výsledok chýbajúcich dát nedokáže prevrátiť verdikt.
3. **Prísny open-set & base-rate bias guard (`status.py`):** Kontroluje podiel splnených **kladných** kľúčových predikcií (`expects >= 0.75`), prítomnosť pozitívnej podpory, absenciu pure-prior výhry (`post_u`) a silné kontradikcie.
4. **Falsifier-safe Early Stopping (`engine.py`):** Voliteľný `Engine(ds, case, early_stop=True)` zastaví vyšetrovanie hneď po `accept == True`, ak žiadny zostávajúci dostupný zdroj už neobsahuje netestovaný silný falsifikátor vodcu (`expects >= 0.80` alebo `<= 0.20`). Zachováva `0.0 %` open-set chýb a šetrí kolá.
5. **Zachovaný `TEAM.md` kontrakt + rozšírené metriky (`report.py`, `benchmark.py`):** Pridané `raw_margin`, `flip_margin`, `early_stopped` (100 % strict JSON safe bez `NaN`/`Infinity`) a reportovanie `DIAGNOSED`/`UNDETERMINED` v `benchmark.py`.

## Finálne výsledky na nedotknutých odložených seedoch `700–709` + reálny Huawei

| Sada / režim | Predtým (`origin/engine/undetermined`) | Teraz (`engine/perun-v2`, `early_stop=False`) | Teraz (`early_stop=True`) |
| :--- | :--- | :--- | :--- |
| **Plné dáta – hidden** (n=120) | 100 % ok / 0 % zle | **100,0 % ok / 0,0 % zle** (4,67 kôl) | **100,0 % ok / 0,0 % zle** (**4,00 kôl**) |
| **Plné dáta – obvious** (n=120) | 97 % ok / 0 % zle | **97,5 % ok / 0,0 % zle** (4,67 kôl) | **97,5 % ok / 0,0 % zle** (**4,03 kôl**) |
| **Skrytá príčina, chýba 1 zdroj** (n=440) | **0 % ok** / 0 % zle / 100 % neurčené | **26,4 % ok / 0,0 % zle** (100 % presnosť) | **26,4 % ok / 0,0 % zle** |
| **Očividná príčina, chýba 1 zdroj** (n=440) | 55 % ok / 0 % zle | **81,1 % ok / 0,0 % zle** (100 % presnosť) | **81,1 % ok / 0,0 % zle** |
| **Očividná príčina, chýbajú 2 zdroje** (n=360) | 27 % ok / 0 % zle | **58,9 % ok / 0,0 % zle** (100 % presnosť) | **58,9 % ok / 0,0 % zle** |
| **Open-set – hidden** (vymazaná príčina, n=120) | 2,8 % falošné tvrdenie (dev) | **0,0 % zle** (100 % neurčené) | **0,0 % zle** (100 % neurčené) |
| **Open-set – obvious** (vymazaná príčina, n=120) | 0,0 % zle | **0,0 % zle** (100 % neurčené) | **0,0 % zle** (100 % neurčené) |
| **Reálny Huawei alarm storms** (n=211) | 62,1 % ok / **24,2 % zle** (72,0 % prec) | 29,9 % ok / **2,4 % zle** (**92,65 % prec**, Top-1 65,4 %, Top-3 87,7 %) | zhodné |
| **Reálny TelecomTS 5G** (n=494, jamming vs congestion) | — (nový adaptér) | **100,0 % Top-1**, **91,7 % ok / 0,0 % zle** (**100,0 % prec**, 3,00 kôl) | zhodné (**2,08 kôl**, `-31 %`!) |
| **Reálny Optical Failure SPO 1400** (n=177, hard/soft) | — (nový adaptér) | **74,0 % Top-1** (vs 55,4 % 1. dojem), **63,8 % ok / 6,8 % zle** (**90,4 % prec**) | zhodné |
| **Rozpory `house.accept` vs `status`** | **182/211 Huawei, 71/72 hidden** | **0 / 2 962 (0,0 %)** | **0 / 2 962 (0,0 %)** |

## Verifikácia

```powershell
python -m pytest -q tests
```

- **47 passed, 1 skipped** (RCAEval nestiahnuté lokálne)
- **94 % pokrytie jadra** (`engine.py` 94 %, `house.py` 95 %, `report.py` 93 %, `status.py` 94 %)
