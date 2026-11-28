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

Počíta to `drhouse/core/status.py` (návrh z Perunu, skontrolovaný a zmeraný). Nový kľúč najprv zapíšte sem.

### Namerané na syntetických dátach, seedy 700–709 (nepoužité pri úpravách)
| | predtým (vždy tvrdil) správne / zle | teraz správne / zle / neurčené |
|---|---|---|
| plné dáta | 100 % / 0 % | 100 % / 0 % / 0 % |
| skrytá príčina, chýba 1 zdroj | 74 % / 26 % | 0 % / 0 % / 100 % |
| skrytá príčina, chýbajú 2 | 48 % / 52 % | 0 % / 0 % / 100 % |
| očividná, chýba 1 | 100 % / 0 % | 55 % / 0 % / 45 % |
| očividná, chýbajú 2 | 100 % / 0 % | 27 % / 0 % / 73 % |

**Známe limity:** je to opatrné, pri skrytej príčine stačí chýbajúci zdroj a systém sa zdrží, aj keď by väčšinou trafil. Doplnená poistka na neznámu príčinu: väčšina vlastných kľúčových predpovedí vodcu sa musí naplniť. Skúška s vymazanou skutočnou príčinou (seedy 700–709): nesprávne tvrdenie pri očividných prípadoch 100 % → 0 %, cena je 97 % namiesto 100 % diagnostikovaných očividných prípadov pri plných dátach. Overené len na troch syntetických scenároch. Kritik (`house.py`) má vlastné prijatie a môže si so `status` protirečiť. `benchmark.py` stav ešte nereportuje. Vyšetrovanie sa nezastavuje skôr.

## Míľniky (návrh)
so 18:00 prvá verzia každého prúdu v samostatnej vetve · so 22:00 zlúčené do `main` · so 24:00 engine zmrazený · ne 08:00 jeden beh na odloženej sade · ne 10:00 zmrazenie kódu a záložné video · ne 10–12 nácvik a odovzdanie

## Ako používať AI
- **Codex:** jeden prúd, vlastná vetva alebo kópia, nikdy dva nástroje v tých istých súboroch.
- **Perun:** ohraničené úlohy (kritika, útočné scenáre, texty). Výstup je návrh, pred použitím ho overiť. Neposielať kľúče ani osobné údaje.
- Čísla do prezentácie len z behu, ktorý vieme zopakovať.
