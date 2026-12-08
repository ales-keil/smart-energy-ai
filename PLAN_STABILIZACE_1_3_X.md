# Smart Energy AI — závazný stabilizační plán 1.3.x
Aktualizace: 2026-12-08. Plán 00 + 30 pracovních úseků / 10 bloků. Výchozí vydání v1.3.0 (standardní release, bez RC), commit ba81d2fe3e5c54a2506aab90b275247cc54b7a68. Repo ales-keil/smart-energy-ai. Vývojová větev stabilization-1.3.x; main je rozcestník a vydaný základ. Tag neměnit. Tento plán nahrazuje PLAN_11_BLOKU.md jako zadání; starší plán je historický.

## Stav a pokračování
- [x] 00: zadání, rozdělení, předávací dokumentace a inventura dat (viz docs/STABILIZACE_00_INVENTURA.md).
- [x] 01: izolovaná storage vrstva, CI 48015346287, 9/9 testů OK, kontrolní součty a syntaxe OK.
- [x] 02: samostatné API revizí, CI 48017602349, 15/15 kumulativních testů OK. Napojení skutečných nastavení a mapování zbývá v 03.
- [x] 03: runtime SQLite, převod vlastních dat, revize, model, logy a obnova; funkční commit 7fa1797, storage 25/25, plná CI 223/187 OK/36 skipped, oba HA Core smoke OK. Verze 1.3.1 na vývojové větvi; číslovací commit 2ef52d2: všechny CI 48021351149/48021351179/48021351193 úspěšné.
- [x] 04: deterministický decision_frame, CI 48022513101/48022513095/48022513099 OK (227 testů, 191 OK, 36 skipped).
- [x] 05: společný stavový automat a hypotetický efektový adaptér; d163364b, CI 48023522825/48023522885/48023522941 OK.
- [ ] 06: společný počáteční plán, adaptivní požadavek, odlišení kandidáta od aktivního plánu a replay všech režimů; čeká CI. 07–30 čekají. Stav vydané verze nezměněn, žádné nové release.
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
