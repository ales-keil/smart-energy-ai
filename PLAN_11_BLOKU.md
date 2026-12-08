> HISTORICKÝ PLÁN. Aktuální zadání a další krok: [PLAN_STABILIZACE_1_3_X.md](PLAN_STABILIZACE_1_3_X.md). Standardní release v1.3.0 byl vydán; zde uvedený stav kandidáta je historický.

# Smart Energy AI — závazný plán 11 bloků a předání vývoje

Aktualizace: 2026-12-08. Bloky 01–11 prošly technickým CI v PR #12, 1.3.0 schváleno k SIM prerelease; čeká main CI a publikace. Veřejný katalog mimo rozsah; fyzická akceptace čeká.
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
- Dokumentace a návaznost práce v GitHubu, nezávislá na historii konkrétního chatu. Implementovat vždy pouze blok výslovně vyžádaný zadavatelem.

## Plán a akceptace

| ID | Stav | Oblast | Akceptační kritérium |
|---|---|---|---|
| 01 | Dokončeno – dokumentace | Dokumentace a evidence | Jediný aktuální rozcestník, stav všech bloků, rozhodnutí, historie změn, související soubory, testy a další krok. |
| 02 | CI úspěšné; skutečný HA čeká | Čistá instalace a odstranění legacy importu | Instalace na čistý HA bez 2.x; vlastní senzory, binary senzory, přepínače, čísla, volby, tlačítka, časové parametry, panely a storage vzniknou bez ručního YAML. Odstranění importu 2.x včetně UI/služeb/testů; vlastní data a upgrade integrace zachovány. |
| 03 | CI úspěšné; skutečný HA čeká | Konfigurace a mapování | Průvodce se ptá na chybějící povinné hodnoty, rozlišuje volitelné moduly, validuje doménu/jednotky/rozsah/dostupnost, zachová všechna ostatní nastavení při změně jednoho parametru a po reloadu/restartu. |
| 04 | CI úspěšné; skutečný HA čeká | Self-check a lifecycle | Kontrola při instalaci, startu, změně konfigurace, pravidelně a na vyžádání: entity, služby, registry, čerstvost, jednotky, storage, DB, model, plánovač, API a konflikty řízení. Výsledek OK/WARN/ERROR, příčina a postup nápravy. Při chybě bezpečný režim, audit i při částečném startu. |
| 05 | CI úspěšné; skutečný HA čeká | Diagnostika a export | Podrobné strukturované logy s časem, režimem, korelací rozhodnutí, vstupy, stavem a důvody; žádné automatické mazání; export kompletního ZIP a ruční Smazat diagnostická data. Ochrana aktivního recovery žurnálu, redakce tajných údajů, signalizace místa na disku. Stávající cesta se nemění. |
| 06 | CI úspěšné; skutečný HA čeká | Nastavení automatizací a UI | Samostatné přehledné skupiny pro Auto NT/FVE/Grid, domácnost NT, ruční prodej/nabíjení a AI; editace všech vlastních parametrů, validace, persistentní hodnoty, read-only informační položky, shoda backendu a panelu, srozumitelná chyba u nedostupného zdroje. Desktopové panely a použitelnost na mobilu. |
| 07 | CI úspěšné; skutečný HA čeká | Auto NT/FVE/Grid | Cílové SOC, hystereze, NT okna, restart/STOP minuty, FVE minima, Zappi STOP/FAST, potvrzený readback, ochrana baterie a správná obnova nastavení i při odpojení auta či výpadku. |
| 08 | CI úspěšné; skutečný HA čeká | Deye, domácnost NT a manuální režimy | Jediná brána zápisů, priority a vlastnictví, domácnost NT, ruční prodej s limity SOC/čas/cena a plánem od-do, návrat exportního limitu, ruční nabíjení; ověřit souběh auta a baterie s limitem 3 kW a čerstvým readbackem v obou směrech. Nezrušit ochranu domácnosti při ukončení auta. |
| 09 | CI úspěšné; skutečný HA čeká | AI a plánování | STOP/SIM/PRODUKCE, adaptivní přepočet i při změně vstupů, ruční přepočet, nové ceny, odchylky SOC, validní plán, učení ze skutečných dat, finanční historie a notifikace. SIM bez fyzických příkazů a bez učení z fiktivních výsledků. |
| 10 | CI úspěšné; skutečný HA čeká | Zálohy a obnova | Záloha parametrů i AI/dat bez globálního STOP, konzistentní SQLite snapshot, kontrolní součty, validace archivů, bezpečná atomická obnova a rollback. Žádná automatická reaktivace starých fyzických povelů. Test za běhu i při výpadku. |
| 11 | Audit a opravy ve větvi, čeká CI a akceptaci | Finální audit a release | Regresní testy, čistý HA Core, přímá instalace aktuální verze i upgrade z vlastních podporovaných verzí, chybějící zdroje, restart, reload, bezpečnost, metadata Home Assistant Marketplace/CI, UI, fyzické Deye/Zappi a notifikace; release podle skutečných výsledků. Bez potvrzeného hardwarového ověření pouze testovací kandidát. |

## Ověřený výchozí stav (dokumentovaný v repozitáři, nikoli nově spuštěné testy)

- [DEV_1_2_0.md](DEV_1_2_0.md), [CHANGELOG.md](CHANGELOG.md), [AUDIT.md](AUDIT.md), [DIAGNOSTIKA.md](DIAGNOSTIKA.md), [ENTITY.md](ENTITY.md), [PREREQUISITES.md](PREREQUISITES.md), [DOKUMENTACE.md](DOKUMENTACE.md), [TESTY.txt](TESTY.txt).
- Manifest v main: 1.2.0-rc.2. Existují nativní režimové moduly, vlastní entity, panely, koordinátor, logy, zálohování, self-check na vyžádání a testy; nelze je pokládat za dokončené bez ověření.
- Dokumentace výslovně uvádí zálohy pouze STOP; změnit v bloku 10.
- Dřívější vývoj už doplnil část souběhu 3 kW, adaptivní plán a mapování registrů; nejprve ověřit aktuální implementaci, nepřepisovat funkční kód naslepo.
- TESTY.txt uvádí 165 testů, 129 prošlo, 36 přeskočeno (chybí historické archivy), 0 selhalo; compileall a Node syntax OK; upozornění na neuzavřené SQLite spojení; skutečný HA/Deye/Zappi/telefon netestován. Tento historický výsledek není nově provedený test.
- Audit z 2026-12-07: nedokončené ovládání parametrů, chybějící ověření čistého HA a fyzického provozu, nedotažená diagnostika/retence, legacy import a bezpečnostní omezení záloh. Verze skutečně instalovaná u uživatele musí být ověřena z diagnostiky/manifestu.

## Inventura výchozího stavu a mapa implementace (blok 01)

Stav zjištěný z manifestu, stromu repozitáře a dostupné dokumentace RC.2 na výchozím commitu `0b29b5772a1ab3fcf0d5c9807970ed14c0589688`. Jde o dokumentační inventuru, nikoli novou revizi implementace řádek po řádku. Cesty Python/JS v tabulce jsou relativní k `custom_components/energie_ai_sim/`.

| Blok | Existující implementace dle dokumentace a stromu | Otevřený problém / další práce | Hlavní soubory a existující testy |
|---|---|---|---|
| 02 | Config entry, nativní platformy sensor/switch/number/select/datetime/button, vlastní panely, vlastní DB a upgrade schémat | Ověřit čistou instalaci bez 2.x; odstranit párový/legacy import a závislosti, nikoli vlastní schématové upgrady. Samostatný binary_sensor.py ve stromu není; ověřit, které binární stavy opravdu potřebují vlastní platformu. | __init__.py, config_flow.py, const.py, profile.py, migration.py, history_import.py, manifest.json, legacy_2_6_3/; test_startup_120.py, test_migration_127.py, test_native_120.py |
| 03 | Mapování zdrojů, profil registrů, kontrola konfigurace, doplnění zdrojů, HDO a mobilní služba | Skutečný config/options flow a persistence neověřeny; zkontrolovat změnu jediného parametru bez ztráty ostatních, chybějící údaje a kompatibilitu mapování. | config_flow.py, config_check.py, setup_sources.py, device_profile.py, adapter.py, fields.py, profile.py, strings.json, translations/; test_sources_120.py, test_startup_120.py |
| 04 | Startup audit, manuální self-check, nouzová diagnostika, pozdní příchod zdrojů | Periodické kontroly, pokrytí všech modulů, srozumitelné nápravy a částečný start v reálném HA; doložit bezpečné blokace. | __init__.py, config_check.py, monitoring.py, runtime_audit.py, setup_sources.py; test_startup_120.py, test_hotfix_120.py, test_stage5_120.py |
| 05 | runtime.jsonl, live_events.jsonl, SQLite, export ZIP, NORMAL/DEBUG a časové filtry | Ponechat datovou cestu; rozšířit pokrytí a kumulaci, zrušit automatické mazání, bezpečné tlačítko smazat diagnostiku. Zkontrolovat retenci, plný disk, redakci tajemství, export i při chybě startu. | runtime_audit.py, journal.py, live.py, __init__.py, engine/energy_diagnostics.py, frontend/panel.js; test_stability_111.py, test_dev4.py, test_hotfix_120.py |
| 06 | Čtyři desktopové panely a vlastní režimové entity, nastavení přes UI/API | Uživatel hlásí nefunkční nastavení ostatních automatizací. Ověřit backend, UI binding, zápis, readback a persistenci všech parametrů; rozlišit needitovatelné a nedostupné hodnoty. Zachovat desktopový rozsah. | frontend/panel.js, mode_entity.py, setting_entity.py, mode_coordinator.py, switch.py, number.py, datetime.py, button.py, select.py, sensor.py; test_ui_112.py, test_stage5_120.py, test_native_120.py |
| 07 | Oddělené režimy Auto NT/FVE/Grid, STOP/FAST, hypotetické SIM a nativní brána | Reálný průběh NT, FVE minima, GRID, odpojení, cíle, hystereze, ochrana a obnova registrů; cloudová zpoždění Zappi. | automation_modes/car.py, native_runtime.py, live.py, device_profile.py; test_native_120.py, test_stage3_128.py, test_live_110.py |
| 08 | Domácnost NT, ruční prodej/nabíjení, společný koordinátor, omezení výkonu souběhu dle dev.4, předání Low SOC dle dev.8 | Ověřit reálný souběh a priority v obou směrech, readback a zotavení; neukončit ochranu domácnosti při ukončení auta. | automation_modes/house.py, automation_modes/sale.py, automation_modes/battery.py, mode_coordinator.py, native_runtime.py, live.py, engine/controller264.py; test_dev4.py, test_stage3_128.py, test_native_120.py |
| 09 | Adaptivní výpočty, plánovací engine, SIM náhled/přepočet, model, Recorder a účetnictví | Ověřit adaptivní přepočty, změny cen/SOC, intervaly, statistiky, telefonní notifikace, ochranu aktivního okna a učení ze skutečných dat. | adaptive_runtime.py, engine/, model_store.py, recorder_learning.py, compare.py, native_runtime.py; test_stage4_129.py, test_stage5_120.py, test_offline.py |
| 10 | Kompletní ZIP, modelové operace, SQLite snapshot, kontrola integrity a rollback | Dosavadní dokumentace vyžaduje STOP; zálohu povolit v každém režimu s konzistentním snapshotem. Obnovu/reset synchronizovat bez obcházení recovery ochrany. | data_backup.py, model_store.py, journal.py, __init__.py, frontend/panel.js; test_native_120.py, test_migration_127.py, test_stability_111.py |
| 11 | Offline a browser testy, SHA256SUMS, CI a neměnný RC tag | Clean HA, Marketplace, reálné entity/zařízení, notifikace, upgrade/rollback, regresní a bezpečnostní scénáře; bez těchto důkazů pouze RC. | .github/workflows/ci-release.yml, SHA256SUMS.txt, manifest.json, const.py, CHANGELOG.md, TESTY.txt, test_*.py |

### Výchozí testy a distribuce — ověřitelné důkazy

- [TESTY.txt](TESTY.txt): historický report RC.2, 129 prošlo, 36 přeskočeno, 0 neúspěšných; ResourceWarning SQLite zůstává. Nepovažovat za nové testování.
- [GitHub Actions – úspěšný běh](https://github.com/ales-keil/smart-energy-ai/actions/runs/47917094495): dokončený success na commitu 0b29b5772a1ab3fcf0d5c9807970ed14c0589688 před dokončením bloku 01.
- [GitHub Releases – v1.2.0-rc.2](https://github.com/ales-keil/smart-energy-ai/releases/tag/v1.2.0-rc.2): existující prerelease, není draft ani potvrzené produkční vydání. Tím je starší zmínka o neexistujícím tagu v README historická.
- Skutečný HA Core, Marketplace na čistém HA, fyzické Deye/Zappi a telefonní služba stále nemají potvrzené výsledky. Uživatelova skutečně nasazená verze integrace není z tohoto inventáře určena.
- Workflow ověřuje SHA256SUMS, syntaxe, shodu verze manifest/const/frontend/CHANGELOG a offline/browser regresi; na main může automaticky vytvořit nový číslovaný prerelease. Existující tag nepřesouvá. Dokumentační blok verzi nezvyšuje. Pokud je nutné upravit workflow pro budoucí vydávání pouze na výslovný pokyn, naplánovat v bloku 11 před zvýšením verze, případně před dřívějším kódovým commitem.
- Při úpravě checksummovaného souboru měnit SHA256SUMS.txt ve stejném commitu. Nové pracovní dokumenty PLAN_11_BLOKU.md a AGENTS.md nejsou ve stávajícím seznamu kontrolních součtů RC.2; seznam původního releasu v tomto bloku neměníme.

### Rozcestník dokumentace a konflikty zadání

- [AGENTS.md](AGENTS.md): stručné pokyny pro nové chaty a automatizované vývojové nástroje.
- [README.md](README.md), [CTI_NEJDRIVE.md](CTI_NEJDRIVE.md), [PREREQUISITES.md](PREREQUISITES.md): popis existujícího kandidáta a jeho instalace. Starší postupy ruční instalace, párového profilu a importu 2.x nejsou cílové požadavky. Aktualizovat návody podle skutečné implementace v bloku 02.
- [DOKUMENTACE.md](DOKUMENTACE.md), [ENTITY.md](ENTITY.md), [DEV_1_2_0.md](DEV_1_2_0.md), [DIAGNOSTIKA.md](DIAGNOSTIKA.md): zdroje pro technickou inventuru; obsahují starší kapitoly, které nesmí přepsat nové zadání. Aktualizovat při příslušném bloku.
- [AUDIT.md](AUDIT.md), [CHANGELOG.md](CHANGELOG.md), [TESTY.txt](TESTY.txt): kumulativní historie a důkazy; zachovat, přidávat nové skutečné výsledky.
- [Starý plán pěti etap](docs/PLAN_5_ETAP.md), [etapa 3](docs/ETAPA_3_RIZENI.md), [etapa 4](docs/ETAPA_4_AI.md), [etapa 5](docs/ETAPA_5_AKCEPTACE.md), [UI 1.1.2](docs/UI_1_1_2.md), docs/historie_1_0_1/ a docs/historie_1_1_0/: historické podklady, ne současné řízení úkolů. Původní bezpečnostní poznatky zachovat; požadavky na legacy import, podmínku STOP pro zálohování a retenci aktualizovat v nových blocích.

### Připravený další krok: blok 02

1. Načíst aktuální manifest a startup/config/platformy, prohledat všechny závislosti na 2.x, legacy import, historické porovnávání, UI a testy. Rozlišit vlastní upgrade schémat a import cizího balíku.
2. Sestavit inventuru všech interních entit a externích zdrojů; zajistit vytvoření interních entit a panelů, stabilní unique_id a persistence bez YAML.
3. Odstranit pouze jednorázovou migraci/import a požadavek na staré pomocníky; zachovat funkční řídicí logiku, bezpečnost a vlastní data. Nepřepisovat soubory nasazené 2.6.4.
4. Připravit testy čistého startu bez jakékoli entity 2.x, chybějících externích zdrojů, reloadu/restartu, opakovaného setup/unload a přímého upgrade vlastních podporovaných verzí. Nepouštět fyzické povely.
5. Aktualizovat relevantní dokumentaci, test report, kontrolní součty a deník; commit bez nevyžádaného releasu. Bez reálného HA evidovat zbývající akceptaci.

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
- Tehdejší další krok: dokončit dokumentační inventuru bloku 01 (viz novější zápis níže).

### 2026-12-07 — upřesnění distribučního kanálu
- Zadavatel výslovně potvrdil nativní HA Marketplace, nikoli HACS. Upraveny požadavky a akceptace distribuce. Bez změny aplikačního kódu či release.

### 2026-12-07 — blok 01 dokončen
- Inventura manifestu, úplného stromu repozitáře, kořenové dokumentace, plánu pěti etap, akceptační matice, CI workflow a kontrolních součtů. Zaznamenány existující funkce, nedodělky, vazby na soubory, testy a dokumenty pro všech 10 dalších bloků.
- Nový rozcestník AGENTS.md: commit `73fc66c8e2aececd4652f34295c46faa8f183546`.
- Ověřen existující prerelease v1.2.0-rc.2 a předchozí úspěšný CI běh. Testy aplikace v tomto dokumentačním bloku nově nespouštěny; nový CI výsledek po dokumentačním commitu je samostatný.
- Původní dokumenty a checksummované soubory ponechány beze změny. Verze, kód, data a tagy nezměněny.
- Stav 1/11. Další blok 02 připraven, implementaci zahájit až na další pokyn.

### 2026-12-07 — blok 02 / 1.2.1
- Zadavatel požaduje číselné verze bez RC; další verze 1.2.1. Číselné označení neznamená produkční akceptaci.
- Ve větvi block-02-1.2.1 odstraněn import parametrů, modelu a historie 2.x, nastavena výchozí samostatná konfigurace, povoleno založení integrace při nedostupných zdrojích, zachovány vlastní upgrady a obnovovací ochrana. Starý aktivní párový žurnál je výjimka pouze kvůli bezpečné obnově, nikoli novému párovému řízení.
- Commity d3f9e3848f985dc3ae4c767d7e5da7dd3589d036 a 389b5033ddb9a0cde15b6dfafd56929a15c955ba. Upraven manifest, const, frontend, konfigurace, runtime, testy a návody. Čeká skutečný výsledek CI a test čistého HA; blok není označen jako dokončený. Žádné mazání provozních dat a žádný produkční release.


### 2026-12-07 — bloky 02 a 03 / 1.2.2
- Blok 02: CI 47920948802 neprošlo kvůli zastaralému importu odstraněného history_import v test_dev4.py (ostatní 119 úspěšných, 36 přeskočených). Opraven test bez odstranění ostatních scénářů, commit e74906c8d2a9abc99bd11e56a369382abb6c6970; [opakované CI](https://github.com/ales-keil/smart-energy-ai/actions/runs/47922566949) úspěšné. Reálný čistý HA a Marketplace stále neověřeny.
- Blok 03: větev block-03-1.2.2 vychází z opraveného bloku 02. Úpravy config_flow.py, setup_sources.py, runtime_audit.py, live.py, __init__.py, překladů a testů. Volitelné mapování se odstraňuje výslovně, vynechané vazby zůstávají, chybějící zdroje lze doplňovat postupně; ruční výběr obecně pojmenovaných měření, kontrola duplicit, vyloučení vlastních entit z výběru. Částečné API změny zachovají ostatní parametry; ověření znovunačtení. Provozní parametry po instalaci jen v panelu, konfigurace zdrojů v HA. Žádné oslabení podmínek LIVE.
- Commity 0e4e020b1671f48eef936c0ad48b34bc32154302 a 07443d32fe67bea7e3d318d288908aa8502da858, navazující verze 1.2.2. Čeká výsledek CI, reálné config/options flow HA, čistá Marketplace instalace a fyzický test. Bez nového release; blok 04 nezačínat bez dalšího pokynu.

- Blok 02 sloučen do main: PR #3, commit 23aef87d92ae6fcc418b64754e491bde93160032. Blok 03: [PR #4](https://github.com/ales-keil/smart-energy-ai/pull/4), head 6daab0084ffe5335e84073ab3777eb082e31bdd7. CI in_progress / bez výsledku — https://github.com/ales-keil/smart-energy-ai/actions/runs/47923922439. Před dalším blokem vyřešit případné chyby a ověřit CI.

- Blok 03: CI 47923922439 dokončeno úspěšně, 170 testů, 134 prošlo, 36 přeskočeno (chybí historické diagnostické archivy). Syntaxe a SHA256 OK. Konflikt dokumentace s main řešen zachováním obou zápisů. Skutečný config flow/Marketplace/HW nadále neověřeny.


### 2026-12-07 — blok 04 / 1.2.3
- Navazuje na blok 03, jehož CI 47923922439 a 47924854675 prošly. Konflikt dokumentace byl vyřešen v merge commitu 8772c04f06d3ca8b1050cf41833191c9c56580f4.
- Implementováno v runtime_audit.py, __init__.py, live.py, button.py a panelu: úplný Self-check po startu, HA started, každých 5 minut samostatnou úlohou, ruční panel/API/tlačítko. Kontrola zdrojů dále každých 30 sekund. Stav, čas, spouštěč, důvod, náprava a blokace; audit start/complete i při chybě; nouzová kontrola po částečném startu.
- Kritická interní chyba nebo zastaralá úplná kontrola blokuje nový LIVE a nové fyzické povely, při LIVE STOP a zachování snapshotu. Bez automatického obnovení produkce; obnova má vlastní bezpečnostní podmínky a není blokována Self-checkem. SIM, měření a diagnostika pokračují dle dostupnosti.
- Commit 068255a9fa4ceac8179c980f71b8cbde20cb4a21 a následná verze 1.2.3 včetně UI a testů. Retence, kumulace, mazání a rozšíření logování zůstávají blok 05. Čeká CI, skutečný HA/Marketplace, ověření hardware. Žádné produkční vydání.

### 2026-12-07 — oprava bloku 04 (stále nevydaná 1.2.3)
- CI [47925868642](https://github.com/ales-keil/smart-energy-ai/actions/runs/47925868642): syntaxe a SHA256 OK, 172 testů, 135 úspěšných, 36 přeskočených, 1 chyba v Playwright (čekání na starý přesný text). Backend test startu/obnovy prošel.
- Opraven frontend a regresní test; skutečný kontrakt Self-check odpovědi, scénáře OK → ERROR → OK, zákaz aktivace při chybě a zachování tlačítka STOP. Ruční kontrola i bez dostupného GET; ochrana proti přepsání výsledku pomalou periodickou odpovědí a obnovování diagnostiky i bez nového měření. Výjimka interní kontroly zdrojů nově blokuje LIVE do úspěšného dalšího cyklu; nedostupný senzor není automaticky interní chyba.
- [PR #5](https://github.com/ales-keil/smart-energy-ai/pull/5) zůstává pracovní; před merge ověřit opakované CI. Číselná verze 1.2.3 zůstává, protože nebyla vydána. Blok 05 nezačínat. Reálný HA/HW zůstává neověřen.


### 2026-12-07 — blok 05 / 1.2.4
- Blok 04 opraven a CI [47927028862](https://github.com/ales-keil/smart-energy-ai/actions/runs/47927028862) úspěšné: 172 testů, 136 prošlo, 36 přeskočeno, 0 chyb. PR #5 sloučen do main 4a297c39d2282b2bcb7e98b0ee2102cad43f1159.
- Blok 05: runtime_audit.py, journal.py, live.py, __init__.py, data_backup.py a panel. Rostoucí rotace bez přepsání; unikátní ZIPy; zrušena retence DB při exportu. Streamování logů do ZIP bez držení append locku po dobu komprese; kompatibilita auditních souborů záloh. Podrobné vstupy, cykly a rozhodnutí v DEBUG, redakce nových diagnostických kopií, varování nízkého disku.
- Mazání je výslovné, pouze přes admin API s confirm a tlačítkem. Chrání DB včetně vzorků (slouží i historii), model, nastavení, recovery, zálohy a archive_*.zip (mohou obsahovat jedinou kopii historických vzorků). Logování po smazání pokračuje. Soukromé starší logy se zpětně nepřepisují. Plný backup bez STOP až blok 10; skutečný HA a fyzická zařízení až provozní akceptace.
- Nové regresní testy a SHA256, verze 1.2.4. Čeká CI, nevydáno. Nezahajovat blok 06 bez dalšího pokynu.


### 2026-12-07 — blok 06 / 1.2.5
- Blok 05 CI [47929365689](https://github.com/ales-keil/smart-energy-ai/actions/runs/47929365689) úspěšné: 173 testů, 137 prošlo, 36 přeskočeno (historické archivy), 0 chyb. PR #6 sloučen do main 7d369be03a1fe432f42a2395b687f0bd774766ec.
- Blok 06: frontend/panel.js, live.py, mode_entity.py, setting_entity.py, test_ui_112.py, test_native_120.py. Sedm samostatných karet a přepínačů, read-only skutečné údaje, formuláře s oddělenými změnami, odeslání pouze patch, potvrzení backendem, zachování odmítnutých a ostatních rozpracovaných změn, reset dané karty. Ovládání i při nedostupném měření, pokud funguje řadič. Native entity oznamují změny po persistenci. Žádné změny fyzických algoritmů ani ID entit.
- Commity af0a8b03d95b1e60eb81ed4522acee01a0d7be22, d62cc7e0001904e8a7e15307d3b73720f5ff2d21, 309f714eb36c3a3ee8bc2bf16c721f68c5c61f30 a dokumentační commit. Nové regresní testy, UI desktop i mobil, aktualizovány SHA256. Čeká CI. Domácnost NT má zatím jen vlastní přepínač; její časové a řídicí parametry budou řešeny v bloku 08. Bez vydání. Skutečný HA/Marketplace/HW nadále neověřeny. Blok 07 zahájit až na další pokyn.


### 2026-12-07 — blok 07 / 1.2.6
- Blok 06 CI [47930882729](https://github.com/ales-keil/smart-energy-ai/actions/runs/47930882729) úspěšné: 174 testů, 138 prošlo, 36 přeskočeno, 0 chyb. PR #7 sloučen do main c44b2ea350ca44c3a09210e233081024dbdba040.
- Blok 07: automation_modes/car.py, native_runtime.py, live.py, test_stage3_128.py. NT konec podle nejbližšího potvrzeného okna; ověření zbývajícího NT a nového reportu odpojení. FVE zachovává FAST podle SOC rezervy; hystereze startu nepřechází na běhovou před FAST. Zappi nový FAST podléhá kontrole čerstvého fyzického měření, režimu, bezpečné přípravy a ověřené jednotky. Po potvrzení FAST sleduje skutečný tok; timeout 300 s je nově zvolená konzervativní vývojová hranice a přechází do STOP s obnovou, bez samovolného LIVE. Obnova Zappi a Deye vyžaduje 180 s průběžného ověření STOP s novými reporty režimu, konektoru a výkonu; mezera delší než 30 s resetuje časovač. Neznámé stavy nezakládají potvrzení.
- Commity d50d946821e9b9e2ea2582ba789b12396eeddfe8, 20fa5881589c90be02701828df2074b2e43a1ace, 31b6fb7eb32e3e2955eee92d2d5732b4f3464bc8 a dokumentační commit. Přidány regresní testy a SHA256, CI zatím neověřeno. Souběh 3 kW, ochrana domácnosti, prodej a úplné předání Deye jsou blok 08. FVE není striktně přebytkový režim. Skutečné chování Zappi, Deye a HA/Marketplace čeká na akceptaci. Bez vydání.


### 2026-12-07 — blok 08 / 1.2.7
- Blok 07 CI [47932523244](https://github.com/ales-keil/smart-energy-ai/actions/runs/47932523244) úspěšné: 181 testů, 145 prošlo, 36 přeskočeno, 0 chyb. PR #8 sloučen do main 1688f79701c2092ebfd28cb13df1b0a36e8de4d9.
- Blok 08: native_runtime.py, live.py, automation_modes/{house,sale,battery}.py, test_dev4.py. Souběh v obou směrech přes potvrzené ukončení a opětovné nastavení, nikoli neověřenou změnu registrů za chodu. Uživatel může pozorovat dočasné přerušení nabíjení auta. Limit 3000 W všech šesti registrů a měřeného DC nabíjení, zároveň nižší schválený výkon; před Grid readback registrů a STOP auta, před FAST 30 s nepřerušené kontroly a nový report; fyzická okamžitá AC ochrana se tím negarantuje. Při překročení/timeoutu bezpečná obnova a dočasná blokace kombinace. Domácnost 5 min před nejbližší hranicí NT, zachování originálního Low SOC při převzetí i vrácení ochrany. Ruční prodej: výhradní priorita, čerstvá cena aktuální čtvrthodiny při zapnuté cenové podmínce, reset ukončovací západky výslovným vypnutím/zapnutím; ruční nabíjení BMS validace.
- Commity b66f5011fd4480fe6694c88aa8d2484bf0fd031f, 6fbf5391943922033ef91824792badf222f7053f, 080909157a0b934a5c4d9d6cb49bbe54b68850a4 a dokumentační commit. Nové regresní testy, SHA256. Čeká CI. Skutečné přechody Zappi/Deye, zpoždění měření, HA/Marketplace akceptace a fyzická bezpečnost neověřeny. Bez vydání. Blok 09 nezačínat bez dalšího pokynu.

### 2026-12-07 — oprava CI bloku 08
- CI 47934214919: 187 testů, 150 prošlo, 36 přeskočeno, 1 selhal pouze kvůli porovnání textového Low SOC 25 vs 25.0. Opraveno číselné porovnání, kontroly pořadí STOP → Grid → FAST zůstávají. Čeká opakované CI; bez vydání.


### 2026-12-07 — blok 09 / 1.2.8
- Blok 08 po opravě číselného testu prošel [CI 47934784476](https://github.com/ales-keil/smart-energy-ai/actions/runs/47934784476), PR #9 sloučen do main de61df6e7803cc229e0f5fec3ed97066b5c8c79e.
- Blok 09: adaptive_runtime.py, engine/energy_adaptive.py, live.py, button.py, frontend/panel.js, journal.py, engine/ai_engine.py a engine/energy_accounts.py. Automatická reakce na změnu cen/HDO/SOC/spotřeby/FVE/BMS v neaktivní transakci, výchozí zapnutý přepínač prepocet_vstupy; 30s pozorování, interval dle nastavení. Ruční přepočet LIVE je uložený požadavek (nikoli okamžitý fyzický povel), čeká na volnou transakci, opakování 5 min, platnost 1 h. Bez rozšíření schváleného horizontu ručním požadavkem, aktivní pojistka zachována. Automatické doplnění dne zůstává samostatný opt-in. Po výpočtu nové ověření vstupů a persistence před použitím.
- Učení kapacity pouze z nových, čerstvých fyzických reportů se správnou jednotkou. Finanční bilance dnešek průběžně, uzavřené dny, neznámé náklady, pokrytí a mezery; LIVE transakční atribuce pouze v potvrzeném běhu, SIM žádné fiktivní tržby. Telefonní notifikace ukončení ručního prodeje po obnově, vyžaduje skutečnou mobile_app službu; nový výchozí přepínač notify_sale_end.
- Commity f92ada0ab0ee43672010333a5568032f130bdfc5, 5955da4d6a91ba59909fde9412c1368d0dff3fca, 1739f620609077a8eb345ddb46f6ec8e25bd4709 a dokumentace. Regresní testy, SHA256; čeká CI. Bez vydání. Neověřen reálný hardware, účetnictví proti fyzickým měřidlům, telefon, Marketplace. Blok 10 až na další pokyn.


### 2026-12-07 — blok 10 / 1.2.9
- Blok 09 CI [47936110379](https://github.com/ales-keil/smart-energy-ai/actions/runs/47936110379) úspěšné: 192 testů, 156 prošlo, 36 přeskočeno, žádná chyba. PR #10 sloučen do main b4677b5f243b81ece4d4c3957686f830caa57b7e.
- Blok 10: data_backup.py, model_store.py, live.py, frontend/panel.js, test_native_120.py, test_stage5_120.py. Záloha dat i modelu ve všech režimech bez zámku fyzického řadiče při dlouhé kompresi. SQLite snapshot, kopie modelu, nezávislý snapshot auditních logů; nastavení zachyceno při požadavku, nikoli garantovaný současný stav všech fyzických měření. Úplná obnova SIM/STOP bez aktivní transakce; model restore/reset bez aktivní transakce i v LIVE, schválený plán se přímo nemění. Zálohy s kontrolními součty, rollback markerem a zachováním diagnostické evidence, žádné přehrání fyzických povelů. Nedokončený rollback blokuje další ovládání do kontroly/reloadu. Zachována cesta backup/. Limit 20 GiB pro extrakci. Komprese mimo zámek dat, nikoli garance nulové latence při zátěži disku.
- Commity 83d0daeb6847eeceaddb75821d1c095b3f51c441 a ace12f239f816deae05c43b40c58abdbaed3fb55 plus dokumentace/verze. Regresní testy a SHA256. Čeká CI. Skutečný HA/Marketplace, Deye/Zappi, zatížení disku a výpadek v reálném provozu čekají na akceptaci. Bez vydání. Blok 11 až na další pokyn.

### Oprava CI bloku 10
- CI 47937881786: 196 testů, 159 prošlo, 36 přeskočeno, 1 chyba v mock UI zálohování: chyběl command v potvrzení a test očekával starý text. Opraven test, nikoli produkční funkce. Opakované CI čeká.


### 2026-12-07 — blok 11 / 1.3.0
- Blok 10 po opravě UI mocku: CI [47938807794](https://github.com/ales-keil/smart-energy-ai/actions/runs/47938807794), 196 testů, 160 prošlo, 36 přeskočeno, žádná chyba; PR #11 sloučen do main 3a40e270e5b071945425eeac3c861f7715312f27.
- Závěrečný cílený audit zdrojů a referenční dokumentace skutečného ZIP 2.6.4, viz AUDIT.md. Není prokázána úplná algoritmická ekvivalence. Opraven vadný pending bez snapshotu, selhání auditu před novým povelem (obnova zůstává), starší paired recovery fallback, zákaz unload a změny mapování během zálohy. Regrese.
- Metadata issue_tracker/minimální HA, Hassfest a katalog bez ignorovaných kontrol, real-ha-smoke.yml a tools/ha_smoke.py pro skutečné Core kontejnery 2026.11.0/2026.12.0 s předem vytvořeným config entry, chybějícími zdroji, registrací entit, restartem a přímým upgradem vlastních schémat. Nejde o skutečný Marketplace klikací průvodce ani HW. Výsledky zatím neověřeny.
- Commity 31405da6224c916077aabff2719c3a874f06430e, d5e900fb6df1f9c0a4bd93bfd6cb44652d3b72ee a dokumentace. Verze 1.3.0, bez RC přípony; žádné publikování ani stabilní release bez odpovídajícího ověření a schválení. Další krok je vyhodnocení všech CI, opravy případných chyb a řízená SIM akceptace; fyzický LIVE až po ověření.

### 2026-12-08 – validační kontrola 1.3.0
- PR #12, CI 47940497039: 162 prošlo, 36 přeskočeno. Marketplace 47940497130: chyba pořadí manifestu a chybějící topics, licence, brand. Technické opravy provedeny; licence čeká na rozhodnutí vlastníka, topics vyžadují nastavení GitHubu. Real HA 47940496964 běží. Bez release.

### Druhá validační kontrola 1.3.0
- Hassfest a brand/categories OK (47941111524); katalog vyžaduje pouze licenci a témata repozitáře. Offline/browser 47941111937 úspěšné. Core 47940496964: obě verze selhaly před načtením integrace kvůli chybějícímu discovery_keys v testovacím záznamu. Opraven fixture, přidána detekce ukončeného kontejneru. Čeká opakování. Přidán publish-sim.yml s přesnou kontrolou všech tří main CI a výslovným schválením SIM prerelease. Bez vydání.

### Schválení vydání 1.3.0
- Offline/browser 47941805034, Hassfest 47941805058, Core 47941805170 obě verze OK (117 entit, restart, upgrade vlastních schémat). Katalog neprošel topics/licence, není součástí instalace vlastního repozitáře. Uživatel schválil vydání, licence se nemění. Automatická publikace povolena výhradně pro 1.3.0 po ověření technických jobů na přesném main SHA. Bez potvrzení fyzického LIVE či skutečného klikacího Marketplace průvodce.
