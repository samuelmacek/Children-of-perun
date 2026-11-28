# Verejné dátové sady pre Dr. House

Cieľ: pokryť čo najviac problémových scenárov, v ktorých je prvé vysvetlenie zavádzajúce.

Engine potrebuje tri veci:
1. **symptóm s časom** (tickety, KPI, alarmy, churn),
2. **viac nezávislých zdrojov**, ktoré sa dajú spojiť cez čas, entitu alebo lokalitu,
3. ideálne **ground truth**, teda označenú skutočnú príčinu (na benchmark presnosti, 35 % bodov).

Legenda:
- **GT** = obsahuje označenú root cause.
- **Multi** = viac typov zdrojov naraz.
- **Kontext** = „nesúvisiaci“ zdroj na prepojenie (počasie, slnko, mesto, energetika). Tu vzniká efekt Dr. House.
- ✓ = overené webovým vyhľadávaním (11/2026). (*) = známy zdroj, ktorý som vyhľadávaním neoveroval, odkaz treba skontrolovať.

---

## A. Root-cause benchmarky s ground truth (najvyššia priorita)

| dataset | doména | čo obsahuje | GT | prečo sa hodí |
|---|---|---|---|---|
| **RCAEval (RE1/RE2/RE3)** ✓ | IT Ops / mikroslužby | 735 incidentov z 3 systémov; RE2 = metriky + logy + trace, RE3 = chyby v kóde | ✓ služba + indikátor | Najlepší kandidát na benchmark: veľa prípadov, multi-source, označená príčina. [GitHub](https://github.com/phamquiluan/RCAEval), [Zenodo](https://zenodo.org/records/14504481), [paper](https://arxiv.org/abs/2412.17015) |
| **LEMMA-RCA** ✓ | IT Ops + úprava vody | logy (milióny udalostí) + metriky (100k+ časových bodov), 2 domény | ✓ čas + entita | Dve domény v jednom = dôkaz, že jadro je doménovo nezávislé. [web](https://lemma-rca.github.io/), [paper](https://arxiv.org/abs/2406.05375) |
| **PetShop (Amazon)** ✓ | mikroslužby | výkonnostné problémy, 41 komponentov | ✓ | Malý a čistý, vhodný na rýchly štart. [GitHub](https://github.com/amazon-science/petshop-root-cause-analysis), [paper](https://arxiv.org/pdf/2311.04806) |
| **GAIA (CloudWise)** ✓ | mikroslužby (MicroSS) | metriky, logy, trace | ✓ | Multimodálny dataset. [TIB katalóg](https://service.tib.eu/ldmservice/dataset/gaia) (dáta na GitHube CloudWise-OpenSource) |
| **AIOps Challenge 2020** ✓ | IT Ops | metriky + trace (bez logov) | ✓ | Klasika, mnoho baseline výsledkov. GitHub NetManAIOps |
| **Nezha** ✓ | TrainTicket, OnlineBoutique | logy, metriky, trace | ✓ | Menší multimodálny dataset (pozri referencie v LEMMA-RCA) |
| **AnoMod** ✓ | mikroslužby | multimodálne anomálie + RCA (2026) | ✓ | Najnovší. [GitHub](https://github.com/EvoTestOps/AnoMod) |
| **Tennessee Eastman Process** ✓ | priemysel (chemický proces) | 52 senzorov, 20 až 28 typov porúch | ✓ typ poruchy | Klasický fault-diagnosis benchmark; poruchy sa šíria a symptóm je ďaleko od príčiny. [Harvard Dataverse](https://dataverse.harvard.edu/dataset.xhtml?persistentId=doi:10.7910/DVN/6C3JR1), [multi-mode verzia](https://www.github.com/Lichen0102/Multi-mode-Fault-Diagnosis-Datasets-with-TE-process) |
| **SKAB (Skoltech)** ✓ | priemysel (čerpadlo, ventily) | 8 senzorov, 34 experimentov, v každom jedna anomália (zatvorený ventil) | ✓ | Typický príklad: symptóm vo vibráciách alebo prúde, príčinou je ventil. [GitHub](https://github.com/waico/SKAB) |

## B. Telekomunikácie (najbližšie k Telekomu)

| dataset | čo obsahuje | GT | použitie |
|---|---|---|---|
| **Huawei PCIC/gCastle** (✅ integrated) | Alarmové dáta z PCIC 2021 a NeurIPS 2023 CSL. MIT licencia. | ✓ | Na analýzu alarmových búrok používame datasety `csl_espk` s označenou príčinou incidentu v `rca_prior.csv`. [GitHub gcastle-hub/dataset](https://github.com/gcastle-hub/dataset) |
| **TelecomTS** (✅ download script) | observability dataset z 5G siete (KPI časové rady + text + reálne RF rušenie/jamming), MIT licencia | ✓ | 5G KPI scenáre (`python scripts/download_telecomts.py`). [Dataset](https://huggingface.co/datasets/AliMaatouk/TelecomTS), [paper](https://arxiv.org/abs/2510.06063) |
| **Optical Failure Dataset (ARNO / Ericsson SPO 1400)** (✅ download script) | 119 430 riadkov reálnej telemetrie (`BER`, `OSNR`, `InputPower`, `OutputPower`, `Failure`) z optickej siete a EDFA zosilňovačov (soft + hard failures) | ✓ | Fyzické poruchy transportnej siete (`python scripts/download_optical_failure.py`). [GitHub](https://github.com/Network-And-Services/optical-failure-dataset) |
| **Generátor telco alarm stormov (NORIA-O / RFC 8632 / TMF642)** ✓ | open-source generátor alarmov s presnou root cause | ✓ | Realistickejšie syntetické alarmy ako naše. [paper](https://arxiv.org/pdf/2610.30004) |
| **TN-RCA530** ✓ | 530 scenárov porúch v telco sieti (alarmy, expertne overené príčiny) | ✓ | Ak je dostupný na stiahnutie. [paper](https://arxiv.org/pdf/2507.18190) |
| **5GC network fault (Zenodo 7003755)** ✓ | alarmy + sieťové prvky + výkonnostné metriky 5G core (malý, 223 kB) | čiastočne | Rýchly test adaptéra. [Zenodo](https://zenodo.org/records/7003755) |
| ~~TeleLogs (Huawei)~~ ❌ | syntetické RCA v 5G z drive-testov | ✓ | **Vyradené:** gated prístup, zakázaná redistribúcia, nie je verejný. [HF](https://huggingface.co/datasets/netop/TeleLogs) |
| **Telecom Italia Big Data Challenge (Miláno, Trentino)** ✓ | SMS, hovory, internet v mriežke 235×235 m, 10-min sloty; aj počasie, elektrina, sociálne siete | – | **Kontext pre mobilné scenáre**: neobvyklý dopyt (koncert, zápas) vs. porucha. [Dataverse DOI 10.7910/DVN/EGZHFV](https://www.nature.com/articles/sdata201555), [info](https://theodi.fbk.eu/openbigdata) |
| **M-Lab NDT** ✓ | jednotlivé merania rýchlosti a latencie, CC0, BigQuery `ndt7_union` | – | Výkon broadbandu podľa ISP a regiónu. [katalóg](https://www.measurementlab.net/data) |
| **Ookla Open Data** ✓ | štvrťročné dlaždice ~610 m (fixed + mobile), S3 `ookla-open-data`, CC BY-NC-SA | – | Regionálne zhoršenie kvality. [AWS registry](https://registry.opendata.aws/speedtest-global-performance/) |
| **FCC Measuring Broadband America** ✓ | surové merania fixného broadbandu (SamKnows) a mobilná appka | – | Rýchlosť, latencia, packet loss domácností; novšie dáta sú riedke. [FCC](https://www.fcc.gov/reports-research/reports/measuring-broadband-america/measuring-broadband-america-mobile-data) |
| **OpenCelliD** ✓ | databáza polôh BTS (potrebný bezplatný token, CC-BY-SA) | – | Geo-prepojenie bunka ↔ udalosť (stavba, koncert). [source.coop mirror](https://source.coop/smartmaps/opencellid) |
| **IBM Telco Customer Churn** (*) | 7 043 zákazníkov, služby, zmluva, churn | – | Churn scenár s reálnymi atribútmi (Kaggle `blastchar/telco-customer-churn`) |

## C. Kontextové zdroje na prepojenie („nesúvisiace“ dáta, ktoré odhalia príčinu)

Táto kategória robí riešenie výnimočným. Ku každému incidentu sa dá automaticky pripojiť:

| zdroj | čo dáva | príklad skrytej príčiny |
|---|---|---|
| **Open-Meteo Historical API** ✓ | hodinové počasie od 1940 (ERA5), bez kľúča, CC BY 4.0 (nekomerčne) | dážď → voda v kábli; mráz → batérie; horúčava → prehriatie skrine. [docs](https://open-meteo.com/en/docs/historical-weather-api) |
| **Východ a západ slnka** | výpočet (napr. knižnica `astral`) alebo Open-Meteo forecast API | LED osvetlenie, solárne panely, zmena času (DST) |
| **SHMÚ open data** ✓ | minútové merania vybraných slovenských staníc, kvalita ovzdušia (od 06/2025) | lokálne SK počasie. [opendata.shmu.sk](https://community.windy.com/topic/40777/shmu-model-aladin-and-other-data) |
| **Bratislava Open Data / mapa obmedzení a porúch** ✓ | dátový portál mesta, API, mapa uzávierok a prác | rozkopávky, stavby, výmena osvetlenia. [portál](https://opendata.bratislava.sk/en/page/data), [API](https://opendata.bratislava.sk/en/page/openapi), [mapa](https://www.bratislava.sk/en/transport-and-maps/road-administration-and-maintenance/restrictions-and-disorders) |
| **data.slovensko.sk** (*) | národný katalóg otvorených dát | stavebné povolenia, udalosti |
| **ENTSO-E Transparency** (*) | výpadky elektrární a prenosovej sústavy, zaťaženie siete v EÚ | výpadok napájania → padajú BTS na batériách |
| **Building Data Genome 2 (ASHRAE)** ✓ | 3 053 meračov, 1 636 budov, hodinovo 2016-17, chladenie, para, elektrina + počasie NOAA | **HVAC vibrácie a disková latencia** (príklad zo zadania). [GitHub buds-lab](https://zenodo.org/record/3887306), [paper](https://arxiv.org/abs/2006.02273) |
| **Kalendár udalostí** (koncerty, zápasy, sviatky) | napr. verejné API športových líg, štátne sviatky | preťaženie bunky pri štadióne ≠ porucha |

## D. IT infraštruktúra, logy a hardvér

| dataset | čo obsahuje | GT | scenár |
|---|---|---|---|
| **Loghub** ✓ | 19 logových datasetov (HDFS, BGL, Thunderbird, …); 6 s anomálnymi labelmi | čiastočne | Logy ako ďalší zdroj; HDFS labely blokov. [GitHub](https://github.com/logpai/loghub) |
| **Backblaze Drive Stats** ✓ | denný SMART stav >250k diskov, zlyhania, štvrťročné CSV, cituj zdroj | ✓ zlyhanie disku | „Disky odchádzajú“: zrejmý je zlý model, skrytá príčina je teplota alebo vibrácie v konkrétnom pode. [drivestats](https://www.backblaze.com/drivestats) |
| **Google cluster traces 2019** ✓ | 8 klastrov × ~12k strojov, máj 2019, 2,4 TiB, BigQuery | – | zlyhania jobov, kontext záťaže |
| **Alibaba cluster trace 2017/2018** ✓ | 24 h, 1 313 strojov, online + batch | – | interferencia co-located workloadov. [spracovaná verzia Zenodo](https://zenodo.org/records/14564935) |
| **Verejné postmortemy (danluu/post-mortems)** ✓ | stovky reálnych incidentov kategorizovaných podľa príčiny (config, hardvér, čas, DB…) | ✓ textovo | **Inšpirácia a validácia znalostnej bázy**: z reálnych postmortemov vytvoriť hypotézy a ich signatúry. [GitHub](https://github.com/danluu/post-mortems) |

## E. Kyberbezpečnosť

| dataset | čo obsahuje | GT | scenár |
|---|---|---|---|
| **LANL Comprehensive Multi-Source Cyber Events** ✓ | 58 dní; auth, procesy, **DNS**, network flows + **red team** udalosti; 1,6 mld. udalostí, CC0 | ✓ red team | **Najlepšia zhoda s príkladom zo zadania** (DNS + prihlásenia + toky). [LANL](https://csr.lanl.gov/data/cyber1/) |
| **CIC-Bell-DNS-EXF-2021** ✓ | 270 MB DNS prevádzky s exfiltráciou súborov (light/heavy) | ✓ | DNS tunelovanie. [UNB](https://unb.ca/cic/datasets/dns-exf-2021.html) |
| **BCCC-CIC-Bell-DNS-2024** ✓ | kombinácia s 6 podkategóriami exfiltrácie | ✓ | [York U](https://www.yorku.ca/research/bccc/ucs-technical/cybersecurity-datasets-cds/malicious-dns-and-attacks-bccc-cic-bell-dns-2024/) |
| **DNS Exfiltration Dataset (ISP, Mendeley)** ✓ | 50M+ DNS dotazov z ISP (DNSExfiltrator, Iodine) | ✓ | realistický objem z ISP. [Mendeley](https://data.mendeley.com/datasets/c4n7fckkz3/3) |
| **CICIDS2017 / UNSW-NB15** (*) | sieťové toky s označenými útokmi | ✓ | „Výpadok služby“: zrejmý je bug, skutočná príčina je DoS (unb.ca/cic/datasets/ids-2017.html) |

## F. Ostatné domény (dôkaz generickosti)

| dataset | doména | GT | scenár |
|---|---|---|---|
| **openFDA / FAERS** ✓ | zdravotníctvo: hlásenia nežiaducich účinkov liekov (štvrťročné súbory) | ✓ liek ↔ reakcia | **Príklad zo zadania** (atropínové kvapky → tachykardia). [FDA](https://www.fda.gov/drugs/fdas-adverse-event-reporting-system-faers/fda-adverse-event-reporting-system-faers-latest-quarterly-data-files) |
| **MIMIC-IV Demo** ✓ | 100 pacientov z JIS, lieky, laboratórium, ODbL, 15 MB, voľne | – | časová os pacienta: lieky × laby × symptómy. [PhysioNet](https://physionet.org/content/mimic-iv-demo/) |
| **Synthea** (*) | generátor syntetických EHR (FHIR/CSV) | ✓ (sami vložíme) | vlastné scenáre s ground truth (github.com/synthetichealth/synthea) |
| **PaySim** ✓ | 6,3M mobilných platieb, 0,13 % podvodov | ✓ | „pokles tržieb“: zrejmé je trh, skryté sú podvody. [GitHub](https://github.com/BBQtime/Synthetic-Financial-Datasets-For-Fraud-Detection) |
| **IEEE-CIS Fraud** (*) | reálne e-commerce transakcie s labelmi (Kaggle) | ✓ | finančné scenáre |
| **NASA C-MAPSS** ✓ | degradácia turbínových motorov, 4 módy porúch | ✓ | prediktívna údržba (dostupnosť na NASA kolíše, mirror na Kaggle/IEEE). [data.gov](https://catalog.data.gov/dataset/c-mapss-aircraft-engine-simulator-data) |

---

## Odporúčanie pre hackatón (čo zapojiť ako prvé)

1. **RCAEval RE2** (✅ integrated): hlavný benchmark na reálnych (nie našich) dátach s ground truth. Adaptér: incident → symptóm (metrika alebo latencia), zdroje = metriky / logy, hypotézy = služby × typ poruchy. Odpovedá na námietku „100 % je len na vašich syntetických dátach“.
2. **Huawei PCIC/gCastle** (✅ integrated). Adaptér vyhodnocuje frekvenciu alarmov, ich historické poradie a kauzálne väzby. Presnosť overuje na označených incidentoch z `csl_espk`.
3. **LANL cyber**: pokrýva príklad zo zadania (DNS + login + toky), red team ako ground truth.
4. **Open-Meteo + slnko + Bratislava open data** ako vrstva automatického kontextu: k akémukoľvek incidentu sa pripoja počasie, súmrak a mestské práce. To je náš „House moment“.
5. Na pitch zdravotníctva: **FAERS** a scenár s atropínom (priamo zo zadania), aby bolo vidno, že engine funguje aj mimo telco.

## Pravidlo hackatónu: dáta musia byť verejné a nekomerčné

Výklad: voľne dostupné pre každého, nie platené, nie za registráciou s obmedzeným prístupom a nie proprietárne. Nekomerčné licencie (CC BY-NC) sú v poriadku, keďže prototyp nie je komerčný.

| status | datasety |
|---|---|
| ✅ **OK: verejné, voľne stiahnuteľné** | RCAEval, LEMMA-RCA, PetShop, GAIA, AIOps 2020, Nezha, AnoMod, Tennessee Eastman (Harvard Dataverse verzia), SKAB, Huawei PCIC/gCastle (MIT), TelecomTS, 5GC Zenodo, Telecom Italia (Harvard Dataverse, licenciu overiť), M-Lab (CC0), Ookla (CC BY-NC-SA), FCC MBA, Open-Meteo (CC BY 4.0, free tier nekomerčne), SHMÚ open data, Bratislava open data, data.slovensko.sk, ENTSO-E, Building Data Genome 2, Loghub, Backblaze, Google/Alibaba traces, danluu postmortems, LANL (CC0), CIC-Bell-DNS (UNB), Mendeley DNS, CICIDS2017, UNSW-NB15, FAERS/openFDA, MIMIC-IV **Demo** (ODbL), Synthea, PaySim, C-MAPSS |
| ⚠️ **Verejné, ale s podmienkou** | OpenCelliD (bezplatný účet a token), Kaggle mirrory (IBM Telco Churn, IEEE-CIS, PaySim: bezplatný účet, IEEE-CIS má súťažné pravidlá), TN-RCA530 (nepotvrdené, či je na stiahnutie). Pred použitím overiť a v pitchi uviesť zdroj a licenciu. |
| ❌ **Vyradené** | TeleLogs (gated, bez redistribúcie), plný MIMIC-IV (len pre credentialed users), Tennessee Eastman na IEEE DataPort (prístup len pre predplatiteľov; použiť Harvard verziu) |

Postup: dáta necommitovať do repozitára, len skript na stiahnutie. Ku každému použitému datasetu uviesť v pitchi aj v README zdroj a licenciu. Pri nejasnostiach (Kaggle, OpenCelliD) sa spýtať mentorov.
