# Technické poznatky a otevřené výhrady

Živá znalostní báze. Aktualizovat při každém důležitém zjištění a rozhodnutí. Závazné požadavky jsou v [plánu](../../PLAN_STABILIZACE_1_3_X.md), aktuální postup v [PREDANI](PREDANI.md). Zde jsou ověřitelné důvody a odkazy, nikoli náhrada zdrojového kódu.

## Architektura a neměnné zásady
- Nativní HA Marketplace přes GitHub; ne HACS, ne ruční instalace. 2.6.4 je funkční předloha, ne runtime závislost. Převod pouze vlastních dat 1.3.0, s ověřenou zálohou.
- STOP / SIM / PRODUKCE (LIVE): společný řadič a plánování, pouze rozdílné efektové adaptéry. SIM bez fyzických služeb a bez syntetického SOC pro učení/účtování. STOP nikdy neblokuje bezpečnou obnovu.
- Deye/Zappi: jeden vlastník, nový readback, čerstvé senzory, BMS, HDO, časové pojistky, STOP/FAST, bezpečný souběh baterie s autem nejvýše 3 kW a zachování původního Low SOC. Nezaměňovat nastavený limit s fyzickým měřením.
- Jedna SQLite `comparison.sqlite`, content-addressed payloads, revize konfigurace/modelu, plan_runs/plan_variants, kumulativní historie. Atomický samostatný fyzický recovery journal zachovat.
- Celé dny Europe/Prague včetně DST 23/25 h. Neznámé hodnoty null, nula jen při skutečné nule. Kandidát, schválený plán, prognóza a naměřená skutečnost musí zůstat oddělené.

## Mapa kódu (ověřit proti aktuálním zdrojům)
| Oblast | Soubory a technická dokumentace |
|---|---|
| SQLite, revize, upgrade | storage.py, revisions.py, storage_runtime.py, migration.py, journal.py; [inventura 00](../STABILIZACE_00_INVENTURA.md) |
| Společný řadič | native_runtime.py, live.py, simulation_runtime.py, planning_runtime.py; [úsek 04](../STABILIZACE_04_RIDIC.md) |
| Priority | priority_matrix.py, mode_coordinator.py; [úsek 07](../STABILIZACE_07_PRIORITY.md) |
| Plánování a audit | planning_history.py, adaptive_runtime.py, compare.py, journal.py, engine/energy_plan_policy.py, engine/nt_baterie.py; [10–12](../STABILIZACE_10_12_PLANNING.md) |
| UI / mapování | frontend/panel.js, config_flow.py, __init__.py, adapter.py, device_profile.py; [ENTITY](../../ENTITY.md) |
| Diagnostika / zálohy | runtime_audit.py, journal.py, model_store.py, data_backup.py; [DIAGNOSTIKA](../../DIAGNOSTIKA.md) |

Python soubory výše relativně k custom_components/energie_ai_sim. Testy v kořeni repozitáře, přesné příkazy v .github/workflows. Není dovoleno odvozovat runtime chování jen z této tabulky.

## Důležité poznatky z oprav
| ID | Zjištění | Oprava a důkaz |
|---|---|---|
| K01 | Náhodné ID ručního přepočtu narušilo SIM/LIVE parity. | d40e02f a následná revize: deterministické ID ve společné logice, unikátní ID auditu mimo rozhodování. |
| K02 | Zápis do DB uvnitř čistého náhledu porušil no-write kontrakt (CI 48030710872). | 81f849d obnovil čistý preview_plan; d6200de oddělil explicitní audited_preview_plan. Původní testy test_stage5_120.Preview zachovány, poslední regrese success. |
| K03 | Audit původně nepoužíval připravené tabulky bloku 01. | 81f849d a 799d02f: plan_runs/plan_variants, reference a komprimované payloady; rollback a replay testy test_planning_134.py. |
| K04 | Při přepočtu se ztrácely předchozí intervaly grafu. | 228452f: plan_history po dnech, původní/latest/elapsed a skutečné slotové vzorky; nové agregace vznikají od nasazení, původní snapshots/forecasts zůstávají. |
| K05 | Pokračování bez plné akceptace vedlo k opakování práce. | Blok 04 přepracován po úsecích 10, 11, 12; povinný postup POSTUP.md. Zelené CI neuzavírá nedoložené požadavky. |

## Otevřený registr (nezaměnit se seznamem potvrzených defektů)
| ID | Stav / dopad | Další krok |
|---|---|---|
| O01 | Výhrada 07: přesný referenční ZIP 2.6.4 FINAL OPRAVENO nebyl dostupný. | Porovnat se zdrojem, nikoli pouze controller264 nebo 2.6.3; výsledek zaznamenat. |
| O02 | 08–09 po revizi technicky přijaty, všechny CI success. Blok 03 formálně otevřen pouze přes O01. | Akceptace 08–09 doložena dokumentací a finální CI e6283cc; fyzické zkoušky viz O03. |
| O03 | Fyzický Deye/Zappi neověřen; mock a izolovaný HA smoke nejsou provozní zkouška. | Kontrolovaná fyzická akceptace s uživatelem, žádný automatický start LIVE. |
| O04 | Přímý upgrade skutečné instalace 1.3.0 přes Marketplace neověřen. | Úsek 27/29 dle plánu; záloha, přímá aktualizace a rollback. |
| O05 | Upozornění ResourceWarning neuzavřených SQLite spojení v dřívějším CI 07. | Při auditu úložiště zjistit reprodukci a skutečný stav; neoznačovat za opravené bez důkazu. |
| O06 | 1.3.3/1.3.4 dosud nepřečíslované kvůli výhradě 03. | Verzi sjednotit až po akceptaci; nepovažovat za release. |
| O07 | Nové API pro celodenní grafy není dosud kompletně napojené do UI. | Úsek 13, inventura 2.6.4, grafy a parita dat. |

## Závazné uživatelské požadavky pro následující UI
Převzít obsah původních pohledů 2.6.4, nikoli nutně rozložení. PC i mobil; dnes a zítra celé dny, stejné cenové měřítko Kč/MWh; podrobná nápověda u každé karty, resize/reorder/hide, uložené rozložení, trvalá karta Konfigurace napojení a skutečná validace mapování, slider plus přesný číselný vstup. STOP a kritické chyby neskrývat. Podrobné podmínky výhradně z plánu 13–15. Zatím žádná nová implementace.

## Jak přidat poznatek
Datum, ID, fakt nebo hypotéza, zdroj (soubor/commit/test či požadavek uživatele), dopad, rozhodnutí, ověřovací důkaz, další krok. Po vyřešení výhradu označit uzavřenou s odkazem; nemaž historii. Citlivé podklady ponechat mimo veřejný GitHub, zapsat pouze bezpečný souhrn.

- 2026-12-08 K06: house_nt z idle dříve čekala na car guard, nyní bezpečně přebírá Low SOC pouze při STOP/no_grid a bez cizího snapshotu. Viz úsek 07; nové testy čekají CI. O01 trvá.

- K07: fáze run sama neurčuje vlastníka; test při více požadavcích musí čekat na konkrétní kind/owners i phase a ověřit skutečné povely. CI 48038542827 zachyceno, nový test zachovává původní aserce.

- K08: poslední readback musí platit i při obnově, ne pouze při FAST. Nová brána závislých zápisů nepřekáží safe STOP/disable, kontroluje stav znovu bezprostředně před povely a před ukončením snapshotu. Viz STABILIZACE_08_OVERLAP.md, testy čekají CI.

- K09: samotná oprava live_state.json neřeší starý autoritativní config SQLite. Nová safety_sale_after_upgrade revize opravuje pouze dříve legální rozsah >20 W, ruční prodej deaktivuje, STOP, zachovává historii. K10: audit failure před rozhodnutím/snapshotem/confirm musí zastavit nové povely, nikdy neblokuje safe recovery. Watchdog doplněn monotonic a revalidace po adaptivitě. Viz STABILIZACE_09_SAFETY.md, čeká CI.

- K11: testy s fixním časem mohou přehlédnout rozdílný klíč ručního prodeje po asynchronním auditu; revalidace používá původní čas záměru, timer commit až po přijetí. Přidán test posunu času.

- 2026-12-08: K06–K11 ověřeny v závěrečné CI e6283cc (64/64 cílených, 240 OK, 36 skipped, oba HA Core success). O02 technicky uzavřeno, O01/O03/O04/O06/O07 nadále otevřené. Žádné skutečné zařízení připojeno.

- 2026-12-08 — O01 aktualizována: referenční archiv dodán, CRC a 88/88 SHA256 OK; zbývá úplné porovnání 07. [REFERENCE_264](REFERENCE_264.md) obsahuje ověřené poznatky, identifikaci archivu a inventuru UI. Zachovat vylepšené ochrany (3 kW skutečná DC mez místo 3,3 kW tolerance, čerstvý readback, export 0–20 W, společný řadič). Původní záznamy o nedostupnosti jsou historické.

- O01 uzavřena 2026-12-08 po porovnání skutečného ZIPu (4), viz STABILIZACE_07_PRIORITY.md. O02 technicky uzavřeno, O06 již není blokováno O01; verzi je nutné sjednotit v kontrolovaném commitu. K12: starý ruční plán mohl být vyňat z ai_block, nový house-only má konzervativně přednost před samostatným nabitím; záměrná odchylka, bez oslabení recovery. Archiv nezveřejňovat s konkrétními identifikátory a replay daty.

- K13: 13 grafy musí číst autoritativní calendar_days/plan_history, ne odvozovat ceny nebo skutečnost z posledního plánu. Společný cenový rozsah obou dnů, DST, mezery, 0 Kč/MWh je skutečná nula. Oddělené body měřeného výkonu a SOC. Viz STABILIZACE_13_UI.md a test_ui_135.py. Čeká CI.

- K14: layout nesmí skrýt STOP, kritické chyby ani měnit runtime. Trvalý formát 1, dva profily, CAS existující config revize; uložení pouze skupiny layout. Layout společný pro instalaci. Viz STABILIZACE_14_LAYOUT.md. Čeká CI.

- K15: čísla posuvníkem i přesně, ukládání a validace backendem; mapování je read-only diagnostika aktuálních entit, změny výhradně v nativní konfiguraci. Stav OK není autorizace LIVE. Viz STABILIZACE_15_SETTINGS.md.

- K16: blok 05 funkčně uzavřen 508c251 (281/245 OK/36 skipped, všechny CI success); verze 1.3.5 sjednocena až po akceptaci 03–05. Číslovací CI ověř dle HEAD. Přesná kompletnost nápovědy backendu testována automaticky; referenční inventura zůstává sanitizovaná.

- K17: oba zdroje (2.6.4 a 1.3.5) dělily výnos přes půlnoc průměrnou cenou celého okna; nově ocenění schválených epoch čtvrthodin, gate bez zaokrouhlení, neplatná účinnost neplánuje. AC okna nekrátit účinností podruhé. Viz STABILIZACE_16_ECONOMICS.md; čeká CI.

- K18: ledger dříve mazal starší dny, opakovaný poll počítal energii a FIFO komprese změnila pořadí. 17 uchovává historii, vyžaduje nové reporty, zachovává loty, rozděluje mezery podle dne, odděluje neoceněné toky a nealokované náklady. Staré chybějící detaily nedopočítávat. Čeká CI.

- K19: finanční kalendářní tok a obchodní den mají jinou alokaci nákupů; UI je odděluje. Neznámé částky null, známé subtotály samostatně, žádný součet přípojky a obchodu. Nový denní finanční detail pouze ze stejného ID plánu, ne z aktuální ceny. Viz STABILIZACE_18_FINANCE_UI.md. Čeká CI.

- K20: blok 06 funkčně uzavřen 599e708, všechny CI success, 299/263 OK/36 skipped. 1.3.6 číslovací CI ověř dle HEAD. Reference 2.6.4 energie_bilance_site.py měla Recorder backfill; neprovádět automatický přepočet staré historie aktuálním tarifem. Přesná fakturační bilance není garantována, chybějící historická data zůstávají neznámá. Dále 19 až na pokyn uživatele.

- K21: fyzické AC/DC přírůstky dříve nebyly přímo využity pro model účinnosti; 19 nová měřená evidence, min 5 kWh oběma směry, reset bez reimportu, čerstvé jednotky/teploty/SOC. Žádné hypotetické potvrzení pro učení. CI čeká.

- K22: forecast polling nesmí navyšovat pokrytí; epoch evidence odděluje podzimní fold, zdroje při změně mapování archivovat. Recorder nesmí extrapolovat wallbox přes nový report/platnost. Chyby obou veličin a walk-forward z minulých dnů, bez aktuálního trendu v backtestu. CI čeká.

- K23: odchylku výkonu neodvozovat z neporovnatelných AC/DC nebo starého reportu. 21 skutečný AC tok a debounce, návrat jen novým reportem, SOC na/po konci okna. Pasivní 5min test z fyzických registrů, nový trigger jednou, strategie zachovány. Learning UI uvádí zdroj a kvalitu. CI čeká.

- K24: blok 07 funkčně uzavřen 37b11b4, všechny CI success, 322/286 OK/36 skipped. 1.3.7 číslovací CI ověř dle HEAD. Přehled skutečné odchylky expiruje po 90 s, neznámé nevydává jako aktuální. Notifikace vyžaduje audit. Dlouhodobá fyzická přesnost a růst modelu otevřeny; další 22 až na pokyn uživatele.

- K25: samostatný ZIP logů má čas od aktuálního okamžiku, ne posledního měření; unknown čas zvlášť, partial při DB chybě. Úplný ZIP zachován. Vyhledávání omezené; export bez mazání. CI čeká.

- K26: storage_stats tabulka dříve neplněna; denní skutečné snímky, bez backfillu, komprese unikátních payloadů, odhad růstu packed od 3 bodů/2 dnů, odlišit WAL a celkový disk. CI čeká.

- K27: revize obnovovat pouze ve STOP s CAS a tokenem náhledu, žádné oživení transakce. HA mapování samostatný reload, nelze atomicky s dalšími skupinami. Nezávazný přepočet v STOP; historie výpočtů zachována. CI čeká.

- K28 (blok 08): zipfile nepovoluje dva souběžné write handly; unknown_time se ukládá do samostatného dočasného streamu. Redakce auditu nesmí skrýt CAS otisk vracený z preview; ostatní redakce zachována. a47f35c všechny CI success. Mapping restore zvlášť přes HA reload. Self-check musí kontrolovat autoritativní SQLite model, nikoli odložený legacy JSON. Limity skenu se vztahují i na nevyhovující řádky. Finální CI 1.3.8 ověř dle HEAD. Dlouhodobý růst a výkon měřit, ne extrapolovat bez dostatku vzorků.

- K29 (25, čeká CI): kopie aktivní DB musí používat jeden čtecí WAL snapshot; model, config a DB audit odvozovat z této kopie, ne z měnící se živé DB. Externí soubory a recovery audit mají vlastní okamžik zachycení, nikdy nepřehrávat. Konzervativní odhad prostoru a 512 MiB rezerva nejsou garantovaná rezervace. Limit kopie 120 s, velké DB a reálná zátěž zatím neověřeny. Při chybě nepublikovat neověřený ZIP ani měnit ukazatel poslední zálohy. Změny restore patří až do 26.

- K30 (25): samostatná záloha modelu musí používat stejný exportní zámek, zachytit autoritativní model a validovat obě připravené kopie před publikací; neplatná aktivní DB nesmí způsobit zálohu prázdného nebo legacy modelu. Po validaci staging je archiv a latest publikován samostatnými atomickými kroky, nikoli jednou cross-file transakcí. Při chybě druhého rename může zůstat nový platný archiv a staré latest. Náprava po pádu během restore je úsek 26. CI revize čeká.

- 25 revize 68b25e9: 48070219260 success, 48070219243 success, 48070219281 success (344 celkem / 308 OK / 36 skipped / 0 failed); 121/121 cílených, [akceptační matice](../STABILIZACE_25_BACKUP.md). K29–K30 technicky ověřeny. Žádný fyzický provoz ani benchmark velké DB. Otevřený rollback/restore v 26 a Marketplace upgrade v 27.

- K31 (26): staré DELETE + INSERT původních tabulek vracelo finanční i měřicí historii do minulosti. Aktivní DB nově zachovává kumulativní data a vrací pouze konfiguraci/model novými revizemi. Starý ZIP nepřepisuje nové účty; automatické slučování cizí historie zakázáno. K32: Live.persist může chybu zachytit a přejít do STOP bez výjimky, potvrzení restore musí kontrolovat storage_fault a režim, audit i marker. Rollback nikdy nevrací starý fyzický povel. CI čeká.

- K33 (26): korekce K32 — persist při selhání normálně vyhazuje OSError po uložení STOP. Explicitní kontrola fault/režimu a audit je další ochrana, ne náhrada výjimky. Vadný restore marker při fyzickém snapshotu nesmí skrýt fyzický řadič; fail closed pro nové povely, pokračování skutečné recovery podle vlastních bezpečnostních podmínek. Po restore přes nepozorovaný čas nelze přenést starý FIFO cost basis jako skutečnost; loty se uchovají v restore_inventory_history, nový aktivní základ je neznámý. CI čeká.

- K34: 26 cd2a94b technicky přijato, všechny CI success, 126/126 cílených, 349/313 OK/36 skipped. ResourceWarning SQLite zůstává O05/28. Úsek 27 nově bootuje skutečný tag v1.3.0 před direct upgradem, staré smoke schema tests zůstávají. Guard je pomocná ochrana po transakčním ACTIVE markeru, jeho selhání nesmí způsobit reimport. Nedokončená kompenzace blokuje aktivaci. Výsledky 27 čekají.

- K35: blok 09 funkčně přijat b1483de, všechny CI success 48073696301/48073696016/48073696378. 128 cílených, 315/351 OK, 36 skipped. Oba skutečné Core bootují přesně v1.3.0 tag a poté aktuální zdroj, zachovávají vlastní data a 117 entit; 41 importovaných logů a jediná konverzní záloha na každém Core, po restartu stejné ID revize/manifestu. O04 aktualizovat: skutečný izolovaný direct source upgrade ověřen, Marketplace UI a produkční instalace ne. O05 stále ResourceWarning, 28 audit. Číslovací CI 1.3.9 ověř podle HEAD; bez release.

- K36: 1.3.9 závěrečná číslovací CI 3515b8e všechny success (48074845254/48074845204/48074845623). Přímý izolovaný upgrade z skutečného v1.3.0 na přesnou 1.3.9 na obou Core, záloha a idempotence potvrzeny. 27/30 přijato. O04 Marketplace UI a O05 ResourceWarning stále otevřené; žádné release. Další 28 až na pokyn.

- K37 (28): Journal.connect musí při existujícím guardu/aktivní DB používat mode=rw a ověřit schema/ACTIVE před migrací; ztráta či nahrazení souboru nesmí vytvořit nová data. O05 konkrétní closing v test_storage_131 opraven, výsledky CI nutno zkontrolovat. Aktivní model max kanonicky 64 MiB, záloha musí přijmout stejný rozsah, fyzický JSON má vlastní omezení. Nové úplné referenční porovnání nelze bez soukromého ZIP, matice používá dříve doložené dílčí zdroje, žádný nový legacy replay. 29 zátěž a další akceptace až po CI.

- K38 (29): 28 947f2f0 všechny CI success, cílená 130/130, plná 353/317 OK/36 skipped. Cílená bez SQLite varování, v plné zbývající dvě test_dev4 implicitní with connect; closing doplněno i do smoke, CI brána kontroluje SQLite ResourceWarning. 36 skipped vyžaduje ENERGIE_HANDOFF nebo skutečný incident export, nikoli úspěch. Nová load zkouška měří skutečné hodnoty, žádná simulace výsledků; O05 zavřít až po výsledku. Hassfest i katalog na vývojové větvi, nepřidávat licenci/topics bez rozhodnutí. Výsledky 29 čekají, bez release.

- 2026-12-08 — 29 f621cd1: cílená CI 48079004241, oba Core 48079004660 a load 48079004770 success; Hassfest success v 48079004349, katalog failure výhradně license/topics (2/10, dřívější rozhodnutí vlastníka neměnit). Load: 141922304 B DB, 135641856 B raw, 78947294 B packed, 32000 logů, 64 config/model revizí, 1000 plánů, 50 souběžných zápisů, backup 18.314 s (163292328 B), log ZIP 23.961 s (76852306 B), extract 2.552 s, integrity 1.324 s, filtered search 0.009 s, bounded 3.001 s/4454 řádků, report 0.104 s, 50 zápisů 0.042 s, restart 0.006 s. Full 48079004689 failure: 353 testů, 316 OK / 36 skipped / 1 error NameError closing v test_dev4.test_limited_export_does_not_prune. Import doplněn a dotčený test přidán do cílené sady; původní aserce nezměněny. 29 stále čeká opakovanou CI, 30 nepřijato, žádný release.


- K39: 29 d827c81: storage 48080195850 (131/131), full 48080196375 (353/317 OK/36 skipped/0 chyb, bez SQLite ResourceWarning), oba skutečné HA Core 48080195868, load 48080195858 success; Hassfest success v 48080196108, katalog failure pouze license/topics. Opakovaná zátěž: DB 141922304 B, raw 135641856 B, packed 78947294 B, 32000 logů, 64+64 revizí, 1000 plánů, 50 souběžných zápisů, backup 18.472 s, export 24.135 s, extract 2.56 s, integrity 1.345 s, filtered 0.009 s, bounded 3.001 s/4433 řádků, report 0.106 s, 50 zápisů 0.040 s, restart 0.007 s. Úsek technicky přijat s fyzickými a katalogovými výhradami. O05 uzavřen pro testované scénáře, nikoli důkaz absence úniků za všech okolností.
- K40: 30: verze 1.3.10 sjednocena manifest/const/frontend/testy/CHANGELOG. Poškozený zlib payload převeden na ValueError; regresní test částečného log exportu zachová dobrý záznam i vadná data. Odstraněny automatické publikační cesty; ruční workflow vyžaduje main SHA, verzi, výslovný souhlas a offline/Core/Hassfest/load. Finální CI tohoto commitu ještě ověřit, žádný merge/release/tag. O01, O03, O04 a ostatní fyzické výhrady trvají; nový úplný ZIP diff nebyl proveden.


- 2026-12-08 — Finální funkční SHA 3aca2d3e30d6352578f416a9e50635eaf9558346: storage 48081570520 success (132/132, test_damaged_compressed_log_still_exports_valid_evidence OK, SHA256 OK); Core 48081570393 oba success (2026.11.0/2026.12.0, skutečný v1.3.0 -> 1.3.10, 117 entit, 41 importovaných událostí, ověřená záloha, model/mapování/historie zachovány, restart bez duplicit); load 48081570506 success (141922304 B DB, 32000 -> 32050 logů, 64+64 revizí, 1000 plánů, raw 135641856 B, packed 78947294 B, backup 14.248 s, ZIP logů 15.393 s, extract 1.853 s, integrity 1.057 s, filtered 0.008 s, bounded 3.001 s/7146 řádků, report 0.105 s, writer 0.045 s, restart 0.008 s); Hassfest success v 48081570382, katalog 8/10 (failure pouze license/topics), plná CI 48081570944 success (354 celkem, 318 OK, 36 skipped, 0 chyb, bez SQLite ResourceWarning). 30/30 implementováno a technicky přijato s výhradami. Žádné vydání ani merge.


- K41: 2026-12-08 — finální funkční commit 3aca2d3e30d6352578f416a9e50635eaf9558346, úplná CI 48081570944 success (354 celkem, 318 OK, 36 skipped, 0 chyb, bez SQLite ResourceWarning). Storage 48081570520 132/132, Core 48081570393 oba success, load 48081570506 success, Hassfest 48081570382 success, veřejný katalog 8/10 (failure pouze licence/topics; rozhodnutí vlastníka zachováno). Všechny technické brány kandidáta pro SIM splněny; 30/30 implementováno a technicky přijato s výhradami. Fyzické LIVE, skutečný Marketplace UI, soukromé regresní podklady a výhrady v dokladu 30 zůstávají. Žádné vydání ani merge; samostatný souhlas a kontrola přesného main SHA před SIM release. Tento následný commit mění pouze dokumentaci a její SHA256, jeho vlastní CI ještě není doložena.


- 2026-12-08 — vlastník výslovně schválil merge a vydání 1.3.10 pro SIM („vydej“). e605a4f: storage 48083052538, full 48083052352, Core 48083052259, load 48083052567 a Hassfest 48083052279 success; katalog failure pouze license/topics. Vlastník uvádí dosavadní funkčnost Deye a známou prodlevu Zappi, nikoli novou měřenou akceptaci 1.3.10 LIVE. PR #13: main obsahuje pouze starší dokumentační rozcestník 1c0d4a7 nad merge base; jeho záměr a odkazy zachovány v novější dokumentaci. Konflikt řešen převzetím ověřeného stabilizačního stromu s aktualizací předání, bez funkční změny; oba rodiče zachováni. Po merge ověřit přesný main SHA a ručně spustit publish-sim.yml s version=1.3.10 a confirm_sim_only=true. Vydání je prerelease, v1.3.0 se nemění. Konečný stav ověřit v Releases; do té doby nevydáno.


- 2026-12-08 — závazný pokyn vlastníka: měnit pouze požadované věci, zachovat funkční mechanismy a nedělat vlastní neodsouhlasený rozvoj. Vydávat po pokynu „vydej“ normální GitHub Latest release, bez prerelease a bez ručních kroků vlastníka. Při 1.3.10 způsobila nevyžádaná změna publikačního postupu zbytečné prodlení; poučení viz AGENTS.md. PR #13 sloučen, main 44801f71acf0b501bb4f82c63504b72396e10a54. První jednorázový prerelease run 48090709379 zrušen; následný standardní run 48091452174 úspěšný. GitHub Releases/latest potvrzuje v1.3.10, draft=false, prerelease=false, tag 44801f71acf0b501bb4f82c63504b72396e10a54. Starší v1.3.0 zachován. Skutečná instalace u vlastníka zatím neověřena. Další krok: aktualizace přes běžný Marketplace, provozní diagnostika dle požadavku. Tento zápis nemění funkční kód ani workflow.


- 2026-12-08 — nový požadavek vlastníka na další rozvoj: TUV (dva bojlery s čidly, vytěžování FVE, cirkulační čerpadlo ovládané Sonoffem). Návrh [ROZVOJ_TUV](ROZVOJ_TUV.md) navazuje na existující letní odhad jednoho bojleru v 1.3.10. Mapování, priority, hydrauliku a parametry potvrdit před implementací. Pouze evidováno, neimplementováno, bez změny verze/release.


- 2026-12-08 — doplnění vlastníka k TUV: v letním režimu volitelný prioritní ohřev s cílem nejméně 55 °C alespoň v jednom bojleru k večeru. TUV má při zapnuté prioritě přednost před plánovaným nabíjením baterie/auta a prodejem i za cenu nulové plánované energetické rezervy domácnosti; fyzické bezpečnostní limity a STOP zůstávají. Přesná večerní hodina, výběr bojleru a povolení dohřevu z baterie/sítě budou upřesněny. Závazný požadavek a návrh algoritmu/akceptace v ROZVOJ_TUV.md §3a; pouze dokumentace, bez implementace a vydání.


- 2026-12-08 — závazné zpřesnění TUV vlastníkem: ohřev běžně výhradně z FVE, nejnižší povolená teplota 43 °C, večer alespoň jeden bojler 55 °C. Jediná výjimka ze sítě je velmi kritický stav, pouze v NT, nejprve upozornit a vyžádat individuální schválení. Bez schválení žádný NT dohřev; VT/spot mimo NT a cílené vybíjení baterie nepovoleny. Priorita TUV může spotřebovat plánovanou rezervu FVE pro domácnost. Návrh kritické logiky a schvalování v ROZVOJ_TUV.md §3b; výklad minima podle zapojení, hystereze a přesný cíl nouzového ohřevu dosud k potvrzení. Pouze dokumentace, bez implementace a vydání.


- 2026-12-08 — vlastník upřesnil hydrauliku TUV: 43 °C je minimum výhradně B1, B2 se nahřívá přenosem tepla z B1 spuštěním cirkulačního čerpadla (Sonoff). B2 není v tomto režimu nezávislý elektrický ohřev. Kritický NT pouze pro B1 po upozornění a individuálním schválení; nízká teplota B2 sama není důvodem. Zachovat večerní cíl 55 °C alespoň jednoho zásobníku; návrh přenosu podle rozdílu teplot, ochrana minima B1 s tepelnou rezervou, potvrzený běh/STOP, parametry a hydraulika k upřesnění. ROZVOJ_TUV.md §3c nahrazuje předchozí předpoklad dvou nezávislých ohřevů. Pouze dokumentace, bez implementace a vydání.


- 2026-12-08 — vlastník požaduje všechny provozní hodnoty TUV nastavitelné z UI; příkon elektrického ohřevu B1 cca 2 kW (výchozí editovatelných 2000 W), B2 především jako tepelné úložiště přebytků FVE s dynamickým plánováním B1 a čerpadla. Minimum B1 výchozí 43 °C, večerní cíl výchozí 55 °C, oba editovatelné v bezpečném rozsahu; žádný nový nezávislý elektrický ohřev B2, zachováno individuální schválení kritického NT a ochrany. Parametry, přepočet a akceptace v ROZVOJ_TUV.md §3d. Pouze dokumentace, bez implementace a vydání.


- 2026-12-08 — vlastník požaduje zachovat kompletní nastavitelné parametry TUV a přidat samostatné adaptivní AI řízení, které se učí a samo optimalizuje ohřev B1 a přenos do B2. Návrh v ROZVOJ_TUV.md §3e: ruční parametry vs. AI, oddělení uživatelských limitů od naučených odhadů, učení z reálného provozu, automatické přepočty, konzervativní fallback, audit/model v existujícím úložišti, karta učení. Zachovat minimum B1, večerní cíl, ochrany, FVE-only a individuální schválení kritického NT; AI nesmí sama změnit konfiguraci ani schválit NT. Pouze dokumentace, bez implementace a vydání.


- 2026-12-08 — nový požadavek vlastníka: Maximální prodej (manual_sale), při požadovaném exportu nad 4,6 kW/4600 W upozornit a vyžádat potvrzení před překročením. Bez souhlasu nepovolit vyšší výkon; návrh individuálního časově omezeného schválení, backendová kontrola, audit a zachování všech stávajících ochran. Výklad celkového exportu, rozsah platnosti souhlasu a omezení vs. neprovedení prodeje při odmítnutí k potvrzení před implementací. Viz ROZVOJ_MAX_PRODEJ.md. Pouze dokumentace, bez implementace a vydání.


- 2026-12-08 — vlastník požaduje rozbalovací strategie a všechna rozbalovací provozní nastavení převést na stupňové posuvníky s viditelnou hodnotou, zjednodušit ve stylu LOW/MED/HIGH/EXTRA HIGH. Inventura skutečného SELECT schématu a návrh v ROZVOJ_STRATEGIE_UI.md; čtyři stupně tam, kde dávají smysl, významové popisy jinde. Sloučení pěti existujících voleb a přesná mapa chování, rozsah nestupnicových výběrů k odsouhlasení, zachovat stávající hodnoty a funkce. Pouze dokumentace, bez implementace a vydání.


- 2026-12-08 — vlastník požaduje denní doplnění plánu jako jediný posuvník Vypnuto / konkrétní čas HH:MM místo minut dne. ROZVOJ_STRATEGIE_UI.md doplněn o převod existujících auto_doplnit a auto_doplnit_minuta (výchozí 870 = 14:30), návrh přesného časového vstupu, zachování uloženého času/stavu, revizí a nezměněného plánovače. Pouze dokumentace, bez implementace a vydání.


- 2026-12-08 — vlastník žádá uživatelsky přívětivější toleranci odchylky. Návrh v ROZVOJ_STRATEGIE_UI.md: citlivost LOW/MED/HIGH/EXTRA HIGH (navržené 15/10/5/2 p. b., výchozí 5 zachovat), přesný vlastní práh 1–50, názorný příklad plán vs skutečnost, samostatný třípolohový způsob reakce a telefonní upozornění. Ověřeno: MAJOR a REPLAN stejný SOC práh, odlišnost zejména výkon; bez změny algoritmu a konfigurace. Návrh k odsouhlasení, pouze dokumentace.


- 2026-12-08 — vlastník žádá prověřit všechna nastavení a zjednodušit je, včetně otázky potřebnosti tolerance. Statická inventura 66 provozních klíčů (42 AI/diagnostika + 24 režimů) a konfigurace napojení v ROZVOJ_AUDIT_NASTAVENI.md. Návrh základní cíle/limity, pokročilé ruční nastavení, AI správa technických odhadů, režimové karty a diagnostika. Tolerance SOC je funkčně používaná; navrženo skrýt ze základní stránky, zachovat jako AI/pokročilý parametr, nikoli smazat. Nové profily a adaptivní algoritmy k odsouhlasení, bez runtime změn a vydání.


- 2026-12-08 — vlastník schválil rozdělení nastavení na základní, pokročilé a automaticky AI spravované. Dále žádá šetrný bateriový režim a týdenní co nejvyšší nabití v nočním NT. Ověřeno: existující tyden95 (false ve výchozím stavu) sleduje skutečných 95 % a 7 dní, plánuje první souvislé NT, nikoli nutně noční. Návrh rozšíření bez duplicit, šetrnost nezávislá na samostatnosti AI, nastavitelné meze a týdenní cíl, výrobce/BMS mají přednost; konkrétní mapování, cíle, započtení FVE a parametry k potvrzení. Viz ROZVOJ_BATERIE_SETRENÍ.md. Pouze dokumentace.


- 2026-12-08 — vlastník schválil odstranění ekonomického režimu ze základního UI, zachování všech čtyř politik v pokročilém nastavení pro ladění a adaptivní výběr AI. Ekonomická optimalizace vždy maximální v rámci pravidel; žádný zvláštní posuvník ekonomiky/cíle. Dva nezávislé stupňové posuvníky samostatnost AI a šetření baterie, minimální požadovaný zisk a ostatní cíle/limity. Vyšší šetrnost mění meze a váhu opotřebení, ne úsilí hledat výhodné ceny. Zachovat detailní parametry, závazné ekonomické podmínky, uloženou konfiguraci a ochrany; přesná metrika a mapa profilů v budoucím implementačním bloku. Aktualizovány ROZVOJ_AUDIT_NASTAVENI, ROZVOJ_STRATEGIE_UI a ROZVOJ_BATERIE_SETRENÍ. Pouze dokumentace dalšího rozvoje, bez implementace a vydání.


- 2026-12-08 — vlastník doporučuje při zjednodušování a AI optimalizaci neztratit dosud navrženou logiku; následně upřesnil, že jde o doporučení pro vyšší efektivitu, nikoli rigidní zákaz zdokonalení. Evidováno v ROZVOJ_AUDIT_NASTAVENI.md. Preferovat využití funkčních mechanismů a porovnání přínosu, detailní parametry pro ladění zachovat; stávající pravidla rozsahu a bezpečnosti beze změny. Pouze dokumentace.


- 2026-12-08 — vlastník chce maximálně využívat cenové špičky, současné chování dle jeho dojmu nevyužívá potenciál. Statická kontrola 1.3.10: 15min ceny, minimální 30min prodej v párech, PEAK bonus 2 % nad min_cena, pevný plánovaný výkon, omezení aktivních přepočtů a rozdílné ekonomické cíle. Konkrétní ušlé špičky bez provozních dat neprokázány. Návrh replay a srovnání na stejných vstupech, efektivní alokace energie, prověření bezpečných 15min variant a výkonů, diagnostika důvodů nevyužití, zachovat všechny ochrany. ROZVOJ_CENOVE_SPICKY.md; pouze dokumentace.


- 2026-12-08 — vlastník chce zlepšit umístění prodeje i o 1–2 Kč, porovnat 15min a posunuté 30min bloky a šetrnost měniče. Rešerše Deye/tepelné cykly/Modbus nedoložila konkrétní bezpečný interval ani životnost registrů jeho modelu. Návrh 15min plánovací rozlišení, všechny sousední dvojice a delší bloky, porovnání celkového přínosu, při shodě méně změn; současný 30min fyzický režim zachovat do ověření kratších prodejů. Bez pevného svévolného prahu dodatečného zisku. Zdroje, příklady a návrh v ROZVOJ_CENOVE_SPICKY.md. Pouze dokumentace.


- 2026-12-08 — vlastník schválil bod 3: zařadit do pokročilého nastavení posuvník Optimalizace délky prodeje (30 min / AI / 15 min). Adaptivní výběr porovnává krátké a dlouhé bloky, preferuje méně zbytečných změn; 15min samostatný export až po ověření, sousední vhodné bloky spojovat. Zachovat dosavadní 30min režim při upgradu. ROZVOJ_CENOVE_SPICKY.md a ROZVOJ_AUDIT_NASTAVENI.md; schválené zadání, nikoli implementace nebo release.


- 2026-12-08 — vlastník žádá simulaci plánování v samostatném okně se stávajícími grafy, nastavitelný počet různých variant a výběr jako podklad učení AI. ROZVOJ_SIMULACE_VARIANT.md: opětovné využití stávajícího plánovače/preview/plan_runs/plan_variants/calendar_days, návrh 2–10 variant (5), stejný snapshot a porovnání, explicitně oddělit prohlížení/uložení preference/použití plánu, učení preferencí oddělené od fyzických měření, zachovat ochrany a aktivní plán. SIMVAR-01–04. Navazuje na odložené preference, ruční editace grafu zatím mimo nové zadání. Pouze dokumentace.


- 2026-12-08 — vlastník upřesnil SIMVAR: přímo stávající ruční Přepočítat plán otevře dialog, zadat počet plánů, vygenerovat, vybrat jeden a uložit jej. Žádné samostatné tlačítko simulace. Společný dialog SIM/LIVE, pouze náhled a automatické přepočty zachovat. Uložit přesně vybraný kandidát, žádná tichá náhrada; ochrany, aktualita a audit. Návrh 1–10 (5) včetně jednoduchého jednoho plánu, volitelné učení při uložení. Aktualizováno ROZVOJ_SIMULACE_VARIANT.md a související plán. Pouze dokumentace.


- 2026-12-08 — vlastník schválil první vizuální návrh simulačního okna (posuvník počtu, stávající grafy, výběrové karty s výsledkem v Kč, bloky a průtokem); žádá Uložit, Přegenerovat a automatické učení. ROZVOJ_SIMULACE_VARIANT.md upřesněn: přegenerování bez změny aktivního plánu, audit sad, skutečně odlišné přípustné alternativy, uložení přesně vybrané varianty a automatický feedback po úspěšném uložení, žádný povinný checkbox v dialogu. Pouhé prohlížení/zrušení/přegenerování není učení. Návrh globálního vypnutí/resetu zachován. Pouze dokumentace.


- 2026-12-08 — vlastník upřesnil povinné grafy v dialogu Přepočítat plán: jeden společný graf okamžitě reagující na výběr varianty je vhodný. Návrh Dnes/Zítra, stávající renderer, pevná cena/NT/měřítko pro den a snapshot, skutečná okna a SOC vybraného plánu, karty a akce přegenerovat/uložit. Přepínání pouze náhled, učení až po uložení. ROZVOJ_SIMULACE_VARIANT.md; bez implementace.


- 2026-12-08 — vlastník žádá podrobný konsolidovaný plán a přenos kontextu pro nový chat. Nová rozhodnutí: nabíjecí výkon vždy maximální povolený, preferovat vysoké SOC a noční NT pro ranní/večerní špičky, žádné deratingy/umělé horní SOC šetrností; ČEZ 4,6 kW bez vyššího automatického požadavku, upozornění při ručním zadání a návrh trvalého upozornění při skutečném překročení (význam trvalosti ještě upřesnit), nikoli opakované per-sale schvalování; všechny teplotní spodní/horní meze B1/B2 nastavitelné; manuální ohřev pouze B1 při zachování předchozích zdrojových ochran. Aktualizovány baterie/export/TUV/audit/špičky a nový docs/vyvoj/PLAN_ROZVOJE_1_4.md s R01–R19, N14-01..24, mapou existujícího kódu, testy, otevřenými vstupy a relevantními výňatky konverzace. Výchozí HEAD 1e89bd6, manifest 1.3.10, storage/full/Core/load success, hassfest success/catalog failure. Další N14-01 pouze na pokyn vlastníka. Dokumentace, bez implementace, merge, release.


## N14-01 — výchozí stav rozvoje 1.4 (2026-12-08)
[Doklad a matice R01–R19](N14_01_BASELINE.md). Výchozí SHA 536176ccfa6150c802b6c9ee8296ccf15f8812fe, manifest/const/frontend 1.3.10, skutečné baseline CI a job logy ověřeny. 66 parametrů = 19+9+14 obecných a 20+4 režimových, mimo enable a OptionsFlow. Fyzický export není totožný s konfigurovaným prodej_kw/sale_power; nová smluvní mez dosud není implementována. Stávající summer je pouze odhad, ne B1/B2 řadič; plan_variants je evidence, ne hotový výběrový dialog/feedback. Historické odhady nabíjení nejsou totéž co max přípustný příkaz. Zachovat společné řízení a data. Nejasnosti řešit u N14-02/04/05/06/07/09/10/11/12/13/16/17/18/20, nikoli předem měnit defaulty. Pouze dokumentace; nové CI čeká; další N14-02.


- 2026-12-08 — organizační rozhodnutí vlastníka: rozvoj 1.4 seskupen do 10 bloků dle §5 PLAN_ROZVOJE_1_4.md, původní N14-01..24 a R01–R19 beze změny. Pokyn k bloku umožní postupné provedení jeho úseků, nikoli přeskočení akceptace nebo automatické vydání. N14-01 technicky přijat s výhradami; další blok 01 (02–04). N14-01 evidence SHA 7989c8c: storage 48165304979, full 48165304825, Core 48165304967, load 48165304819 success, Marketplace 48165304901 failure; předchozí HEAD 0bb3fc3: storage 48165435303, full 48165434877, Core 48165434957, load 48165434948 success, Marketplace 48165435457 hassfest success/catalog failure (license/topics ověřeny v job logu).


- N14-02 (2026-12-08): settings_presentation.py je jediná prezentační mapa 42+24; přidána do live.public.settings_schema.presentation. Nesmí měnit SQLite GROUPS, validátory nebo uložená data. Test test_settings_140.py včetně starých hodnot a restartu; CI čeká. Nové profily ještě neaplikovány, podrobnosti N14_02_SETTINGS.md. Další N14-03 po akceptaci.


- N14-03 (2026-12-08): N14-02 SHA 6621171: full 48167301858 success, 358/322 OK/36 skipped, čtyři nové testy OK; storage 48167301982, load 48167301756, Core 48167301735 oba success; Marketplace 48167301803 hassfest success/catalog failure license/topics. Prezentační skupiny jsou uvnitř původní stabilní karty; posuvník výběru ukládá přesný text původní volby, denní doplnění zachovává dva backendové klíče a OFF/půlnoc. Diagnostika zachovala svůj onchange. Nové testy prohlížeče čekají CI. Další N14-04 po akceptaci, viz N14_03_UI.md.

- 2026-12-08 — N14-03 SHA 3e34778 full 48168359186 success (360/324 OK/36 skipped), storage 48168359625, Core 48168359685, load 48168359123 success; Marketplace 48168360174 hassfest success/catalog failure license/topics. N14-04 runtime commit 76836e318866490e74bc49e2bcded7bdc9c8dff7, CI full 48171065608, Core 48171065649, load 48171065561, storage 48171065592, Marketplace 48171065572; v navazujícím commitu předvolby citlivosti, browser test, chybějící kontext a dokumentace. Vlastní / odchylka_auto=false zachová dosavadní konfiguraci; autonomie je strop oprávnění, nikoli jejich automatické zapnutí. Nové 2 klíče, 12 doložených LIVE hranic, práh nejvýše ruční, staré revize/archivy kompatibilní. [Doklad N14-04](N14_04_AUTONOMY.md). 4/24 implementováno, 3/24 přijato, 0/10 bloků; ověřit CI obou SHA a případné chyby opravit před uzavřením 01. N14-05 až na pokyn vlastníka. Bez release, merge, fyzického ověření či změny verze.

- 2026-12-08 — Blok 01 / N14-01..04 technicky uzavřen s výhradami. Funkční SHA 76836e3: full 48171065608 success (366/330 OK/36 skipped), Core 48171065649, load 48171065561, storage 48171065592 success; Marketplace 48171065572 failure katalogu. Závěrečný funkční SHA 06bfb9403227b3acdfde93454dd17625dcf421af: full 48171464495 success (368 celkem, 332 OK, 36 skipped, 0 chyb), všech 7 testů test_autonomy_140 a browser test přesné hodnoty/předvoleb OK; storage 48171464583 success, load 48171464629 success, Core 48171464608 obě verze 2026.11.0/2026.12.0 success. Marketplace 48171464778: hassfest success, katalog failure výhradně license/topics dle logu. Skutečný fyzický LIVE provoz a přímý Marketplace upgrade z aktuálního tagu 1.3.10 neověřeny; Core smoke ověřuje čistou instalaci a skutečný upgrade z 1.3.0, kompatibilita staré SQLite konfigurace/archivu ověřena fixture testem. Autonomie je konzervativní strop stávajících oprávnění; adaptivní práh je opt-in nejvýše ruční hodnota, parametry 12 hranic/30 dní a 2× medián jsou technický návrh, dlouhodobá kalibrace neověřena. Šetrnost baterie až N14-11. Celkem 4/24 implementováno a technicky přijato s výhradami, 1/10 bloků uzavřen. Další N14-05..06 pouze na pokyn vlastníka a po ověření aktuálního HEAD. Tento zápis je jen dokumentace + kontrolní součty; bez vydání, merge, změny verze a fyzických zásahů.

- 2026-12-08 — vlastník schválil změnu N14-04: citlivost není běžný ovladač; automatické využití evidence nezávislé na profilu (profil nadále omezuje přepočet), ruční fallback v pokročilém, původní klíč odchylka_auto zachován pro revize bez ovladače. Posouzení dopadu na zbývající plán, zejména rezervu a deficit po nabití, přebytek jako podnět k optimalizaci, nikoli garantovaný ekonomický přínos. Každá doložená dokončená hranice posouzena a auditována, telefon dle existujícího opt-in pouze při nevyřešené potřebě přepočtu; automatický přepočet stále dle původních povolení, ostatní změny vstupů a ochrany zachovány. Fallback při nedostatku dat; nelze zaručit vymizení výjimek. Změna implementována, CI čeká. N14-05..06 zadány, až po technické kontrole této změny.

- 2026-12-08 — N14-04 korekce SHA 1f3c9551f7860594e950b55eeb8d625abe5dd29d: full 48173597412 success (370/334 OK/36 skipped), Core 48173597454 oba success, storage 48173597455, load 48173599566 success; Marketplace 48173597433 katalog failure pouze license/topics. N14-05 implementováno: společný AC strop 4600 W/4,6 kW pro AI a ruční nové povely, uložené původní hodnoty beze změny s varováním, plánovací vstup i předposlední transport chráněny, recovery neměněna. Měřený fyzický přetok grid nezávislý na SIM/LIVE/STOP (správná polarita a jednotky, max stáří 180 s); trvalé místní HA upozornění při překročení, stejné ID obnovováno každou aktualizaci, neplatná data nezruší alarm, stav v původní SQLite monitor tabulce přes restart. Návrat <=4600 potvrzeným měřením. Konfigurace >4600 samostatné varování; UI ukazuje požadavek a účinný strop. Strop povelu není garance fyzického exportu (FVE i baterie), bez automatického zásahu do cizího řízení. Testy test_export_limit_140, CI nového SHA čeká; N14-06 po akceptaci 05. Bez vydání/merge/verze.

- 2026-12-08 — N14-05 první SHA dc72ce0afa88589065069c67f24cdf9edd7a2a45: Core 48174634854, storage 48174634819, load 48174634787 success; full 48174634767 failure (375 testů, 1 selhání, 36 skipped) test_audit_failure_blocks_new_write_not_restore posílal 5000 W, nový guard před auditem odmítl bez STOP. Oprava: neočekávaný nadlimitní povel v LIVE vede k STOP/restore, audit explicitního odmítnutí, recovery zachována; původní audit-failure regresi ověřit na povolených 4600 W (nikoli obejít), nový samostatný test 4601 W/STOP/restore. Nový SHA CI čeká, N14-06 zatím nezahájen v runtime.

- 2026-12-08 — N14-05 oprava 54fb0587ac06f11c5f19a6bf6871dd1848f8ffbd: full 48175193197 success (376/340 OK/36 skipped), Core 48175193052, storage 48175193279, load 48175193409 success; katalog 48175193233 failure. Nadlimitní transport STOP/restore, původní audit-failure regrese na platných 4600 W a samostatný test 4601 W prošly. N14-05 technicky přijat s výhradami. N14-06 implementován offline baseline replay, bez změny solveru/řízení; soukromý provozní ZIP nedostupný, syntetická data. CI nového SHA čeká. Doklad N14_06_PEAK_REPLAY.md. Stav 6/24 implementováno, 5/24 technicky přijato, blok 02 čeká CI; blok 03 nezahájen.

- 2026-12-08 — N14-06 první SHA 5da1cc741a06d7ce385859777b70613eb1b96925: full 48176152780 failure, 380 testů, 1 selhání/36 skipped. Syntetický scénář 12 kWh, SOC 60 %, s rezervou nevybral žádný prodej; původní předpoklad testu >0 nebyl splněn. Nejde o chybu změněného solveru (nebyl změněn); zachován explicitní test nulového prodeje a doplněn samostatný scénář 50 kWh/SOC 95 % bez dodatečné rezervy s očekáváním prodeje a izolované nevyužité čtvrthodiny. Opraven příznak pozorovaného netoku před prvním tokem (pozdější netok nesmí být počítán) a delta pouze při ekonomicky přípustné baseline. CI opravy čeká, blok 02 neuzavírat.

- 2026-12-08 — N14-06 funkční SHA 551aa48cb491a1694a789ce20deaec3fd5e2b5f8: full 48176697095 success (380/344 OK/36 skipped), storage 48176697039 success, load 48176696974 success, Core 48176697148 success (obě verze 2026.11.0/2026.12.0); Marketplace 48176697034 hassfest success, katalog failure výhradně license/topics dle logu. Syntetický scénář A 12 kWh/SOC 60 %/rezerva: všech osm porovnání 0 kWh/0 Kč, koncové SOC 40 %, pět drahých čtvrthodin nevybráno. B 50 kWh/SOC 95 % bez dodatečné rezervy: výchozí OPT a MAX_NT 4,6 kWh, obchodní tok 55,20 Kč, koncové SOC 80,2 %; obě nezáporné politiky 6,9 kWh, 57,50 Kč, SOC 75,2 %; všechny prodejní strategie při OPT stejný výsledek; izolovaná 12 Kč/kWh čtvrthodina nevyužita (sousední průměry 6,5 pod minimem 7). Rozdíl 2,30 Kč za dodatečných 2,3 kWh a nižší koncové SOC není prokázaný zisk. Pouze modelová data; reálný provozní ZIP nedostupný. N14-06 offline replay bez změny solveru, skutečná délka náběhu, fyzická bezpečnost 15min prodeje, dlouhodobá kalibrace a skutečný Marketplace upgrade neověřeny. Exportní alarm ověřen při chybějícím měření a restartu se zdravou DB; kombinovaná porucha DB + ztráta měření nebo nechronologické reporty nebyly samostatně otestovány. Celkem 6/24 implementováno a technicky přijato s výhradami, 2/10 bloků uzavřeny. Další blok 03 N14-07..08 výhradně na pokyn vlastníka a po kontrole nového HEAD. Bez release, merge, změny verze a fyzického zásahu.

- 2026-12-08 — N14-07 na pokyn vlastníka (blok 03). Výchozí SHA 6f2d2e0f9220b2f3dc93d4510458390f3672cb95 full 48177215027, Core 48177215477, storage 48177215079, load 48177215324 success; katalog failure 48177214741. Přidán jediný kompatibilní klíč sale_duration (30 min/AI/15 min, výchozí 30), pokročilý posuvník, staré revize doplněny přes existující NEW_DEFAULTS. Tentýž DP má pouze pro hypotetický kandidát rozšířenou volbu samostatné úplné čtvrthodiny nad minimem a zachová všechny původní dvojice; spojování sousedních oken, tie-break méně startů bez umělé minimální Kč hranice. Kandidát je oddělený od vykonatelného 30min plánu, explicitní analysis_only na plánu i oknech, valid_plan/action_for odmítají, žádná změna fyzické pojistky. AI prozatím modelový výběr podle stejného DP skóre, společná finanční metrika a realistický výkon navazují v N14-08. Zobrazení v náhledu/kandidátovi a audit ve stávající DB; timeout zachová baseline. Testy čekají CI. Fyzické 15min řízení nepovoleno (model/firmware, náběh, zápisy neověřeny). Bez release/merge/verze.

- 2026-12-08 — N14-07 SHA bc496762e9fc4f22c83507815ccea1f334eba550 full 48178249480 success (384/348 OK/36 skipped), Core 48178249378 obě verze success, storage 48178249552, load 48178249386 success; Marketplace 48178249495 hassfest success/katalog failure. N14-08 implementován: společná modelová metrika peněžní tok včetně veškerého NT nákupu (i rezerva) + předpokládaná úspora vlastní spotřeby na skutečném HDO rozvrhu + změna hodnoty využitelné zásoby nad 20 % za NT/eta. Počáteční zásoba odečtena; průtok DC a počet bloků/změn, cena degradace neznámá. Explicitní AI strategie porovnává přípustné kandidáty při stejné ekonomické politice a horizontu; strict den/horizont zůstávají povinné, neúplná metrika označena. Hypotetická analýza 30/15 s nastaveným výkonem a navíc 30/15 s odhadem aktuální BMS, skutečné spotřeby a predikce domu, krok/rozsah exportního registru a strop 4600 W; žádná budoucí záruka BMS, žádná aktivace experimentu. Vážený průměr dvojice podle kWh, timeout a neznámý HDO explicitní. Diagnostika v existujícím plánu/UI/trace, špičky a příčiny lokální nikoli prokázaný ušlý zisk. Původní účetnictví, 30min řadič a fyzické pojistky zachovány. CI čeká, N14-08 neuzavírat. Bez release/merge/verze.

- 2026-12-08 — N14-08 první funkční SHA 2f357c9a6d349c9fa80111c0a3b94d46ee1afafc full 48179400601 success (388/352 OK/36 skipped), Core 48179400801 obě verze success, storage 48179400627, load 48179400595 success; Marketplace 48179400590 hassfest success/katalog failure pouze license/topics dle logu. Následná revize diagnostiky: neoznačovat aritmetický průměr dvojice za průkaz nepřípustnosti dynamického výkonu, indexovat důvody podle slotu, v offline replay doplnit společnou hodnotu a delta jen při stejném horizontu a přípustnosti; náhled nesmí přimíchat metriku jiného plánu; ekonomické údaje též v diagnostice. Nové regresní testy +1,15 Kč, tie-break, DST a browser oddělení náhledu; CI této revize čeká. Žádné fyzické změny/release.
