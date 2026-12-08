# Předání vývoje — čti jako první

Aktualizováno 2026-12-08. Toto je živý rozcestník, nikoli druhý plán. Rozsah a akceptace: [PLAN_STABILIZACE_1_3_X.md](../../PLAN_STABILIZACE_1_3_X.md). Pravidla: [POSTUP](POSTUP.md), [ZNALOSTI](ZNALOSTI.md), [AGENTS](../../AGENTS.md).

## Aktuální stav
- Repo `ales-keil/smart-energy-ai`, větev `stabilization-1.3.x`. Ověř aktuální HEAD, nikdy nepoužívej starý SHA jako aktuální.
- Poslední ověřený funkční commit [508c251](https://github.com/ales-keil/smart-energy-ai/commit/508c25159865a2dc07fe0f13e03ed3cbc8ccf451); [storage](https://github.com/ales-keil/smart-energy-ai/actions/runs/48046755552), [plná CI](https://github.com/ales-keil/smart-energy-ai/actions/runs/48046755583) (281 celkem, 245 OK, 36 skipped), [oba HA Core](https://github.com/ales-keil/smart-energy-ai/actions/runs/48046755788) success.
- Manifest na vývojové větvi 1.3.5 po sjednocení bloků 03–05, kontrolní CI číslovacího commitu ověř dle HEAD. Publikovaný release stále v1.3.0.
- 15/30 implementováno a funkčně otestováno (50 %). Úsek 00 mimo jmenovatel. Žádné fyzické ověření.

| Blok | Úseky | Implementováno | Akceptace |
|---|---|---:|---|
| 1.3.1 Databáze | 01–03 | 3/3 | uzavřeno |
| 1.3.2 SIM/LIVE | 04–06 | 3/3 | uzavřeno |
| 1.3.3 Bezpečnost | 07–09 | 3/3 | uzavřeno, zdrojové rozdíly doloženy |
| 1.3.4 Plánování | 10–12 | 3/3 | technicky uzavřeno |
| 1.3.5 UI | 13–15 | 3/3 | funkční CI success, ověř číslovací CI |
| 1.3.6 Ekonomika | 16–18 | 0/3 | nezahájeno |
| 1.3.7 AI/učení | 19–21 | 0/3 | nezahájeno |
| 1.3.8 Diagnostika | 22–24 | 0/3 | nezahájeno |
| 1.3.9 Zálohy | 25–27 | 0/3 | nezahájeno |
| 1.3.10 Audit | 28–30 | 0/3 | nezahájeno |

## Přesný další krok
1. Ověřit HEAD, manifest a všechny CI číslovacího commitu 1.3.5; při chybě opravit, před další prací znovu otestovat.
2. Na pokyn uživatele začít úsekem 16 (blok 06, ekonomika), podle přesných kritérií v plánu. Po každém úseku ověřit CI, zapsat výsledky a předání.
3. Zachovat bezpečnostní rozdíly vůči 2.6.4, skutečná a hypotetická data odděleně. Bez explicitního souhlasu release ani merge.

## Rozpracované výhrady
Fyzická zkouška Deye/Zappi a přímý Marketplace upgrade z 1.3.0 dosud neověřeny. Referenční archiv 2.6.4 (4) ověřen a porovnán; nezveřejněn kvůli provozním identifikátorům, [sanitizovaná reference](REFERENCE_264.md). Rozložení je společné pro administrátory instalace, se samostatnými profily PC/mobil. Mapování je read-only, změny přes HA OptionsFlow. Doklady 13–15: [grafy](../STABILIZACE_13_UI.md), [layout](../STABILIZACE_14_LAYOUT.md), [nastavení](../STABILIZACE_15_SETTINGS.md). Historie revizí a CI je v hlavním plánu.

## Aktualizace předání
Po každém úseku/pozastavení přepiš aktuální stav, konkrétní commit a CI, blokery a další krok; staré záznamy ponech v kumulativním deníku plánu. Dokumentace nemá vydávat verzi. Nepřidávej vymyšlené výsledky ani soukromé podklady.

Aktualizace: CI 1c79536 všechny success. Úsek 16 implementován, viz [ekonomika](../STABILIZACE_16_ECONOMICS.md), čeká CI aktuálního HEAD. Po úspěchu 17 (skutečná bilance a FIFO), poté 18. Manifest stále 1.3.5, bez release.

16 ab7e3cb všechny CI 48048481002/48048481100/48048481045 success. 17 implementace skutečné bilance/FIFO, [dokumentace](../STABILIZACE_17_LEDGER.md), čeká CI aktuálního HEAD. Po úspěchu 18. Historické již odstraněné dny a sloučené loty nelze zpětně rekonstruovat. Bez release.

17 f195b76 všechny CI 48049606212/48049606253/48049606187 success. 18 finanční přehled a detail, [dokumentace](../STABILIZACE_18_FINANCE_UI.md), CI aktuálního HEAD čeká. Teprve poté uzavřít blok 06 a sjednotit 1.3.6. Bez release.
