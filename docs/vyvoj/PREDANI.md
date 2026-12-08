# Předání vývoje — čti jako první

Aktualizováno 2026-12-08. Toto je živý rozcestník, nikoli druhý plán. Rozsah a akceptace: [PLAN_STABILIZACE_1_3_X.md](../../PLAN_STABILIZACE_1_3_X.md). Pravidla: [POSTUP](POSTUP.md), [ZNALOSTI](ZNALOSTI.md), [AGENTS](../../AGENTS.md).

## Aktuální stav
- Repo `ales-keil/smart-energy-ai`, větev `stabilization-1.3.x`. Ověř aktuální HEAD.
- Poslední ověřený funkční commit [68b25e9](https://github.com/ales-keil/smart-energy-ai/commit/68b25e929d4e87d9544984918d4b9cc733429a86); aktuální funkční revize [68b25e9](https://github.com/ales-keil/smart-energy-ai/commit/68b25e929d4e87d9544984918d4b9cc733429a86): 48070219260 success, 48070219243 success, 48070219281 success (344 celkem / 308 OK / 36 skipped / 0 failed); cílené 121/121. [Doklad 25](../STABILIZACE_25_BACKUP.md).
- Vývojový manifest 1.3.8; číslovací CI 8910168 všechny success. Publikované vydání v1.3.0 beze změny.
- 27/30 implementováno (90 %), 26/30 technicky přijato (86,7 %), 00 mimo jmenovatel. Žádné fyzické ani fakturační ověření.

| Blok | Úseky | Implementováno | Akceptace |
|---|---|---:|---|
| 1.3.1 Databáze | 01–03 | 3/3 | uzavřeno |
| 1.3.2 SIM/LIVE | 04–06 | 3/3 | uzavřeno |
| 1.3.3 Bezpečnost | 07–09 | 3/3 | uzavřeno |
| 1.3.4 Plánování | 10–12 | 3/3 | uzavřeno |
| 1.3.5 UI | 13–15 | 3/3 | uzavřeno |
| 1.3.6 Ekonomika | 16–18 | 3/3 | uzavřeno, 7e350be CI success |
| 1.3.7 AI/učení | 19–21 | 3/3 | uzavřeno, 124fccb CI success |
| 1.3.8 Diagnostika | 22–24 | 3/3 | funkční i číslovací CI success |
| 1.3.9 Zálohy | 25–27 | 3/3 | 25–26 přijato, 27 čeká CI |
| 1.3.10 Audit | 28–30 | 0/3 | nezahájeno |

## Přesný další krok
1. HEAD 8910168 před úsekem 25: CI 48066372162/48066372104/48066372173 success; manifest/const/frontend 1.3.8, tag v1.3.0 beze změny.
2. 26 přijato cd2a94b: CI 48072380835/48072380862/48072380864 success. Ověřit HEAD úseku 27 a všechny CI, zejména oba skutečné Core testy s vydaným v1.3.0; při chybě opravit, po akceptaci sjednotit 1.3.9 a znovu ověřit CI. Bez release.
3. Žádný release/merge bez explicitního souhlasu.

## Rozpracované výhrady
Fyzický Deye/Zappi, fakturační přesnost, skutečná telefonní notifikace, dlouhodobá kalibrace předpovědi a přímý Marketplace upgrade 1.3.0 neověřeny. Bilance je odhad ze vzorků AC/DC, nikoli fakturační čítač. Staré již smazané dny a sloučené FIFO loty nejsou obnovitelné z dostupné evidence; žádný zpětný Recorder backfill novými sazbami. Učení účinnosti vyžaduje fyzicky potvrzené LIVE úseky, předpověď nepoužívá počasí. Historické modelové hodnoty bez nové evidence výslovně označeny. Růst modelu/profilů a SQLite revizí kvůli zachování historie prověřit v auditu 28; nepromazávat automaticky. Testováno jednotlivě všech 29 voleb sedmi skupin strategií (viz test, nikoli všechny kombinace). Doklady [19](../STABILIZACE_19_LEARNING.md), [20](../STABILIZACE_20_FORECAST.md), [21](../STABILIZACE_21_ADAPTIVE.md); ostatní výhrady v ZNALOSTI a starších dokladech. Historie revizí a CI v hlavním plánu.

Diagnostika: [22](../STABILIZACE_22_LOGS.md), [23](../STABILIZACE_23_STORAGE.md), [24](../STABILIZACE_24_REVISIONS.md). Dlouhodobý růst a reálný výkon hledání/exportů dosud neměřen; odhad se tvoří jen ze skutečných snímků. Změněné mapování se obnovuje zvlášť přes HA config entry a reload; nelze je atomicky spojit s jinými skupinami. Reálný mapping reload a fyzický hardware neověřeny. Interaktivní log hledání je omezené; kompletní staré neprůhledné záznamy v plném ZIPu.

## Aktualizace předání
Po každém úseku/pozastavení přepiš aktuální stav, konkrétní commit a CI, blokery a další krok; staré záznamy ponech v kumulativním deníku plánu. Dokumentace nemá vydávat verzi. Nepřidávej vymyšlené výsledky ani soukromé podklady.

- 25 první commit 49f548a: CI 48069471538 (119/119), 48069471431 (342/306 OK/36 skipped), 48069471427 oba Core success. Následná revize doplňuje samostatný modelový export (zámky, validace před publikací), zámek rotace při odhadu velikosti a testy zámků/timeoutu; ověř novou CI.

- Úsek 25: [doklad](../STABILIZACE_25_BACKUP.md), revize 68b25e9, 48070219260 success, 48070219243 success, 48070219281 success (344 celkem / 308 OK / 36 skipped / 0 failed). WAL copy timeout 120 s, rezerva 512 MiB je odhad, nikoli rezervace. Fyzické ověření, velkoobjemová zátěž a pád restore zůstávají otevřené. Lokální klon nebyl dostupný, testy přes GitHub Actions.

- 26 implementace: obnovuje konfiguraci/model atomicky a zachová kumulativní historii, validuje zálohu proti SQLite, chrání fyzický journal, kontroluje checkpoint/audit před odstraněním markeru; testy rollback/restart a model. Ověřit aktuální CI a případně opravit před 27; 25 dokumentační CI success. 26 dosud nepřijato.

- 26 doplňující revize: vadný rollback marker už nezablokuje konstrukci fyzického řadiče; STOP + maintenance_fault, snapshot zachován, aktivace zakázána. FIFO evidence zachována, neznámý interval oddělí aktivní nákladový základ. Testy skutečného rollback přes Live audit a marker. Čeká CI.

- 26 doklad [STABILIZACE_26_RESTORE](../STABILIZACE_26_RESTORE.md), cd2a94b 126/126 a 349/313 OK/36 skipped, oba Core success. 27 [STABILIZACE_27_UPGRADE](../STABILIZACE_27_UPGRADE.md) implementace čeká nové CI; testuje skutečný tag v1.3.0, nikoli pouze přepis schématu. Přímé Marketplace UI, fyzický hardware neověřeny.
