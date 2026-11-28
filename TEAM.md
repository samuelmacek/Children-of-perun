# Tímová dohoda (do nedele 29. 11. 12:00)

## Kto čo vlastní (do cudzích súborov nezasahovať bez dohody)
| Prúd | Kto | Súbory | Hotové, keď |
|---|---|---|---|
| **Dizajn a demo UI** | Codex (riadi: ______) | `drhouse/app/`, `.streamlit/` | prezentovateľná vyšetrovacia obrazovka, vrátane stavu „neurčené“ |
| **Engine: „neurčené“, neznáma príčina, zastavenie** | ______ + Claude, pripomienky z Perunu | `drhouse/core/engine.py`, `house.py`, `report.py`, `drhouse/eval/`, `tests/test_engine.py` | pri chýbajúcich dátach takmer žiadne nesprávne tvrdenie, plné dáta stále väčšinou diagnostikované |
| **RCAEval (nezávislé overenie)** | Samuel (návrh, potvrdiť) | nové `rca/`, `tests/test_rca.py` | tabuľka: náš postup, štatistický baseline, LLM; ladené iba na RE1 |
| **Pitch a nezávislé scenáre** | ______ | `docs/` | 3 min demo, odpovede na otázky poroty, scenáre od človeka, ktorý nevidel `kb/` |

`drhouse/kb/` a `drhouse/data/generator/`: priory a `expects` nemeniť kvôli lepším číslam. Zmenu oznámiť tímu.

## Git
- `main` je vždy spustiteľná. Každý prúd má vetvu `ui/...`, `engine/...`, `rca/...`, `docs/...`.
- Malé commity, často `git pull --rebase`. Žiadny force push. Nikdy `.env` ani `perun.env`.
- Zlučujeme po zelených testoch: `python -m pytest -q tests`.

## Kontrakt engine → UI (`build_report`)
| kľúč | typ | význam |
|---|---|---|
| `status` | `"DIAGNOSED"` / `"UNDETERMINED"` | jediný zdroj pravdy, či smieme tvrdiť príčinu |
| `status_reasons` | `list[str]` | prečo záver nie je potvrdený (anglicky, pre ľudí) |
| `missing_data` | `list[{source, title, why}]` | aké dáta by pomohli |
| `verdict`, `verdict_name` | `str` | pri `UNDETERMINED` iba **vedúci podozrivý**, nie verdikt |

Teraz je za tým dočasná logika (prijal to kritik?). Kľúče sa nemenia, mení sa len výpočet. Nový kľúč najprv zapíšte sem.

## Míľniky (návrh)
so 18:00 prvá verzia každého prúdu v samostatnej vetve · so 22:00 zlúčené do `main` · so 24:00 engine zmrazený · ne 08:00 jeden beh na odloženej sade · ne 10:00 zmrazenie kódu a záložné video · ne 10–12 nácvik a odovzdanie

## Ako používať AI
- **Codex:** jeden prúd, vlastná vetva alebo kópia, nikdy dva nástroje v tých istých súboroch.
- **Perun:** ohraničené úlohy (kritika, útočné scenáre, texty). Výstup je návrh, pred použitím ho overiť. Neposielať kľúče ani osobné údaje.
- Čísla do prezentácie len z behu, ktorý vieme zopakovať.
