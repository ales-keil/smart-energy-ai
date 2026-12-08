# Předání vývoje — čti jako první

Aktualizováno 2026-12-08. Toto je živý rozcestník, nikoli druhý plán. Rozsah a akceptace: [PLAN_STABILIZACE_1_3_X.md](../../PLAN_STABILIZACE_1_3_X.md). Pravidla: [POSTUP](POSTUP.md), [ZNALOSTI](ZNALOSTI.md), [AGENTS](../../AGENTS.md).

## Aktuální stav
- Repo `ales-keil/smart-energy-ai`, větev `stabilization-1.3.x`. Ověř aktuální HEAD.
- Poslední ověřený funkční commit [a47f35c](https://github.com/ales-keil/smart-energy-ai/commit/a47f35cb646e5686441dfad3e98ee687d0a3539a); [storage](https://github.com/ales-keil/smart-energy-ai/actions/runs/48065064672), [plná CI](https://github.com/ales-keil/smart-energy-ai/actions/runs/48065064459) (336 celkem, 300 OK, 36 skipped), [oba HA Core](https://github.com/ales-keil/smart-energy-ai/actions/runs/48065064492) success.
- Vývojový manifest 1.3.8; ověř číslovací CI dle HEAD. Publikované vydání v1.3.0 beze změny.
- 24/30 implementováno a funkčně otestováno (80 %), 00 mimo jmenovatel. Žádné fyzické ani fakturační ověření.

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
| 1.3.9 Zálohy | 25–27 | 0/3 přijato | 25 implementační pokus, čeká CI |
| 1.3.10 Audit | 28–30 | 0/3 | nezahájeno |

## Přesný další krok
1. HEAD 8910168 před úsekem 25: CI 48066372162/48066372104/48066372173 success; manifest/const/frontend 1.3.8, tag v1.3.0 beze změny.
2. Úsek 25: ověř přesný aktuální HEAD a nové CI, porovnej každý požadavek s testy, doplň případné chybějící důkazy. WAL snapshot, revize/model/logy, kontrola místa a integrity implementovány, ale zatím nepřijaty. Lokální klon nedostupný. Teprve poté 26 a 27.
3. Žádný release/merge bez explicitního souhlasu.

## Rozpracované výhrady
Fyzický Deye/Zappi, fakturační přesnost, skutečná telefonní notifikace, dlouhodobá kalibrace předpovědi a přímý Marketplace upgrade 1.3.0 neověřeny. Bilance je odhad ze vzorků AC/DC, nikoli fakturační čítač. Staré již smazané dny a sloučené FIFO loty nejsou obnovitelné z dostupné evidence; žádný zpětný Recorder backfill novými sazbami. Učení účinnosti vyžaduje fyzicky potvrzené LIVE úseky, předpověď nepoužívá počasí. Historické modelové hodnoty bez nové evidence výslovně označeny. Růst modelu/profilů a SQLite revizí kvůli zachování historie prověřit v auditu 28; nepromazávat automaticky. Testováno jednotlivě všech 29 voleb sedmi skupin strategií (viz test, nikoli všechny kombinace). Doklady [19](../STABILIZACE_19_LEARNING.md), [20](../STABILIZACE_20_FORECAST.md), [21](../STABILIZACE_21_ADAPTIVE.md); ostatní výhrady v ZNALOSTI a starších dokladech. Historie revizí a CI v hlavním plánu.

Diagnostika: [22](../STABILIZACE_22_LOGS.md), [23](../STABILIZACE_23_STORAGE.md), [24](../STABILIZACE_24_REVISIONS.md). Dlouhodobý růst a reálný výkon hledání/exportů dosud neměřen; odhad se tvoří jen ze skutečných snímků. Změněné mapování se obnovuje zvlášť přes HA config entry a reload; nelze je atomicky spojit s jinými skupinami. Reálný mapping reload a fyzický hardware neověřeny. Interaktivní log hledání je omezené; kompletní staré neprůhledné záznamy v plném ZIPu.

## Aktualizace předání
Po každém úseku/pozastavení přepiš aktuální stav, konkrétní commit a CI, blokery a další krok; staré záznamy ponech v kumulativním deníku plánu. Dokumentace nemá vydávat verzi. Nepřidávej vymyšlené výsledky ani soukromé podklady.

- 25 první commit 49f548a: CI 48069471538 (119/119), 48069471431 (342/306 OK/36 skipped), 48069471427 oba Core success. Následná revize doplňuje samostatný modelový export (zámky, validace před publikací), zámek rotace při odhadu velikosti a testy zámků/timeoutu; ověř novou CI.
