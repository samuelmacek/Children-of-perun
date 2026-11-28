# Pre Patrika: zobraziť v UI to, čím sa odlišujeme (frontend `web/static/*`)

Backend je pripravený vo vetve `ui/api-anchoring` (`web/api.py`, `web/server.py`). Frontend je tvoj, preto doň nesiaham. Prečo na tom záleží: porota dáva 25 % za prekonávanie skreslení a prácu s hypotézami a z výskumu konkurencie vyšlo, že **toto nemá žiadna platforma** (Dynatrace, Datadog, Traversal, incident.io…). Bez UI to porota neuvidí.

## 1. Karta „Prvý dojem → Záver“ (Anchoring Meter), navrchu výsledku
Dáta: `data.report.anchoring` (pri kroku pred prvou stopou je `null`).
```
Prvý dojem: Preťaženie prípojky vo večernej špičke (52 %)
Záver: Elektrické impulzné rušenie z nového pouličného osvetlenia (87 %)
Prečo sa zmenil: 3 rozhodujúce zistenia vyvrátili prvý dojem      → anchoring.headline.why
⚠ Prvý dojem stál najmä na tom, že je táto príčina bežná           → anchoring.headline.bias_warning (iba ak nie je prázdne)
```
- Odznak rizika: `anchoring.anchor_risk` HIGH / MEDIUM / LOW (červená / oranžová / šedá, nie zelená).
- Pod tým 2 až 3 riadky z `anchoring.why_changed[*]`: otázka + odpoveď + dôkaz.
- **Ledger** (rozbaliteľný) pre top 3 hypotézy z `anchoring.ledger`: `prior % → ×evidence_multiplier → posterior %` ako tri malé stĺpiky alebo text „62 % → ×0,11 → 14 %“. Toto je jadro anti-bias príbehu („koľko záveru je z dát a koľko z bežnosti“).
- `anchoring.evidence_share` = podiel záveru z dôkazov (0 až 1), napríklad „Záver stojí z 85 % na dôkazoch“.

## 2. Tlačidlo „Objednať nový test“ (abdukcia), iba pri stave UNDETERMINED
`GET /api/abduce?situation=<id>` (pre demo aj `&remove=<id_skutočnej_príčiny>`, ktoré vymaže príčinu zo znalostnej bázy). Volanie trvá 10 až 30 s (PERUN), takže ukáž načítavanie.
Odpoveď: `triggered`, `before`, `after`, `adopted`, `proposals[{name, posterior, confirmed_by[], refuted_by[]}]`, `llm_error`.
- Zobraz návrhy ako karty: názov, ✅ potvrdené predpovede (`confirmed_by`), ❌ vyvrátené (`refuted_by`), posterior.
- Ak `adopted`: „Nová hypotéza prežila test dát: <názov>“. Stav ber z `after.status`: môže ostať UNDETERMINED, ak má nízku istotu (napr. j5: 39 %). Je to čestné, takže ho zobraz tak, ako je. Inak: „Žiadny návrh neprežil test dát, záver ostáva nepotvrdený.“
- Text pre porotu: „Návrh dal jazykový model, rozhodli dáta.“

## 3. Možná druhá príčina (stratilo sa pri zlúčení `app.js`)
`data.report.second_cause` (ak existuje): malý blok „Možná druhá príčina: <name>“ pri verdikte a jej dôkazy v správe. Pri `status === 'MULTIPLE'` text „Overujeme dve možné príčiny“.

## Demo scenár (návrh, 60 s)
1. Pasca (hero DSL): prvý dojem je preťaženie, záver LED rušenie, karta ukáže HIGH riziko kotvy.
2. Kontrola (rovnaká stopa, obvious): prvý dojem obstál, LOW. *„Nie sme systém, ktorý vždy odporuje.“*
3. Abdukcia: `remove=rein_led`, stav UNDETERMINED, „Objednať nový test“, PERUN navrhne „LED street-light interference“, 9 potvrdených a 0 vyvrátených predpovedí, výsledok DIAGNOSED.
