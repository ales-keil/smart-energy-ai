# Audit shody zadání s vydanou verzí 1.4.0 — 2026-12-09
Vlastník požaduje porovnat zadání s aktuálním stavem. Posouzeno na vydaném tagu v1.4.0 (05eb1462c543b511c46c7755dcefae6d52b6abf2), nikoli na historickém manifestu 1.3.10. Zdroje: dodané exporty 1.pdf (27 stran) a 2.pdf (3 strany, odpovědi asistenta chybí), [jejich rozbor](historie_pozadavku/2026-12-09_EXPORTY.md), [závazný registr](ZAVAZNE_POZADAVKY.md), [R01–R19](PLAN_ROZVOJE_1_4.md) a [historická technická matice](N14_24_FINAL_AUDIT.md). Toto je statický cílený audit zdrojů a doložených předchozích testů, nikoli nová úplná regrese, fyzická zkouška nebo kontrola živé konfigurace HA.
 
## Výsledek R01–R19
Relativní cesty v tabulce jsou v custom_components/energie_ai_sim vydaného tagu. Stav „kód“ značí doloženou implementaci, nikoli fyzickou akceptaci. „Výhrada“ označuje omezení; „vada“ rozpor s aktuálním zadáním; „odklad“ výslovně povolený odklad.
| ID | Požadavek | Aktuální stav a důkaz |
|---|---|---|
| R01 | Základní/pokročilé/AI, zachovat parametry, posuvníky | Kód/VADA: settings_presentation.py, panel.js L159–176; skupiny a posuvníky jsou, hlavní Vypnuto/Manuál/AI není (nově explicitní FIX-140-02). |
| R02 | Autonomie a šetrnost nezávislé, maximální ekonomika | Kód/výhrada: adaptive_policy.py L59–96, battery_saving.py L42–63. Autonomie pouze strop již nastavených oprávnění; ani EXTRA HIGH není kompletní AI; šetrnost nezávislá, kompromis default 0 Kč. |
| R03 | Denní doplnění OFF/HH:MM a automatická tolerance | Kód: panel.js L161–175 skrývá odchylka_auto, fallback v pokročilém, dailyExtensionField; adaptive_runtime.py L90–95, L287–289 posuzuje dopad a upozorní na nevyřešenou potřebu přepočtu při opt-in. Nutno ověřit notifikace a reálné učení. |
| R04 | Maximální povolené nabíjení | Kód: live.py L167–210, energy_charge.py, native_runtime.py L181–183; schválený strop, aktuální BMS/registry, souběh auta. Historie pro plán, fyzický výkon ověřit. |
| R05 | Vysoké noční SOC, využít ranní/večerní špičky | Kód: ai_engine.py L210–267, price_statistics.py L1–90 (90 dní, úplné dny). Podmíněno ekonomikou, HDO, BMS; ne garantované noční nabití každý den. |
| R06 | Šetrnost bez umělých stropů SOC a výkonu | Kód: battery_saving.py L28–63, policy; mění preference, nikoli tvrdý max. EFC proxy, nikoli měřené opotřebení. |
| R07 | Týdenní vysoké nabití | Kód: weekly_charge.py L22–114, konfigurovatelný cíl 95–99, 1–30 dní, noční okno, skutečný report; výchozí kompatibilní legacy 95 %, nový profil s cílem 99 %. Nutno zvolit aktivní profil; ne důkaz balancování. |
| R08 | Optimalizace špiček, společná ekonomika | Kód/výhrada: economic_projection.py L22–99, peak_replay.py, policy. Reálné krátké špičky a dynamický výkon nejsou vykonatelné (R09), chybějící data brání úplné metrice (R11). |
| R09 | Délka prodeje 30 min / AI / 15 min | ČÁSTEČNĚ: energy_plan_policy.py L270–326 vždy vrací 30min vykonatelný plán. 15min a AI výběr jsou porovnávací diagnostika, nikoli skutečně vykonaná 15min strategie. Původní bezpečnostní podmínka fyzického ověření platí; bez ní neuvolňovat fyzické zkrácení. SIM hypotetická varianta má být zřetelně oddělena a nesmí být předstírána jako LIVE volba. |
| R10 | Smluvní 4,6 kW, upozornění | Kód: export_guard.py L8–68, live.py L63/L210; strop nových povelů a monitor fyzického přetoku, ne garantovaný tok celé FVE. Nutno ověřit skutečné měření a alarm. |
| R11 | Varianty, společný graf, přesná volba | VADA FIX-140-01. variant_generation.py L79–155 mění jen měkký prodejní cíl, bias, allow_sale; předčasně ukončí při rank=None, další varianty filtruje readiness; panel.js L125–126 karty pouze společná hodnota, bloky, průtok, rozdíl. Nezobrazuje úplné použité parametry. Uložení konkrétního ID a graf existují. |
| R12 | Učení z uložené volby | Kód/výhrada: preference_runtime.py L45–77, user_preferences.py L38–51; pouze informativní výběr mezi srovnatelnými variantami, nejméně 5 vzorků ze 2 dnů a další prahy. Jediná varianta nevytváří informativní preferenci. Zlepšení R11 je předpoklad použitelnosti. |
| R13 | B1 a B2, volitelný příkon | Kód + ODKLAD: tuv_config.py L40–95 a tuv_control.py L13–22, B1 a pumpa, volitelné W; samostatná elektrická B2 odložena TUV-NEXT-01. |
| R14 | Letní priorita TUV, alespoň jeden 55 °C | Kód dle N14-19/22 a N14-24, tuv_simulation.py a tuv_control.py; plán/model, ne záruka teploty, aktivní transakci Deye/Zappi nepřerušuje. Fyzické ověření nutné. |
| R15 | Běžně FVE, kritický NT jen schválený | Kód: tuv_control.py offer/decide, N14-20/24; individuální NT rozsah B1 nebo B1+pump, ochrany. Hardware a notifikace neověřeny. |
| R16 | Teploty a limity nastavitelné | Kód: tuv_config.py NUM L5–39, UI dle N14-21; start −10 °C, stop −15 °C editovatelné; nutné doplnit skutečné objemy, maxima a parametry. |
| R17 | Manuální ohřev jen B1 | Kód dle tuv_control.py a N14-20/24; manuální B1 sám nespouští pumpu, existuje samostatná B2 volba. |
| R18 | AI učení TUV i manuální běh, čtyři polohy | Kód dle tuv_control.py L13–22, panel.js L486/L516 a N14-21; Vypnuto/AI/Teploty/Manuál, přenos jen s potvrzeným B1, učení z fyzických reportů, ne SIM. Reálné učení a teploty neověřeny. |
| R19 | Samostatná integrace, distribuce, STOP/SIM/LIVE, data | Kód a historická CI dle N14-24, Latest v1.4.0 ověřen; přímý Core upgrade doložen pro vývojový kód, nativní Marketplace UI/download a fyzický LIVE bez důkazu. |
 
## Další konkrétní pozorování a návrhy k potvrzení (ne nové schválené funkce)
- AUD-140-03: 15min/AI prodej je modelový, i v SIM hlavní vykonatelný plán zůstává 30min. Uživatel má vidět jasný rozdíl mezi hypotetickou a použitelnou variantou; při fyzické akceptaci řešit reálný náběh, obnovu a bezpečnost. Nelze odstranit ochranu jen kvůli názvu posuvníku.
- AUD-140-04: variant_selection.py L15, L21–30, L75–103 odmítá výběr po 300 s, po změně čtvrthodiny, modelu/revize, BMS, teploty, SOC >1 p.b., FVE/dům >500 W či registrů. Riziko opakovaného přegenerování při běžné aktualizaci; není doloženo, že se na uživatelově HA skutečně stalo. Cíleně otestovat reálný tok, zobrazit konkrétní důvod; zachovat bezpečnost a přesné ID.
- AUD-140-05: panel.js L159/L171 zobrazuje týdenní noční okno jako minuty od půlnoci. Funkční, ale nekonzistentní s pohodlným HH:MM pro denní doplnění. Před změnou potvrdit jako UX návrh, protože dřívější explicitní HH:MM se vztahovalo na denní doplnění, nikoli nutně všechny časy.
- AUD-140-06: UI variant L125–126 nemá přehled jednotlivých použitých nastavení, samostatných nákladů/nákupu/prodeje/konečného SOC. Součást FIX-140-01, nikoli další nezávislá vada.
- test_variants_140.py L54–59 výslovně vyžaduje count=1 a jeden solver call při neúplné ekonomice; test reálného solveru L80–85 rovněž očekává jeden plán, zatímco testy N=1/2/5/10 používají testovací náhradu. Zelená CI tedy nemohla odhalit tento rozpor s požadavkem. Opravit očekávání po schválení nového chování, doplnit vícenásobný reálný solver a neúplné vstupy, zachovat dedup a hard guards.
- Přesná příčina neúplné metriky na konkrétním HA není ze screenshotu zjistitelná (ceny dneška 0/96 chybějících neznamená úplný celý ekonomický horizont). Vyžádat anonymizovaný export diagnostiky variant, vstupní hodnoty a důvody odmítnutí; nepublikovat surové osobní údaje.
 
## Priorita
1. FIX-140-01 – skutečný generátor variant a kompletní karta; regresní test z reálného případu 5/1.
2. FIX-140-02 – hlavní tři režimy a skutečná logika autonomní správy; zkontrolovat zachování individuálních limitů a oprávnění.
3. Prověřit použitelnost uložení a diagnostiku, jasno v 15min SIM/LIVE; nezměnit fyzická povolení bez ověření.
4. TUV-NEXT-01 – dříve povolený odklad, ne chyba vydání 1.4.0.
5. Ostatní R01–R19 regresně ověřit na skutečné konfiguraci před označením za provozně splněné. Historická CI 464 celkem/428 OK/36 skipped/0 chyb pro funkční kandidát dle N14-24, nová testovací sada zde nespouštěna. Žádné runtime změny ani release.
