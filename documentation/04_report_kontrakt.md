# 4. Kontrakt engine → UI (`build_report`)

`drhouse.core.report.build_report(eng, inv)` vráti slovník čistých faktov. Číta ho web (`web/api.py`), Streamlit, CLI (`render_text`) aj benchmarky. Autoritatívny popis kontraktu je v [`TEAM.md`](../TEAM.md). Nový kľúč treba **najprv zapísať tam**.

## Stav (z `status.investigation_status`)

| kľúč | typ | význam |
|---|---|---|
| `status` | `"DIAGNOSED"` / `"UNDETERMINED"` / `"MULTIPLE"` | **jediný zdroj pravdy**, či smieme tvrdiť príčinu. `MULTIPLE` = dve podozrivé príčiny, nie potvrdená kauzalita. |
| `status_reasons` | `list[str]` | prečo (anglicky; web prekladá cez `web/sk.py`) |
| `missing_data` | `list[{source, title, why}]` | ktoré dáta by pomohli, zoradené podľa užitočnosti |
| `raw_margin`, `flip_margin` | `float \| None` | log-odds náskok vodcu pred najbližším rivalom; náskok po najhoršom prípade chýbajúcich dát |
| `coverage` | `dict` | pokrytie symptómov po hypotézach (`EXPLAINED` / `UNEXPLAINED` / `CONTRADICTED` / `UNKNOWN`) |
| `unexplained` | `list` | kritické symptómy, ktoré nevysvetľuje žiadna známa hypotéza |
| `second_cause` | `{id, name, leader_evidence, second_evidence}` | voliteľné; podozrivá druhá príčina |
| `phase` | `str` | `INVESTIGATING` / `INSUFFICIENT_EVIDENCE` / `INCONCLUSIVE` / `PROVISIONAL_DIAGNOSIS` / `VERIFIED` |
| `next_action` | `str \| None` | jedna veta pre operátora |

## Verdikt

| kľúč | význam |
|---|---|
| `case` | názov prípadu z KB |
| `verdict`, `verdict_name` | id a názov vedúcej hypotézy. Pri `UNDETERMINED` je to iba **vedúci podozrivý**, nie verdikt. |
| `confidence` | posterior vodcu (pri tempering ide o heuristiku, nie kalibrovanú pravdepodobnosť) |
| `confidence_vs_rival` | `p_vodca / (p_vodca + p_najlepší_rival)` bez `unknown`; skóre, nič sa podľa neho nefiltruje |
| `mechanism`, `chain`, `action` | mechanizmus, kauzálny reťazec a odporúčaný zásah z KB |
| `first_impression`, `first_impression_name` | vodca po prvom kole (len počiatočné zdroje) |
| `overturned` | `true`, ak sa prvý dojem zmenil |

## Dôkazy

| kľúč | význam |
|---|---|
| `support`, `against` | merania za / proti vodcovi: `{obs, question, answer, evidence, llr, sources}`, prah \|log-LR\| > 0,1 |
| `rejected` | ostatné hypotézy (bez `unknown`): `{id, name, obvious, prior, posterior, peak, killers}`; `killers` sú merania, ktoré ich vyvrátili. Najprv samozrejmé hypotézy. |
| `trajectory` | jedno kolo = `{round, added, <hypotéza>: posterior, info_gain, contributions[]}`; `contributions` = `{obs_id, question, value, sources, log_lr, favours}` zoradené podľa \|log_lr\| |
| `stop_round` | prvé kolo, v ktorom kritik prijal |
| `early_stopped` | či engine skončil skôr |
| `house` | výstup kritika z posledného kola: `leader`, `rival`, `points`, `ask_next`, … ; `accept` je zosúladené s finálnym `status` |

## Kvalita a robustnosť

| kľúč | význam |
|---|---|
| `data_quality` | `list[str]` z čistenia dát a zlyhaných meraní |
| `quality` | `{summary, measurements}` z `evidence.py` (príznaky, faktor, úplnosť, čerstvosť) |
| `sensitivity` | leave-one-group-out: `{leader, confidence, fragile, groups, influential, summary}` |
| `source_sensitivity` | po zdrojoch: `{source, title, n_obs, leader_without, verdict_depends_on_source, own_log_lr_for_leader, conflicts_with_rest}` |
| `composite` | vyhodnotenie dvojíc príčin: `{single, best_composite, claimable, ambiguous, evaluated, unexplained, reason}` |
| `onset`, `affected`, `windows` | začiatok symptómu, dotknuté entity, počet časových okien |

Hodnoty sú JSON-bezpečné (bez `NaN` / `Infinity`), web ich serializuje s `allow_nan=False`.

## Čo pridáva web

`web/api.py` z reportu vyberá a lokalizuje kľúče a pridáva vlastné, napr. `anchoring` (z `core/bias.py`), slovenské `next_action` a dáta len z **preverených** zdrojov (pravidlo v [`web/INTERFACE.md`](../web/INTERFACE.md)).
