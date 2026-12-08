# Předání vývoje — čti jako první

Aktualizováno 2026-12-08. Toto je živý rozcestník, nikoli druhý plán. Rozsah a akceptace: [PLAN_STABILIZACE_1_3_X.md](../../PLAN_STABILIZACE_1_3_X.md). Pravidla: [POSTUP](POSTUP.md), [ZNALOSTI](ZNALOSTI.md), [AGENTS](../../AGENTS.md).

## Aktuální stav
- Repo `ales-keil/smart-energy-ai`, větev `stabilization-1.3.x`. Ověř aktuální HEAD.
- Poslední ověřený funkční commit [37b11b4](https://github.com/ales-keil/smart-energy-ai/commit/37b11b40a32e2960bb28da511902b2f69cc2e5ae); [storage](https://github.com/ales-keil/smart-energy-ai/actions/runs/48057458801), [plná CI](https://github.com/ales-keil/smart-energy-ai/actions/runs/48057458697) (322 celkem, 286 OK, 36 skipped), [oba HA Core](https://github.com/ales-keil/smart-energy-ai/actions/runs/48057458857) success.
- Vývojový manifest 1.3.7; ověř číslovací CI dle HEAD. Publikované vydání v1.3.0 beze změny.
- 21/30 implementováno a funkčně otestováno (70 %), 00 mimo jmenovatel. Žádné fyzické ani fakturační ověření.

| Blok | Úseky | Implementováno | Akceptace |
|---|---|---:|---|
| 1.3.1 Databáze | 01–03 | 3/3 | uzavřeno |
| 1.3.2 SIM/LIVE | 04–06 | 3/3 | uzavřeno |
| 1.3.3 Bezpečnost | 07–09 | 3/3 | uzavřeno |
| 1.3.4 Plánování | 10–12 | 3/3 | uzavřeno |
| 1.3.5 UI | 13–15 | 3/3 | uzavřeno |
| 1.3.6 Ekonomika | 16–18 | 3/3 | uzavřeno, 7e350be CI success |
| 1.3.7 AI/učení | 19–21 | 3/3 | funkční CI success, ověř číslovací CI |
| 1.3.8 Diagnostika | 22–24 | 0/3 | nezahájeno |
| 1.3.9 Zálohy | 25–27 | 0/3 | nezahájeno |
| 1.3.10 Audit | 28–30 | 0/3 | nezahájeno |

## Přesný další krok
1. Ověřit HEAD, manifest a všechny CI 1.3.7; při chybě opravit, před další prací znovu otestovat.
2. Na pokyn uživatele začít úsekem 22 (blok 08, diagnostika): přesná kritéria v plánu, log export ZIP 24 h/7/30 dní/vše, filtrování, nouzová cesta, ruční mazání pouze diagnostiky. Dále 23 a 24 vždy po CI a doložení.
3. Žádný release/merge bez explicitního souhlasu.

## Rozpracované výhrady
Fyzický Deye/Zappi, fakturační přesnost, skutečná telefonní notifikace, dlouhodobá kalibrace předpovědi a přímý Marketplace upgrade 1.3.0 neověřeny. Bilance je odhad ze vzorků AC/DC, nikoli fakturační čítač. Staré již smazané dny a sloučené FIFO loty nejsou obnovitelné z dostupné evidence; žádný zpětný Recorder backfill novými sazbami. Učení účinnosti vyžaduje fyzicky potvrzené LIVE úseky, předpověď nepoužívá počasí. Historické modelové hodnoty bez nové evidence výslovně označeny. Růst modelu/profilů a SQLite revizí kvůli zachování historie prověřit v auditu 28; nepromazávat automaticky. Testováno jednotlivě všech 29 voleb sedmi skupin strategií (viz test, nikoli všechny kombinace). Doklady [19](../STABILIZACE_19_LEARNING.md), [20](../STABILIZACE_20_FORECAST.md), [21](../STABILIZACE_21_ADAPTIVE.md); ostatní výhrady v ZNALOSTI a starších dokladech. Historie revizí a CI v hlavním plánu.

## Aktualizace předání
Po každém úseku/pozastavení přepiš aktuální stav, konkrétní commit a CI, blokery a další krok; staré záznamy ponech v kumulativním deníku plánu. Dokumentace nemá vydávat verzi. Nepřidávej vymyšlené výsledky ani soukromé podklady.

1.3.7 závěrečná CI success. 22 implementace logů [doklad](../STABILIZACE_22_LOGS.md), ověř CI HEAD; poté 23 úložiště. Manifest 1.3.7; bez release.

- 2026-12-08 — 22 první CI 48062800216 selhala (108 testů, 3 chyby): zipfile nepovoluje současné zapisovací handly. Oprava: oddělený dočasný stream pro unknown_time, po uzavření logs přidán do ZIPu, bez změny testů. Další CI nutná; 23 zatím nezahájen.

22 fb09d6b všechny CI success (328/292 OK/36 skipped). 23 implementován [doklad](../STABILIZACE_23_STORAGE.md); ověř CI HEAD, poté 24 revize a přepočty.

23 d0bdd78 CI success (332/296 OK/36 skipped). 24 implementován [doklad](../STABILIZACE_24_REVISIONS.md), ověř CI HEAD; potom 1.3.8 po akceptaci. Mapování samostatně přes HA reload, fyzická akceptace otevřená.

- 2026-12-08 — 24 první cílená CI 48064824358 selhala (114 testů, 1 chyba): redakce tokenu náhledu skryla CAS otisk. Oprava výhradně v návratové hodnotě preview, obecná redakce auditu zachována. Test nezměněn; čeká opakování CI.
