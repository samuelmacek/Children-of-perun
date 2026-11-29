# Prezentácia NEXUS (4 minúty)

Offline kópia prezentácie „NEXUS – Dr. House pre sieť“ z 29. 11. 2026. Funguje bez internetu, iba písma sa bez internetu nahradia systémovými.

## Spustenie
Otvoriť `index.html` v prehliadači (dvojklik). Ak sa video nespustí zo súboru, spustiť z koreňa repozitára:

```powershell
.venv\Scripts\python.exe -m http.server 8710 --directory docs/prezentacia
```

a otvoriť http://127.0.0.1:8710.

| kláves | akcia |
|---|---|
| → / medzerník / klik vpravo | ďalšia snímka |
| ← / klik vľavo | predošlá snímka |
| F | celá obrazovka |
| N | poznámky pre rečníka (čas a text) |

Snímka 4 má video `assets/bratislava40.mp4` (1920×1080, 40 s). Spustí sa samo, klik naň ho pozastaví.

## Obsah
- `index.html`: hotová prezentácia, 9 snímok.
- `assets/`: video, jeho náhľad a snímky obrazovky z aplikácie (Trnava, Prešov, Žilina).
- `zdroj/`: pôvodné súbory snímok (`deck.json`, `deck.css`, `slides/*.html`) z online verzie. Ich odkazy `/_blob/…` platia len online, rovnaké súbory sú v `assets/`.

Čísla v prezentácii overuje `scripts/demo_check.py`. Pravidlá, čo sa smie povedať, sú v `docs/external_results.md` a `docs/demo_3min.md`.
