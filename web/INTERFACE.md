# Rozhranie enginu

`web/api.py` je jediný adaptér webu k vyšetrovaciemu enginu a generátoru dát. Poskytuje zoznam situácií, krok vyšetrovania a správu; ostatné časti webu používajú jeho výsledky alebo dáta sprístupnené cez webové endpointy. Adaptér musí označiť preverené zdroje a sprístupniť iba ich riadky a súhrny. Pri výmene enginu zachovajte štruktúru odpovedí, jednotky, identifikátory tabuliek a pravidlo preverených zdrojov; grafy neodvodzujú údaje zo skrytých zdrojov.
