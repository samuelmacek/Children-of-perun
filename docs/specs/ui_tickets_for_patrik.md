# Pre Patrika: ticketing v hlavnom UI (`web/static/app.js`, `index.html`)

Backend je hotový vo vetve `feature/ticketing` (`drhouse/ticketing/`, `web/ticketing_api.py`, routy v `web/server.py`, 35 testov). **Rozhoduje server**: UI nič neuzatvára samo, iba zobrazuje výsledok. Požiadavky: `docs/specs/ticketing_requirements.md`, kapitola 6.

## 1. Navigácia a obrazovky (podľa existujúcich konvencií)
- `index.html` → v `<nav aria-label="Hlavné menu">` pridaj `<button id="nav-tickets">Tickety</button>` (rovnako ako `nav-start`, `nav-data`, `nav-analytics`).
- Nové obrazovky ako ostatné: `<main id="tickets-screen" hidden>` s `<header class="topbar">` (h1 „Tickety“, prepínač **Tickety | Tasky**), `<main id="ticket-detail" hidden>`, `<main id="task-detail" hidden>`. Prepínanie cez existujúce `showScreen(id)`, `$('nav-tickets').onclick=()=>showScreen('tickets-screen')`.
- Zoznamy: tabuľka (`table-scroll` ako v Dátach). Ticket: ID, názov, stav, auto-uzatváranie, počet povinných opráv. Task: ID, typ (Diagnostika/Oprava), názov, stav, potvrdenie. Filter stavu stačí na klientovi (API filter nemá). Prázdny stav: „Zatiaľ žiadne tickety.“

## 2. API (všetky volania s hlavičkami)
`X-User`, `X-Role`, `X-Project`. Demo: `samko` / `supervisor` / `demo`. Zvoliteľné v malom select-e pri päte menu (viewer / operator / supervisor), aby šlo ukázať oprávnenia. Body je JSON, chyby majú tvar `{error:{code,message}}`.

| akcia | volanie |
|---|---|
| zoznamy | `GET /api/tickets`, `GET /api/tasks` |
| detail ticketu | `GET /api/tickets/{id}` → `links[{task, role, baseline_seq, confirmation, satisfied}]`, `why_still_open` (objekt s `reason_code`, `reason` alebo `null`), polia uzavretia |
| detail tasku | `GET /api/tasks/{id}` → `confirmation`, `links[{ticket, role, can_help_close, would_close_on_confirm}]`, `preview{confirmable, task_version, would_close[], skipped[], reason_code, reason}` |
| vytvoriť | `POST /api/tickets {title, description?}`, `POST /api/tasks {kind: "DIAGNOSTIC"\|"REPAIR", title}` |
| upraviť | `PATCH /api/tickets/{id}` / `PATCH /api/tasks/{id}` s poliami + `expected_version` |
| väzby | `POST /api/links {ticket_id, task_id, role?}` (predvolená `RELATED`), `PATCH /api/links {ticket_id, task_id, role}`, `DELETE /api/links {ticket_id, task_id}` |
| **Potvrdiť úspešnú opravu** | `POST /api/tasks/{id}/confirm {expected_version, verification_note}` + hlavička `Idempotency-Key` → `{confirmation{id,seq}, task_version, closed[], skipped[{ticket_id, reason_code, reason, pending_task_ids?}], closed_count, skipped_count, operation_id}` |
| stav tasku / reopen tasku | `POST /api/tasks/{id}/status {status, outcome?}`, `POST /api/tasks/{id}/reopen {}` |
| ticket: zavrieť / znovu otvoriť / povoliť automatiku | `POST /api/tickets/{id}/close {reason}`, `/reopen {reason}`, `/auto-close {}` |
| audit | `GET /api/audit?entity=ticket\|task&id={id}` |

Chyby → hláška: 400 „Neplatné údaje.“, 403 „Na túto akciu nemáte oprávnenie.“, 404 „Záznam neexistuje alebo k nemu nemáte prístup.“, **409 „Údaje sa medzitým zmenili. Načítali sme aktuálny stav, skúste to znova.“** (po 409 znova načítaj detail), 422 „Táto požiadavka už bola odoslaná s inými údajmi.“

## 3. Detail ticketu
- Hlavička: názov, stav, „Automatické uzatváranie: zapnuté/vypnuté“.
- Tabuľka súvisiacich taskov: názov, typ, **rola** (Súvisiaci / Povinná oprava, select pri oprávnení), stav potvrdenia (`satisfied` → „Potvrdená“, inak „Čaká na potvrdenie“), Odpojiť.
- Box **„Prečo je ticket otvorený“** z `why_still_open.reason` (+ ktoré povinné opravy chýbajú).
- Uzavretý ticket: dôvod, čas, `close_origin` (Automaticky/Ručne), odkaz na task, ktorý ho uzavrel (`closed_by_task_id`).
- Akcie: Pripojiť task (select existujúcich), Zavrieť ručne (dôvod), **Znovu otvoriť** (povinný dôvod; po reopen zobraz „Automatické uzatváranie je vypnuté“), **Znovu povoliť automatické uzatváranie** s textom: *„Započítajú sa až opravy potvrdené po tomto kroku. Samotné povolenie ticket neuzavrie.“*
- Rozbaliteľný Audit.

## 4. Detail tasku
- Prepojené tickety. Odlíš tie, ktorým oprava môže pomôcť (`can_help_close`, `would_close_on_confirm` → štítok „Uzavrie sa po potvrdení“).
- Pri opravnom tasku formulár **Potvrdiť úspešnú opravu**: povinné textové pole „Ako bola oprava overená“, pod ním **náhľad dopadu** z `preview` („Uzavrie: #1, #2 · Zostane otvorený: #3, čaká na inú povinnú opravu“). Po odoslaní zobraz **skutočný výsledok** zo servera (`closed`, `skipped` s dôvodmi), nie náhľad.
- `Idempotency-Key`: vygeneruj `crypto.randomUUID()` pri otvorení formulára a použi ho aj pri opakovaní (dvojklik, retry). Nový kľúč až pri novom potvrdení.
- Ostatné akcie: Zmeniť stav (Neúspešná / Zrušená), Znovu otvoriť task.

## 5. Prepojenie s diagnostikou („Vytvoriť ticket a task“)
Na výsledku vyšetrovania (kde sa zobrazuje `data.action`) pridaj tlačidlo **„Vytvoriť ticket a opravu“**:
1. `POST /api/tickets {title: data.title, description: report.verdict_name}`,
2. `POST /api/tasks {kind:"REPAIR", title: data.action}`,
3. `POST /api/links {ticket_id, task_id}` (rola RELATED; povinnú opravu volí supervízor ručne v detaile),
4. otvor detail ticketu.

Diagnostika ani incident nikdy neuzatvárajú ticket. Uzavrie ho až potvrdená oprava.

## 6. Slovenské texty
- Stavy ticketu: OPEN „Otvorený“, IN_PROGRESS „Rieši sa“, PENDING_APPROVAL „Čaká na schválenie“, CLOSED „Uzavretý“, CANCELLED „Zrušený“, ARCHIVED „Archivovaný“.
- Stavy tasku: OPEN „Nový“, IN_PROGRESS „Prebieha“, DONE „Hotový“, FAILED „Neúspešný“, CANCELLED „Zrušený“.
- Roly: RELATED „Súvisiaci“, REQUIRED_REPAIR „Povinná oprava“.
- reason_code:
  - TERMINAL_STATE „Ticket je už uzavretý alebo zrušený.“
  - NEEDS_MANUAL_APPROVAL „Vyžaduje ručné schválenie.“
  - AUTO_CLOSE_DISABLED „Automatické uzatváranie je vypnuté.“
  - PENDING_REQUIRED_REPAIR „Čaká na ďalšiu povinnú opravu.“
  - NO_REQUIRED_LINKS „Nemá nastavenú povinnú opravu.“

## 7. Ručný test (2 minúty)
1. Vytvor 2 tickety „Výpadok internetu, Kvetná 5/9“ a task Oprava „Vymeniť chybný zdroj v rozvádzači“. Pripoj ho k obom ako Povinnú opravu.
2. Potvrď s poznámkou „Napájanie stabilné a pripojenie obnovené“. Oba tickety sa uzavrú a v audite sú 2 záznamy SYSTEM.
3. Znovu otvor jeden s dôvodom „Zákazník stále hlási výpadok“. Má vypnuté auto-uzatváranie, druhý ostáva uzavretý.
4. Tretí ticket s dvoma povinnými opravami: po prvej ostane otvorený („Čaká na ďalšiu povinnú opravu“), po druhej sa uzavrie.

Spustenie: `.venv\Scripts\python web/server.py`. Databáza je `data/ticketing.db` (alebo `DRHOUSE_TICKETING_DB`), migrácia prebehne automaticky.
