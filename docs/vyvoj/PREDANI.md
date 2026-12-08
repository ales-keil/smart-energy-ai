# Předání vývoje — čti jako první

Aktualizováno 2026-12-08. Toto je živý rozcestník, nikoli druhý plán. Rozsah a akceptace: [PLAN_STABILIZACE_1_3_X.md](../../PLAN_STABILIZACE_1_3_X.md). Pravidla: [POSTUP](POSTUP.md), [ZNALOSTI](ZNALOSTI.md), [AGENTS](../../AGENTS.md).

## Aktuální stav
- Repo `ales-keil/smart-energy-ai`, větev `stabilization-1.3.x`. Ověř aktuální HEAD.
- Poslední ověřený funkční commit [599e708](https://github.com/ales-keil/smart-energy-ai/commit/599e7086990f3784d062cda12212eb61a81b0f72); [storage](https://github.com/ales-keil/smart-energy-ai/actions/runs/48050448339), [plná CI](https://github.com/ales-keil/smart-energy-ai/actions/runs/48050448282) (299 celkem, 263 OK, 36 skipped), [oba HA Core](https://github.com/ales-keil/smart-energy-ai/actions/runs/48050448259) success.
- Vývojový manifest 1.3.6; ověř číslovací CI dle HEAD. Publikované vydání v1.3.0 beze změny.
- 18/30 implementováno a funkčně otestováno (60 %), 00 mimo jmenovatel. Žádné fyzické ani fakturační ověření.

| Blok | Úseky | Implementováno | Akceptace |
|---|---|---:|---|
| 1.3.1 Databáze | 01–03 | 3/3 | uzavřeno |
| 1.3.2 SIM/LIVE | 04–06 | 3/3 | uzavřeno |
| 1.3.3 Bezpečnost | 07–09 | 3/3 | uzavřeno |
| 1.3.4 Plánování | 10–12 | 3/3 | uzavřeno |
| 1.3.5 UI | 13–15 | 3/3 | uzavřeno, 1c79536 CI success |
| 1.3.6 Ekonomika | 16–18 | 3/3 | funkční CI success, ověř číslovací CI |
| 1.3.7 AI/učení | 19–21 | 0/3 | nezahájeno |
| 1.3.8 Diagnostika | 22–24 | 0/3 | nezahájeno |
| 1.3.9 Zálohy | 25–27 | 0/3 | nezahájeno |
| 1.3.10 Audit | 28–30 | 0/3 | nezahájeno |

## Přesný další krok
1. Ověřit HEAD, manifest a všechny CI 1.3.6; při chybě opravit, před další prací znovu otestovat.
2. Na pokyn uživatele začít úsekem 19 (blok 07, AI/učení), přesná kritéria v plánu: kapacita/BMS/teplota/účinnost a kvalita skutečných vzorků, bez falešných SIM dat. Po každém úseku ověřit CI a aktualizovat deník.
3. Žádný release/merge bez explicitního souhlasu.

## Rozpracované výhrady
Fyzický Deye/Zappi, fakturační přesnost bilance a přímý Marketplace upgrade 1.3.0 neověřeny. Bilance je odhad ze vzorků AC/DC, nikoli fakturační čítač. Staré již smazané dny a sloučené FIFO loty nejsou obnovitelné z dostupné evidence; žádný zpětný Recorder backfill novými sazbami. Referenční ZIP (4) skutečně otevřen, nezveřejněn; zdrojové rozdíly doloženy [16](../STABILIZACE_16_ECONOMICS.md), [17](../STABILIZACE_17_LEDGER.md), [18](../STABILIZACE_18_FINANCE_UI.md). Ostatní dřívější výhrady v ZNALOSTI. Historické důkazy a CI v hlavním plánu.

## Aktualizace předání
Po každém úseku/pozastavení přepiš aktuální stav, konkrétní commit a CI, blokery a další krok; staré záznamy ponech v kumulativním deníku plánu. Dokumentace nemá vydávat verzi. Nepřidávej vymyšlené výsledky ani soukromé podklady.

1.3.6 závěrečná CI 7e350be success (48051075798/48051075698/48051075877). 19 implementován, viz [učení](../STABILIZACE_19_LEARNING.md), ověř CI HEAD. Poté 20 historie/předpovědi. Manifest 1.3.6, bez release.

19 94acf17 všechny CI success (305/269 OK/36 skipped). 20 implementace predikce/historie, [doklad](../STABILIZACE_20_FORECAST.md). CI aktuálního HEAD čeká, poté 21 strategie a UI. Bez release.

20 1518644 všechny CI success (312/276 OK/36 skipped). 21 implementace strategie/adaptivita/odchylky/model UI, [doklad](../STABILIZACE_21_ADAPTIVE.md), CI HEAD čeká. Po úspěchu sjednotit 1.3.7, bez release.
