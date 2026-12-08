# Smart Energy AI — závazný vstup pro každý nový chat a vývojáře

**Nezačínej pracovat z paměti chatu ani z historického plánu.** GitHub je trvalý zdroj projektových znalostí a důkazů. Aktivní vývoj probíhá na `stabilization-1.3.x`; `main` je vydaný základ a rozcestník. Před jakoukoli změnou ověř skutečnou větev, HEAD, manifest a stav CI.

## Povinné načtení v tomto pořadí
1. [PŘEDÁNÍ — aktuální stav a další krok](https://github.com/ales-keil/smart-energy-ai/blob/stabilization-1.3.x/docs/vyvoj/PREDANI.md).
2. [Závazný plán 00–30 a kumulativní deník](https://github.com/ales-keil/smart-energy-ai/blob/stabilization-1.3.x/PLAN_STABILIZACE_1_3_X.md).
3. [Pracovní postup a akceptační brány](https://github.com/ales-keil/smart-energy-ai/blob/stabilization-1.3.x/docs/vyvoj/POSTUP.md).
4. [Technická znalostní báze a registr otevřených zjištění](https://github.com/ales-keil/smart-energy-ai/blob/stabilization-1.3.x/docs/vyvoj/ZNALOSTI.md).
5. Relevantní zdroje, testy a technická dokumentace odkazované v předání; [Actions](https://github.com/ales-keil/smart-energy-ai/actions), [Releases](https://github.com/ales-keil/smart-energy-ai/releases).

Po každém požadavku, rozhodnutí, opravě, testu i přerušení zaznamenej na vývojové větvi výsledek, stav a přesný další krok. Pokud uživatel požádá o poznámku bez implementace, aktualizuj jen zadání/znalostní bázi. Při chybě zápisu nebo chybějícím přístupu to výslovně uveď; nepředstírej dokončení. Předání musí stačit k pokračování bez opakovaného vysvětlování uživatelem.

**Nepřeskakuj úseky a nezkracuj akceptaci.** Zelené CI je nutné, ne samo o sobě dostačující. Každý požadavek musí mít doloženou implementaci a test nebo explicitní výhradu. Žádné automatické vydání, změna tagu ani sloučení do main. Soukromá data do veřejného repozitáře nepatří.

## Dosavadní závazná pravidla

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
- Při změně souborů obsažených v SHA256SUMS.txt aktualizuj kontrolní součty v témže commitu. Pro release musí souhlasit manifest, const, frontend a CHANGELOG. CI nepublikuje automaticky; ruční publish-sim.yml pouze na přesném main SHA, s výslovným souhlasem a úspěchem offline/Core/Hassfest/load. Bez souhlasu neměň verzi ani nevytvářej nový tag.
- Veřejný repozitář: žádné soukromé diagnostické exporty, databáze, zálohy, klíče, hesla, tokeny ani nové osobní identifikátory. Diagnostické podklady analyzuj mimo GitHub.
- Rozliš implementaci, offline/mock test, skutečný HA Core a fyzické ověření Deye/Zappi. Bez doložených výsledků neoznačuj produkční režim za ověřený.
- Před zahájením dalšího bloku vždy nejprve zkontroluj poslední zápis v deníku a aktuální stav GitHubu.

- Od bloku 02 používat číselné verze X.Y.Z bez RC/dev přípony (první 1.2.1). Číselná verze sama o sobě neznamená stabilní nebo produkční release. Bez prokázaných výsledků nezveřejňovat produkční vydání.
