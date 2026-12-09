# Blok 10 — závěrečná akceptace (rozpracováno)
Datum 2026-12-09; vlastník požádal o další blok. Výchozí HEAD `ba58ab42f3a96be2dfb716ca075c08d3969c5ac7`, manifest 1.4.0, vydaný tag v1.4.0 05eb1462c543b511c46c7755dcefae6d52b6abf2; porovnání tagu a větve: diverged, 32 commitů ahead. Žádné sloučení, tag ani release.
 
## Skutečně ověřená výchozí CI
- Full [48393255544](https://github.com/ales-keil/smart-energy-ai/actions/runs/48393255544): log 514 testů, 478 OK, 36 skipped, 0 chyb, 65.617 s.
- [Core 48393255469](https://github.com/ales-keil/smart-energy-ai/actions/runs/48393255469): 2026.11.0 i 2026.12.0 úspěšné; čistá instalace a přímé upgrady 1.3.0 a 1.3.10, nikoli dosud přesný vydaný tag 1.4.0.
- Storage 48393255467 a load 48393255422 success; Hassfest success v 48393255402. Katalog 48393255402 failure: log potvrzuje pouze chybějící topics a license (8/10); neměnit licenci/distribuci bez rozhodnutí vlastníka.
 
## Vzhled
Načtena závazná specifikace UI a SVG rekonstrukce. Vizuálně zkontrolovány skutečné browser snímky PC 07/08/09 v ui-navrhy: kruhové neonové toky, oddělená tepelná cesta, BMS a EQV; dva cenové grafy, NT stín i pás, baterie/auto, přímý výběr; jediný skutečný graf historie a kompaktní kontextový grid. Syntetická data, nikoli skutečné měření vlastníka. Snímky jsou jednotlivé sekce, ne úplný integrovaný screenshot; mobil a jednotná statistika vyžadují souhrnnou vizuální kontrolu. Originální PNG není v GitHubu, pouze SVG rekonstrukce a popis. Fyzická akceptace nezjištěna.
 
## Doplněný test
Rozšířit existující Core testy na přesný tag 1.4.0 v obou Core verzích. Zachovat starší scénáře. Nový scénář spustí starý kód, uloží skutečnou SQLite revizi starého schématu s NORMAL, rozložením a vzorkem, model, dokončený a čekající plán, variantu a audit; nahradí kód kandidátem a ověří zachování 76 parametrů s výslovnou migrací NORMAL→MED, nový manuální režim, původní revizi, mapování, data a model, zrušení čekajícího plánu, bezpečný SIM, idempotentní restart. Test neověřuje fyzický hardware ani Marketplace UI. Dosud neprovedeno na novém commitu, výsledek nepředjímat. Testovací workflow pouze, žádná změna runtime nebo distribuce.
 
## Další přesný krok
Ověřit CI nového SHA, případnou chybu testu/runtime analyzovat, dokončit celkovou matici FIX a R01–R19, mobilní/integrované vizuální ověření, zachování úplné zálohy a dokumentaci. Číslo další verze určí vlastník, žádné automatické vydání. TUV-NEXT-01 odložen, 15min fyzický prodej bez potvrzení neuvolňovat.
