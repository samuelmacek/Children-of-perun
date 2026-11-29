# 7. Rozšírenie, tímové pravidlá a známe limity

## 7.1 Nová doména (nový prípad)

Engine sa nemení.

1. Do `drhouse/kb/` pridajte prípad (alebo nový YAML súbor; `find_case` prehľadá všetky `*.yaml`):
   - `symptom`: tabuľka, časový stĺpec, entita, filter, `bin`, `min_count`, `pad`,
   - `inventory` (voliteľné), `initial_sources`,
   - `observations`: otázka, primitíva z [3.3](03_engine.md#33-kontext-a-primitívy-primitivespy), zdroje, parametre,
   - `hypotheses`: `name`, `prior`, `obvious`, `mechanism`, `chain`, `action`, `expects`, vrátane `unknown`.
2. Dodajte dáta ako CSV + `meta.json` (`core/loaders.py: save_dataset` / `load_dataset`), alebo napíšte adaptér v `drhouse/data/`, ktorý vráti `Dataset`.
3. Overte: `python -m drhouse.cli <priecinok>` a test v `tests/`.

`expects` nastavujte z doménovej znalosti alebo z `train` splitu, **nikdy podľa výsledkov na teste**.

## 7.2 Nová primitíva

Funkcia v `drhouse/core/primitives.py` so signatúrou `f(ctx: Context, **params) -> ObsResult`, registrovaná v `PRIMITIVES`. Ak sa otázka nedá zodpovedať (chýba stĺpec, prázdne dáta), vráťte `ObsResult(None, 0.5, "<prečo>")`, nie `False`. Výnimky engine zachytí a zapíše do `ds.quality`.

## 7.3 Nový kľúč v reporte

1. Zapíšte ho do tabuľky kontraktu v [`TEAM.md`](../TEAM.md).
2. Pridajte ho v `drhouse/core/report.py` (JSON-bezpečný, bez `NaN`).
3. Aktualizujte [04_report_kontrakt.md](04_report_kontrakt.md) a dajte vedieť vlastníkovi `web/` (Patrik).

## 7.4 Tímové pravidlá (výťah z `TEAM.md` a `CLAUDE.md`)

- `main` je vždy spustiteľná. Práca vo vetvách `engine/…`, `data/…`, `ui/…`, `rca/…`, `docs/…`; zlúčenie cez PR po zelených testoch.
- Malé commity (`feat:`, `fix:`, `docs:`, `test:`, `chore:`, `refactor:`), často `git pull --rebase`, nikdy force push.
- Nezasahovať do cudzích súborov bez dohody: `drhouse/app/`, `.streamlit/`, `web/` (Patrik); `rca/`, `drhouse/data/rcaeval.py`, `huawei_alarms.py`, `lanl.py`, `drhouse/core/bias.py`, `drhouse/eval/paired_bench.py` (Samuel).
- Priory a `expects` v `drhouse/kb/` a `drhouse/data/generator/` nemeniť kvôli lepším číslam; zmenu oznámiť tímu.
- Nikdy necommitovať `.env`, `perun.env`, kľúče ani `data/external/`.
- Výstup LLM (PERUN, Codex…) je návrh; pred použitím ho overiť. Čísla do prezentácie len z behu, ktorý vieme zopakovať.
- Každý člen si vedie status v `docs/status/<meno>.md`.

## 7.5 Známe limity

- **Opatrnosť.** Pri skrytej príčine stačí jeden chýbajúci rozhodujúci zdroj a systém sa zdrží (`UNDETERMINED`), hoci by väčšinou trafil. Je to zámer: nesprávne tvrdenie je drahšie ako „neviem“.
- **Pravdepodobnosti nie sú kalibrované.** Tempering korelovaných dôkazov a `confidence_vs_rival` sú heuristiky. `confidence` nečítajte ako pravdepodobnosť správnosti.
- **Naive Bayes.** Korelované príznaky v naučenej KB zvyšujú počet zlých diagnóz, keď sa pridá viac kontrol na triedu.
- **Syntetika.** Ručná KB je overená na troch syntetických scenároch; generátory aj KB písal ten istý tím.
- **Reálne dáta.** TelecomTS RSRP je skratka miesta merania; syntetické triedy TelecomTS (buffer_overflow, doppler, faulty_handover, resource_allocation_bug) sú takmer na 0 %. Cisco test má len 5 prípadov.
- **`MULTIPLE`** označuje dve podozrivé príčiny. Oddelené zdroje nedokazujú nezávislé fakty.
- **Ticketing** nemá skutočnú autentifikáciu (hlavičky `X-User` / `X-Role` / `X-Project`).
- **Statická ukážka** (`gh-pages`) je snapshot; neukladá tickety a nemusí zodpovedať najnovšiemu `main`.
