# Smart Energy AI — závazný stabilizační plán 1.3.x
Aktualizace: 2026-12-08. Plán 00 + 30 pracovních úseků / 10 bloků. Výchozí vydání v1.3.0 (standardní release, bez RC), commit ba81d2fe3e5c54a2506aab90b275247cc54b7a68. Repo ales-keil/smart-energy-ai. Vývojová větev stabilization-1.3.x; main je rozcestník a vydaný základ. Tag neměnit. Tento plán nahrazuje PLAN_11_BLOKU.md jako zadání; starší plán je historický.

## Vstup pro nový chat
Povinně načti [PREDANI](docs/vyvoj/PREDANI.md), [POSTUP](docs/vyvoj/POSTUP.md) a [ZNALOSTI](docs/vyvoj/ZNALOSTI.md) vedle tohoto plánu a AGENTS.md. Plán je autoritou pro rozsah; předání je krátký živý stav, znalostní báze uchovává důvody a poznatky. Aktualizovat společně při každém úseku a před koncem relace.

## Stav a pokračování
- [x] 00: zadání, rozdělení, předávací dokumentace a inventura dat (viz docs/STABILIZACE_00_INVENTURA.md).
- [x] 01: izolovaná storage vrstva, CI 48015346287, 9/9 testů OK, kontrolní součty a syntaxe OK.
- [x] 02: samostatné API revizí, CI 48017602349, 15/15 kumulativních testů OK. Napojení skutečných nastavení a mapování zbývá v 03.
- [x] 03: runtime SQLite, převod vlastních dat, revize, model, logy a obnova; funkční commit 7fa1797, storage 25/25, plná CI 223/187 OK/36 skipped, oba HA Core smoke OK. Verze 1.3.1 na vývojové větvi; číslovací commit 2ef52d2: všechny CI 48021351149/48021351179/48021351193 úspěšné.
- [x] 04: deterministický decision_frame, CI 48022513101/48022513095/48022513099 OK (227 testů, 191 OK, 36 skipped).
- [x] 05: společný stavový automat a hypotetický efektový adaptér; d163364b, CI 48023522825/48023522885/48023522941 OK.
- [x] 06: společný počáteční plán, adaptivní požadavek, odlišení kandidáta od aktivního plánu a replay sedmi režimů. Funkční commit a9635dd: CI 48025002874/48025002576/48025002774 OK (233 testů, 197 OK, 36 skipped).
- [x] 07: revidované priority d0e833c, CI success, zdrojové porovnání dodaného ZIPu dokončeno, záměrné odchylky doloženy v docs/STABILIZACE_07_PRIORITY.md. Účely a bezpečnostní invarianta ověřeny, nikoli fyzický provoz.
- [x] 08: revidovaná ochrana souběhu a recovery, dc87cb9; CI 48039517384/48039517369/48039517333 success; fyzické zařízení neověřeno.
- [x] 09: revidovaný fault handling, audit, watchdog a historická SQLite revize, e6283cc; CI 48040443149 (64/64), 48040443257 (276 celkem, 240 OK, 36 skipped), oba HA Core 48040443309 success.
- [x] 10: kalendářní horizont a bezpečná extenze, opravný commit f68a901; cílené 48033408905, úplná CI 48033408646, HA Core 48033408915 — vše success.
- [x] 11: oddělená denní historie a vlastní časová osa, commit 228452f; CI 48033996777/48033996832/48033996854 success.
- [x] 12: evidence přepočtů, deduplikace, replay, export a ukončení požadavků, funkční commit 799d02f; cílené CI 48036200765 (61/61), úplná CI 48036200605 (265 celkem, 229 OK, 36 skipped), oba HA Core 48036200642 success.
- [x] 13: celodenní grafy a sanitizovaná inventura, commit 6544ce4, CI 48044397350/48044397276/48044397315 success; 277 testů, 241 OK, 36 skipped, DST browser test OK.
- [x] 14: layout engine, SQLite revize/CAS, chráněné karty, PC/mobil, opravný commit 2892969, CI 48045792146/48045791684/48045791457 success.
- [x] 15: nastavení, posuvníky a přesné vstupy, nápověda, read-only validace napojení, funkční commit 508c251, CI 48046755552/48046755583/48046755788 success. Číslovací commit + doplňující test úplnosti čeká na opakovanou CI.
- [x] 16: přesné schválené čtvrthodiny, porovnání solveru 2.6.4, golden testy; ab7e3cb, CI 48048481002/48048481100/48048481045 success.
- [x] 17: uchování historie, skutečná bilance, FIFO a nové reporty; f195b76, CI 48049606212/48049606253/48049606187 success.
- [x] 18: finance dnes/zítra, skutečnost/odhad, historie revizí, gate a FIFO, 599e708, CI 48050448339/48050448282/48050448259 success; 299/263 OK/36 skipped.
- [x] 19: fyzické učení, kapacita, BMS, teplota, účinnost; 94acf17, CI 48055227709/48055227638/48055227520 success (305/269 OK/36 skipped).
- [x] 20: Recorder, skutečné profily, původ dat, předpovědi a backtest; 1518644, CI 48056102421/48056102494/48056102603 success (312/276 OK/36 skipped).
- [x] 21: strategie, fyzické odchylky, 95 %, noční fáze, pasivní test, notifikace a UI modelu; 37b11b4, CI 48057458801/48057458697/48057458857 success (322/286 OK/36 skipped).
- [x] 22: samostatný export logů a hledání, nouzová cesta, ruční mazání; fb09d6b CI 48063048701/48063048471/48063048584 success (328/292 OK/36 skipped).
- [x] 23: skutečné velikosti, komprese, počty, historie a graf 7/30/365; d0bdd78 CI 48063854546/48063854484/48063854704 success (332/296 OK/36 skipped).
- Bloky 01–07 (01–21) technicky přijaty dle funkčních testů. 21/30 (70 %). Manifest vývojové větve 1.3.7, kontrolní CI číslovacího commitu čeká. Publikovaný release stále v1.3.0. Fyzické/fakturační ověření, dlouhodobá predikční přesnost a přímý Marketplace upgrade zůstávají otevřené.
- Při zahájení dalšího chatu načíst tento plán, AGENTS.md, deník níže, inventuru, aktuální head vývojové větve, manifest, relevantní zdroje, Actions a Releases. Pokud nejsou dostupné, netvrdit, že byly přečteny. Ověřit referenční ZIP 2.6.4 FINAL OPRAVENO, nikoli odhad podle názvu souboru; chybí-li, označit srovnání jako neověřené.
- Po každém úseku aktualizovat deník i stav; uvést commit/PR, soubory, testy skutečně provedené, výsledky, blokery, další krok. Udržovat checksum manifest a dokumentaci. Číslované verze 1.3.1–1.3.10 pouze na dokončení bloku, bez RC přípon; žádná automatická publikace ani změna tagu bez výslovného souhlasu. Průběžné commity na stabilization-1.3.x, PR a sloučení do main až po kontrole a autorizaci vydání. Při potřebě upravit rozcestník main pouze dokumentační commit.

## Neměnné požadavky
- Nativní HA Marketplace přes GitHub, nikoli HACS ani ruční kopírování. Čistá instalace a přímý upgrade z 1.3.0 bez meziverzí. Původní Energie AI 2.6.4 je jen funkční a obsahová předloha; žádná migrace ani zásah do jejího nasazení.
- STOP / SIM / PRODUKCE. Jeden rozhodovací algoritmus, stejná pravidla, přepočty, stavový automat, priority a vstupy. Rozdíl pouze efektový adaptér: SIM zaznamená zamýšlený povel, LIVE provede a ověří jej. Hypotetická potvrzení oddělit od reálných měření, nikdy je nepoužít k technickému učení či finanční evidenci. Stejné vstupy, stav, čas a model => stejný návrh. V SIM nemůže být pravdivě potvrzen fyzický účinek, označit nejistotu. STOP blokuje nové povely, pokračuje monitoring/logování a bezpečná obnova.
- Bezpečnost má přednost: výhradní vlastnictví Deye/Zappi, aktuální data, platný HDO, BMS, SoC, časová pojistka, readback, obnovovací žurnál, STOP/FAST, obousměrný souběh baterie s autem <=3 kW. Nezaručovat absolutní AC limit bez měření. Nezjednodušovat ochrany ani obnovu.
- Obsah všech pohledů odpovídá 2.6.4, nové desktopové rozložení zachovat a zlepšit. Dnešek/zítřek plné kalendářní dny Europe/Prague včetně DST 23/25 h. Historie, schválený plán, skutečnost, náhledy oddělené, žádná vymyšlená měření/ceny.
- Žádné automatické mazání logů, dat ani historií. Ruční mazání diagnostiky s potvrzením, oddělit konfiguraci, model, účetnictví, aktivní transakci. Všechna data lokálně; veřejný GitHub bez privátních logů, DB, tokenů a skutečných identifikátorů.
- Jedna vlastní SQLite jako hlavní zdroj konfigurace, historie, plánů, logů, modelů a měření, mimo HA Recorder. Zachovat HA config entry pro integraci; jednoznačné vlastnictví polí. Malý nouzový log při nedostupné DB; bezpečnostní recovery žurnál smí zůstat samostatný atomický soubor, nelze ho nahradit slabším mechanismem. Žádné dva soupeřící zdroje pravdy.
- Převod pouze vlastních dat 1.3.0 jednorázově, automatická záloha, ověření, atomická aktivace, odolnost proti pádu, idempotentní opakování nedokončeného převodu; úspěšný převod neopakovat. Čistá instalace bez převodu. Zachovat původní archiv; podporovat přeskok meziverzí. Neobnovovat staré fyzické povely z archivu.
- Automatická revize při každé skutečné změně nastavení, ne při posunu neuloženého ovladače. Pojmenovaná revize, diff, výběr skupin při obnově (rozhodování, hodnoty, ceny, auto, domácnost, manuál, adaptivita, notifikace, diagnostika, mapování, UI). Náhled obnovy, validace, nová revize, případný přepočet; model samostatně. Bez nevyžádaného startu LIVE, bezpečné pozastavení/obnova při změně aktivní konfigurace. UI preference oddělit od parametrů řadiče.
- Každý ruční i automatický přepočet, náhled, neúspěch/odmítnutí/odklad zaznamenat: unikátní ID požadavku/výpočtu, datum, režim, trigger, revize/diff, skutečně použitá konfigurace, vstupní hodnoty s kvalitou/časem, HDO/ceny, BMS/model/verze algoritmu, předchozí plán, všechny skutečně vyhodnocené varianty a důvody odmítnutí (nedokončené označit), výsledek, ekonomika, chyby. Zaznamenat už při kliknutí a znovu při provedení odloženého výpočtu; provázat. Povinné i NORMAL, deduplikace a komprese payloadů, žádná ztráta auditu. Není třeba samostatné Zalogovat.
- Všechny pohledy Přehled, Automatizace/Nastavení, Diagnostika: karty skrýt/zobrazit, měnit šířku/výšku grafu, Drag & Drop pořadí + přístupné ovládání, responzivní PC/mobil, uložené rozložení pro uživatele a breakpoint, obnova defaultu, zachování po aktualizaci. Skrytí karty nikdy nevypne funkci. STOP a kritické chyby vždy viditelné.
- Nastavení: posuvník + přesný číselný vstup a jednotka u číselných hodnot, skutečné rozsahy backendu, strategie select, bool přepínač, čas/datum odpovídající picker. Uložit jen změny po potvrzení, zachovat draft při refresh. Nápověda na každé kartě všech pohledů: modální okno s podrobným srozumitelným popisem všech položek, dopady, rozsahy/jednotky/default, příklady, závislosti a bezpečnostní omezení.
- Trvale dostupná samostatná karta **Konfigurace napojení** v Nastavení automatizací (i když nechybí žádná povinná entita a bez prvního měření). Přehled skutečně namapovaných externích entit po skupinách Deye/SOC/BMS/výkony/FVE, HDO, spotové ceny dnes/zítra, Zappi/vozidlo, volitelné moduly, ovládací registry a notifikační služba podle zvoleného profilu. Zobrazit název, entity_id, hodnotu/jednotku, čas posledního platného měření, povinnost pro zvolenou funkci, stav dostupnosti a validace (chybí, nedostupná, neplatná, neaktuální, v pořádku, nepoužívá se); nesměšovat nenamapovanou a nedostupnou entitu. Z karty otevřít existující nativní HA konfiguraci (Nastavení → Zařízení a služby → Smart Energy AI → Konfigurovat), pro změnu použít týž OptionsFlow a bezpečnostní brány, žádné paralelní mapování ani bypass LIVE/pending/backup/recovery. Po uložení aktualizovat revizi mapování, validaci, self-check a stav karty. Zachovat výběr entit HA, opravu pouze chybějících i kompletní konfiguraci, nápovědu každé položky, responzivní/uložitelné rozložení. Ověřit přímo stav konfigurace; nepovažovat nenamapované volitelné moduly za chybu.
- Diagnostika zachovat všechny stávající možnosti, self-check, export kompletní, mazání, model a zálohy i v SIM/LIVE. Přidat samostatný export logů ZIP za 24 h/7/30 dní/vše, jasný rozsah, bez mazání. Záloha za běhu SQLite Backup API + konzistentní model/konfigurační revize, kontrolní součty, ověření obnovení. Nouzový export i při chybě DB.
- Karta úložiště: fyzická DB + WAL/SHM a indexy/režie, logická nekomprimovaná vs komprimovaná velikost srovnatelného payloadu, skutečná úspora, velikost kategorií (odhad označit), počet revizí/výpočtů/záznamů, průměrný denní přírůstek, odhad roku, graf 7/30/365 dní, velikost záloh a archivu, volno a integrita. Modelové odhady nesměšovat se skutečnou velikostí, nedostatek historie označit.

## 30 úseků (implementace + akceptace)
| Úsek | Blok/verze | Výstup / minimální akceptace |
|---|---|---|
| 01 | 1.3.1 | SQLite schéma a storage API; transakce, indexy, content-addressed komprimované BLOB, verzování a integrita. Test nové DB, restart, poškození, deduplikace, rollback; zatím bez přepnutí runtime. |
| 02 | 1.3.1 | Revize konfigurace, diffs a selektivní restore API s validací a generací; identické hodnoty nevytvářejí revizi, stará revize neměnná, návrat vytvoří novou. Test konfliktů a restartu; revize mapování i při uložení přes HA OptionsFlow. |
| 03 | 1.3.1 | Jednorázový převod 1.3.0 a přepnutí storage, kumulativní logování do DB. Ověřit všechny typy dat, chybu zápisu/pád/rollback, fresh install, přímý upgrade, archiv, nouzový log; bez importu 2.6.4. |
| 04 | 1.3.2 | Inventura rozhodovacích větví SIM/LIVE, čistá společná deterministická funkce, explicitní vstupní stav/čas/konfigurace. Golden scénáře. |
| 05 | 1.3.2 | Společný stavový automat, efektové adaptéry SIM a LIVE; hypotetický readback oddělený, STOP a recovery zachovány. Spy test nula fyzických zápisů SIM. |
| 06 | 1.3.2 | Společné plánování, adaptivita a učení, parity replay pro všechny režimy a chyby. Shoda návrhů při stejných vstupech a stavu; rozdíly jen skutečné fyzické efekty. |
| 07 | 1.3.3 | Matice priorit ruční prodej/nabití, baterie AI, domácnost NT, Auto NT/FVE/Grid, jedno vlastnictví; ověřit se 2.6.4 a zdokumentovat rozdíly. |
| 08 | 1.3.3 | Obousměrný souběh <=3 kW, šest registrů, nový fyzický readback, stabilita a STOP/FAST, obnova Low SOC; test obou pořadí startu. |
| 09 | 1.3.3 | Výpadek, restart, časové pojistky, BMS, stale data, konkurující řadiče, limity prodeje včetně rozsahu sale_after, chyba auditu. Fault injection a recovery. |
| 10 | 1.3.4 | Kalendářní horizont dnes/zítra, HDO a ceny, bezpečná automatická extenze, zachovat schválené okno. Test půlnoci, DST, chybějících cen. |
| 11 | 1.3.4 | Historie původního a aktualizovaného plánu + měřená skutečnost; neaktuální plán zobrazit bez spouštění; společná časová osa z vlastních režimů, ne z legacy pomocníků. |
| 12 | 1.3.4 | Kompletní audit každého přepočtu včetně odloženého a odmítnutého, provázat revizi/model/vstupy/výsledek/varianty; replay a export. |
| 13 | 1.3.5 | Inventura všech karet 2.6.4 (soubor 03_Prehled_a_plan.yaml a další); plné denní grafy dnes/zítra, společné cenové měřítko Kč/MWh, mezery a historie, detail Kč/kWh/SOC, reálné vs plán; test datové parity. |
| 14 | 1.3.5 | Layout engine pro všechny pohledy: viditelnost, resize, reorder, PC/mobil, verze layoutu, reset, neukrytelný STOP, dostupnost klávesnicí/dotykem; browser test persistence. |
| 15 | 1.3.5 | Všechny číselné parametry slider + přesné pole, validace, strategie a čas, nápověda každé karty, uložení draftu/revize; test úplnosti podle backend schématu; trvalá karta Konfigurace napojení s přehledem všech mapování, live validací a odkazem na původní OptionsFlow. |
| 16 | 1.3.6 | Porovnat ekonomický solver a strategie s 2.6.4, rezervu, ztráty, nákup NT/VT a účinnost; numerické golden testy. |
| 17 | 1.3.6 | Skutečná domácí bilance 7/30/60 dní, FIFO, peněžní tok vs marže, neznámé náklady, měřené pokrytí, výpadky/DST; test AC/DC a ceny. |
| 18 | 1.3.6 | Finanční přehled dnes/zítra, skutečnost vs odhad, denní i celkové hodnoty, původní detail plánů, rozdíly proti 2.6.4. |
| 19 | 1.3.7 | Ověřit učenou kapacitu, BMS, teplotu, účinnost, kvalitu vzorků, bez falešných dat SIM. |
| 20 | 1.3.7 | Historie Recorderu čtení, predikce FVE a spotřeby, chybějící wallbox/zdroj, dny/týden, trend a chyby odhadu; backtest. |
| 21 | 1.3.7 | Všechny stávající strategie a adaptivní pravidla, měřené odchylky, 95 %, noční fáze, notifikace; zobrazit naučené hodnoty a kvalitu. |
| 22 | 1.3.8 | Diagnostický přehled a samostatný log export, vyhledávání a filtry, nouzová cesta, období, zachovat kompletní ZIP, ruční mazání jen diagnostiky. |
| 23 | 1.3.8 | Karta úložiště: skutečné velikosti, komprese, odhady růstu, graf 7/30/365, počty, integrita, disk a archiv; browser test layout. |
| 24 | 1.3.8 | Historie revizí a přepočtů, pojmenování, diff, selektivní restore dialog, náhled a potvrzení, volitelný přepočet; bezpečnost a nápověda. |
| 25 | 1.3.9 | Konzistentní zálohy konfigurace/modelu/DB za běhu bez STOP, kontrola integrity a prostoru, exportní zámky; test současného provozu. |
| 26 | 1.3.9 | Obnova a rollback po chybě/pádu, reset modelu, zachovat historii a fyzickou recovery; audit a test poškozeného modelu. |
| 27 | 1.3.9 | Čistý HA, přímá aktualizace 1.3.0->aktuální, jednorázový převod, restart a idempotence; skutečný Core 2026.11/12 nebo aktuální podporované verze. |
| 28 | 1.3.10 | Úplná obsahová a funkční matice 2.6.4 vs integrace, porovnat zdroj i chování, všechny rozdíly doložit. |
| 29 | 1.3.10 | CI regresní/paritní/fault/browser/Core/Hassfest testy, zátěž a velikost DB, přímý upgrade, Marketplace metadata; zaznamenat reálné fyzické akceptační scénáře. |
| 30 | 1.3.10 | Finální audit a dokumentace, review změn, ověření tag/release a ručně schválené vydání. Neoznačovat za fyzicky ověřené bez Deye/Zappi testu. |

## Odloženo (Nice to have, mimo tento plán)
Editovatelný graf preferovaných časů nabíjení/prodeje, vlastní návrh vs AI/kompromis, procento splnění a kalibrovaná pravděpodobnost, učení uživatelských preferencí a úrovně samostatnosti LOW/MED/HIGH. Nepřidávat v těchto úsecích.

## Deník
- 2026-12-08 — 00: ověřen release v1.3.0 (draft=false, prerelease=false), commit tagu ba81d2fe3e5c54a2506aab90b275247cc54b7a68, výchozí main 7d183054ec165b6f10cb0c713c8969dc6b47a747. Prohlédnuty zdroje storage, migration, log, recovery, backup a startup. Dokumentační změna, žádný nový runtime test. Podrobnosti docs/STABILIZACE_00_INVENTURA.md. Další 01.

- 2026-12-08 — doplněno zadání 00: ověřeno v tagu v1.3.0, config_flow.py Options.async_step_init/full/repair_missing a busy(); frontend/panel.js configBlock() nyní ukazuje odkaz pouze při config_missing. Přidána trvalá karta Konfigurace napojení do úseku 15 a vazba revizí mapování na úsek 02. Zachovat jediný OptionsFlow a bezpečnostní brány. Pouze dokumentace; 30 úseků, další 01, bez runtime změn/testů.

- 2026-12-08 — 01 implementace: storage.py, test_storage_131.py, workflow stabilization-storage.yml, SHA256SUMS. Samostatné SQLite schéma 1, WAL, transakce, komprimované payloady s SHA-256, FK, event append/import dedup, statistiky a kontrola integrity. Zachován starý user_version a tabulky; bez automatické aktivace. Testy zatím čekají na Actions, žádná změna runtime/release.

- 2026-12-08 — 01 ověřeno na commitu 30e4aaacefdb9eed512552c4211c7c2c1f5ca45e: GitHub Actions 48015346287, job 147302959104, 9/9 úspěšných testů. 02: revisions.py a test_revisions_131.py; transakční CAS revize, diff, pojmenování, validovaný selektivní návrat bez změny nevybraných skupin, oddělený runtime. Čeká CI; napojení HA v 03, bez vydání.

- 2026-12-08 — 02 ověřeno 9790bfe39568225ccc30ef230ddab6de8ef60ce2, Actions 48017602349, job 147310383730: 15/15 OK. 03 staged import: storage_upgrade.py a test_storage_upgrade_131.py; ověřený ZIP před importem, SQLite online backup, zachování původních souborů, transakční import logů/modelu/revize, marker, retry, odmítnutí aktivní obnovy, bez fyzických příkazů. Neaktivovat, dokud nejsou zapojeny skutečné konfigurace, model, DB logy, export a bezpečná obnova DB bez ztráty kumulativního auditu. CI čeká.

- 2026-12-08 — 03 staged import test 993ac1f0f1d281f63c5fe8c5ce240b09fb0d183d, Actions 48018148065 job 147312198881: 20/20 OK. Přidán storage_runtime.py: mapování skutečných parametrů do skupin revizí, DB model, atomický checkpoint s revizí, příprava obnovy jen původních provozních tabulek bez ztráty nových auditů. Zpřísněna validace původní DB a atomický marker aktivace. Dosud nezapojeno do běžného startu; čeká cílené CI a napojení logů, HA a záloh.

- 2026-12-08 — 980809fad208e23059d3101bda57f6e20563d133 / CI 48019512137, 22/22 OK. Napojen start HA, konfigurace a checkpoint, DB model a audit, export, mazání logů, záloha a restore původních provozních tabulek bez mazání nových revizí a logů. Přidány testy a upraveny startup smoke testy; čeká CI, bez vydání.

- 2026-12-08 — 46ef472: cílené CI 48019995110 OK, skutečný Core 2026.11.0 a 2026.12.0 CI 48019995007 OK. Kompletní CI 48019995220: 222 testů, 1 chyba (mazání souborových logů při nečitelné DB), 36 skipped. Opraveno: nouzové mazání logů pokračuje a hlásí chybu DB; trvalá pojistka proti tichému vytvoření DB po ztrátě aktivního úložiště, checkpoint bez dlouhého zámku výpočtu. Opakované CI čeká.

- 2026-12-08 — funkční závěr bloku 01, commit 7fa1797cdc3ce4eb080fefea5ef3e7a9f842737e: Actions 48020749262 storage 25/25, 48020748991 kompletní 223 testů (187 OK, 36 přeskočeno), 48020748990 HA 2026.11.0 a 2026.12.0 OK (117 entit, SQLite revize OK, restart). Nastaveno číslo 1.3.1, bez release. Selektivní obnova revizí má interní API; uživatelský dialog a napojení obnovy mapování na OptionsFlow až 24. Přímý upgrade skutečné instalace tagu 1.3.0 přes Marketplace a fyzické zařízení neověřeny; syntetický vlastní převod otestován, širší upgrade akceptace v 27. Další 04 po ověření číslovacího commitu.

- 2026-12-08 — 1.3.1 číslovací commit 2ef52d26457aaf20fd623f744f6fa9663837e3d8 všechny tři CI OK. 04: docs/STABILIZACE_04_RIDIC.md, native_runtime.py, test_shared_controller_132.py. Explicitní deterministické rozhodnutí s kopií paměti, skutečný native.tick jej používá; nové testy replay, alarm, ownership a car guard. Čeká CI; 05 nezačínat bez ověření.

- 2026-12-08 — 04 ověřeno 602b790a516adc93e0e038ca6e9e2c9e54419a8e, všechny 3 CI OK. 05: simulation_runtime.py, Live.deliver, Live.tick, Journal už neprovádí samostatnou SIM arbitráž, panel zobrazuje společné rozhodnutí. Oddělený hypotetický stav, pouze registry, skutečné report timestamp a senzory, bez HA services/physical checkpoint; STOP ruší pouze hypotetickou transakci. Shoda house povelů a nulové fyzické zápisy testovány v CI po commitu. Inicializace a ruční přepočet plánu ještě dopracovat v 06.

- 2026-12-08 — 868c044: storage CI 48023280397 33 testů, jedna chyba v testu parity (produkční fixture měla default battery_ai, SIM house_nt). Opraven vstupní cfg testu, opakované CI čeká.

- 2026-12-08 — 05 opravená fixture d163364b0f31b29a790261d78526d1f34cd13aa9: storage, úplná CI a oba HA Core smoke OK. 06: planning_runtime.py a společná Journal.activation_preview; Live i SIM stejná počáteční kalkulace a request_manual, UI rozlišuje kandidáta a aktivní plán. Přidán replay sedmi režimů a test ručního přepočtu. Bez zásahu do fyzické recovery, bez změny release. CI čeká.

- 2026-12-08 — d00576a: cílené CI 48024372963 a oba HA Core 48024373046 OK; úplná CI 48024372957 233 testů, jedna chyba browser testu očekávajícího starou hlášku. Aktualizován test na kandidáta a ověření obou označení plánů. Čeká opakování CI.

- 2026-12-08 — závěr bloku 02, funkční commit a9635dd7b594fd2c8faab760995ec24f3c726d45: CI 48025002874 cílené OK, 48025002576 úplné 233/197 OK/36 skipped, 48025002774 oba skutečné HA Core OK. Nastaveno číslo 1.3.2, bez release. SIM používá tentýž native.tick/Live.send/restore a plánovací funkce, fyzické efekty odděleny, reálné SOC/výkony a timestamp neměněny. Hypotetický efekt nemůže potvrdit reálný tok; při chybějících reportech či konkurenčním řadiči se zobrazuje blokace, kandidát lze počítat. Při změně nastavení může být hypotetický běh znovu inicializován, bez přenosu hypotetických hodnot do LIVE. Replay všech 7 režimů je omezený na testované sekvence, podrobná matice souběhů/fault recovery až blok 03, fyzická zařízení a Marketplace neověřeny. Další 07 po ověření číslovacího commitu.

- 2026-12-08 — 07 rozpracováno: deklarativní `priority_matrix.py` společná pro nativní SIM/LIVE a archivní referenční koordinátor; manuální prodej výhradní, auto > domácnost > ruční nabití > AI, domácnost a souběh pouze po existujících fyzických bránách. Přidán `test_priority_133.py`, `docs/STABILIZACE_07_PRIORITY.md`, kontrolní součty a workflow. Čeká ověření Actions; skutečný archiv 2.6.4 FINAL OPRAVENO není v této relaci dostupný, úplná zdrojová parita neověřena. Žádná změna fyzické recovery, žádné vydání.

- 2026-12-08 — 07 výsledky commitu 1474c2d5f52fb0d88e908fb2417004937b8a2808: cílené testy 44/44 OK, syntaxe a SHA256SUMS OK; celá CI 48027205720 PASS (242 celkem, 206 OK, 36 skipped), skutečný izolovaný HA Core smoke 48027205716 PASS pro 2026.11.0 i 2026.12.0. Upozornění: v offline testech ResourceWarning ohledně neuzavřených SQLite spojení (ponecháno pro další audit). SIM/LIVE parity v regresních sekvencích bez nové fyzické akceptace. Matice priorit jako kód otestována, úsek 07 zůstává NEAKCEPTOVÁN do porovnání s přesným archivem 2.6.4. Žádný nový tag, žádný release.

- 2026-12-08 — 08 implementace na výslovný pokyn pokračovat, s otevřenou výhradou 07 (přesný archiv 2.6.4). Nové reporty všech šesti výkonových registrů po přípravě a všech šesti Charging registrů po enable; čerstvý vzorek BP po enable; poslední brána Grid/FAST kontroluje čas reportu. Zachována obnova a 30 s stabilita. Změny native_runtime.py, live.py, test_dev4.py; CI zatím neověřeno. Bez release.

- 2026-12-08 — 08 ověřeno: commit 255aab0, všechny tři CI 48029039200/48029039261/48029039329 success. 09 implementace: bezpečný rozsah sale_after 0–20 W, načtení historické hodnoty mimo rozsah se STOP a zachováním recovery, bezpečný fallback obnovy exportu, STOP při zpětném skoku času nebo výpadku cyklu >300 s. Přidány čtyři fault/regresní testy. Dosavadní BMS, stale, audit a vlastnictví kryty existujícími testy; čeká nové CI. Bez release; verzi neměnit před akceptací.

- 2026-12-08 — 09 CI 48029501307/48029501315/48029501348 success. Blok 04, první implementační změny 10–12: kalendářní sloty dnes/zítra včetně DST a chybějících cen, extenze pouze do plného konce dne, vlastní časová osa, zachování posledního kandidáta pro zobrazení, evidence výpočtů kandidátů a adaptivních pokusů. Přidány testy kalendáře. Zatím čeká CI; úplná auditní parita všech cest a persistentní historie/replay ještě neakceptovány. Bez release.

- 2026-12-08 — CI 48030081015/48030080979 failed: náhodné manual_request_id porušilo deterministickou paritu SIM/LIVE; HA smoke 48030080821 success. Oprava: deterministické ID, trvalé uložení posledního kandidáta a forecastů schválených plánů, evidence UI/activation preview včetně odmítnutí, offline replay z uložených vstupů a kontextu, regresní test. Nové CI čeká. Bez release.

- 2026-12-08 — revize bloku 04 po CI 48030710872 failed (2 původní testy no-write UI preview). Původní testy zachovány. Náhled znovu čistě read-only; aktivní schéma sekce 01 nyní používá plan_runs/plan_variants s komprimovanými payloady, vazbou na existující revize, záznam odmítnutého kandidáta, adaptivní varianty a export plan_runs.jsonl. Nové testy integrity a rollback. Toto je opravný commit, ne akceptace 10–12; další ověření po CI. Bez release.

- 2026-12-08 — opravný commit 81f849d ověřen: cílené 50/50 (48032794462), úplná regrese 254 celkem / 218 OK / 36 skipped (48032794370), oba HA Core smoke 48032794414 success. Oba původní no-write preview testy OK. Úsek 10 samostatná revize: úplné kalendářní HDO intervaly a ceny, smíšené čtvrthodiny s délkou NT, výchozí auto_doplnit zapnuto (explicitní uložené off respektováno), oprava převodu epoch cen schváleného plánu na ISO baseline, reálný test extenze bez přepisu oken, neúplných cen a retry po půlnoci. Čeká CI; 11–12 zatím neuzavírat. Bez release.

- 2026-12-08 — 10 f68a901 ověřen všemi CI 48033408905/48033408646/48033408915. Úsek 11 samostatně: oddělené denní záznamy candidate/SIM/LIVE, neměnný původní plán, poslední aktualizace a uplynulá prognóza bez vymyšleného SOC; dostupnost/stale; skutečné vzorky po 15min slotech s validací časů, bez interpolace; časová osa z vlastních režimů a skutečné/hypotetické fáze řadiče. Data jsou připravena pro UI úseku 13. Test restartu, historie a vlastní časové osy. Čeká CI. 07 stále výhrada přesného ZIPu; bez release.

- 2026-12-08 — 11 CI všechna success. Úsek 12: explicitní UI náhled auditovaný odděleně od čisté funkce; kliknutí přepočtu uložené před výpočtem, ID sdílené s adaptivním SIM požadavkem; výsledek propojený s požadavkem, stav dokončen/odmítnut, návrh LIVE finalizován až po persist; replay a export propojených výsledků, trace i při výjimce. Testy na aktivní SQLite, export, read-only náhled, finalizace. CI čeká, bez release.

- 2026-12-08 — 12 d6200de: cílené 57/57 48034863765, úplné 48034863513 a Core 48034863677 success. Závěrečné doplnění životního cyklu ručního přepočtu: finalizace po přijetí/STOP/vypršení, odmítnutý klik SIM s důvodem, vazba pouze na skutečně čekající ruční požadavek, regresní test s aktivní SQLite. CI nového commitu zatím čeká. Bez release.

- 2026-12-08 — b8dc2f6 CI 48035473419 (58/58), 48035473471 (262 celkem, 226 OK, 36 skipped), 48035473379 oba Core success. Závěrečná revize 12: auditní solver trace oddělen od vykonatelného plánu; explicitní incomplete timeout a důvod ekonomického odmítnutí; deduplikované přímé FK modelu, předchozího plánu a variant, čtení staršího formátu; restart uzavírá nepotvrzené requested/proposed bez automatického provedení. Testy a docs/STABILIZACE_10_12_PLANNING.md. CI čeká, bez release.

- 2026-12-08 — závěr přepracování bloku 04: 81f849d (oprava read-only preview), f68a901 (10), 228452f (11), d6200de, b8dc2f6, 799d02f (12). Všechny finální CI 48036200765/48036200605/48036200642 success, 61/61 cílených, 229 OK / 36 skipped / 0 failed z 265; HA Core 2026.11.0 a 2026.12.0 OK. Akceptace 10–12 na úrovni vývoje; žádná fyzická zkouška, žádná úplná shoda se zdrojovým ZIPem 2.6.4. Nové denní agregace vznikají od nasazení, původní uložené snapshots/forecasts zůstávají. Další krok dle uživatele: formální výhrada bloku 03, následně 13. Bez vydání a bez přečíslování před vyřešením 03.

- 2026-12-08 — na požadavek uživatele zaveden povinný GitHub handoff: AGENTS/README rozcestník, docs/vyvoj/PREDANI.md, POSTUP.md, ZNALOSTI.md. Předchozí dokumentační commit 6600b53 všechny tři CI success (48036562313/48036562396/48036562248). Žádná implementace bloku 05 ani změna verze; další krok a výhrady v PREDANI. Záznam změn požadavků, chyb, výsledků a rozhodnutí povinný i při přerušení.

- 2026-12-08 — zahájena revize 03 dle uživatele, základ a0547f8, všechny CI 48037700759/48037700570/48037700595 success. 07: oprava ochrany domácnosti při čekání auta; testy priority a nepřevzetí cizího FAST/Grid, viz STABILIZACE_07_PRIORITY. Přesný archiv opět nedostupný (Project/Library a lokální soubory), akceptační výhrada ponechána. CI čeká, dále 08 pouze po zelených testech a v rámci výslovně vyžádané revize 03.

- 2026-12-08 — d0c6f49 cílené 48038542860 success, úplná CI 48038542827 failed (test_house_off_does_not_stop_grid: první run je nyní house). Test zpřesněn a rozšířen o skutečný car/run, FAST a zachování původního Low SOC; původní závěrečné aserce neměněny. Čeká opakování CI, 08 ještě nezahájen.

- 2026-12-08 — 07 d0e833c CI 48038989047/48038989087/48038989036 success, regrese 267 celkem, 231 OK, 36 skipped. Přesný ZIP stále chybí, 07 neuzavřen. 08 revize: nové BP hlášení až po začátku 30s pozorování; čerstvost BP 90s; last-moment recovery dependency gate, bezpečné disable/STOP bez této závislosti, finální ověření snapshotu a test změny Grid po auditu. Viz STABILIZACE_08_OVERLAP.md. CI čeká; 09 po kontrole.

- 2026-12-08 — 08 dc87cb9 CI 48039517384/48039517369/48039517333 success. 09 samostatná revize: audit rozhodnutí/snapshotu/confirm musí uspět před novými povely, recovery nezávislá; STOP z adaptivity, opětovná kontrola před snapshotem, invalidate observation při chybných vstupech, monotonic watchdog; migrace starého sale_after v SQLite novou revizí bez mutace historické. Testy fault a DB, docs/STABILIZACE_09_SAFETY.md. Čeká CI. 07 přesný ZIP chybí, blok 05 nezačínat, bez release.

- 2026-12-08 — 09 db27482 cílené 48040168463 success; statická kontrola nové revalidace odhalila možnost odlišného sale key při skutečném plynoucím čase, opraven dočasný kontext a přidán test posunu mezi rozhodnutím a snapshotem. Další CI čeká, bez vydání.

- 2026-12-08 — závěr revize 03: d0c6f49, d0e833c (07), dc87cb9 (08), db27482, e6283cc (09). db27482 CI 48040168463/48040168483/48040168470 success (275/239 OK/36 skipped); finální e6283cc všechny CI 48040443149/48040443257/48040443309 success, 64/64 cílených, 276 celkem / 240 OK / 36 skipped / 0 failed. Oba HA Core 2026.11.0 a 2026.12.0 úspěšné. 08 a 09 technicky přijaty; 07 zdrojová výhrada trvá, žádná fyzická zkouška, manifest 1.3.2, release v1.3.0 beze změny. Dále získat přesný ZIP a doložit paritu 07; 05 nezahájeno. Viz aktualizované předání a dokumentaci 07–09.

- 2026-12-08 — uživatel poskytl referenční ZIP 2.6.4 FINAL OPRAVENO (4), ověřeno 88/88 SHA256 a CRC, záznam docs/vyvoj/REFERENCE_264.md. Zachovat lepší bezpečnost a architekturu nové integrace; zdrojová reference není požadavek na návrat ke starému řešení. 07 nyní čeká na dokončení porovnání, nikoli na získání souboru v tomto chatu. Základ 223f656 CI 48040962667/48040962638/48040962660 success. Pouze dokumentace, bez změny verze a release.

- 2026-12-08 — ZIP (4) znovu otevřen a porovnán, 07 technicky přijato, O01 uzavřeno. Zachovány nové přísnější mechanismy; house-only před samostatným ručním nabitím je doložená konzervativní odchylka. 12/30 technicky uzavřeno (40 %). 9e88950 všechny 3 CI 48042976300/48042974466/48042974523 success. Archiv nezveřejněn kvůli provozním identifikátorům; dokumentace bez citlivých údajů. Na pokyn uživatele dále blok 05, po úsecích 13–15; číslování 1.3.3/1.3.4 sjednotit před/ při závěru dalšího bloku, bez release.

- 2026-12-08 — 13 implementace po zdrojovém porovnání 07 c6b5f43. Sanitizovaná inventura všech tří pohledů v docs/STABILIZACE_13_UI.md; frontend calendarChart používá celý kalendář i historii, jednotka Kč/MWh společná pro oba dny, chybějící ceny/NT a vzorky oddělené, původní/aktualizovaný plán a aktuální hypotetický nebo schválený zdroj, detail SOC a Kč/kWh, planEvidence a stav časové osy. Browser test test_ui_135.py. Čeká CI, 14 nezahajovat před ověřením. Manifest zatím 1.3.2, bez release.

- 2026-12-08 — 13 všechny CI success. 14: společný layout engine na 4 pohledech, verze 1, desktop/mobile, přesun, šířka, viditelnost, reset, trvalá SQLite revize/CAS, chráněné bezpečnostní karty. Testy browser a storage; docs/STABILIZACE_14_LAYOUT.md. CI čeká. 15 nezačínat před kontrolou; bez release.

- 2026-12-08 — 14 uzavřen, 2892969, tři CI success. 15 implementace nastavení, posuvníky + přesné hodnoty, nápověda a inventura mapování; změny přes existující OptionsFlow, testy browser a readback. CI čeká.

- 2026-12-08 — blok 05 funkční commit 508c251, storage 48046755552/full 48046755583/Core 48046755788 success, 281/245 OK/36 skipped. Přehled mapování pouze čtení, OptionsFlow zůstává jediná cesta změn. Všechny 66 nápovědy ověřeny proti schématu. Číslo sjednoceno na 1.3.5 v manifest/const/frontend, aktualizovány testy a doplněn automatický test úplnosti. Kontrolní CI číslovacího commitu čeká; žádný release. Po ověření pokračovat 16 (ekonomika).

- 2026-12-08 — závěrečná CI 1.3.5 (1c79536): 48047354365/48047354349/48047354347 success. Úsek 16: přesný referenční ZIP (4) znovu otevřen, solver a strategie porovnány. Oprava rozdělení schválených cen přes půlnoc, denní gate před zaokrouhlením a neplatná kapacita/SOC/účinnost. Golden testy test_economics_136.py, docs/STABILIZACE_16_ECONOMICS.md. CI čeká; 17 nezačínat před ověřením.

- 2026-12-08 — 16 všechny CI success; 17 skutečné AC/DC účetnictví, odstranění mazání historie, nové reporty, FIFO pořadí, časové mezery, neoceněné toky. Testy ActualAccounting, docs/STABILIZACE_17_LEDGER.md. Čeká CI, 18 nezačínat. Bez release.

- 2026-12-08 — 17 všechny CI success. 18 finanční prezentace dneška/zítřka a 7/30/60/celkem, původní/poslední plan detail per-source, známý subtotal vs neznámá cena, FIFO vs cash, gate vs kalendářní tok. Testy FinancialPresentation a FinancialBrowser, docs/STABILIZACE_18_FINANCE_UI.md. Čeká CI. Bez release.

- 2026-12-08 — blok 06 funkční commit 599e708: storage 48050448339, plná CI 48050448282 (299 celkem, 263 OK, 36 skipped, 0 failed), oba Core 48050448259 success. Číslo sjednoceno na 1.3.6, doplněny součty přípojky a explicitní den bez plánu, odstraněna duplicitní tabulka při novém API, historie uvedena přesně bez zpětného účtování Recorderu. Reference 2.6.4 energie_bilance_site.py 242–396 prováděla backfill/repair starých dnů s nastavenými sazbami; integrace záměrně ponechává pouze vlastní doloženou evidenci a nevyplňuje staré mezery současnou cenou. Jde o výslovný rozdíl, nikoli plná parita historie. Kontrolní CI číslovacího commitu čeká; bez release. Další 19 po ověření a pokynu uživatele.

- 2026-12-08 — 1.3.6 závěrečný commit 7e350be, CI 48051075798/48051075698/48051075877 success. 19 implementace kvality fyzických vzorků, DC kapacity, BMS/teploty a přírůstkové účinnosti z potvrzeného LIVE ledgeru. Testy PhysicalLearning, docs/STABILIZACE_19_LEARNING.md. CI čeká; 20 po ověření. Bez release.

- 2026-12-08 — 19 všechny CI success; 20 implementace skutečné historie, distinct reports, epoch evidence DST, archivace mapování, Recorder změny car, predikce a walk-forward backtest. Testy ForecastLearning, docs/STABILIZACE_20_FORECAST.md; CI čeká. 21 nezačínat před kontrolou.

- 2026-12-08 — 20 všechny CI success; 21 měřené AC odchylky, čerstvé SOC hranice, pasivní test a jeho adaptivní trigger, fyzické 95 %, testy strategií a zobrazení kvality učení. Dokumentace STABILIZACE_21_ADAPTIVE.md; CI čeká. Teprve po akceptaci 1.3.7. Bez release.

- 2026-12-08 — blok 07 funkční commit 37b11b4, storage 48057458801/full 48057458697 (322/286 OK/36 skipped)/Core 48057458857 success. Sjednocena 1.3.7, doplněn read-only stav odchylky s expirací 90 s, pozorování i bez povolené notifikace, blokované vstupy zneplatní aktuální odchylku, audit power notification před odesláním, dodatečné testy ziskového scénáře a expirace. Původní pokus o hromadný zápis překročil limit volání, druhý narazil na textovou kotvu; HEAD ověřen nezměněný, finální atomický commit ze dvou stromů. CI číslovacího commitu čeká. Výhrady: žádná fyzická zkouška, skutečná telefonní notifikace nebo dlouhodobá kalibrace; růst modelu a payloadů z nepromazávané historie auditovat v 28. Další 22 po ověření a pokynu. Bez release.

- 2026-12-08 — 1.3.7 závěrečná CI 124fccb 48059008083/48059007467/48059007516 success (324/288 OK/36 skipped). 22 samostatný log export, hledání, filtry, nouzový režim, bezpečné mazání; docs/STABILIZACE_22_LOGS.md a test_diagnostics_138.py, CI čeká. 23 až po ověření.

- 2026-12-08 — 22 první CI 48062800216 selhala (108 testů, 3 chyby): zipfile nepovoluje současné zapisovací handly. Oprava: oddělený dočasný stream pro unknown_time, po uzavření logs přidán do ZIPu, bez změny testů. Další CI nutná; 23 zatím nezahájen.

- 2026-12-08 — 22 opravená CI success. 23 storage_report.py, skutečné soubory, počty, komprese, denní měření, graf a podmíněný odhad růstu, browser test; docs/STABILIZACE_23_STORAGE.md. CI čeká. Bez release.

- 2026-12-08 — 23 všechny CI success. 24 revize, diff, selektivní bezpečná obnova, pojmenování, historie přepočtů, nezávazný přepočet STOP. Mapování samostatně přes HA reload, ne atomicky s ostatními skupinami. docs/STABILIZACE_24_REVISIONS.md. CI čeká, bez release.

- 2026-12-08 — 24 první cílená CI 48064824358 selhala (114 testů, 1 chyba): redakce tokenu náhledu skryla CAS otisk. Oprava výhradně v návratové hodnotě preview, obecná redakce auditu zachována. Test nezměněn; čeká opakování CI.
