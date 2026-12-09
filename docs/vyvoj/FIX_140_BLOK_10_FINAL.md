# Blok 10 — závěrečná akceptace (technicky uzavřeno s výhradami)
Datum 2026-12-09; vlastník požádal o další blok. Výchozí HEAD `ba58ab42f3a96be2dfb716ca075c08d3969c5ac7`, manifest 1.4.0, vydaný tag v1.4.0 05eb1462c543b511c46c7755dcefae6d52b6abf2; porovnání tagu a větve: diverged, 32 commitů ahead. Žádné sloučení, tag ani release.
 
## Skutečně ověřená výchozí CI
- Full [48393255544](https://github.com/ales-keil/smart-energy-ai/actions/runs/48393255544): log 514 testů, 478 OK, 36 skipped, 0 chyb, 65.617 s.
- [Core 48393255469](https://github.com/ales-keil/smart-energy-ai/actions/runs/48393255469): 2026.11.0 i 2026.12.0 úspěšné; čistá instalace a přímé upgrady 1.3.0 a 1.3.10, nikoli dosud přesný vydaný tag 1.4.0.
- Storage 48393255467 a load 48393255422 success; Hassfest success v 48393255402. Katalog 48393255402 failure: log potvrzuje pouze chybějící topics a license (8/10); neměnit licenci/distribuci bez rozhodnutí vlastníka.
 
## Vzhled
Načtena závazná specifikace UI a SVG rekonstrukce. Vizuálně zkontrolovány skutečné browser snímky PC 07/08/09 v ui-navrhy: kruhové neonové toky, oddělená tepelná cesta, BMS a EQV; dva cenové grafy, NT stín i pás, baterie/auto, přímý výběr; jediný skutečný graf historie a kompaktní kontextový grid. Syntetická data, nikoli skutečné měření vlastníka. Snímky jsou jednotlivé sekce, ne úplný integrovaný screenshot; mobil a jednotná statistika vyžadují souhrnnou vizuální kontrolu. Originální PNG není v GitHubu, pouze SVG rekonstrukce a popis. Fyzická akceptace nezjištěna.
 
## Doplněný test
Rozšířit existující Core testy na přesný tag 1.4.0 v obou Core verzích. Zachovat starší scénáře. Nový scénář spustí starý kód, uloží skutečnou SQLite revizi starého schématu s NORMAL, rozložením a vzorkem, model, dokončený a čekající plán, variantu a audit; nahradí kód kandidátem a ověří zachování 76 parametrů s výslovnou migrací NORMAL→MED, nový manuální režim, původní revizi, mapování, data a model, zrušení čekajícího plánu, bezpečný SIM, idempotentní restart. Test neověřuje fyzický hardware ani Marketplace UI. Dosud neprovedeno na novém commitu, výsledek nepředjímat. Testovací workflow pouze, žádná změna runtime nebo distribuce.
 
## Další přesný krok
Ověřit CI nového SHA, případnou chybu testu/runtime analyzovat, dokončit celkovou matici FIX a R01–R19, mobilní/integrované vizuální ověření, zachování úplné zálohy a dokumentaci. Číslo další verze určí vlastník, žádné automatické vydání. TUV-NEXT-01 odložen, 15min fyzický prodej bez potvrzení neuvolňovat.

## 2026-12-09 — výsledky přímého upgrade a souhrnná matice
SHA dffe177d04388a8967dae9b737125fc7bc5d6dc1, Core [48405955974](https://github.com/ales-keil/smart-energy-ai/actions/runs/48405955974) oba skutečné HA 2026.11.0 / 2026.12.0: logy obou jobů výslovně PASS pro čistou instalaci, 1.3.0, 1.3.10, 1.4.0, zachování 76 parametrů (NORMAL→MED), manuální policy, layout, sample, model, plán, variantu, audit, zrušení čekajícího plánu a idempotentní restart. Full 48405955996: 514/478 OK/36 skipped/0 chyb, 47.442 s; storage 48405955874, load 48405955990 success; katalog 48405955977 failure, historická metadata. Bez fyzických zařízení.
 
| FIX | Technický důkaz (plná regrese výše) |
|---|---|
| 01 | test_variants_140, test_variant_selection_140, test_variant_ui_140, test_post140_baseline; skutečný solver, odlišné varianty a neúplná ekonomika, staleness a volba; N není garantováno při dedup/safety. |
| 02 | test_battery_mode_post140; kompatibilita bool, oddělené nastavení, přepínač a SIM/LIVE gate. |
| 03–04 | test_mapping_layout_post140; PC/mobil, pořadí, persistence, read-only mapping a filtry. |
| 05–06 | test_diagnostic_levels_post140; čtyři log levels, reálné samples, NORMAL/backup/restore, UI skupiny. |
| 07,10 | test_dashboard_post140; animované směry, moduly, BMS, vysoké SOC, výhradně aktivní plán; PC snímek a browser mobil. |
| 08 | test_actual_energy_post140; NT/VT, účel, součty, pokrytí, DST, jeden řádek/období, sticky a scroll. |
| 09 | test_spot_post140 + test_charge_preference_post140; NT pás, 23/25h, chybějící údaje, skutečná interakce a preference. |
| 11 | test_history_post140; skutečné SQLite, interval, aktivita/unknown, limit a read-only, browser PC/mobil. |
 
### Zachované R01–R19
- R01–03: test_settings_140, test_battery_mode_post140, test_diagnostic_levels_post140 a původní adaptivní regrese; oddělené strategie/šetrnost a autonomie, tolerance není oprávnění k povelu.
- R04–07: původní controller/planning a weekly/saving/noční testy v plné sadě; maximální povolený výkon, vysoké SOC podle HDO/BMS, nikoli fyzická záruka.
- R08–10: test_economic_projection_140, původní peak/export/controller regrese; 4.6 kW guard, 15min jen modelová vrstva, neověřené fyzické řízení neuvolněno.
- R11–12: test_variants_140, test_variant_selection_140, test_variant_ui_140 a preference; učení pouze po uložené informativní volbě. Nepředstírat 5/10 odlišných bezpečných alternativ při neexistenci.
- R13–18: původní TUV regrese v plné sadě; B1, pumpa, teploty, interlock, souhlasy a učení. Samostatná B2 spirála výslovně odložena; fyzické potvrzení chybí.
- R19: přímý Core upgrade všech doložených tagů, SQLite/backup/restore a Hassfest; STOP/SIM/LIVE zachováno. Nativní Marketplace UI/download a fyzický LIVE nebyly provedeny. 36 přeskočených testů zůstává transparentně mimo důkaz.
 
Mobilní screenshoty spotu a historie vizuálně zkontrolovány: grafy pod sebou, mini souhrn, jeden skutečný graf. Přenos mobilního screenshotu živých toků z dosavadního logu poškozen; místo tvrzení o vizuálním přijetí přidán nový společný browser test `test_complete_dashboard_pc_mobile` s reálnou funkcí draw(), ledgerem, SQLite historií, ověřením všech panelů, výběrů a nulových POST. Emituje celé snímky PC/mobil a samostatnou statistiku/flow s SHA256. Čeká na CI, vizuální výsledek nepředjímat. Původní PNG se v aktuálním vyhledávání knihovny nepodařilo dohledat; SVG a závazná specifikace jsou referencí.

## První souhrnný browser test
SHA 15657c38cb4678e47e14215742261c781a24d2cc, full [48408082643](https://github.com/ales-keil/smart-energy-ai/actions/runs/48408082643): 515 testů / 479 OK / 36 skipped / 0 chyb, 63.700 s. Souhrnný test skutečného draw() PC/mobil prošel, výběr grafů, jediná tabulka a historie, NT/auto/aktivní plán, bez POST. Storage 48408082630 a load 48408082664 OK. Z logu skutečně načteno všech šest JPEG, ale celostránkové a mobilní flow jsou oříznuté vnitřním scroll hostem testovacího prohlížeče; nejde o úplný vizuální důkaz. Ve statistice a flow také nalezeno záporné zaokrouhlené nula. Oprava: normalizace pouze zobrazeného -0, žádná změna hodnot, controlleru či ekonomiky; rozšíření testovacího hostu jen pro screenshot, HA-like tmavé proměnné a kontrola -0. Nová CI čeká.
 
Originální schválený PNG **Neonový dashboard s tarify VT a NT.png** byl nyní dohledán přes seznam osobní knihovny, vizuálně načten a porovnán (941 × 1672, metadata 1 874 400 B); předchozí tvrzení o nedohledání je překonáno. Raw-byte materializace není autorizována, nelze bezpečně přenést originální bajty do GitHubu, zůstává SVG a popis. Předloha má kompaktní hlavní sekce; reálné UI respektuje HA téma, správné kW/kWh, rozšířená tabulka má další schválené evidence a horizontální scroll, historie adaptivní kontextový grid místo jedné široké řady. Grafické odlišnosti jsou funkční (nepřepisovat skutečná data podle ilustrace). Není to pixel-identický obraz ani fyzická akceptace.

## Druhý souhrnný browser test
SHA 9599fbddcab107b12bdf3b60ebf747c3c69f6f16, full 48408724955: 515/479 OK/36 skipped/0 chyb, 71.335 s; storage 48408725110/load 48408725040 OK, Hassfest OK, katalog 48408725190 pouze licence/topics. Snímky full PC/mobil a samostatné flow, spot, statistika již bez ořezu a bez -0. Vizuální kontrola odhalila nízký kontrast standardních buněk tabulek v tmavém tématu (UA barva tabulky); oprava explicitní barvy podle HA primary-text-color, zachovat warning barvu částečných údajů. Souhrnný test používá skutečný backend active_view pro timeline/weekly a doplněný SIM stav místo neúplných syntetických owner/action. Přidán assert kontrastu a žádného undefined. Žádné jiné změny vzhledu ani backendu. Další CI a finální snímky čekají.

## Finální technická akceptace — 2026-12-09
Finální funkční SHA 36f89360586de9988d5c320d51fb09879727a76c; full 48409523412 515 testů / 479 OK / 36 skipped / 0 chyb (74.200 s); Core 48409523629 oba skutečné HA 2026.11.0 a 2026.12.0 PASS včetně čisté instalace, 1.3.0 / 1.3.10 / 1.4.0 přímého upgrade a restartu; storage 48409523466 success, load 48409523420 success, Hassfest 48409523716 success, katalog failure (historická licence/topics). Logy obou Core jobů výslovně potvrzují PASS skutečného v1.4.0 → kandidát, všech 76 původních hodnot (NORMAL→MED), manuální policy, layout, sample, model, původní revizi, plán a variantu, čekající plán zrušen, restart idempotentní. 36 přeskočených: 35 vyžaduje soukromý ENERGIE_HANDOFF ZIP a 1 konkrétní incident; neprovedeno, nezveřejňovat data. Záloha/restore a zátěž potvrzeny na testovacích datech.
 
Skutečné snímky browseru z finálního funkčního SHA, job 148680959301: [pc-full](ui-navrhy/final-blok-10-pc-full.jpg) · [pc-stats](ui-navrhy/final-blok-10-pc-stats.jpg) · [pc-flow](ui-navrhy/final-blok-10-pc-flow.jpg) · [pc-spot](ui-navrhy/final-blok-10-pc-spot.jpg) · [mobil-full](ui-navrhy/final-blok-10-mobil-full.jpg) · [mobil-stats](ui-navrhy/final-blok-10-mobil-stats.jpg) · [mobil-flow](ui-navrhy/final-blok-10-mobil-flow.jpg) · [mobil-spot](ui-navrhy/final-blok-10-mobil-spot.jpg). Všech osm bajtových SHA256 ověřeno vůči hodnotám přímo z testu, evidováno v SHA256SUMS. Celé PC i mobil a tabulky vizuálně zkontrolovány: čitelné standardní buňky, žádné -0, žádné undefined, neonové uzly, BMS a skutečný/předpokládaný vysoký SOC odděleně, jedna tabulka (vodorovný posun kvůli rozšířeným metrikám), dva cenové grafy, NT stín/pás, samostatné plány, jeden graf historie jako poslední karta a kontextové buňky. Test používá skutečný active_view, ledger, SQLite, skutečný panel, syntetické vstupy a bridge; nikoli živá instalace vlastníka ani autorizovaný HA HTTP end-to-end. Ikona EQV ověřena dříve v test_dashboard_post140, nyní výchozí generická. Snímky bez pixel-identické shody s ilustračním PNG: respektují HA téma, správná data a doplňující závazky. Původní obrázek vizuálně načten, raw přenos omezen.
 
## Závěr
10/10 bloků a 11/11 FIX technicky uzavřeno s výhradami, matice R01–R19 výše; historické otevřené stavy jsou překonány pro vývojovou větev, nikoli vydaný tag 1.4.0. Neměněny fyzické bezpečnostní podmínky, verze ani distribuce. Fyzický Deye/Zappi/TUV a reálné Marketplace stažení/UI neověřeny; 15min prodej jen modelová vrstva, druhá spirála B2 odložena, reálné 5/10 variant závisí na proveditelnosti. Licence/topics zůstávají výhradou HACS katalogu, žádná změna licence bez souhlasu. Další krok pouze na výslovný pokyn vlastníka: určení číselné verze, ověření publikační cesty a standardní release. Tento závěrečný commit mění pouze dokumentaci a snímky, jeho vlastní opakovaná CI není zde předjímána.
