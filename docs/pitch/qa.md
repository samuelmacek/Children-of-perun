# Q&A hárok pre porotu

Rečníkov treba prideliť (vlastník pitchu v `TEAM.md` je zatiaľ prázdny). Stĺpec „Odpovedá“ doplní tím.

| Otázka | Krátka odpoveď | Odpovedá |
|---|---|---|
| Nie je 100 % na syntetike podozrivé? | Áno, je to test, že mechanizmus robí, čo má, na scenároch, ktoré sme navrhli. Presnosť ukazujeme na reálnych dátach s n a CI. | ______ |
| Porazili ste baseline? | Na RE2-TT nie: max-z 85,6 % vs. engine 80,0 % (n=90). Engine k záveru dáva vysvetlenie a vie sa zdržať. Slabina: strata paketov (0/15). | ______ |
| Čo robíte, keď chýbajú dáta? | Stav `UNDETERMINED` + zoznam chýbajúcich zdrojov. Pri skrytej príčine a 1 chýbajúcom zdroji 0 % zlých tvrdení (n=440, syntetika). | ______ |
| Je `confidence` pravdepodobnosť? | Nie. Je to skóre na zoradenie; na RCAEval je zle kalibrované (ECE 0,54). Rozhodnutie robí `status`, nie skóre. | ______ |
| Ako ste predišli úniku labelov / pretrénovaniu? | Ladenie na dev seedoch 200–205, čísla z odložených 700–709; priory a `expects` sa nemenili podľa výsledkov; reálne datasety s chronologickým splitom a embargom. | ______ |
| Prečo TelecomTS 100 %? | Pravdepodobne skratka v dátach (RSRP podľa miesta merania). Ako úspech to neprezentujeme. | ______ |
| Kde zlyháva? | Huawei net6 (4/23), Cisco port_flap (0/6), optical hard (8,4 % zlých tvrdení), RE2-TT loss. | ______ |
| Ako to súvisí s biasom (anchoring)? | Engine nezačína prvým dojmom; meriame „anchoring“ na párových pasciach a kontrolách (`docs/specs/paired_bench.md`). | ______ |
| Používate LLM? | V deme nie. LLM (PERUN) len navrhuje hypotézy mimo KB (abdukcia), ktoré potom testuje engine na dátach. (Pozor: podmienka „adoptovať len pri `after.status == DIAGNOSED`“ v `drhouse/core/abduction.py` ešte nie je zavedená, kým nebude, toto netvrdiť.) | ______ |
| Dá sa to nasadiť? | Prototyp. Nový zdroj dát = adaptér + položky v KB; kontrakt engine → UI je v `TEAM.md`. | ______ |
