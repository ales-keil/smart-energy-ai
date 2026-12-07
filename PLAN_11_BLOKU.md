# Smart Energy AI — závazný plán 11 bloků a předání vývoje

Aktualizace: 2026-12-07. Stav: plánování, bez zásahu do funkčního kódu a bez nového release.
Repozitář: ales-keil/smart-energy-ai, větev main. Výchozí manifest ověřen: 1.2.0-rc.2, doména energie_ai_sim.
Tento dokument má přednost před staršími plány vývoje tam, kde se požadavky změnily. Historické dokumenty zůstávají zachovány.

## Závazné rozhodnutí zadavatele

- Distribuční kanál je výhradně vestavěný Home Assistant Marketplace (Nastavení → Marketplace, od HA 2026.11), nikoli samostatná integrace HACS. Ověřit instalaci z GitHub repozitáře, vydání, aktualizaci a požadavky podle [oficiální příručky Marketplace](https://contributors.home-assistant.io/marketplace/guides/integrations/). Zachovat kompatibilní metadata, včetně hacs.json, pokud je Marketplace vyžaduje; název souboru sám o sobě neznamená závislost na HACS.

- Samostatná nativní integrace instalovatelná přes nativní Home Assistant Marketplace na čistý HA; žádné ruční kopírování YAML, helpers, dashboardů ani nutnost instalovat meziverze.
- Nasazený balík Energie AI 2.6.4 zůstává samostatný; slouží pouze jako funkční předloha. Odstranit jednorázový import/migraci jeho konfigurace, historie, modelu a závislost na jeho pomocných entitách. Nepřepisovat ani nemazat jeho soubory a automatizace. Zachovat potřebnou kompatibilitu při aktualizaci samotné integrace Smart Energy AI a její vlastní data.
- Tři režimy STOP, SIMULACE, PRODUKCE; SIM nikdy neposílá fyzické povely, při neúplné konfiguraci zakázat produkční řízení, při souběhu se starým či jiným řadičem nesmí docházet ke konfliktu. Produkce až po ověření a explicitním povolení.
- Současné datové umístění /config/energie_ai_sim_data zatím neměnit, reorganizace úložiště a rozsáhlý redesign logovací architektury odloženy. Rozšíření obsahu diagnostiky a kumulace dat jsou požadovány.
- Detailní vývojová diagnostika všech relevantních vstupů, rozhodnutí, odmítnutých akcí, změn, chyb, příkazů a readbacku. Žádné automatické mazání diagnostických dat během vývoje; případná rotace pouze archivuje, bez ztráty. Upozorňovat na místo na disku, řešit chybu zápisu bezpečně; nelogovat tajné údaje. Ruční mazání diagnostiky s potvrzením, oddělit od modelu, nastavení, účetnictví a aktivního obnovovacího žurnálu.
- Zálohy nastavení, dat a AI modelu bez podmínky CENTRÁLNÍ STOP; konzistentní snapshot za běhu. Obnova nebo reset měnící aktivní řízení musí používat transakční synchronizaci, validaci a případné bezpečné pozastavení pouze dotčeného modulu; nikoli svévolné odstranění bezpečnostních zábran.
- Všechny vlastní entity vytvoří integrace; reálné externí senzory, HDO, ceny, Deye/Zappi a služby musí být dostupné z příslušných integrací nebo mapovány uživatelem. Chybějící údaje nesmí být nahrazeny fiktivním měřením.
- Dokumentace a návaznost práce v GitHubu, nezávislá na historii konkrétního chatu. Zatím pouze poznámky, nezačínat implementaci bez dalšího pokynu.

## Plán a akceptace

| ID | Stav | Oblast | Akceptační kritérium |
|---|---|---|---|
| 01 | Rozpracováno – založen tento plán | Dokumentace a evidence | Jediný aktuální rozcestník, stav všech bloků, rozhodnutí, historie změn, související soubory, testy a další krok. |
| 02 | Čeká | Čistá instalace a odstranění legacy importu | Instalace na čistý HA bez 2.x; vlastní senzory, binary senzory, přepínače, čísla, volby, tlačítka, časové parametry, panely a storage vzniknou bez ručního YAML. Odstranění importu 2.x včetně UI/služeb/testů; vlastní data a upgrade integrace zachovány. |
| 03 | Čeká | Konfigurace a mapování | Průvodce se ptá na chybějící povinné hodnoty, rozlišuje volitelné moduly, validuje doménu/jednotky/rozsah/dostupnost, zachová všechna ostatní nastavení při změně jednoho parametru a po reloadu/restartu. |
| 04 | Čeká | Self-check a lifecycle | Kontrola při instalaci, startu, změně konfigurace, pravidelně a na vyžádání: entity, služby, registry, čerstvost, jednotky, storage, DB, model, plánovač, API a konflikty řízení. Výsledek OK/WARN/ERROR, příčina a postup nápravy. Při chybě bezpečný režim, audit i při částečném startu. |
| 05 | Čeká | Diagnostika a export | Podrobné strukturované logy s časem, režimem, korelací rozhodnutí, vstupy, stavem a důvody; žádné automatické mazání; export kompletního ZIP a ruční Smazat diagnostická data. Ochrana aktivního recovery žurnálu, redakce tajných údajů, signalizace místa na disku. Stávající cesta se nemění. |
| 06 | Čeká | Nastavení automatizací a UI | Samostatné přehledné skupiny pro Auto NT/FVE/Grid, domácnost NT, ruční prodej/nabíjení a AI; editace všech vlastních parametrů, validace, persistentní hodnoty, read-only informační položky, shoda backendu a panelu, srozumitelná chyba u nedostupného zdroje. Desktopové panely a použitelnost na mobilu. |
| 07 | Čeká | Auto NT/FVE/Grid | Cílové SOC, hystereze, NT okna, restart/STOP minuty, FVE minima, Zappi STOP/FAST, potvrzený readback, ochrana baterie a správná obnova nastavení i při odpojení auta či výpadku. |
| 08 | Čeká | Deye, domácnost NT a manuální režimy | Jediná brána zápisů, priority a vlastnictví, domácnost NT, ruční prodej s limity SOC/čas/cena a plánem od-do, návrat exportního limitu, ruční nabíjení; ověřit souběh auta a baterie s limitem 3 kW a čerstvým readbackem v obou směrech. Nezrušit ochranu domácnosti při ukončení auta. |
| 09 | Čeká | AI a plánování | STOP/SIM/PRODUKCE, adaptivní přepočet i při změně vstupů, ruční přepočet, nové ceny, odchylky SOC, validní plán, učení ze skutečných dat, finanční historie a notifikace. SIM bez fyzických příkazů a bez učení z fiktivních výsledků. |
| 10 | Čeká | Zálohy a obnova | Záloha parametrů i AI/dat bez globálního STOP, konzistentní SQLite snapshot, kontrolní součty, validace archivů, bezpečná atomická obnova a rollback. Žádná automatická reaktivace starých fyzických povelů. Test za běhu i při výpadku. |
| 11 | Čeká | Finální audit a release | Regresní testy, čistý HA Core, přímá instalace aktuální verze i upgrade z vlastních podporovaných verzí, chybějící zdroje, restart, reload, bezpečnost, metadata Home Assistant Marketplace/CI, UI, fyzické Deye/Zappi a notifikace; release podle skutečných výsledků. Bez potvrzeného hardwarového ověření pouze testovací kandidát. |

## Ověřený výchozí stav (dokumentovaný v repozitáři, nikoli nově spuštěné testy)

- [DEV_1_2_0.md](DEV_1_2_0.md), [CHANGELOG.md](CHANGELOG.md), [AUDIT.md](AUDIT.md), [DIAGNOSTIKA.md](DIAGNOSTIKA.md), [ENTITY.md](ENTITY.md), [PREREQUISITES.md](PREREQUISITES.md), [DOKUMENTACE.md](DOKUMENTACE.md), [TESTY.txt](TESTY.txt).
- Manifest v main: 1.2.0-rc.2. Existují nativní režimové moduly, vlastní entity, panely, koordinátor, logy, zálohování, self-check na vyžádání a testy; nelze je pokládat za dokončené bez ověření.
- Dokumentace výslovně uvádí zálohy pouze STOP; změnit v bloku 10.
- Dřívější vývoj už doplnil část souběhu 3 kW, adaptivní plán a mapování registrů; nejprve ověřit aktuální implementaci, nepřepisovat funkční kód naslepo.
- TESTY.txt uvádí 165 testů, 129 prošlo, 36 přeskočeno (chybí historické archivy), 0 selhalo; compileall a Node syntax OK; upozornění na neuzavřené SQLite spojení; skutečný HA/Deye/Zappi/telefon netestován. Tento historický výsledek není nově provedený test.
- Audit z 2026-12-07: nedokončené ovládání parametrů, chybějící ověření čistého HA a fyzického provozu, nedotažená diagnostika/retence, legacy import a bezpečnostní omezení záloh. Verze skutečně instalovaná u uživatele musí být ověřena z diagnostiky/manifestu.

## Pravidla pokračování v jiném chatu

1. Připojit GitHub, načíst tento dokument, aktuální manifest, CHANGELOG, TESTY, příslušné technické dokumenty a poslední změny větve. Staré plány jsou historické; tento plán je aktuální.
2. Pracovat po jednom bloku (ne všech 11 současně). Předem určit přesný rozsah, otevřené závislosti a testy.
3. Po každé práci aktualizovat stav bloku a chronologický deník níže. Zapsat datum, změněné soubory, commit/PR, co bylo opraveno, co zůstává, jaké testy byly skutečně spuštěny a jejich výsledky, co nelze ověřit, další krok. Funkční dokumentaci, changelog a případné kontrolní součty aktualizovat spolu s kódem dle pravidel repozitáře.
4. Rozlišovat plánováno, rozpracováno, implementováno, ověřeno offline, ověřeno v HA a ověřeno na HW. Neoznačovat blok hotový pouze podle existence kódu.
5. Každý blok má vlastní kontrolovatelný commit nebo PR; nevydávat automaticky veřejný release po každém bloku. Žádné nezadané nové funkce, žádné ztráty dat, žádná tajemství nebo osobní provozní logy ve veřejném repozitáři.
6. Závěrečný report až po kontrole všech bloků; pro produkční provoz musí být splněny bezpečnostní podmínky a reálné ověření.

## Deník vývoje / předání

### 2026-12-07 — plánování, blok 01
- Zapsáno nové zadání, rozdělení do 11 bloků a pravidla předávání.
- Ověřen manifest a přečteny DEV_1_2_0.md a TESTY.txt z main.
- Odloženo: přesun logovacího úložiště; zrušeno: jednorázová migrace z 2.x.
- Žádné úpravy aplikačního kódu, žádné nově spuštěné testy ani release.
- Další krok po pokynu uživatele: dokončit dokumentační inventuru bloku 01, poté blok 02 — samostatná instalace a odstranění legacy importu.

### 2026-12-07 — upřesnění distribučního kanálu
- Zadavatel výslovně potvrdil nativní HA Marketplace, nikoli HACS. Upraveny požadavky a akceptace distribuce. Bez změny aplikačního kódu či release.
