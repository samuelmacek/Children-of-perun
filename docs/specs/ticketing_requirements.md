# Dr. House · Implementačný prompt pre Claude Code

Implementuj ticketing v existujúcom repozitári Dr. House. Operátor eviduje hlásenia ako **tickety** a prácu na diagnostike alebo oprave ako samostatné **tasky**. Jeden task môže byť prepojený s viacerými ticketmi a jeden ticket s viacerými taskmi. Keď oprávnený používateľ potvrdí úspešnú opravu, systém v rovnakej transakcii automaticky uzavrie všetky prepojené tickety, ktoré spĺňajú podmienky uvedené nižšie.

## 1. Začni v existujúcom repozitári

1. Prečítaj projektové pokyny vrátane dostupných `CLAUDE.md`, `AGENTS.md` a `README`. Zisti, kde sú dátové modely, migrácie, pravidlá autorizácie, serverové operácie, UI, audit a testy. Skontroluj existujúce zmeny v pracovnom strome a zachovaj ich.
2. Vyhľadaj existujúce tickety, tasky, incidenty alebo diagnostické prípady a zisti, ktoré z nich môžeš rozšíriť. Použi existujúci databázový a aplikačný stack, názvy, komponenty a príkazy projektu. Názvy a stavy v tomto zadaní sú návrhy logických významov. Zmapuj ich na existujúce konvencie.
3. Po prieskume napíš stručný plán s dotknutými modulmi a pokračuj implementáciou, migráciou a testami. Udrž zmenu úmernú existujúcej aplikácii. Ak repo už má incidenty, môžeš na ne nadviazať existujúcim spôsobom. Incident ani výstup diagnostického enginu nesmie sám spustiť uzatváranie ticketov.

## 2. Dátový model a väzby M:N

| Entita | Účel a potrebné údaje |
| --- | --- |
| **Ticket** | Hlásenie príznaku. Použi existujúce ID, názov, opis, stav a časové údaje. Eviduj čas, pôvod a dôvod posledného uzavretia a prípadne identitu opravy, ktorá uzavretie spustila. Eviduj, či je automatické uzatváranie povolené. |
| **Task** | Práca na diagnostike (`DIAGNOSTIC`) alebo oprave (`REPAIR`). Eviduj stav, výsledok a pri potvrdenej oprave aj používateľa, čas, poznámku o overení a identifikátor potvrdenia. |
| **Väzba ticket ↔ task** | Prepojovacia tabuľka alebo existujúci ekvivalent s unikátnou dvojicou `ticket_id` + `task_id`. Rola `RELATED` poskytuje kontext. Rola `REQUIRED_REPAIR` znamená, že úspešné potvrdenie tejto opravy je podmienkou pre automatické uzavretie ticketu. Túto rolu môže mať iba opravný task. |
| **Audit** | Záznam aktéra, času, akcie, dotknutých entít, zmeny stavu a dôvodu. Použi existujúci audit a spôsob korelácie súvisiacich udalostí, ak sú k dispozícii. |

- Pri pripájaní tasku je predvolená rola `RELATED`. Používateľ musí zvoliť, že oprava je podmienkou uzavretia. Jeden opravný task môže mať pre rôzne tickety rôzne roly. Oprava s rolou `REQUIRED_REPAIR` nesmie zmenou typu tasku potichu prestať blokovať uzavretie. Odmietni takú zmenu, kým oprávnený používateľ výslovne neupraví väzby.
- Vynúť referenčnú integritu a jedinečnosť väzieb v databáze, ak to použitá perzistencia umožňuje. Umožni efektívne načítanie väzieb v oboch smeroch. Over používateľské oprávnenia a existujúce hranice projektu, organizácie alebo tenanta pri každej zmene a pri zobrazovaní prepojených údajov.
- Pri novom tickete je automatické uzatváranie predvolene povolené. Kým nemá výslovne nastavenú povinnú opravu, nemôže sa uzavrieť automaticky. Pri migrácii zachovaj stavy a históriu starých záznamov aj existujúce blokovanie automatiky. Ak história spoľahlivo ukazuje, že ticket bol znovu otvorený a stále čaká na riešenie, nastav mu vypnutú automatiku. Pri starých väzbách použi `RELATED`, pokiaľ existujúce dáta spoľahlivo nepreukazujú, že už išlo o povinné opravné väzby. Samotná migrácia nesmie uzavrieť žiadny ticket ani spätne uznať starý stav tasku za nové potvrdenie.

## 3. Potvrdenie opravy a automatické uzavretie

Použi samostatnú serverovú operáciu **Potvrdiť úspešnú opravu**. Je dostupná pre opravný task v stave, z ktorého repo dovoľuje potvrdenie, a vyžaduje oprávnenie, krátku poznámku o spôsobe overenia a aktuálnu verziu tasku alebo ekvivalentnú kontrolu súbehu. Potvrdenie môže nasledovať po vykonaní opravy v jednom kroku, ak to existujúci workflow umožňuje. Bežné dokončenie diagnostického tasku, zmena hypotézy, získané meranie, generická zmena stavu, neúspešná oprava a zrušenie tasku nevyvolajú automatické uzavretie. Všetky vstupné body vrátane priameho volania API použijú rovnaké serverové pravidlá.

Po úspešnom potvrdení opravy server vyhodnotí každý ticket, pre ktorý má tento task rolu `REQUIRED_REPAIR`. Uzavrie ho, ak súčasne platí všetko uvedené nižšie.

1. Ticket je v aktívnom stave, z ktorého existujúci workflow dovoľuje automatické uzavretie. Už uzavreté, zrušené, archivované a ostatné koncové stavy preskoč. Pri stave vyžadujúcom ručné schválenie ho rešpektuj.
2. Ticket má povolené automatické uzatváranie a aspoň jednu aktívnu väzbu `REQUIRED_REPAIR`.
3. Každý task priradený cez `REQUIRED_REPAIR` má aktuálne platné úspešné potvrdenie pre danú väzbu. Čakajúci, neúspešný, zrušený alebo znovu otvorený povinný task blokuje automatické uzavretie, kým nebude oprava potvrdená alebo kým používateľ výslovne neupraví väzbu. `RELATED` nevstupuje do rozhodnutia.
4. Zmena spĺňa existujúce pravidlá autorizácie pre túto automatickú operáciu a zostáva v rovnakom rozsahu projektu alebo tenanta.

Pri uzavretí vyplň stav, čas a dôvod a zaznamenaj spúšťajúci task a jeho potvrdenie. Audit zachytí aj platné potvrdenia ostatných povinných opráv, ak boli potrebné. Zachovaj štandardné vedľajšie účinky bežného uzavretia, ktoré aplikácia už má. Server vráti výsledok vrátane počtu uzavretých a preskočených kandidátov a zrozumiteľných dôvodov, v rozsahu oprávnení používateľa. Pri nulovom počte kandidátov sa platná oprava aj tak uloží ako potvrdená.

### Platnosť potvrdenia pre konkrétnu väzbu

- Každá nová úspešná verifikácia tasku má rastúcu verziu potvrdenia alebo porovnateľný trvalý identifikátor s jednoznačným poradím. Opakovanie už spracovanej požiadavky nesmie vytvoriť ďalšiu verziu. Ak sa potvrdený task znovu otvorí, jeho doterajšie potvrdenie prestáva byť aktuálne. Zachovaj ho v histórii.
- Pri vytvorení väzby `REQUIRED_REPAIR` alebo zmene z `RELATED` zaznamenaj aktuálnu poslednú verziu potvrdenia tasku ako hranicu pre väzbu. Započítaj až úspešné aktuálne potvrdenie s vyššou verziou. Takto sa už potvrdená staršia oprava nezapočíta spätne. Použi verziu alebo identifikátor udalosti, aby rozhodovanie nezáviselo od presnosti časových pečiatok.
- Zmena alebo odstránenie väzby sama ticket neuzavrie. Platí to aj vtedy, keď sa odstráni posledný blokujúci task. Ďalšie oprávnené potvrdenie môže uzavretie vyvolať podľa aktuálnych väzieb. Operátor môže použiť aj existujúce ručné uzavretie podľa bežných oprávnení a pravidiel.

## 4. Opätovné otvorenie ticketu

1. Oprávnený používateľ pri opätovnom otvorení uvedie dôvod. V jednej transakcii presuň ticket do aktívneho stavu, vypni jeho automatické uzatváranie a pridaj audit. Aktuálne polia uzavretia nastav podľa existujúceho workflow a predchádzajúce uzavretie zachovaj v histórii. Opätovné otvorenie ticketu nemení stav spoločného tasku ani ostatných ticketov.
2. Automatické uzatváranie znovu povoľ iba výslovnou, auditovanou akciou oprávneného používateľa na danom tickete. Pri povolení nastav pre všetky jeho aktuálne povinné väzby hranicu na poslednú verziu potvrdenia príslušného tasku. Samotné povolenie ticket neuzavrie. Následne sa počítajú čerstvé potvrdenia nových alebo opätovne vykonaných opráv. Existujúce opravy, ktoré už netreba opakovať, vie operátor ponechať ako kontext zmenou ich roly na `RELATED`.
3. Opakovaná alebo oneskorená požiadavka na už potvrdenú opravu nesmie zavrieť znovu otvorený ticket ani po opätovnom povolení automatického uzatvárania. Po opätovnom otvorení opravného tasku odmietni zastaranú požiadavku z predchádzajúceho pracovného cyklu. Opätovné otvorenie tasku samo nemení stavy už uzavretých ticketov.

## 5. Transakcie, súbeh a audit

- Potvrdenie tasku, načítanie a vyhodnotenie aktuálnych kandidátov, uzavretie všetkých oprávnených ticketov a súvisiace databázové auditné záznamy patria do jednej transakcie. Pri chybe zápisu alebo auditu vráť všetky jej zmeny späť. Preskočenie ticketu podľa pravidiel je očakávaný výsledok. Pri opakovaní transakcie vyhodnoť kandidátov nanovo.
- Použi transakčnú izoláciu, zámky alebo kontrolu verzií podľa existujúcej databázy. Zabezpeč konzistentné poradie zmien a pokry aj vloženie alebo odpojenie väzby počas potvrdenia, zmenu roly, dve súbežné opravy jedného ticketu a súbeh potvrdenia s reopen alebo opätovným povolením. Pri dvoch súbežných potvrdeniach nesmie vzniknúť dvojité uzavretie ani zmeškané uzavretie ticketu, ktorému sa tým splnili všetky podmienky. Ak uzavretie prebehne pred reopen, výsledkom je znovu otvorený ticket. Ak reopen prebehne prvý, potvrdenie už rešpektuje vypnutú automatiku.
- Na potvrdenie použi existujúci mechanizmus idempotencie alebo trvalý identifikátor operácie s jednoznačnou ochranou pred opakovaným spracovaním. Rozlíš opakovanie tej istej požiadavky od zastaraného alebo odlišného príkazu. Pri opakovaní vráť výsledok pôvodnej operácie ako historický výsledok bez prepočítania kandidátov, ďalšieho potvrdenia, zmeny alebo auditu. Nová požiadavka so zastaranou verziou tasku vráti konflikt podľa konvencií aplikácie. Rovnaký kľúč s odlišnými údajmi odmietni. Vrátené údaje filtruj podľa aktuálnych oprávnení.
- Audituj potvrdenie opravy, každé automatické uzavretie, ručné uzavretie, opätovné otvorenie, znovupovolenie automatiky aj pridanie, odobratie a zmenu roly väzby. Pri hromadnom uzavretí ulož samostatný auditný záznam pre každý ticket a prepoj ich identifikátorom jednej operácie. Pri automatickom uzavretí zachyť systémový pôvod a identitu používateľa, ktorý opravu potvrdil.
- Ak aplikácia už odosiela notifikácie alebo udalosti mimo databázy, použi jej existujúci mechanizmus odoslania po úspešnom potvrdení transakcie. Zachovaj existujúce pravidlá proti duplicitnému odoslaniu.

## 6. Používateľské rozhranie

- Sprístupni samostatné zoznamy **Tickety** a **Tasky**, prípadne rozšír existujúce obrazovky. Umožni vytvorenie a základnú správu oboch entít a zobrazenie stavu. Na detaile ticketu zobraz súvisiace tasky, rolu väzby, stav potvrdenia a dôvod, pre ktorý ticket zostáva otvorený. Na detaile tasku zobraz prepojené tickety a odlíš tie, ktorým oprava môže pomôcť uzavrieť hlásenie. Umožni pripájať existujúce záznamy, meniť rolu a odpájať väzby v rozsahu oprávnení.
- Na detaile opravného tasku pridaj akciu **Potvrdiť úspešnú opravu** s poľom na výsledok overenia. Pred potvrdením ukáž aktuálny orientačný dopad a po uložení zobraz skutočný výsledok zo servera. Pri preskočených kandidátoch ukáž konkrétny dôvod, napríklad čakajúcu povinnú opravu, vypnutú automatiku alebo koncový stav. Zobraz iba údaje, ktoré používateľ môže vidieť. Pri konflikte obnov údaje a umožni opätovné potvrdenie používateľom.
- Na detaile uzavretého ticketu zobraz dôvod a odkaz na opravu, ak je prístupná. Pri opätovnom otvorení vypýtaj dôvod a zobraz, že automatické uzatváranie je vypnuté. Oprávnenému používateľovi sprístupni akciu **Znovu povoliť automatické uzatváranie** a vysvetli, že sa budú počítať až následné potvrdenia opráv.
- Použi existujúce komponenty, navigáciu, preklady a vizuálny štýl. Zobraz prázdny stav, priebeh ukladania, chybu a potvrdený výsledok. Rozhodnutie o uzavretí robí server.

## 7. Testy a akceptačné scenáre

Pridaj testy v existujúcom testovacom rámci. Pre transakcie, súbeh a migráciu použi integračné testy so skutočnou databázovou vrstvou projektu, pokiaľ ju možno spustiť lokálne. Prejdi hlavný tok aj cez bežné UI alebo existujúci systém testovania UI.

| Scenár | Očakávaný výsledok |
| --- | --- |
| Jedna spoločná oprava a tri aktívne tickety s touto jedinou povinnou väzbou | Potvrdenie uzavrie všetky tri a pre každý uloží samostatný audit s odkazom na opravu. |
| Ticket vyžaduje opravy A aj B | Potvrdenie A nechá ticket otvorený. Potvrdenie B ho uzavrie, ak je potvrdenie A stále platné. |
| Opravný task má pri tickete A rolu `REQUIRED_REPAIR` a pri tickete B rolu `RELATED` | Potvrdenie automaticky uzavrie iba A, ak spĺňa ostatné podmienky. |
| Dokončenie diagnostiky, neúspešná alebo zrušená oprava, uzavretý či archivovaný ticket | Nevznikne automatické uzavretie ani prepísanie pôvodného uzavretia. Dokončenú diagnostiku nie je možné použiť ako povinnú opravu. |
| Pripojenie už potvrdenej opravy alebo odobratie blokujúcej väzby | Žiadna okamžitá zmena stavu. Staré potvrdenie novej povinnej väzby sa nezapočíta ani pri následnom potvrdení iného tasku. |
| Reopen automaticky uzavretého ticketu a oneskorený opakovaný príkaz | Ticket zostane otvorený. Ostatné tickety aj stav spoločného tasku ostanú zachované. |
| Opätovné povolenie automatiky a následné čerstvé potvrdenie | Samotné povolenie a stará požiadavka ticket neuzavrú. Znova ho možno automaticky uzavrieť po čerstvom potvrdení všetkých aktuálnych povinných opráv. |
| Rovnaká požiadavka dvakrát, aj súbežne | Jedno potvrdenie, najviac jedno uzavretie každého kandidáta a žiadne duplicitné auditné udalosti. |
| Dve súbežné povinné opravy, reopen alebo úprava väzby počas potvrdenia | Konečný stav a audit zodpovedajú platnému poradiu operácií. Ticket s oboma čerstvo potvrdenými opravami sa uzavrie práve raz, ak v tom poradí stále spĺňa podmienky. |
| Chyba pri uzatváraní jedného ticketu alebo pri zápise auditu | Celá operácia sa vráti späť vrátane potvrdenia tasku a prípadných predchádzajúcich uzavretí v rovnakej transakcii. |
| Chýbajúce oprávnenie alebo nesprávny rozsah projektu | Operácia neumožní neoprávnenú zmenu, vytvorenie väzby ani získanie cudzích údajov. |
| Migrácia na existujúcich dátach | Pôvodné dáta a stavy zostanú zachované. Po migrácii funguje nový tok aj pre existujúci ticket. |

Pri manuálnom overení vytvor dva tickety s výpadkom internetu v rovnakej lokalite a opravný task **Vymeniť chybný zdroj v rozvádzači**. Pripoj ho k obom ako povinnú opravu, potom ho potvrď s poznámkou **Napájanie stabilné a pripojenie obnovené**. Over uzavretie oboch ticketov a dva auditné záznamy. Znovu otvor iba jeden ticket s dôvodom **Zákazník stále hlási výpadok**, over jeho stav a vyskúšaj nový cyklus potvrdenia. Doplň scenár, v ktorom jeden ticket vyžaduje ešte druhú opravu a musí medzi potvrdeniami zostať otvorený.

## 8. Dokončenie práce

Dodaj fungujúci tok od UI cez server až po uložené dáta, migráciu a audit. Spusť relevantné existujúce testy, nové testy a bežné projektové kontroly. Na záver uveď zmenené moduly, postup lokálneho spustenia alebo migrácie, stručný postup manuálneho overenia a výsledky kontrol. Ak niektorú kontrolu prostredie neumožnilo vykonať, uveď konkrétny dôvod. Pre toto zadanie stačí ručne potvrdená oprava a explicitné väzby M:N. Automatickú koreláciu, externé integrácie, SLA a automatizované vyhodnocovanie telemetrie ponechaj mimo tejto implementácie.
