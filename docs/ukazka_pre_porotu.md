# Skúška naslepo pre porotu

**Kde:** Prehľad siete → *Skúška naslepo: simulovať poruchu* (adresa `#simulate`). Funguje bez internetu.

## Postup (asi 2 minúty)

1. Porota vyberie typ siete, príčinu (alebo *Náhodná, nikto ju nevidí*) a podmienky. *Spustiť skúšku*.
2. Ukážte diagnózu a časť *Ako k tomu dospel*. Skutočná príčina je ešte skrytá.
3. *Odhaliť skutočnú príčinu*. Pečať (SHA-256) potvrdí, že príčina bola daná pred diagnózou.
4. Zopakujte s *Veľa rušivých záznamov*, potom so *Systém skutočnú príčinu nepozná*: systém ju nesmie potvrdiť.

## Namerané 28. 11. 2026 (nové náhodné dáta, rovnaký výpočet ako v appke)

| podmienky | pokusy | správne potvrdené | nepotvrdené | nesprávne potvrdené |
|---|---|---|---|---|
| bežné | 48 | 48 | 0 | 0 |
| silný šum | 48 | 48 | 0 | 0 |
| vypnutý kľúčový zdroj | 48 | 24 | 24 | 0 |
| príčina vymazaná zo znalostí | 48 | 0 | 48 (správne) | 0 |

Pri 24 nepotvrdených s vypnutým zdrojom viedla správna príčina v 11 a iná v 13 prípadoch.

## Čo povedať pravdivo

- „Sú to simulované dáta. Skúšali sme dve rodiny porúch (pevný internet a mobil), spolu štyri typy príčin.“
- „Generátor dát aj znalostnú bázu písal náš tím. Skúška ukazuje, že engine nepozná odpoveď vopred a že radšej nepotvrdí, než aby hádal. **Neukazuje presnosť v skutočnej sieti.**“
- „V externom teste RCAEval náš engine neprekonal jednoduchý štatistický základ.“
- Netvrďte „100 % presnosť“.

## Pred ukážkou

Spustite server nanovo, otvorte `#simulate` a urobte jednu skúšku. Nezaručujte, že vyjde každá: pri vypnutom zdroji je správny výsledok často „nepotvrdzujem“.
