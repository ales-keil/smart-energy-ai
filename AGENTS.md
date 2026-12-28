# Smart Energy AI — závazný vstup pro každý nový chat a vývojáře

## REQ-1411-RELEASE-20261228 · blok 08/08 · 28. 12. 2026

Vlastník výslovně schválil závěrečný blok a publikaci Smart Energy AI 1.4.11 jako standardní Latest. [Plán](docs/vyvoj/PLAN_SOUBEH_PREDEHREV_20261222.md) a [předání](docs/vyvoj/PREDANI.md) rozlišují výsledky CI a fyzické ověření.

## REQ-1410-NT-20261221 · vydání 1.4.10

Vlastník schválil opravu po návratu časů Deye na původní hodnoty, omezené opakování, potvrzení nabíjení a upozornění. Standardní Latest přímo po technických kontrolách včetně přechodu z 1.4.9. Fyzickou akceptaci ověřit v dalším NT.

## REQ-149-NT-20261221 · vydání 1.4.9

Vlastník schválil souběh řízený v A i W, návrat původního proudu a výkonu podle právě platného plánu, potvrzení měřením a diagnostiku. Standardní Latest přímo po technických kontrolách včetně přechodu z 1.4.8. Fyzická akceptace vyžaduje nové měření na místě.

## REQ-148-RELEASE-20261221 · vydání 1.4.8

Vlastník výslovně schválil standardní vydání 1.4.8 jako Latest v rozsahu dokončených REQ-LIVE-20261220, REQ-ZAPPI-STOP-20261220 a kontroly REQ-NOC-20261221. Bez změny logiky mimo připravené opravy. Ověřit přímý přechod z 1.4.7 a technické brány přesného main, následně shodu tagu a Latest. Fyzická akceptace zůstává otevřená.

## REQ-PANEL-20261220 · vydání 1.4.7

Vlastník výslovně schválil standardní vydání 1.4.7 jako Latest v rozsahu [napojení, panelu a bojlerů](docs/vyvoj/NASTAVENI_20261220.md). Ověřit přímý přechod z 1.4.6, kontroly na přesném main a po publikaci shodu tagu i Latest. Fyzické ověření zůstává otevřené.

## REQ-HDO-146-20261220 – pokyn vlastníka

Obecné upozornění na telefon při výpadku HDO platí i ve STOP a bez zapnutého režimu. Nemění řízení. Zachovat pravidla REQ-PARITY-MODES-20261220. Vlastník schválil přímé vydání 1.4.6 jako standardní Latest po technických kontrolách.

## REQ-PARITY-MODES-20261220 – aktuální pokyn vlastníka

Chování Auto NT, ručního nabíjení a ručního prodeje srovnat s funkční předlohou. Žádné svévolné podmínky nebo nové ovladače. Pouze režim podmíněný HDO nesmí spustit úkon bez potvrzeného potřebného HDO; při návratu dat automaticky pokračuje bez centrálního STOP. Ruční časový plán nabíjí i ve VT či při neznámém HDO, pouze upozorní na telefon. Zappi: do tří pokusů po 180 s / celkem 540 s, krátký výpadek dat auta 90 s, rozpor za běhu 180 s; při nepotvrzeném Stopped neobnovit Deye, další explicitní STOP obnoví pokusy. Stop pouze dotčeného úkonu, oznámit chybu přes existující službu telefonu a zachovat volbu Zapnuto. Globální STOP zůstává pro explicitní STOP a skutečnou nezajištěnou společnou obnovu/vlastnictví/úložiště. Ruční prodej: Low SOC jako nastavení registru, koncové SOC/cena/délka/časové okno jsou nezávislé volitelné stop podmínky, výkon po prodeji dle nastavení v rámci již schváleného smluvního limitu 4,6 kW. Nevracet původní balík ani simulaci, neměnit uložené volby. Dokumentace: [audit a opravy](docs/vyvoj/AUDIT_AUTO_NT_RUCNI_20261220.md). Bez pokynu nevydávat release.

## REQ-NT-06-RELEASE-20261220 – aktuální pokyn vlastníka

Vlastník výslovně schválil dokončení šestého bloku a standardní Latest 1.4.5. Platí [aktuální plán NT](docs/vyvoj/PLAN_STABILIZACE_NT_20261219.md). Žádný starý řídicí balík, jeho pomocník, rozhodovací veto ani režim simulace v aktivním provozu. Zachovat skutečná fyzická omezení, trvalou zálohu, historii a instalované identifikátory. Historické pokyny níže neplatí pro aktuální řízení. Publikaci ověřit na přesném main SHA, bez dalších podmínek mimo stávající technické kontroly.

## REQ-PROD-RESTART-20261220 – aktuální rozhodnutí vlastníka

Restart HA zachovává poslední zvolený režim Zapnuto/STOP. Zapnuté řízení naváže automaticky po potřebné obnově a dostupnosti vstupů; bez ručního potvrzení. Explicitní STOP a zastavení následkem skutečné chyby se nesmějí samovolně aktivovat. Tento požadavek má přednost před dřívějšími zmínkami o povinném STOP po restartu. Žádné vydání bez pokynu.

## REQ-144-RELEASE • 18. 12. 2026
Vlastník výslovně schválil vydání 1.4.4 jako standardní Latest po dokončení 6/6 bloků. Toto schválení nahrazuje předchozí čekání na pokyn. Rozsah zahrnuje verzi, identifikátory panelu a cache, testy a dokumentaci. Použít stávající jednorázový postup po technických kontrolách přesného main commitu. Stav ověřit v [Releases/latest](https://github.com/ales-keil/smart-energy-ai/releases/latest). Fyzický LIVE, reálný upload a přehrání provozního incidentu zůstávají neověřené.

## Nejnovější plán dalšího vydání — 2026-12-18
Vlastník požaduje pevný denní přepočet, zachování vlastního plánu, věrné grafy a zjednodušení nastavení bez duplicit. [PLAN_OPRAV_PO_1_4_3.md](docs/vyvoj/PLAN_OPRAV_PO_1_4_3.md) je nejnovější plán (pracovní 1.4.4, 6/6), který má přednost před dřívějšími návrhy času přepočtu. Přečti spolu s registrem, předáním, auditem 14:30 a požadavkem na ruční GitHub diagnostiku. Rozsah výslovně schválen 2026-12-18: všechny body přehledu 1–13 kromě bodu 5 (SP05; zvláštní řešení změn již zveřejněných cen). Zachovat stávající cenové a bezpečnostní ochrany. Všech šest bloků je implementováno. Výsledky viz předání REQ-144-06. Číslování a vydání vyžaduje samostatný výslovný pokyn vlastníka. Po získání reportu ověřit skutečný průběh ve 14:30.

## Nejnovější opravný plán po 1.4.2 — 2026-12-11
[PLAN_OPRAV_PO_1_4_2.md](docs/vyvoj/PLAN_OPRAV_PO_1_4_2.md) je nejnovější návrh oprav a akceptace, vyžádaný vlastníkem. Před pokračováním načíst spolu s PREDANI, registrem a původním obrázkem z 3(2).pdf str. 15. 0/8, zatím pouze plán; zahájit blok jen na výslovný pokyn. Starší plány jsou historie; zachovat dohodnuté funkce a odklady. Bez nových funkcí a bez release.

**Nezačínej pracovat z paměti chatu ani z historického plánu.** GitHub je trvalý zdroj projektových znalostí a důkazů. Aktivní vývoj probíhá na `stabilization-1.3.x`; `main` je vydaný základ a rozcestník. Před jakoukoli změnou ověř skutečnou větev, HEAD, manifest a stav CI.

## Závazné pravidlo vlastníka (2026-12-08) — rozsah zadání a publikace

- Implementovat výhradně výslovně požadované změny. Funkční mechanismy, rozložení, chování a způsob distribuce zachovat; žádná samovolná vylepšení, reorganizace ani dodatečné podmínky vydání. Nápad mimo zadání nejprve předložit vlastníkovi a realizovat teprve po schválení.
- Příkaz „vydej“ znamená standardní číselný GitHub release (Latest, nikoli prerelease ani draft), dostupný běžnou aktualizací nativního Marketplace bez ruční instalace, meziverzí či zvláštních přepínačů. Neměnit způsob publikace bez předchozího souhlasu. Nezaměňovat distribuční status s doloženým ověřením LIVE; bezpečnostní podmínky samotné integrace zachovat.
- Před zahájením vydání ověřit, že dostupné nástroje skutečně umožní publikaci. Nezavádět nový postup, který přesouvá práci na vlastníka. Ověřit výsledný release přímo přes GitHub; dokud není skutečně dostupný, nehlásit vydání jako hotové. Zachovat existující tagy a výsledky testů. Nové dodatečné kontroly či změny publikačního mechanismu vyžadují souhlas vlastníka.
- Tato aktuální pravidla mají přednost před staršími pokyny o povinném SIM prerelease a ručním spouštění publish-sim.yml. Bez výslovného souhlasu žádné vydání ani merge. Tento zápis je pouze dokumentace, není schválením dalších změn kódu či workflow.

## Evidence zadání a vizuálních návrhů — závazné pravidlo vlastníka 2026-12-09

- Před zahájením jakéhokoli nového chatu nebo bloku nejprve načti [ZAVAZNE_POZADAVKY.md](docs/vyvoj/ZAVAZNE_POZADAVKY.md), včetně otevřených oprav a odkazů na vizuální návrhy. Poté pokračuj předáním, aktuálním plánem a důkazy. Nejnovější výslovné rozhodnutí vlastníka má přednost před staršími návrhy.
- Každé nové zadání, připomínku, změnu rozhodnutí a schválení zaznamenej na GitHubu hned v daném kroku, i když jde jen o poznámku bez implementace. Uveď ID, datum, zdroj, přesné funkční chování, výchozí hodnoty/limity, vztah ke staršímu zadání, stav, konkrétní akceptační scénáře a odkazy na kód, testy, commit/CI a případné fyzické ověření.
- Vizuální návrhy ukládej jako samostatný obrázek nebo SVG (ideálně též editovatelný zdroj) do docs/vyvoj/ui-navrhy/ a propojuj s ID požadavku. U interaktivních ukázek zachovej všechny stavy a popis chování. Rozliš původní screenshot, rekonstrukci, ilustrační čísla, schválený návrh a reálnou implementaci. Nezveřejňuj citlivé údaje ani soukromé odkazy na chaty.
- Po každém bloku zkontroluj shodu zadání, skutečného UI, backendu, testů a dokumentace; rozliš „evidováno“, „implementováno“, „technicky ověřeno“, „ověřeno vlastníkem na hardware“, „odloženo“. Neoznačuj opravu za hotovou pouze proto, že prošla CI. Před vydáním zkontroluj otevřené vady a explicitní rozsah schválený vlastníkem. Před přerušením ulož stav, přesný další krok a vizuální artefakty; ověř, že zápis na GitHubu skutečně existuje.
- Historické PDF exporty a soukromé konverzace sanitizuj před zápisem do veřejného repo. Pokud nelze zachovat originální soubor nebo interaktivní návrh, zaznamenej omezení; nepředstírej úplný archiv. Žádná změna runtime/release pouhým dokumentačním zápisem.

## Nejnovější souhrn po vydání 1.4.1 — 2026-12-10
[PLAN_DALSIHO_RELEASE.md](docs/vyvoj/PLAN_DALSIHO_RELEASE.md) je konsolidovaný rozsah dalšího vydání podle posledních rozhodnutí vlastníka. Před pokračováním povinně načíst spolu s [registrem po 1.4.1](docs/vyvoj/POZADAVKY_PO_1_4_1.md), PREDANI a schváleným obrázkem. Má přednost před rozpornými staršími návrhy. Čeká na diagnostiku a výslovný implementační pokyn; číslo 1.4.2 pouze pracovní. Zvláštní priorita: skutečně viditelná miniatura MB EQV jako na schválené předloze. Bez dalších nevyžádaných funkcí.

## Aktuální schválený plán po 1.4.0 — 2026-12-09 (má přednost před historickými plány)
Po načtení registru a předání je jediným aktivním realizačním plánem [PLAN_OPRAV_PO_1_4_0.md](docs/vyvoj/PLAN_OPRAV_PO_1_4_0.md), 10 bloků / 11 FIX. Povinně načíst [UI_SCHVALENO_2026_12_09.md](docs/vyvoj/UI_SCHVALENO_2026_12_09.md) a jeho grafickou referenci; finální výslovné korekce vlastníka mají přednost. Stav a další krok ber z nejnovějšího deníku a předání, nikoliv z uzavřeného 1.3.x nebo N14-01..24. Zahájit pouze vyžádaný blok, aktualizovat dokumentaci, ověřit funkční UI, backend a testy. Při dokumentačním commitu žádná změna verze, release ani merge.

## Povinné načtení v tomto pořadí (starší podklady; aktuální plán výše)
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
