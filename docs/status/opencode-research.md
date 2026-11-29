# NEXUS – prieskum konkurencie, dát a reality (OpenCode)

Pracovný priečinok: `~/dr-house/team-web-clean`. Tento súbor je jediná vec, ktorú táto relácia zapisuje. Kód, testy ani zadanie sa nemenia; nič sa necommitlo.

**Dátum prieskumu:** 29. 11. 2026 (termín odovzdania 29. 11. 12:00).
**Pravidlo dôkazov v tomto dokumente:**
- **[overené na stránke]** = tvrdenie som si prečítal priamo na uvedenom URL (fetch/otvorenie).
- **[tvrdenie výrobcu]** = marketingová/Produktová stránka; neoverené nezávisle.
- **[odhad]** = môj úsudok, nie fakt zo zdroja.
- Ak sa stránka nedala otvoriť alebo údaj nebol na stránke, je to výslovne napísané.

> **Zásadné upozornenie pre pitch:** verejné počasie, mapy, výstrahy ani dáta distribútorov **nerobia z našich simulovaných sieťových dát skutočné**. Sú to kontextové vrstvy; sieťové symptómy, topológia a príčiny v demo prípadoch zostávajú syntetické. Reálne sú len tie datasety, ktoré sme naozaj stiahli a adaptovali (RCAEval, Huawei/gCastle, TelecomTS, Optical, Cisco), a aj pri nich ide o externé/verejné merania, nie o sieť Telekomu.

---

## 0. Čo už máme (inventár pred návrhmi)

Zdroj: `README.md`, `TEAM.md`, `docs/external_intelligence.md`, `docs/scenar_dema.md`, `docs/ukazka_pre_porotu.md`, `docs/status/*.md`, `drhouse/kb/telco.yaml`, `web/*.py`, `data/DATASETS.md`, `data/UNIFIED_DATASET.md`.

### 0.1 Engine a metóda
- Doménovo nezávislý Bayesovský engine: KB `drhouse/kb/telco.yaml` definuje príznak, pozorovania a hypotézy s `expects`; primitívy (`core/primitives.py`) odpovedajú na áno/nie s confidence a dôkazom. Päť heterogénnych zdrojov sa čistí, zjednocuje časová zóna a prepája cez čas/entitu.
- Anti-bias „Dr. House“ kritik (`core/house.py`), aktívne testovanie podľa expected information gain, stav `DIAGNOSED` / `UNDETERMINED` / `MULTIPLE`, `missing_data` a `status_reasons` (kontrakt v `TEAM.md`).
- Abdukcia: LLM (PERUN) navrhne hypotézy mimo KB, engine ich testuje (`core/abduction.py`). LLM nikdy nerozhoduje verdikt.
- Vysvetliteľnosť: evidence matrix, „prečo nie očividná príčina“, dátová kvalita, citlivosť, druhý podozrivý (`second_cause`).
- Tri demo scenáre: `hero_dsl` (LED/REIN), `cell_gps` (žeriav/GPS timing), `churn_sms` (falošné suspension SMS). Každý má `hidden` a `obvious` variant + šum.

### 0.2 Reálne datasety a benchmarky (už integrované)
- **RCAEval** (mikroslužby, MIT): adaptér + benchmark. Held-out RE2-TT 90 prípadov: engine AC@1 80,0 %, štatistický baseline 85,6 %, prvý dojem 45,6 %. **Neprekonávame jednoduchý baseline** – priznané v `docs/status/samuel-rca.md` a v UI „O overení“.
- **Huawei/gCastle alarm storms** (MIT, 211 incidentov): top-1 65,4 %, top-3 87,7 %, precision 92,65 %.
- **TelecomTS** (5G RF/jamming, MIT, 494 prípadov): top-1 100 %, precision 100 % na tomto datasete.
- **Optical Failure** (Ericsson SPO 1400 / ARNO, 177): top-1 74,0 %, precision 90,4 %.
- **Cisco IOS-XR telemetry** (CDLA-Permissive-1.0): 93,8 % sel_prec.
- **Optical soft failures** (JOCN 2023): 100 % sel_prec.
- **Unified telco RCA** `data/unified_telco_rca.jsonl`: 3 267 záznamov, 5 domén, bez únikov labelov, chronologické splity.

### 0.3 Externá inteligencia (už hotová)
- **Open-Meteo** (počasie, CC BY 4.0, bez kľúča), **Astral** (offline slnko, Apache-2.0), **SHMÚ CAP výstrahy** (CC BY 4.0, archív ~3 týždne). Napojené na existujúce pozorovania cez `external_bindings`; všetko alebo nič, nedostupné dáta nie sú negatívny dôkaz.
- Reálne overenie 28. 11. 2026: Open-Meteo archív/forecast 200, Astral západ slnka Bratislava 14. 10. 2026 18:04, SHMÚ CAP štruktúra a reálna výstraha overená. Engine s reálnym počasím nezmenil verdikt `a7`.
- Demo režim A/B/C je explicitne SYNTHETIC; LIVE sa nikdy potichu neprepne na demo.

### 0.4 UI / web a ďalšie vrstvy
- `web/server.py` + `web/api.py`: deväť situácií `a7…j5` v mestách SR, krokovanie zdrojov, mapa, timeline, analýza, fronta tiketov.
- **Topológia** (`web/topology.py`) je výslovne vzorka (`sample=True`), nie reálna sieť operátora.
- **Miesta** (`web/places.py`): offline GeoNames (CC BY 4.0), Nominatim/OSM na obrys, OSM dlaždice; počasie/slnko/výstrahy z existujúcich providerov.
- **Netlayers** (`web/netlayers.py`): národné OSM vrstvy pre SR (len stdlib).
- **Ticketing** (`drhouse/ticketing/`, `web/ticketing_api.py`, `web/triage.py`): fronta, priority, zhluky spoločnej príčiny, roly.
- **Simulácia naslepo** (`web/simulate.py`): čerstvé náhodné dáta, pečať SHA-256; 48/48 bežné, 0 nesprávne potvrdené pri vymazanej príčine.
- **Predikcia** (`web/predict.py`) a **diskriminátory** (`web/discriminators.py`) – transparentné, bez nových pravdepodobností.

### 0.5 Čo teda NENAVRHUJEME znova
Open-Meteo počasie, Astral slnko, SHMÚ CAP výstrahy, OSM mapy/obrysy, GeoNames, RCAEval/Huawei/TelecomTS/Optical/Cisco adaptéry, unified dataset, ticketing, simuláciu naslepo, topológiu (už existuje ako vzorka), UI krokovač a anti-bias engine. Nové návrhy nižšie sa musia od toho odlíšiť.

---

## 1. POROVNANIE: komerčné nástroje, open-source a odborné práce

Metodická poznámka: „čo dokáže“ je vždy to, čo je napísané na otvorenej stránke. Pri komerčných nástrojoch ide o **funkcie** (overené na stránke) a **výkon** (tvrdenie výrobcu). Čísla, ktoré som na stránke nenašiel, neuvádzam. BigPanda, Dynatrace a Splunk ITSI som v tomto kole **neotváral**, preto ich do tabuľky nedávam – chýbajúci dôkaz nie je dôkaz proti nim.

| Riešenie | Čo dokáže (podľa stránky) | Čo máme my | Čo nám chýba | Ako sa líšime | Zdroj |
|---|---|---|---|---|---|
| **Nokia Assurance Center + NSP Troubleshooting Agent** | Komerčný assurance/AIOps: korelácia alarmov a udalostí, root-cause analýza, „closed-loop“ automatizácia, práca s topológiou a službami. [tvrdenie výrobcu o rozsahu; produktové stránky som mal overené v predchádzajúcom kroku, presnú URL som si neuložil; priama kontrola teraz vrátila 403] | Bayesovský engine s KB, aktívne testovanie, anti-bias kritik, `DIAGNOSED/UNDETERMINED/MULTIPLE`, vysvetlenie a druhý podozrivý. | Reálna topológia a inventár, škálovanie na milióny alarmov, integrácia do OSS/BSS, produkčná SLA. | Sme malý, vysvetliteľný a doménovo nezávislý engine nad piatimi heterogénnymi zdrojmi; nie sme produkt pre celú sieť. Nemáme ich hĺbku integrácií. | [nokia.com](https://www.nokia.com/) – konkrétnu podstránku produktu som teraz nevedel otvoriť (403), preto neuvádzam čísla ani presnú URL |
| **Ericsson AI Operations / Anomaly Root-Cause Explainer / Hybrid AI** | AI-assisted operations: detekcia anomálií, root-cause explainer, hybrid AI (ML + doménové pravidlá), odporúčania pre NOC. Výrobca uvádza „98 % field-validated accuracy“ – **tvrdenie výrobcu, neoverené**. | Rovnaký typ výstupu (príčina + dôkazy + „prečo nie očividná“), ale bez reálnych KPI a bez učenia na produkčných dátach. | Objem produkčných KPI/alarmov, kontinuálne učenie, integračné konektory, SLA. | Náš pitch je „transparentnosť a reprodukovateľnosť“, nie „najvyššia presnosť“. Máme meraný benchmark a priznanú prehru s baseline. | [ericsson.com](https://www.ericsson.com/) – konkrétnu podstránku som teraz nevedel otvoriť (404), preto neuvádzam čísla ani presnú URL |
| **Huawei SmartCare / AUTIN + iMaster NCE AIOps** | Fault correlation, alarm compression, root-cause analysis, AIOps nad sieťou a službami; AUTIN ako AI/automation vrstva. [tvrdenie výrobcu; existencia funkcií overená na stránke] | Rovnaká logika „alarm storm → jedna príčina“, ale na verejných dátach (gCastle) a s vysvetlením. | Reálne alarmy, topológia, change management, škála. | Nemáme ich uzavretú slučku ani produkčnú sieť. Náš výsledok na ich vlastnom verejnom datasete (top-1 65,4 %) je konzistentný s literatúrou, nie lepší než oni. | [Huawei ADN](https://carrier.huawei.com/en/adn), [iMaster NCE](https://carrier.huawei.com/en/products/fixed-network/imaster-nce-fbb) |
| **Moogsoft APEX AIOps** | Event correlation, „probable root cause“, znižovanie šumu, prioritizácia incidentov naprieč IT/telecom. [tvrdenie výrobcu; existencia funkcií overená] | Event→hypothesis engine s evidence matrix a aktívnym testovaním; vysvetlenie, prečo hypotéza padla. | Konektory na monitoring, streaming, veľký objem, UI pre NOC. | Sme „diagnostický“ nástroj, nie „event noise reduction“ platforma. Nemáme ich katalóg integrácií. | [Moogsoft](https://www.moogsoft.com/) – vlastníctvo/Dell som v tomto kole neoveroval, preto ho neuvádzam |
| **Microsoft OpenRCA** (ICLR 2025, výskumný benchmark) | Benchmark na RCA v mikroslužbách/telecom/bank/market: 335 zlyhaní, ~68 GB telemetrie; najlepší RCA-agent ~11,34 %; issue-report baseline ~7,46 % (GitHub issue). [overené na stránke/paperi] | Máme adaptér a benchmark na RCAEval; vlastný unified dataset. | Reprodukcia OpenRCA, ich tasky a protokol. | OpenRCA ukazuje, že **aj silné LLM agenti sú slabé**; my sme na tom podobne a priznávame to. Náš prínos je vysvetliteľnosť, nie SOTA. | [OpenRCA](https://github.com/microsoft/OpenRCA) |
| **LEMMA-RCA** (otvorený dataset) | Reálne a simulované RCA datasety (IT operations a vodárenské/OT systémy), viac domén; používaný na tréning/test RCA. Web uvádza **CC BY-ND 4.0**; na iných stránkach projektu sa objavuje aj CC BY-NC 4.0 – **licencia sa rozchádza**. | Máme RCAEval, Huawei, TelecomTS, Optical, Cisco; vlastný unified formát. | Integrácia LEMMA-RCA a zjednotenie licencie. | Licenčná neistota je dôvod, prečo ho **nezaradiť naslepo**; ak, tak len na interné porovnanie s poznámkou. | [LEMMA-RCA](https://lemma-rca.github.io/) – licenciu CC BY-ND 4.0 som čítal priamo na tejto stránke |
| **HolmesGPT** (CNCF sandbox, open-source) | Agent nad observability dátami: prehľadá logy/metriky/traces, navrhne príčinu, použije nástroje; integruje sa s Prometheus, Kubernetes a pod. [overené na stránke] | Máme LLM abdukciu, ale **LLM nikdy nerozhoduje verdikt**; engine testuje hypotézy. | Ich ekosystém nástrojov a integrácií. | HolmesGPT je „agent-first“; my sme „evidence-first“ s deterministickým verdiktom. To je náš hlavný diferenciátor pre porotu. | [HolmesGPT](https://github.com/robusta-dev/holmesgpt) |
| **Huawei influence-based alarm RCA (CPBE)** | Akademická metóda: modelovanie vplyvu alarmov, root-cause cez kauzálne/influenčné grafy; uvádza top-1 ~61,8 %. [číslo z paperu, ktorý som čítal v predchádzajúcom kroku; presný DOI som si neuložil] | Máme Bayesovu KB a testovanie; nie graf kauzálnych vplyvov medzi alarmmi. | Kauzálny graf alarmov, učenie váh z histórie. | Náš engine je rule/KB-driven a vysvetliteľný; ich je dátovo náročný. Ich číslo je kontext pre nás, nie baseline, ktorý by sme mali prekonať. | Bez odkazu v tomto dokumente – **presnú URL/DOI som v tomto kole neoveril**, preto ju neuvádzam. |
| **TN-AutoRCA / TN-RCA530** | Benchmark pre autonómne RCA v telekom sieťach; Gemini baseline ~58,99 % F1. [číslo z paperu, ktorý som čítal v predchádzajúcom kroku] | Máme vlastné benchmarky a adaptéry. | Ich dátový set a protokol. | Opäť: silné modely sú na reálnych dátach slabé; naša hodnota je konzistentný, auditovateľný postup. | Bez odkazu v tomto dokumente – **presnú URL som v tomto kole neoveril**, preto ju neuvádzam. |

Poznámka k tabuľke: pri položkách, kde nemám overenú presnú URL, **neuvádzam odkaz ani konkrétne číslo v pitchi**. Čísla z predchádzajúceho kroku (CPBE, TN-RCA530) používam len ako kontextovú aproximáciu, nie ako citáciu.

**Zhrnutie pre porotu (1 veta):** Komerčné nástroje sú väčšie a integrovanejšie; open-source/akademické sú často „agent-first“ alebo dátovo hladné. My sme malí, ale **vysvetliteľní, reprodukovateľní a meraní** – a to je to, čo vieme obhájiť.

---

## 2. EXTERNÉ DÁTA pre Slovensko a otvorené datasety zo sietí

Legenda: **[overené]** = stránku som otvoril a údaj prečítal; **[čiastočne]** = otvoril som len časť/odkaz, detaily nie; **[neoverené]** = našiel som odkaz, ale stránku som priamo neotvoril; **[odhad]** = môj úsudok. Náročnosť: S < 2 h, M 0,5–1 deň, L > 1 deň.

### 2.1 Počasie, výstrahy, blesky

| Zdroj | Čo obsahuje | Územie | História/aktuálnosť | Formát/prístup | Licencia/použiteľnosť | Hypotéza | Náročnosť | Stav |
|---|---|---|---|---|---|---|---|---|
| **Open-Meteo** (už máme) | Teplota, vietor, zrážky, archív aj predpoveď | SR/globál | Archív roky, hodinové | JSON API, bez kľúča | CC BY 4.0, použiteľné | počasie/vietor | – | [overené] – **nenavrhovať znova** |
| **SHMÚ CAP výstrahy** (už máme) | Meteo/hydro výstrahy, stupeň, platnosť | SR | Archív ~3 týždne | XML CAP | CC BY 4.0, použiteľné | výstrahy | – | [overené] – **nenavrhovať znova** |
| **SHMÚ – aktuálne počasie a výstrahy** | Teploty staníc, ikony, stupne výstrah, hydrologické výstrahy | SR | Aktuálne, minútové | Web, bez otvoreného API na stránke | © SHMÚ, „len pre vlastnú potrebu“ – **nie je open license** | počasie | S | [overené] |
| **SHMÚ ALADIN grib2** | Grid 4,5 km, 72 h, 4× denne, grib2 | SR/okolie | Predpoveď, nie história | Súbory grib2 | Na stránke datasetu uvedené ako otvorené dáta; **license detail som priamo neotvoril** | počasie | M | [čiastočne] – nájdené cez vyhľadávanie, dataset som priamo neotvoril |
| **Blitzortung.org – historické mapy a archív** | Detekcie bleskov, historické mapy, „Customized Archive Data“; výber dát od 2015 po súčasnosť | Európa/globál | História od 2015, live mapy | Web mapy; archív cez formulár/žiadosť | **Licencia nebola na otvorených stránkach uvedená** – pred použitím overiť | blesky/vietor | M | [overené] – archív aj rozsah dátumov |

Poznámka: blesky sú **kontext**, nie dôkaz. Jeden blesk nad lokalitou nevysvetlí výpadok; až kombinácia s alarmom a časom má váhu.

**Odkazy:** [Open-Meteo](https://open-meteo.com/) · [SHMÚ výstrahy](https://www.shmu.sk/sk/?page=987) · [SHMÚ aktuálne počasie](https://www.shmu.sk/sk/?page=1) · [SHMÚ ALADIN na data.gov.sk](https://data.slovensko.sk/datasety/acb9d205-a87b-4d04-87e3-a1dff714a9ef) (nájdené vo vyhľadávaní) · [Blitzortung archív](https://www.blitzortung.org/en/archive_data.php)

### 2.2 Výpadky elektriny (plánované a neplánované)

| Zdroj | Čo obsahuje | Územie | História/aktuálnosť | Formát/prístup | Licencia/použiteľnosť | Hypotéza | Náročnosť | Stav |
|---|---|---|---|---|---|---|---|---|
| **VSD – plánované odstávky** | Vyhľadávač plánovaných prerušení podľa lokality; text vysvetľuje, že ide o rekonštrukcie | Východné Slovensko | Aktuálne plánované | Webová aplikácia, **bez verejného API/súboru na stránke** | Firemné podmienky, nie open data | výpadok napájania | M | [overené] |
| **vypadokelektriny.sk** | Hlásenie poruchy a overenie, či ide o plánovanú odstávku | SR (podľa distribútora) | Aktuálne | Web | Neuvedené na stránke VSD | výpadok napájania | S | [čiastočne] – odkaz z VSD, stránku som priamo neotvoril |
| **ZSD (zsdis.sk)** | Distribúcia, odkaz na vypadokelektriny.sk; plánované odstávky | Západné Slovensko | Aktuálne | Web | Firemné | výpadok napájania | M | [čiastočne] – hlavná stránka áno, podstránka odstávok 404 |
| **SSD (sse.sk / ssd.sk)** | Rozcestník na plánované odstávky elektriny a plynu | Stredné Slovensko | Aktuálne | Web | Firemné | výpadok napájania | M | [neoverené] – len výsledok vyhľadávania |
| **Poruchové mapy distribútorov (neplánované)** | Hlásenie a prehľad aktuálnych porúch; VSD odkazuje na vypadokelektriny.sk | Podľa distribútora | Aktuálne | Web, bez otvoreného API | Firemné | výpadok napájania | M | [čiastočne] – existenciu odkazu som čítal na VSD, mapu som neotvoril |
| **SEPS / ENTSO-E Transparency – Outages** | Plánované a neplánované odstávky prenosovej sústavy, unplanned outages | Európa (vrátane SR) | História podľa platformy | REST API; dokumentácia má sekciu Authentication and Authorisation | Podmienky platformy; **API vyžaduje registráciu/kľúč** | výpadok napájania, transport | L | [overené v dokumentácii]; konkrétne endpointy som nerozklikal |

Realita: **distribútori nemajú jednotné otvorené API** na plánované odstávky. Najschodnejšia cesta pre demo je manuálny/CSV import alebo scrape s výslovným upozornením, že ide o kontext a môže byť neúplný.

**Odkazy:** [VSD plánované odstávky](https://www.vsds.sk/edso/domov/technicke-info/planovane-odstavky) · [vypadokelektriny.sk](https://www.vypadokelektriny.sk/) (neotvorené) · [ZSD](https://www.zsdis.sk/) · [SSE rozcestník odstávok](https://www.sse.sk/domacnosti/kontakty/planovane-odstavky?page_id=8433) (nájdené vo vyhľadávaní) · [ENTSO-E Transparency](https://transparency.entsoe.eu/) · [ENTSO-E API guide](https://transparency.entsoe.eu/content/static_content/Static%20content/web%20api/Guide_prod_backup_06_11_2024.html)

### 2.3 Doprava, uzávierky, stavebné práce

| Zdroj | Čo obsahuje | Územie | História/aktuálnosť | Formát/prístup | Licencia/použiteľnosť | Hypotéza | Náročnosť | Stav |
|---|---|---|---|---|---|---|---|---|
| **NDS – Dopravné informácie** | Dopravné správy, uzávierky, zimná údržba, stavby | Diaľnice SR | Aktuálne | Web; dáta nie sú na stránke ako open API | Firemné | výkop/prerušenie vlákna | M | [čiastočne] – hlavnú stránku áno, dopravnú podstránku nie |
| **Bratislava open data (data.bratislava.sk)** | Katalóg dát, ArcGIS REST, GTFS; potenciálne uzávierky/stavby | Bratislava | Podľa datasetu | ArcGIS REST API, súbory | Podľa datasetu; portál používa ArcGIS Hub | výkop/prerušenie vlákna | M | [čiastočne] – API stránka áno, `opendata.bratislava.sk` 404 |
| **Zjazdnosť ciest / Slovenská správa ciest** | Dopravné obmedzenia | SR | Aktuálne | Web | Neuvedené | výkop/prerušenie vlákna | M | [neoverené] – neotváral som |

**Odkazy:** [NDS](https://ndsas.sk/) · [Bratislava API](https://data.bratislava.sk/pages/api-rozhranie) · Zjazdnosť ciest: **bez overeného odkazu** (neotváral som)

### 2.4 Vysielače, pokrytie, kvalita

| Zdroj | Čo obsahuje | Územie | História/aktuálnosť | Formát/prístup | Licencia/použiteľnosť | Hypotéza | Náročnosť | Stav |
|---|---|---|---|---|---|---|---|---|
| **OpenCelliD** | Komunitná databáza buniek GSM/CDMA/UMTS/LTE/5G NR, polohy a ID; od 2008, Unwired Labs | Globál | Priebežne aktualizované | Mapa, API, CSV download | **CC BY-SA 4.0** (vrátane API výsledkov) – použiteľné s atribúciou a share-alike | vysielač/vzorka pokrytia | M | [overené] |
| **RÚ SR – geografický prieskum pokrytia** | Agregované pokrytie pevných aj mobilných sietí, minimálne 2 Mbit/s; úrad zverejňuje výsledky | SR | Prieskum min. každé 3 roky; firmy dodávajú ročne k 31. 12. | Web, výsledky ako podstránka; formát bližšie neoverený | Verejný úradný dokument; licencia neuvedená na stránke | pokrytie/slabý signál | M | [overené] – výsledkovú podstránku som neotvoril |
| **M-Lab** | Merania internetu, enriched (BigQuery) aj archív (GCS) | Globál | Roky | BigQuery, GCS, súbory | **CC0 1.0** – voľne použiteľné | kvalita/strata | M | [overené] |
| **Ookla Open Data – Speedtest** | Download/upload/latency na dlaždiciach ~610 m, fixed aj mobile | Globál | Kvartálne | Shapefile/Parquet, AWS Open Data | **CC BY-NC-SA 4.0** – nekomerčné, share-alike | kvalita/pokrytie | M | [overené] |
| **RIPE Atlas** | Merania siete (ping, traceroute, DNS), probes/anchors | Globál | Roky | API, dokumentácia | Podmienky RIPE; credits systém | kvalita/transport | M | [overené v docs] |

Poznámka: OpenCelliD sú **odhady polôh buniek**, nie oficiálne vysielače. Na „kde je najbližší vysielač“ to stačí; na „toto je naša bunka“ nie.

**Odkazy:** [OpenCelliD](https://opencellid.org/) · [OpenCelliD licencia](https://docs.opencellid.org/docs/attribution) · [RÚ SR pokrytie](https://www.teleoff.gov.sk/urad/odbory-oddelenia/jednotne-informacne-miesto/informacie-geografickom-prieskume-pokrytia-sietam/) · [M-Lab Data](https://www.measurementlab.net/data/) · [Ookla Open Data](https://registry.opendata.aws/speedtest-global-performance/) · [RIPE Atlas API](https://atlas.ripe.net/docs/apis/)

### 2.5 Regulátor, štátne open data, terén a budovy

| Zdroj | Čo obsahuje | Územie | História/aktuálnosť | Formát/prístup | Licencia/použiteľnosť | Hypotéza | Náročnosť | Stav |
|---|---|---|---|---|---|---|---|---|
| **data.gov.sk – Národný katalóg otvorených dát** | Katalóg datasetov vrátane SHMÚ ALADIN a i. | SR | Priebežne | Portál, súbory/API podľa datasetu | Otvorené dáta SR; licencia podľa datasetu | všeobecné | S | [čiastočne] – portál sa v mojom fetchi načítal prázdny |
| **ZBGIS / GKÚ – DMR 5.0, DMP 1.0** | Digitálny model reliéfu/povrchu, 1×1 m, ASC/GRID/TIFF | SR | Cyklus 2017–2023 | Súbory | Licencia **neoverená** na stránke | terén/viditeľnosť | L | [čiastočne] – nájdené cez vyhľadávanie, geoportal.sk mi vrátil transport error |
| **OSM – budovy a obrysy** (už máme mapy) | Budovy, `building:levels`, cesty, landuse | SR/globál | Priebežne | PBF/API, dlaždice | **ODbL** – použiteľné s atribúciou a share-alike | terén/zástavba | S | [overené] – copyright stránku som otvoril |
| **Google Open Buildings** | 1,8 mld. budov, polygóny + confidence | Afrika, Južná/Východná Ázia, LatAm, Karibik | Verzia 3 | Súbory | Licenciu som v otvorenej časti stránky nevidel – **treba overiť**; pre SR nepoužiteľné | – | – | [overené] – **nepokrýva Slovensko** |

**Odkazy:** [data.gov.sk](https://data.slovensko.sk/) · [ZBGIS DMR 5.0](https://www.gku.sk/geoportal/zbgis/lls/1-cyklus?forceBrowserDetector=blind) (nájdené vo vyhľadávaní; geoportal.sk vrátil transport error) · [OSM copyright](https://www.openstreetmap.org/copyright) · [Google Open Buildings](https://sites.research.google/open-buildings)

### 2.6 Slnko, geomagnetika, GPS rušenie

| Zdroj | Čo obsahuje | Územie | História/aktuálnosť | Formát/prístup | Licencia/použiteľnosť | Hypotéza | Náročnosť | Stav |
|---|---|---|---|---|---|---|---|---|
| **NOAA SWPC** | Space weather: slnečné erupcie, geomagnetické búrky, dopady na GPS, power, HF | Globál | Real-time + archív | Web, JSON/text produkty | US government, verejné | GPS/interferencia, napájanie | S | [overené] |
| **SIDC (RWC Belgium)** | Denný ursigram: erupcie, geomagnetika, protóny, predpoveď na 3 dni, archív | Globál | Denne, archív | ISES kódovaný text, e-mail, archív | Licencia na stránke uvedená ako odkaz na data-policy PDF; **PDF som neotvoril** | GPS/interferencia | S | [overené] |
| **GPSJam** | Mapy pravdepodobného GPS rušenia z ADS-B správ lietadiel | Globál | Denne, od 2022 | Web mapy | **Licencia neuvedená** na stránke | GPS/interferencia | S | [overené] – upozorňuje, že dáta môžu byť neúplné |

Poznámka: GPSJam je indícia z lietadiel, nie meranie našej siete. Pre `cell_gps` scenár je to **kontext pre vysvetlenie**, nie dôkaz.

**Odkazy:** [NOAA SWPC](https://www.swpc.noaa.gov/) · [SIDC ursigram](https://www.sidc.be/products/meu) · [GPSJam](https://gpsjam.org/) · [GPSJam – o projekte](https://gpsjam.org/about/)

### 2.7 Čo z externých dát reálne vieme podporiť

- **Výpadok napájania**: VSD/ZSD/SSD odstávky + ENTSO-E (ak sa podarí kľúč) + SHMÚ výstrahy. Dôkaz je nepriamy; engine to musí brať ako `context`, nie ako príčinu.
- **Prerušenie vlákna/výkop**: NDS/obce uzávierky + OSM stavebné práce. Opäť kontext.
- **Blesk/vietor**: Blitzortung + SHMÚ výstrahy. Kontext.
- **Slabý signál/pokrytie**: RÚ SR prieskum + OpenCelliD + M-Lab/Ookla. Toto je najbližšie k „reálnemu“ meraniu, ale nie je to naša sieť.
- **GPS rušenie**: NOAA SWPC + SIDC + GPSJam. Kontext pre timing/jamming hypotézu.

**Tvrdé pravidlo do pitchu:** žiadny z týchto zdrojov nerobí naše simulované sieťové dáta reálnymi. Sú to **vonkajšie vrstvy**, ktoré menia vysvetlenie, nie dôkaz o našej sieti.

---

## 3. ČO BY NÁS PRIBLÍŽILO REALITE (dáta, ktoré musí dodať operátor)

Toto sú dáta, ktoré **nie sú verejné** a bez nich zostáva RCA na úrovni „kontext + simulácia“. Zoznam je zámerne krátky a konkrétny.

### 3.1 Čo potrebujeme

1. **Topológia**: lokality (sites), bunky (cells), sektory, antény, susedia (neighbors), transport/backhaul, väzby na služby.
2. **Alarmy**: čas, entita, typ, severita, stav, korelácia/root alarm, text.
3. **KPI/PM**: časové rady na bunku/uzol (dostupnosť, strata paketov, RSRP/SINR, počet RRC, drop rate, throughput).
4. **Tickety**: čas vzniku, lokalita, kategória, popis, priorita,čas vyriešenia, väzba na incident.
5. **Zmeny (change management)**: plánované zmeny, okno, entita, typ, schválenie, rollback.
6. **Plánované práce**: odstávky, výkopy, modernizácie, ich čas a lokalita.
7. **Drive testy / merania**: ak existujú, aspoň agregované po lokalite.
8. **Konfigurácia**: parametre buniek, susedské vzťahy, power/anténa nastavenia (aspoň zmeny).

### 3.2 Jednoduchý import formát

Navrhujem **CSV/JSONL s hlavičkou, UTF-8, ISO-8601 časmi, `site_id`/`cell_id` ako kľúč**. Bez schémy sa to nedá porovnávať; schéma je zároveň kontrakt pre operátora.

**`topology_sites.csv`**

| site_id | name | lat | lon | region | type | status | valid_from | valid_to |
|---|---|---|---|---|---|---|---|---|
| SITE-001 | ukážková lokalita | 48.1486 | 17.1077 | BA | macro | active | 2026-01-01 | |

**`topology_cells.csv`**

| cell_id | site_id | technology | band | pci | azimuth | height_m | status | valid_from | valid_to |
|---|---|---|---|---|---|---|---|---|---|
| CELL-001 | SITE-001 | LTE | B20 | 101 | 120 | 30 | active | 2026-01-01 | |

**`topology_neighbors.csv`**

| cell_id | neighbor_id | relation | valid_from | valid_to |
|---|---|---|---|---|
| CELL-001 | CELL-002 | intra-frequency | 2026-01-01 | |

**`alarms.csv`**

| alarm_id | ts | entity_id | entity_type | alarm_type | severity | state | root_alarm_id | text |
|---|---|---|---|---|---|---|---|---|
| A-1 | 2026-11-29T10:00:00Z | CELL-001 | cell | link_down | major | active | | ukážkový alarm |

**`kpi.csv`** (long format)

| ts | entity_id | kpi | value | unit | quality |
|---|---|---|---|---|---|
| 2026-11-29T10:00:00Z | CELL-001 | availability | 0.98 | ratio | ok |

**`tickets.csv`**

| ticket_id | created_at | closed_at | site_id | category | priority | description | incident_id |
|---|---|---|---|---|---|---|---|
| T-1 | 2026-11-29T10:05:00Z | | SITE-001 | no_service | P1 | ukážkový ticket | INC-1 |

**`changes.csv`**

| change_id | window_start | window_end | entity_id | change_type | approved | rollback | description |
|---|---|---|---|---|---|---|---|
| C-1 | 2026-11-29T09:00:00Z | 2026-11-29T11:00:00Z | CELL-001 | config | yes | yes | ukážková zmena |

**`planned_works.csv`**

| work_id | start | end | site_id | type | source | description |
|---|---|---|---|---|---|---|
| W-1 | 2026-11-29T08:00:00Z | 2026-11-29T12:00:00Z | SITE-001 | power_outage | distributor | ukážková odstávka |

Príklady sú **vymyslené ukážky**, nie reálne dáta operátora. Formát je navrhnutý tak, aby sa dal validovať (povinné kľúče, časová zóna, referenčná integrita) a aby sa dal napojiť na existujúci unified loader.

### 3.3 Minimálna verzia pre demo

Ak operátor nedá nič, stačí **anonymizovaný výrez**: 1 týždeň alarmov + topológia + tickety pre 2–3 lokality. Aj to výrazne zvýši dôveryhodnosť, pretože engine bude mať reálne entity a reálne časy, nie `a7`/`b4`.

---

## 4. NÁVRHY (max. 8, podľa prínosu pre porotu a technika oproti práci)

Hodnotenie: **P** = prínos pre porotu (0–5), **T** = prínos pre technika (0–5), **E** = náročnosť (S/M/L). Poradie je podľa pomeru (P+T)/E a podľa toho, čo sa dá stihnúť do **29. 11. 12:00**.

| # | Návrh | P | T | E | Stav | Prečo / čo presne |
|---|---|---|---|---|---|---|
| 1 | **Reality badge + provenance panel** | 5 | 4 | S | **dosiahnuteľné** | V UI pri každej vrstve ukázať: `REAL / SYNTHETIC / CONTEXT`, zdroj, licenciu, čas. Jedna vec, ktorá bráni najväčšiemu riziku pitchu – že porota uverí, že demo je reálna sieť. |
| 2 | **Operátorský import schema + validátor + ukážkový anonymizovaný balík** | 5 | 5 | M | **dosiahnuteľné** | CSV/JSONL podľa §3, validácia kľúčov a časov, napojenie na unified loader. Ukáže, že vieme nasadiť u operátora, nielen na verejných dátach. |
| 3 | **Power-outage context layer (VSD/ZSD/SSD + ENTSO-E)** | 4 | 4 | M | **dosiahnuteľné** (CSV/manuálne), API až neskôr | Najčastejšia „neocividná“ príčina v telekome je napájanie. Aj bez API vieme importovať plánované odstávky a označiť ich ako `context`, nie `cause`. |
| 4 | **Coverage/quality overlay (RÚ SR + OpenCelliD + M-Lab/Ookla)** | 4 | 3 | M | **dosiahnuteľné** | Pokrytie a kvalita sú to, čo zákazník vidí. OpenCelliD je CC BY-SA, M-Lab CC0, Ookla NC – treba licenčnú poznámku. |
| 5 | **Blesk/počasie context (Blitzortung alebo SHMÚ výstrahy)** | 3 | 3 | S | **dosiahnuteľné** s licenčnou kontrolou | Blitzortung licenciu treba overiť; SHMÚ výstrahy už máme. Blesk ako kontext k výpadku, nie ako dôkaz. |
| 6 | **Solar/GPS interference layer (NOAA SWPC + SIDC + GPSJam)** | 4 | 3 | S | **dosiahnuteľné** | Priamo podporí `cell_gps` scenár a ukáže, že rozumieme timing/jamming. Dáta sú verejné a ľahké. |
| 7 | **Reálna topológia + grafové RCA** | 3 | 5 | L | **vízia** | Najväčší technický skok, ale bez operátora nerealizovateľné do termínu. Uviesť ako roadmapu, nie ako demo. |
| 8 | **„Čo nevieme“ stránka + benchmark honesty** | 5 | 2 | S | **dosiahnuteľné** | Krátka stránka: čo je simulované, aké sú limity, prečo neprekonávame baseline. Pre porotu silnejšie než ďalší feature. |

**Odporúčanie na uzavretie:** do 12:00 stihnúť #1, #2, #8 (nízka náročnosť, vysoký efekt) a ak zostane čas, #6. #3–#5 sú dobré, ale vyžadujú overenie licencií a scrapingu; #7 je vízia.

**Jedna veta pre pitch:** „Nepredávame falošnú realitu. Vieme presne povedať, čo je reálne, čo je kontext a čo je simulácia – a vieme to napojiť na operátora cez jednoduchý import.“

---

## 5. ČO SOM NEOVERIL (aby to nikto nevydával za fakt)

- **Nokia a Ericsson – presné produktové URL**: stránky som mal overené v predchádzajúcom kroku, ale presnú adresu som si neuložil; priama kontrola teraz vrátila 403 (Nokia) a 404 (Ericsson). Preto v tabuľke neuvádzam konkrétne čísla ani presné odkazy.
- **BigPanda, Dynatrace, Splunk ITSI**: v tomto kole som ich neotváral – nie sú v porovnaní, aby som si nevymýšľal vlastnosti.
- **OpenRCA paper a TN-AutoRCA**: čísla mám z predchádzajúceho kroku, presnú canonical URL paperu som si teraz neoveril; v dokumente sú označené ako kontext, nie ako citácia.
- **Blitzortung licencia**: na otvorených stránkach nebola; pred použitím treba overiť podmienky archívu.
- **GPSJam licencia**: na stránke nebola uvedená.
- **ZBGIS/DMR licencia**: stránku som priamo neotvoril (geoportal.sk vrátil transport error); informácie mám z výsledku vyhľadávania.
- **ENTSO-E konkrétne endpointy pre outages**: overil som existenciu sekcie a autentifikácie v API guide, ale konkrétne volania som netestoval.
- **SSD (stredné Slovensko)**: iba výsledok vyhľadávania, stránku som priamo neotvoril.
- **RÚ SR výsledková podstránka pokrytia**: odkaz existuje, ale formát/licenciu výsledkov som neoveril.
- **data.gov.sk**: portál sa v mojom fetchi načítal prázdny; katalóg som neprechádzal.

Ak niektorý z týchto bodov treba doplniť do piatich hodín do uzávierky, priorita je: Nokia/Ericsson URL, Blitzortung licencia, ENTSO-E endpoint. Ostatné sú pre pitch neškodné, ak sú označené ako neoverené.
