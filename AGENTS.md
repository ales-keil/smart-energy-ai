# Smart Energy AI — předání stabilizačního vývoje 1.3.x

1. Začni [PLAN_STABILIZACE_1_3_X.md](PLAN_STABILIZACE_1_3_X.md) — jediný závazný aktuální plán, úseky 00–30, deník a další krok.
2. Načti [inventuru úložiště](docs/STABILIZACE_00_INVENTURA.md), ověř head větve stabilization-1.3.x, manifest, Actions, Releases a relevantní zdroje.
3. Vydaný tag v1.3.0 neměnit. Původní [PLAN_11_BLOKU.md](PLAN_11_BLOKU.md) je historický. Pracuj po jednom úseku, průběžně zapisuj stav do plánu na vývojové větvi; nepokračuj přes neúspěšný test, žádné vydání bez výslovného schválení.
4. Výhradně nativní Marketplace, bez migrace YAML 2.6.4. Jednorázově převést vlastní data 1.3.0 s bezpečnou zálohou. SIM/LIVE společný řadič, SIM bez fyzických příkazů. Neoslabovat recovery. Žádná soukromá data v GitHubu.
5. Aktualizuj SHA256SUMS.txt pro změněné sledované soubory. Číselné verze bez RC, dokumentační úsek verzi nezvyšuje. Rozliš statickou kontrolu, offline test, CI, skutečný HA Core a fyzické ověření.

## Historické pokyny (platí, pokud nejsou v rozporu s novým plánem)

- Distribuce: nativní vestavěný Home Assistant Marketplace z GitHubu, bez požadavku na HACS či ruční instalaci.
- Samostatná integrace na čistém HA; žádná migrace nebo funkční závislost na Energie AI 2.6.4, žádné zásahy do nasazeného balíku. 2.6.4 pouze funkční předloha; zachovat vlastní data a upgrade schémat Smart Energy AI.
- STOP / SIMULACE / PRODUKCE; fyzické zápisy pouze při splněných bezpečnostních podmínkách a výhradním řízení. Nevynechávat kontrolní mechanismy. SIM bez fyzických povelů.
- Pracuj pouze na vyžádaném bloku. Zachovej funkční části, žádné samovolné release. Nezvyšuj verzi při čistě dokumentačním commitu.
- Po každém bloku aktualizuj plán a deník: rozsah, změněné soubory, commit/PR, výsledky skutečně provedených testů, známé chyby a další krok. Udržuj CHANGELOG a technickou dokumentaci v souladu se skutečným chováním.
- Při změně souborů obsažených v SHA256SUMS.txt aktualizuj kontrolní součty v témže commitu. Pro release musí souhlasit manifest, const, frontend a CHANGELOG. CI na main ověřuje integritu, syntaxi a regresi; může publikovat nový číslovaný prerelease. Bez souhlasu neměň verzi ani nevytvářej nový tag.
- Veřejný repozitář: žádné soukromé diagnostické exporty, databáze, zálohy, klíče, hesla, tokeny ani nové osobní identifikátory. Diagnostické podklady analyzuj mimo GitHub.
- Rozliš implementaci, offline/mock test, skutečný HA Core a fyzické ověření Deye/Zappi. Bez doložených výsledků neoznačuj produkční režim za ověřený.
- Před zahájením dalšího bloku vždy nejprve zkontroluj poslední zápis v deníku a aktuální stav GitHubu.

- Od bloku 02 používat číselné verze X.Y.Z bez RC/dev přípony (první 1.2.1). Číselná verze sama o sobě neznamená stabilní nebo produkční release. Bez prokázaných výsledků nezveřejňovat produkční vydání.
