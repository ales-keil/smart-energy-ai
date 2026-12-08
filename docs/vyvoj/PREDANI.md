# Předání vývoje — čti jako první

Aktualizováno 2026-12-08. Toto je živý rozcestník, nikoli druhý plán. Rozsah a akceptace: [PLAN_STABILIZACE_1_3_X.md](../../PLAN_STABILIZACE_1_3_X.md). Pravidla: [POSTUP](POSTUP.md), [ZNALOSTI](ZNALOSTI.md), [AGENTS](../../AGENTS.md).

## Výchozí stav
- Repo `ales-keil/smart-energy-ai`, aktivní větev `stabilization-1.3.x`. Vždy ověř aktuální HEAD; nekopíruj starý SHA jako aktuální.
- Poslední ověřený funkční commit: [799d02f](https://github.com/ales-keil/smart-energy-ai/commit/799d02f12aa0b4d4d59702566f5a41c37f0fe93a).
- Poslední ověřený dokumentační commit před tímto předáním: [6600b53](https://github.com/ales-keil/smart-energy-ai/commit/6600b53c797e727b593aa5199599d126fa9c8686), všechny tři CI success.
- Manifest na vývojové větvi 1.3.2; poslední publikované vydání v1.3.0. Plánované názvy bloků 1.3.3/1.3.4 nejsou vydané verze.
- 12/30 implementováno (40 %), 9/30 technicky uzavřeno podle stávajícího plánu (30 %). 08–09 mají CI success, ale formálně nejsou uzavřeny společně s blokem 03. Úsek 00 mimo jmenovatel.
- Funkční commit 799d02f: [61/61 cílených](https://github.com/ales-keil/smart-energy-ai/actions/runs/48036200765), [265 celkem, 229 OK, 36 skipped, 0 failed](https://github.com/ales-keil/smart-energy-ai/actions/runs/48036200605), [oba izolované HA Core 2026.11.0/2026.12.0 OK](https://github.com/ales-keil/smart-energy-ai/actions/runs/48036200642). Nezaměňovat s fyzickým ověřením.

| Blok | Úseky | Implementováno | Akceptace |
|---|---|---:|---|
| 1.3.1 Databáze | 01–03 | 3/3 | uzavřeno |
| 1.3.2 SIM/LIVE | 04–06 | 3/3 | uzavřeno |
| 1.3.3 Bezpečnost | 07–09 | 3/3 | otevřeno; přesná parita 2.6.4 |
| 1.3.4 Plánování | 10–12 | 3/3 | technicky uzavřeno |
| 1.3.5 UI | 13–15 | 0/3 | nezahájeno |
| 1.3.6 Ekonomika | 16–18 | 0/3 | nezahájeno |
| 1.3.7 AI/učení | 19–21 | 0/3 | nezahájeno |
| 1.3.8 Diagnostika | 22–24 | 0/3 | nezahájeno |
| 1.3.9 Zálohy | 25–27 | 0/3 | nezahájeno |
| 1.3.10 Audit | 28–30 | 0/3 | nezahájeno |

## Přesný další krok
1. Načíst aktuální HEAD a ověřit CI posledního commitu. Zkontrolovat změny od tohoto předání a případný nový pokyn uživatele.
2. Vyřešit výhradu 07: získat přesný referenční ZIP Energie AI 2.6.4 FINAL OPRAVENO z uživatelských podkladů (mimo veřejný GitHub), porovnat priority, zaznamenat důkazy a rozdíly; ověřit 08–09 proti akceptaci. Pokud zdroj chybí, nezavírat výhradu a nevydávat; jiné práce jen na výslovný pokyn s uvedenou výhradou.
3. Po akceptaci bezpečnostního bloku sladit číslování dle plánu, manifest/const/frontend/CHANGELOG/checksum. Bez explicitního souhlasu žádný release.
4. Po pokynu k bloku 05 zahájit výhradně úsek 13: inventura skutečných karet a dat referenčního 2.6.4 (03_Prehled_a_plan.yaml a další); porovnat se stávajícím panel.js a API. Nepřeskakovat na 14/15. Grafy musí zobrazit celé dnes/zítra, nikoli pouze zbývající část dne; používat calendar_days a plan_history, mezery nevyplňovat nulou. Akceptační kritéria přesně z plánu.

## Rozpracované výhrady
Viz [ZNALOSTI](ZNALOSTI.md). Žádná fyzická zkouška Deye/Zappi, přesný archiv nebyl dostupný, skutečný přímý Marketplace upgrade z 1.3.0 ještě neověřen. Poslední požadavek uživatele: přepracovat blok 03 po jednotlivých úsecích. Revize 07: ochrana domácnosti při čekání auta, nový commit a CI ověřit podle HEAD. Přesný ZIP znovu nedostupný. 05 nezahájeno.

## Aktualizace předání
Po každém úseku/pozastavení přepiš aktuální stav, konkrétní commit a CI, blokery a další krok; staré záznamy ponech v kumulativním deníku plánu. Dokumentace nemá vydávat verzi. Nepřidávej vymyšlené výsledky ani soukromé podklady.

Revize 07: d0c6f49 cílená CI OK, úplná CI 48038542827 failed; opravný test ověřuje obě fáze house/run a car/run. Ověřit nový HEAD a všechny CI před 08.

Revize 07 d0e833c všechny CI success, 231 OK/36 skipped; zdrojová výhrada trvá. Úsek 08 revidován (readback i při recovery), čeká CI nového HEAD. Po úspěchu přejít na revizi 09; 05 stále nezahájen.

Revize 08 dc87cb9 všechny CI success 48039517384/48039517369/48039517333. Úsek 09 revidován: audit fault, STOP a monotonic, historická SQLite revize sale_after. Ověřit nový HEAD, všechny CI, poté zapsat výsledky a aktualizovat akceptaci 08–09; 07 zdrojová výhrada trvá.

09: db27482 cílená CI OK; doplněna oprava identity ručního prodeje při plynoucím čase. Ověřit poslední SHA; 07 ZIP výhrada trvá.
