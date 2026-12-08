# Předání vývoje — čti jako první

Aktualizováno 2026-12-08. Toto je živý rozcestník, nikoli druhý plán. Rozsah a akceptace: [PLAN_STABILIZACE_1_3_X.md](../../PLAN_STABILIZACE_1_3_X.md). Pravidla: [POSTUP](POSTUP.md), [ZNALOSTI](ZNALOSTI.md), [AGENTS](../../AGENTS.md).

## Výchozí stav
- Repo `ales-keil/smart-energy-ai`, aktivní větev `stabilization-1.3.x`. Vždy ověř aktuální HEAD; nekopíruj starý SHA jako aktuální.
- Poslední ověřený funkční commit: [e6283cc](https://github.com/ales-keil/smart-energy-ai/commit/e6283cc5b5dbd16e8f2bef99a8b251a30ea48a38).
- Poslední ověřený dokumentační commit před tímto předáním: [a0547f8](https://github.com/ales-keil/smart-energy-ai/commit/a0547f8908ed6c4226f36943a49bdb83187e48ba), všechny tři CI success.
- Manifest na vývojové větvi 1.3.2; poslední publikované vydání v1.3.0. Plánované názvy bloků 1.3.3/1.3.4 nejsou vydané verze.
- 12/30 implementováno a technicky uzavřeno (40 %), 07 zdrojové porovnání hotovo, 08–09 již přijaty. Úsek 00 mimo jmenovatel.
- Funkční commit e6283cc: [64/64 cílených](https://github.com/ales-keil/smart-energy-ai/actions/runs/48040443149), [276 celkem, 240 OK, 36 skipped, 0 failed](https://github.com/ales-keil/smart-energy-ai/actions/runs/48040443257), [oba izolované HA Core 2026.11.0/2026.12.0 OK](https://github.com/ales-keil/smart-energy-ai/actions/runs/48040443309). Nezaměňovat s fyzickým ověřením.

| Blok | Úseky | Implementováno | Akceptace |
|---|---|---:|---|
| 1.3.1 Databáze | 01–03 | 3/3 | uzavřeno |
| 1.3.2 SIM/LIVE | 04–06 | 3/3 | uzavřeno |
| 1.3.3 Bezpečnost | 07–09 | 3/3 | uzavřeno, zdrojové rozdíly doloženy |
| 1.3.4 Plánování | 10–12 | 3/3 | technicky uzavřeno |
| 1.3.5 UI | 13–15 | 0/3 | nezahájeno |
| 1.3.6 Ekonomika | 16–18 | 0/3 | nezahájeno |
| 1.3.7 AI/učení | 19–21 | 0/3 | nezahájeno |
| 1.3.8 Diagnostika | 22–24 | 0/3 | nezahájeno |
| 1.3.9 Zálohy | 25–27 | 0/3 | nezahájeno |
| 1.3.10 Audit | 28–30 | 0/3 | nezahájeno |

## Přesný další krok
1. Načíst aktuální HEAD a ověřit CI posledního commitu. Zkontrolovat změny od tohoto předání a případný nový pokyn uživatele.
2. O01 uzavřena. Porovnání zdrojů 07 viz [dokumentace](../STABILIZACE_07_PRIORITY.md), zachovat záměrné přísnější ochrany.
3. Po akceptaci bezpečnostního bloku sladit číslování dle plánu, manifest/const/frontend/CHANGELOG/checksum. Bez explicitního souhlasu žádný release.
4. Na pokyn uživatele zahájit výhradně úsek 13: inventura skutečných karet a dat referenčního 2.6.4 (03_Prehled_a_plan.yaml a další); porovnat se stávajícím panel.js a API. Nepřeskakovat na 14/15. Grafy musí zobrazit celé dnes/zítra, nikoli pouze zbývající část dne; používat calendar_days a plan_history, mezery nevyplňovat nulou. Akceptační kritéria přesně z plánu.

## Rozpracované výhrady
Viz [ZNALOSTI](ZNALOSTI.md). Žádná fyzická zkouška Deye/Zappi, referenční archiv dodán a 07 porovnán, skutečný přímý Marketplace upgrade z 1.3.0 ještě neověřen. Poslední požadavek uživatele: přepracovat blok 03 po jednotlivých úsecích. Revize 07–09 nahrána a všechny finální CI success. 05 nezahájeno.

## Aktualizace předání
Po každém úseku/pozastavení přepiš aktuální stav, konkrétní commit a CI, blokery a další krok; staré záznamy ponech v kumulativním deníku plánu. Dokumentace nemá vydávat verzi. Nepřidávej vymyšlené výsledky ani soukromé podklady.

## Revize bloku 03 — předané důkazy
- 07: d0e833c, CI 48038989047/48038989087/48038989036 success, 267 celkem, 231 OK, 36 skipped. První běh 48038542827 neprošel kvůli čekání testu na první run (house namísto car). Opravený test ověřuje obě fáze a zachovává původní koncové aserce. Přesný ZIP nedostupný. [Dokumentace](../STABILIZACE_07_PRIORITY.md).
- 08: dc87cb9, CI 48039517384/48039517369/48039517333 success. Bezpečné obnovení závislých registrů a nové hlášení výkonu. [Dokumentace](../STABILIZACE_08_OVERLAP.md).
- 09: db27482 a e6283cc, všechny závěrečné CI success. Audit fault, monotonic watchdog, STOP po přepočtu, historická SQLite revize a revalidace prodeje s plynoucím časem. [Dokumentace](../STABILIZACE_09_SAFETY.md).

- Nový podklad: [REFERENCE_264.md](REFERENCE_264.md), první ověřené poznatky a inventura UI. Archiv samotný nezveřejněn. 223f656 všechny tři CI success. Další krok: úsek 13; 07 uzavřen.

Aktuální pokyn: další blok 05. Začít úsekem 13 po kontrole CI; zachovat původní údaje, nová data calendar_days/plan_history, společné měřítko Kč/MWh; 14 a 15 až po ověření. Číslo manifestu prozatím 1.3.2, funkční stav 1.3.4, sjednotit v samostatném číslovacím commitu. Žádné vydání.

Úsek 13 implementován: calendarChart + planEvidence, sanitizovaná inventura v [STABILIZACE_13_UI](../STABILIZACE_13_UI.md), browser test test_ui_135.py. Ověřit aktuální HEAD a CI; po úspěchu vyhodnotit úplnost 13 a zahájit 14. Nepřepisovat bezpečnostní logiku. Původní ZIP má osobní identifikátory, zůstává mimo veřejný GitHub.

13 commit 6544ce4: všechny CI success, 241 OK/36 skipped; technicky uzavřen. 14 implementace layout engine + SQLite revize, čeká CI aktuálního HEAD. Po úspěchu 15. 13–14 jsou skutečné UI změny, ne fyzické ověření.

14 první CI: storage a oba Core success, plná CI 48045036641 failure (předčasné překreslení izolovaného grafu při resize). Oprava podmínky lifecycle nahrána; znovu ověřit všechny CI. 15 zatím nezahájen.

14 uzavřen: opravný commit 2892969, všechny 3 CI 48045792146/48045791684/48045791457 success. 15 implementováno: posuvníky a přesné hodnoty, kontextová nápověda, read-only karta mapování v Nastavení a HA OptionsFlow. Ověřit aktuální HEAD a CI, teprve poté uzavřít blok 05 a srovnat verzi. Bez release.
