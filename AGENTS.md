# Smart Energy AI — pokyny pro pokračování vývoje

## Začni zde

1. Načti [PLAN_11_BLOKU.md](PLAN_11_BLOKU.md) — jediný závazný aktuální plán, rozhodnutí zadavatele, stav 11 bloků, inventura funkcí, deník a další krok.
2. Ověř aktuální větev, commit, manifest, [CHANGELOG.md](CHANGELOG.md), [TESTY.txt](TESTY.txt), GitHub Actions a Releases. Stav ověřuj, nepřebírej stará čísla jako nové výsledky.
3. Načti příslušné technické dokumenty a zdrojové soubory uvedené v plánu. Starší dokumenty zachycují chování RC.2 či dřívějších verzí, nejsou nadřazené aktuálnímu zadání.

## Pravidla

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
