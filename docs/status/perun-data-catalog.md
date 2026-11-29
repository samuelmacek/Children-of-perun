# Katalóg verejných dát pre diagnostiku porúch siete (SK)

Dátum overenia: 2026-11-29. Overenie: `curl -sS -L -m 20` (pri Overpass `-m 25`), výstup skrátený.
Cieľové obdobie: október–november 2026. Mestá: Bratislava, Trnava, Prešov, Žilina, Banská Bystrica, Trenčín.
Nič sa nestahovalo vo veľkom, nepoužili sa kľúče ani registrácia.

## 1. Počasie a hydrometeorológia

### Open-Meteo Archive API
- URL: `https://archive-api.open-meteo.com/v1/archive?latitude=48.1486&longitude=17.1077&start_date=2026-10-01&end_date=2026-11-29&daily=temperature_2m_max,precipitation_sum&timezone=Europe%2FBratislava`
- Overenie: HTTP 200. Polia: `daily.time`, `daily.temperature_2m_max`, `daily.precipitation_sum`. Pre Bratislavu 1.–3. 10. 2026: max 24,0 / 23,7 / 23,3 °C, zrážky 0,0 mm.
- Overenie všetkých miest: 6/6 HTTP 200 (BA, TT, PO, ZA, BB, TN) pre 1. 10.–29. 11. 2026.
- Pokrytie: áno, všetky mestá a celé obdobie; súradnice sa zadávajú v URL.
- Licencia: CC BY 4.0 podľa dokumentácie Open-Meteo (neoverené v tomto behu).
- Kľúč: nie.
- Hodí sa na: dážď, vietor, teplotné extrémy, hromadné výpadky napájania, vlhkosť/ kondenzáciu.
- Hotové za 1 h: áno.

### SHMÚ Open Data
- URL: `https://opendata.shmu.sk/` (README), `https://opendata.shmu.sk/meteorology/weather/radar/`, `.../nwp/`
- Overenie: HTTP 200; README potvrdzuje „bez registrácie“ a CC BY 4.0. Radarové adresáre `composite/`, `volume/`, `nwp/` HTTP 200.
- Pokrytie: národné dáta; historické pokrytie presne pre 10–11/2026 neoverené (adresáre sú dostupné, obsah súborov sa neskúmal).
- Licencia: CC BY 4.0 (potvrdené v README).
- Kľúč: nie.
- Hodí sa na: búrky, zrážky, radarové echo, NWP predpoveď.
- Hotové za 1 h: áno (základné pole), ale historické súbory treba dohľadať.

### Open-Meteo lightning_potential
- URL: `https://api.open-meteo.com/v1/forecast?latitude=48.1486&longitude=17.1077&hourly=lightning_potential&past_days=7&forecast_days=1`
- Overenie: HTTP 200, pole `hourly.lightning_potential` (J/kg), len posledných 7 dní + predpoveď.
- Archív: `archive-api` vrátil HTTP 200, ale jednotky `undefined` a hodnoty nepoužiteľné.
- Pokrytie: len near-real-time, nie október–november 2026.
- Licencia: CC BY 4.0 (neoverené).
- Kľúč: nie.
- Hodí sa na: riziko konvekcie/bleskov, nie ako história úderov.
- Hotové za 1 h: áno na monitoring, nie na spätnú analýzu.

### Blitzortung
- URL: `https://www.blitzortung.org/en/live_lightning_maps.php`
- Overenie: HTTP 200, HTML live mapa. `historical_data.php` = HTTP 404.
- Pokrytie: live/posledné dáta; historický archív pre 10–11/2026 neoverený.
- Licencia: neoverené.
- Kľúč: nie (verejná mapa).
- Hodí sa na: lokalizácia bleskov v čase incidentu.
- Hotové za 1 h: nie bez archívu/API.

### Visit Bratislava – podujatia
- URL: `https://www.visitbratislava.com/events/`
- Overenie: HTTP 200, HTML „Events in Bratislava“.
- Pokrytie: Bratislava, aktuálny program; historické podujatia 10–11/2026 neoverené.
- Licencia: neoverené.
- Kľúč: nie.
- Hodí sa na: vysvetlenie zvýšeného zaťaženia/zhromaždení.
- Hotové za 1 h: áno ako HTML zdroj, nie ako API.

## 2. Elektrina a výpadky

### Výpadok elektriny (VSD + ZSD agregátor)
- URL: `https://www.vypadokelektriny.sk/`
- Overenie: HTTP 200. HTML mapa s Google Maps; titulok „Výpadok elektriny – poruchy a odstávky | VSD a ZSD“.
- Pokrytie: západ (ZSD: BA, TT, TN) a východ (VSD: PO); stred (SSE: ZA, BB) chýba.
- Licencia: neoverené.
- Kľúč: nie.
- Hodí sa na: výpadky distribučnej sústavy, plánované odstávky.
- Hotové za 1 h: áno len scraping/mapa, bez stabilného API.

### Západoslovenská distribučná (ZSD)
- URL: `https://www.zsdis.sk/Uvod/Odstavky-a-poruchy`
- Overenie: HTTP 200, HTML „Odstávky a poruchy“, vyhľadávač podľa EIC.
- Pokrytie: ZSD – BA, TT, TN.
- Licencia: neoverené.
- Kľúč: nie.
- Hodí sa na: plánované odstávky a poruchy v západnej časti.
- Hotové za 1 h: áno scraping, bez API.

### SSE – poruchy/odstávky
- URL: `https://www.sse.sk/najcastejsie-otazky/technicke-otazky/poruchy-odstavky?page_id=9195`
- Overenie: HTTP 200, FAQ článok; mapa/API pre aktuálne poruchy neoverená.
- Pokrytie: stred Slovenska (ZA, BB) len cez FAQ/odkazy, nie overený strojový feed.
- Licencia: neoverené.
- Kľúč: nie.
- Hodí sa na: výpadky v stredoslovenskej distribučnej sústave.
- Hotové za 1 h: nie bez nájdenia mapového endpointu.

## 3. Sieťové merania a výpadky internetu

### RIPEstat
- URL: `https://stat.ripe.net/data/bgp-updates/data.json?resource=6855&starttime=2026-10-01T00:00:00Z&endtime=2026-10-02T00:00:00Z`
- Overenie: HTTP 200. Polia: `data.resource`, `data.query_starttime`, `data.query_endtime`, `data.bgp_updates`.
- Pokrytie: SK ASN a prefixy, ľubovoľné dátumy.
- Licencia: RIPEstat Terms of Service (neoverené ako open licencia).
- Kľúč: nie.
- Hodí sa na: BGP výpadky/odstavenia prefixov, routing anomaly.
- Hotové za 1 h: áno.

### RIPE Atlas
- URL: `https://atlas.ripe.net/api/v2/probes/?country_code=SK&page_size=1`
- Overenie: HTTP 200, `count: 151` SK sond; `results[0].geometry` a `asn_v4` dostupné. Zoznam meraní: `https://atlas.ripe.net/api/v2/measurements/?type=ping&status=1&page_size=1` HTTP 200.
- Pokrytie: 151 verejných SK sond; historické výsledky podľa measurement ID.
- Licencia: RIPE Atlas ToS (neoverené).
- Kľúč: nie na čítanie; vlastné nové merania vyžadujú kredity/účet.
- Hodí sa na: latencia, strata paketov, dostupnosť z SK pohľadu.
- Hotové za 1 h: áno na čítanie existujúcich meraní.

### IODA
- URL: `https://api.ioda.inetintel.cc.gatech.edu/v2/signals/raw/country/SK?from=1790294400&until=1796083200&datasource=bgp`
- Overenie: HTTP 500 (aj pre ASN a jednodňový rozsah). UI `https://ioda.inetintel.cc.gatech.edu/` HTTP 200.
- Pokrytie: zamýšľané SK/ASN výpadky, ale API bolo pri overení nefunkčné.
- Licencia: neoverené.
- Kľúč: nie.
- Hodí sa na: detekcia výpadkov internetu podľa krajiny/ASN.
- Hotové za 1 h: nie, kým API nevráti 200.

### USGS Earthquake API
- URL: `https://earthquake.usgs.gov/fdsnws/event/1/query?format=geojson&starttime=2026-10-01&endtime=2026-11-30&minlatitude=47.7&maxlatitude=49.6&minlongitude=16.8&maxlongitude=22.6&minmagnitude=2`
- Overenie: HTTP 200, `metadata.count: 0`, `features: []`.
- Pokrytie: SK bbox, október–november 2026; žiadne M2+ zemetrasenie.
- Licencia: public domain (USGS; neoverené).
- Kľúč: nie.
- Hodí sa na: seizmické poškodenie káblov/stožiarov (veľmi zriedkavé).
- Hotové za 1 h: áno.

## 4. Geomagnetika a GNSS

### NOAA SWPC – planetárny Kp index
- URL: `https://services.swpc.noaa.gov/products/noaa-planetary-k-index.json`
- Overenie: HTTP 200. Polia: `time_tag`, `Kp`, `a_running`, `station_count`.
- Pokrytie: globálne, 3-hodinové Kp; historické aj aktuálne.
- Licencia: public domain (US gov; neoverené).
- Kľúč: nie.
- Hodí sa na: geomagnetické búrky, možné rušenie GNSS a rádiových spojov.
- Hotové za 1 h: áno.

### GPSJam
- URL: `https://gpsjam.org/?date=2026-11-20`
- Overenie: HTTP 200, HTML „GPSJAM GPS/GNSS Interference Map“. CSV `https://gpsjam.org/data/2026-11-20.csv` = HTTP 404; API nenájdené.
- Pokrytie: denné mapy GNSS rušenia; strojové dáta pre SK neoverené.
- Licencia: neoverené (dáta z ADS-B Exchange).
- Kľúč: nie na mapu.
- Hodí sa na: GNSS jamming/interference v okolí letísk a miest.
- Hotové za 1 h: nie bez CSV/API.

## 5. Doprava, uzávierky, OSM

### OpenStreetMap Overpass API
- URL: `https://overpass-api.de/api/interpreter` (POST `data=[out:json][timeout:10];way[highway=construction](48.0,16.9,48.3,17.3);out count;`)
- Overenie: HTTP 200. Odpoveď: `ways: 29`, `total: 29` v bbox Bratislavy. Prvý pokus timeoutol, druhý prešiel; API je pomalé.
- Pokrytie: celé SK, historické značky `construction` závisia od OSM histórie.
- Licencia: ODbL 1.0 (potvrdené v odpovedi).
- Kľúč: nie.
- Hodí sa na: stavebné práce, uzávery ciest, výkopové práce pri kábloch.
- Hotové za 1 h: áno (počítať s timeoutmi).

### NDS – dopravná situácia
- URL: `https://ndsas.sk/sluzby/dopravne-informacie`
- Overenie: HTTP 200, HTML „Dopravná situácia na diaľniciach a rýchlostných cestách“.
- Pokrytie: diaľnice a rýchlostné cesty; strojový feed/API neoverené.
- Licencia: neoverené.
- Kľúč: nie.
- Hodí sa na: uzávery diaľnic, obmedzenia pri optických trasách.
- Hotové za 1 h: áno scraping, bez API.

## 6. Sviatky a podujatia

### Nager.Date – verejné sviatky SK
- URL: `https://date.nager.at/api/v3/PublicHolidays/2026/SK`
- Overenie: HTTP 200, 15 sviatkov. V období 10–11/2026: 2026-11-01 „Sviatok Všetkých svätých“, 2026-11-17 „Deň boja za slobodu a demokraciu“.
- Pokrytie: celé SK, všetky mestá.
- Licencia: neoverené (projekt Nager.Date).
- Kľúč: nie.
- Hodí sa na: zmeny zaťaženia, dopravy a dostupnosti servisných tímov.
- Hotové za 1 h: áno.

## 7. Open data miest a národný katalóg

### Bratislava – Open Data / ArcGIS Hub
- URL: `https://opendata.bratislava.sk/`, API `https://hub.arcgis.com/api/v3/datasets?q=bratislava&page%5Bsize%5D=1`
- Overenie: portál HTTP 200; Hub API HTTP 200, napr. dataset „Adresné body Bratislava“ s URL `https://geoportal.bratislava.sk/.../MapServer/0`.
- Pokrytie: Bratislava, priestorové dáta; dátová sada o poruchách neoverená.
- Licencia: neoverené.
- Kľúč: nie.
- Hodí sa na: adresné body, dopravné a územné vrstvy.
- Hotové za 1 h: áno na obecné vrstvy, nie na poruchy.

### Trnava – Open Data Portal
- URL: `https://opendata.trnava.sk/`, dataset `https://opendata.trnava.sk/sk/dataset/zoznam-dopravnych-scitacov`
- Overenie: HTTP 200; portál aj dataset. Licencia na stránke: „CC BY 4.0“.
- Pokrytie: Trnava; dopravné sčítače, chodci, stav vozovky.
- Licencia: CC BY 4.0 (potvrdené na stránke).
- Kľúč: nie.
- Hodí sa na: dopravné zaťaženie, stavebné práce, pohyb osôb.
- Hotové za 1 h: áno.

### Žilina – Open Data Portal
- URL: `https://opendata.zilina.sk/`, dataset `https://opendata.zilina.sk/sk/dataset/zastavky-a-odchylky`
- Overenie: HTTP 200; portál aj dataset. Licenčné pole je na stránke, hodnota sa nepodarila jednoznačne extrahovať.
- Pokrytie: Žilina; zastávky, odchýlky, parkovanie, vozidlá.
- Licencia: neoverené.
- Kľúč: nie.
- Hodí sa na: dopravné a mestské aktivity.
- Hotové za 1 h: áno.

### Banská Bystrica – Open Data Portal
- URL: `https://opendata.banskabystrica.sk/`
- Overenie: HTTP 200; portál má datasety „história meraní stavu vozovky“, „obsadenosť detektorov“ a pod.
- Pokrytie: BB; dopravné merania, parkovanie.
- Licencia: neoverené.
- Kľúč: nie.
- Hodí sa na: dopravné zaťaženie a mestské aktivity.
- Hotové za 1 h: áno.

### Prešov a Trenčín
- Prešov: `https://opendata.presov.sk/` – DNS neexistuje (curl 000).
- Trenčín: `https://opendata.trencin.sk/` – TLS certifikát nesedí na hostname (curl 000).
- Pokrytie: bez overeného mestského open-data portálu.
- Licencia: neoverené.
- Kľúč: nie.
- Hotové za 1 h: nie.

### Národný katalóg otvorených dát
- URL: `https://data.gov.sk/`
- Overenie: HTTP 200, ale je to SPA; `api/3/action/package_search` vracia HTML/404, `sparql` tiež HTML.
- Pokrytie: celé SK, ale strojový prístup neoverený.
- Licencia: neoverené.
- Kľúč: nie.
- Hodí sa na: vyhľadanie ďalších datasetov (manuálne).
- Hotové za 1 h: nie ako API.

## 8. Registre vysielačov

### Teleoff – zoznam FM vysielačov
- URL: `https://www.teleoff.gov.sk/urad/odbory-oddelenia/odbor-spravy-frekvencneho-spektra/sprava-frekvencii-regulacia/rozhlasove-analogove-pozemske-vysielanie/zoznam-fm-vysielacov/`
- Overenie: HTTP 200; súbor `fm-k-30-09-2026.xlsx` HTTP 200, `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`, 166 936 B.
- DAB: stránka „Skoordinované 2 vrstvy z DAB frekvenčného plánu“ HTTP 200, PDF odkazy.
- Pokrytie: celé SK, stav k 30. 9. 2026.
- Licencia: neoverené.
- Kľúč: nie.
- Hodí sa na: poruchy vysielačov, interferencie, plánovanie spektra.
- Hotové za 1 h: áno (XLSX sa dá načítať).

## 9. Datasety s labelom príčiny poruchy

### Zenodo – data of 5GC network fault
- URL: `https://zenodo.org/api/records/7052603` (record `https://zenodo.org/records/7052603`)
- Overenie: HTTP 200. Licencia `cc-by-4.0`; veľkosť prvého súboru 180 551 B; popis: alarm information, network element information, performance metrics.
- Pokrytie: 5G core, nie SK/2026; vhodné ako tréningový dataset.
- Licencia: CC BY 4.0 (potvrdené).
- Kľúč: nie.
- Hodí sa na: alarmy + metriky + klasifikácia porúch.
- Hotové za 1 h: áno na stiahnutie malého súboru, ale labely treba overiť.

### Kaggle – telecom-network-fault-detection
- URL: `https://www.kaggle.com/api/v1/datasets/view/magoanswar/telecom-network-fault-detection`
- Overenie: HTTP 200. `licenseNameNullable: GNU Lesser General Public License 3.0`, `totalBytesNullable: 19 040 007`.
- Pokrytie: telecom fault detection, nie SK; obsah a labely neoverené (súbor sa nestahoval).
- Licencia: LGPL-3.0 (potvrdené v metadátach).
- Kľúč: nie na metadata; sťahovanie cez Kaggle môže vyžadovať prihlásenie.
- Hodí sa na: klasifikácia porúch, root cause.
- Hotové za 1 h: áno na metadata, nie na dôkladnú validáciu.

### Zenodo – LEMMA-RCA
- URL: `https://zenodo.org/api/records/20516735`
- Overenie: HTTP 200. Názov „LEMMA-RCA: A Large Multi-modal Multi-domain Dataset for Root Cause Analysis“; licencia `cc-by-nd-4.0`.
- Pokrytie: multi-domain RCA, nie špecificky SK telecom.
- Licencia: CC BY-ND 4.0 (potvrdené).
- Kľúč: nie.
- Hodí sa na: benchmark root-cause analýzy.
- Hotové za 1 h: áno na metadata; väčší dataset treba plánovať.

## Súhrn pokrytia miest

| Zdroj | BA | TT | PO | ZA | BB | TN |
|---|---|---|---|---|---|---|
| Open-Meteo | áno | áno | áno | áno | áno | áno |
| SHMÚ | áno | áno | áno | áno | áno | áno |
| Výpadky elektriny | áno | áno | áno | nie | nie | áno |
| RIPE Atlas/RIPEstat | áno | áno | áno | áno | áno | áno |
| OSM/NDS | áno | áno | áno | áno | áno | áno |
| Mestské open data | áno | áno | nie | áno | áno | nie |

## TOP 5

1. **Open-Meteo Archive** – overene 200 pre všetkých 6 miest a celé obdobie, bez kľúča, okamžite použiteľné na dážď/vietor/teploty.
2. **SHMÚ Open Data** – národný zdroj s CC BY 4.0, radar/NWP/README overené; dobré na búrky a zrážky.
3. **RIPE Atlas + RIPEstat** – 151 SK sond a BGP updaty overené 200; najbližšie k samotnej sieti.
4. **Výpadok elektriny (VSD+ZSD) + ZSD** – overené 200, priama príčinnosť voči výpadkom; chýba SSE (ZA, BB) a API.
5. **Zenodo „data of 5GC network fault“** – malý (180 kB), CC BY 4.0, alarmy + metriky; jediný overený dataset blízky labelovanej príčine poruchy.

Poznámka: IODA by patrila do TOP, ale API pri overení vracalo HTTP 500; GPSJam je len mapa bez overeného CSV/API. Prešov a Trenčín nemajú overený mestský open-data portál.
