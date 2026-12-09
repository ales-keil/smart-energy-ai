# N14-14 — dialog plánování

- 2026-12-09 — N14-13 funkční c0a7107994d5f42bea4591a15b17d45b922baf0a: full 48263222030 success, 414/378 OK/36 skipped, všech 6 nových testů OK; Core 48263222013 obě verze success, storage 48263221980, load 48263222043 success; Marketplace 48263222014 hassfest success/katalog failure pouze license/topics dle logu. N14-13 technicky přijat s výhradami. N14-14 implementován: obě stávající tlačítka ručního přepočtu otevírají jeden dialog SIM/LIVE, count 1–10/default 5 (posuvník + přesné číslo), generování/přegenerování s ID předchozího auditu, karty, jeden graf Dnes/Zítra s výslovnými daty kandidáta a samostatnou volbou čtvrthodiny, reference mimo N; SOC jako odhad pouze v koncích oken. Výběr bez výpočtu či zápisu; neshodné snapshoty ekonomicky nesměšovat. Zrušení žádá cancel, pozdní odpověď ignorována, STOP přístupný i v modálním okně. Starý čistý náhled, automatické přepočty a hlavní grafy zachovány. Uložit zatím záměrně neaktivní do N14-15, žádný skrytý fallback na starý přepočet. Browser regrese původního toku upravena pouze podle výslovně schváleného nového chování a nové testy dialogu (PC/mobil, DST, chybějící zítřek, výběr, přegenerování, zrušení). CI N14-14 čeká; 14/24 implementováno, 13/24 přijato, 5/10 bloků uzavřeno. Další N14-15 až po CI. Bez release/merge/verze.

## Akceptace

- PC/mobil, existující graf s výslovnými daty a společnou cenovou osou, DST 100/96, chybějící ceny explicitně. Reference oddělená od N; modelové metriky a SOC konců oken, ne fakturační zisk. Žádné mutace this.d/this.live při výběru. Zrušení nepřijme pozdní odpověď a odešle cancel, STOP dostupný v dialogu. Výsledek UI není fyzická akceptace.
- Aktuální vývojový stav bez možnosti uložení; N14-15 provede bezpečné serverové uložení konkrétního ID a aktivuje tlačítko. Do té doby nevydávat.

N14-14 funkční SHA d5b68419cd99d4f0d05ae19058583a12ad06a0cf: full/Core/storage/load success; technicky přijato. N14-15 aktivuje Uložit přes bezpečné serverové ověření.
