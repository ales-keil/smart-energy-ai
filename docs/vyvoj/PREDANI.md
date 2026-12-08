# Předání vývoje — čti jako první

Aktualizováno 2026-12-08. Toto je živý rozcestník, nikoli druhý plán. Rozsah a akceptace: [PLAN_STABILIZACE_1_3_X.md](../../PLAN_STABILIZACE_1_3_X.md). Pravidla: [POSTUP](POSTUP.md), [ZNALOSTI](ZNALOSTI.md), [AGENTS](../../AGENTS.md).

## Aktuální stav
- **Vydáno: 1.3.10 — standardní Latest release, nikoli prerelease.** Ověřeno přes GitHub Releases/latest. Nové závazné pravidlo vlastníka v AGENTS.md má přednost před historickými pokyny o SIM prerelease. Níže uvedené starší stavy jsou historické.
- Repo `ales-keil/smart-energy-ai`, větev `stabilization-1.3.x`. Ověř aktuální HEAD.
- Poslední ověřený funkční commit `3aca2d3e30d6352578f416a9e50635eaf9558346`; finální technické brány úspěšné, podrobnosti níže.
- Vývojový manifest 1.3.10. Finální funkční SHA 3aca2d3e30d6352578f416a9e50635eaf9558346: storage 48081570520 success (132/132, test_damaged_compressed_log_still_exports_valid_evidence OK, SHA256 OK); Core 48081570393 oba success (2026.11.0/2026.12.0, skutečný v1.3.0 -> 1.3.10, 117 entit, 41 importovaných událostí, ověřená záloha, model/mapování/historie zachovány, restart bez duplicit); load 48081570506 success (141922304 B DB, 32000 -> 32050 logů, 64+64 revizí, 1000 plánů, raw 135641856 B, packed 78947294 B, backup 14.248 s, ZIP logů 15.393 s, extract 1.853 s, integrity 1.057 s, filtered 0.008 s, bounded 3.001 s/7146 řádků, report 0.105 s, writer 0.045 s, restart 0.008 s); Hassfest success v 48081570382, katalog 8/10 (failure pouze license/topics), plná CI 48081570944 success (354 celkem, 318 OK, 36 skipped, 0 chyb, bez SQLite ResourceWarning). 30/30 implementováno a technicky přijato s výhradami. Žádné vydání ani merge.
- 30/30 implementováno (100 %), 30/30 technicky přijato s výhradami (100 %), 00 mimo jmenovatel. Žádné fyzické ani fakturační ověření.

| Blok | Úseky | Implementováno | Akceptace |
|---|---|---:|---|
| 1.3.1 Databáze | 01–03 | 3/3 | uzavřeno |
| 1.3.2 SIM/LIVE | 04–06 | 3/3 | uzavřeno |
| 1.3.3 Bezpečnost | 07–09 | 3/3 | uzavřeno |
| 1.3.4 Plánování | 10–12 | 3/3 | uzavřeno |
| 1.3.5 UI | 13–15 | 3/3 | uzavřeno |
| 1.3.6 Ekonomika | 16–18 | 3/3 | uzavřeno, 7e350be CI success |
| 1.3.7 AI/učení | 19–21 | 3/3 | uzavřeno, 124fccb CI success |
| 1.3.8 Diagnostika | 22–24 | 3/3 | funkční i číslovací CI success |
| 1.3.9 Zálohy | 25–27 | 3/3 | uzavřeno, funkční i číslovací CI success |
| 1.3.10 Audit | 28–30 | 3/3 | 28–30 technicky přijato s výhradami |

## Další rozvoj — nové zadání vlastníka
**Pro pokračování v novém chatu čti [PLAN_ROZVOJE_1_4.md](PLAN_ROZVOJE_1_4.md) jako hlavní plán po 1.3.10.** Obsahuje 19 požadavků, 10 pracovních bloků / 24 implementačních úseků, mapu skutečných funkcí, testy, otevřené vstupy a kontext konverzace. Novější rozhodnutí mají přednost. Stav 4/24 provedeno a technicky přijato s výhradami, 1/10 bloků uzavřen; N14-01..04 technicky přijaty; [doklad N14-01](N14_01_BASELINE.md). Blok 01 technicky uzavřen. Další blok 02 (N14-05..06) pouze na pokyn vlastníka po kontrole aktuálního HEAD a CI.
- [TUV: dva bojlery, vytěžování FVE a cirkulace](ROZVOJ_TUV.md). Evidováno 2026-12-08; prioritní letní ohřev alespoň jednoho bojleru na 55 °C k večeru i na úkor plánované rezervy domácnosti (§3a), minimum B1 43 °C, výhradně FVE, mimořádný NT B1 jen po upozornění a individuálním schválení (§3b), B2 ohříván přenosem z B1 přes Sonoff čerpadlo (§3c); před realizací upřesnit TUV-01, žádná automatická implementace. Původní odložené požadavky zůstávají v plánu.

- [Limit ČEZ 4,6 kW a upozornění](ROZVOJ_MAX_PRODEJ.md) — nové zadání nahrazuje starší per-sale schvalování; automatika nepožaduje nadlimitní export, upozornění při ručním zadání a návrh trvalého upozornění na skutečné překročení.

- [Zjednodušení strategií a rozbalovacích nastavení na stupňové posuvníky](ROZVOJ_STRATEGIE_UI.md) — evidováno, neimplementováno; nejprve potvrdit mapu starých voleb na zjednodušené stupně.

- [Audit všech nastavení a návrh základní/pokročilé/AI](ROZVOJ_AUDIT_NASTAVENI.md) — 66 provozních klíčů + konfigurace napojení, rozdělení a přesun ekonomického režimu schváleny, přesná mapa profilů před implementací.

- [Šetrný bateriový profil a týdenní vysoké nabití](ROZVOJ_BATERIE_SETRENÍ.md) — návrh, bez implementace; rozdělení základní/pokročilé/AI vlastník schválil.

- [Maximální využití cenových špiček](ROZVOJ_CENOVE_SPICKY.md) — statická zjištění a návrh, bez prokázaného ušlého zisku; před implementací replay.

- [Simulace plánování a učení z výběru variant](ROZVOJ_SIMULACE_VARIANT.md) — nové zadání, návrh SIMVAR-01–04; bez implementace.

## Přesný další krok
1. Plán 00–30 dokončen po technické stránce, blok 10 přijat s výhradami. Ověřit aktuální dokumentační HEAD a jeho CI před další prací.
2. 1.3.10 již vydáno jako standardní Latest. Nové zadání: [PLAN_ROZVOJE_1_4.md](PLAN_ROZVOJE_1_4.md), N14-01 technicky přijat s výhradami; další blok 01 (N14-02..04) na pokyn vlastníka, po ověření CI aktuálního HEAD. Skutečný Marketplace upgrade a provozní akceptace podle [29](../STABILIZACE_29_VALIDATION.md) zůstávají neověřené; fyzické bezpečnostní podmínky zachovat.
3. Žádný release/merge bez explicitního souhlasu.

## Rozpracované výhrady
Fyzický Deye/Zappi, fakturační přesnost, skutečná telefonní notifikace, dlouhodobá kalibrace předpovědi a přímý Marketplace upgrade 1.3.0 neověřeny. Bilance je odhad ze vzorků AC/DC, nikoli fakturační čítač. Staré již smazané dny a sloučené FIFO loty nejsou obnovitelné z dostupné evidence; žádný zpětný Recorder backfill novými sazbami. Učení účinnosti vyžaduje fyzicky potvrzené LIVE úseky, předpověď nepoužívá počasí. Historické modelové hodnoty bez nové evidence výslovně označeny. Růst modelu/profilů a SQLite revizí kvůli zachování historie prověřit v auditu 28; nepromazávat automaticky. Testováno jednotlivě všech 29 voleb sedmi skupin strategií (viz test, nikoli všechny kombinace). Doklady [19](../STABILIZACE_19_LEARNING.md), [20](../STABILIZACE_20_FORECAST.md), [21](../STABILIZACE_21_ADAPTIVE.md); ostatní výhrady v ZNALOSTI a starších dokladech. Historie revizí a CI v hlavním plánu.

Diagnostika: [22](../STABILIZACE_22_LOGS.md), [23](../STABILIZACE_23_STORAGE.md), [24](../STABILIZACE_24_REVISIONS.md). Dlouhodobý růst a reálný výkon hledání/exportů dosud neměřen; odhad se tvoří jen ze skutečných snímků. Změněné mapování se obnovuje zvlášť přes HA config entry a reload; nelze je atomicky spojit s jinými skupinami. Reálný mapping reload a fyzický hardware neověřeny. Interaktivní log hledání je omezené; kompletní staré neprůhledné záznamy v plném ZIPu.

## Aktualizace předání
Po každém úseku/pozastavení přepiš aktuální stav, konkrétní commit a CI, blokery a další krok; staré záznamy ponech v kumulativním deníku plánu. Dokumentace nemá vydávat verzi. Nepřidávej vymyšlené výsledky ani soukromé podklady.

- 25 první commit 49f548a: CI 48069471538 (119/119), 48069471431 (342/306 OK/36 skipped), 48069471427 oba Core success. Následná revize doplňuje samostatný modelový export (zámky, validace před publikací), zámek rotace při odhadu velikosti a testy zámků/timeoutu; ověř novou CI.

- Úsek 25: [doklad](../STABILIZACE_25_BACKUP.md), revize 68b25e9, 48070219260 success, 48070219243 success, 48070219281 success (344 celkem / 308 OK / 36 skipped / 0 failed). WAL copy timeout 120 s, rezerva 512 MiB je odhad, nikoli rezervace. Fyzické ověření, velkoobjemová zátěž a pád restore zůstávají otevřené. Lokální klon nebyl dostupný, testy přes GitHub Actions.

- 26 implementace: obnovuje konfiguraci/model atomicky a zachová kumulativní historii, validuje zálohu proti SQLite, chrání fyzický journal, kontroluje checkpoint/audit před odstraněním markeru; testy rollback/restart a model. Ověřit aktuální CI a případně opravit před 27; 25 dokumentační CI success. 26 dosud nepřijato.

- 26 doplňující revize: vadný rollback marker už nezablokuje konstrukci fyzického řadiče; STOP + maintenance_fault, snapshot zachován, aktivace zakázána. FIFO evidence zachována, neznámý interval oddělí aktivní nákladový základ. Testy skutečného rollback přes Live audit a marker. Čeká CI.

- 26 doklad [STABILIZACE_26_RESTORE](../STABILIZACE_26_RESTORE.md), cd2a94b 126/126 a 349/313 OK/36 skipped, oba Core success. 27 [STABILIZACE_27_UPGRADE](../STABILIZACE_27_UPGRADE.md) implementace čeká nové CI; testuje skutečný tag v1.3.0, nikoli pouze přepis schématu. Přímé Marketplace UI, fyzický hardware neověřeny.

- Blok 09 funkčně přijat b1483de, storage 128/128, full 351/315 OK/36 skipped, oba Core 2026.11.0/12.0 se skutečným startem v1.3.0 a přímým upgrade, 117 entit, jediný import 41 záznamů v každém běhu a ověřený původní archiv. Sjednoceno 1.3.9, ověř číslovací CI. Neověřeno skutečné Marketplace UI/download, fyzická zařízení, výkon velké DB a náhrada zničené DB. ResourceWarning SQLite auditovat v 28. Žádný release.

- Blok 09 definitivně technicky uzavřen: 3515b8e, 48074845254/48074845204/48074845623 success, 128 cílených, 315/351 OK, 36 skipped, skutečný source upgrade na 1.3.9 na obou Core. 27/30 (90 %). Čistě dokumentační HEAD bez změny funkce; další 28 na pokyn uživatele. Výhrady viz 26/27 a O05; vydání stále 1.3.0.

- 28 [audit](../STABILIZACE_28_AUDIT.md): konsolidovaná referenční matice, nový přístup k soukromému ZIP nedostupný. Opraven chybějící closing v testu, zabráněno znovuvytvoření aktivní DB a nesoulad limitu modelu. Ověřit HEAD a CI; 29 nezačínat před akceptací. Výhrady zaznamenány; žádný release.

- 28 [audit](../STABILIZACE_28_AUDIT.md) 947f2f0 všechny CI success; 130 cílených, 317/353 OK, 36 skipped. 29 [validace](../STABILIZACE_29_VALIDATION.md) přidává load benchmark a metadata CI, opravuje poslední známá neuzavřená testovací spojení a kontroluje ResourceWarning. Ověřit CI a skutečné metriky, fyzické scénáře neprovedeny. 30 zatím nezačato.

- 2026-12-08 — 29 f621cd1: cílená CI 48079004241, oba Core 48079004660 a load 48079004770 success; Hassfest success v 48079004349, katalog failure výhradně license/topics (2/10, dřívější rozhodnutí vlastníka neměnit). Load: 141922304 B DB, 135641856 B raw, 78947294 B packed, 32000 logů, 64 config/model revizí, 1000 plánů, 50 souběžných zápisů, backup 18.314 s (163292328 B), log ZIP 23.961 s (76852306 B), extract 2.552 s, integrity 1.324 s, filtered search 0.009 s, bounded 3.001 s/4454 řádků, report 0.104 s, 50 zápisů 0.042 s, restart 0.006 s. Full 48079004689 failure: 353 testů, 316 OK / 36 skipped / 1 error NameError closing v test_dev4.test_limited_export_does_not_prune. Import doplněn a dotčený test přidán do cílené sady; původní aserce nezměněny. 29 stále čeká opakovanou CI, 30 nepřijato, žádný release.


- 29 d827c81: storage 48080195850 (131/131), full 48080196375 (353/317 OK/36 skipped/0 chyb, bez SQLite ResourceWarning), oba skutečné HA Core 48080195868, load 48080195858 success; Hassfest success v 48080196108, katalog failure pouze license/topics. Opakovaná zátěž: DB 141922304 B, raw 135641856 B, packed 78947294 B, 32000 logů, 64+64 revizí, 1000 plánů, 50 souběžných zápisů, backup 18.472 s, export 24.135 s, extract 2.56 s, integrity 1.345 s, filtered 0.009 s, bounded 3.001 s/4433 řádků, report 0.106 s, 50 zápisů 0.040 s, restart 0.007 s. Úsek technicky přijat s fyzickými a katalogovými výhradami.
- 30: verze 1.3.10 sjednocena manifest/const/frontend/testy/CHANGELOG. Poškozený zlib payload převeden na ValueError; regresní test částečného log exportu zachová dobrý záznam i vadná data. Odstraněny automatické publikační cesty; ruční workflow vyžaduje main SHA, verzi, výslovný souhlas a offline/Core/Hassfest/load. Finální CI tohoto commitu ještě ověřit, žádný merge/release/tag.


- 2026-12-08 — Finální funkční SHA 3aca2d3e30d6352578f416a9e50635eaf9558346: storage 48081570520 success (132/132, test_damaged_compressed_log_still_exports_valid_evidence OK, SHA256 OK); Core 48081570393 oba success (2026.11.0/2026.12.0, skutečný v1.3.0 -> 1.3.10, 117 entit, 41 importovaných událostí, ověřená záloha, model/mapování/historie zachovány, restart bez duplicit); load 48081570506 success (141922304 B DB, 32000 -> 32050 logů, 64+64 revizí, 1000 plánů, raw 135641856 B, packed 78947294 B, backup 14.248 s, ZIP logů 15.393 s, extract 1.853 s, integrity 1.057 s, filtered 0.008 s, bounded 3.001 s/7146 řádků, report 0.105 s, writer 0.045 s, restart 0.008 s); Hassfest success v 48081570382, katalog 8/10 (failure pouze license/topics), plná CI 48081570944 success (354 celkem, 318 OK, 36 skipped, 0 chyb, bez SQLite ResourceWarning). 30/30 implementováno a technicky přijato s výhradami. Žádné vydání ani merge.


- 2026-12-08 — finální funkční commit 3aca2d3e30d6352578f416a9e50635eaf9558346, úplná CI 48081570944 success (354 celkem, 318 OK, 36 skipped, 0 chyb, bez SQLite ResourceWarning). Storage 48081570520 132/132, Core 48081570393 oba success, load 48081570506 success, Hassfest 48081570382 success, veřejný katalog 8/10 (failure pouze licence/topics; rozhodnutí vlastníka zachováno). Všechny technické brány kandidáta pro SIM splněny; 30/30 implementováno a technicky přijato s výhradami. Fyzické LIVE, skutečný Marketplace UI, soukromé regresní podklady a výhrady v dokladu 30 zůstávají. Žádné vydání ani merge; samostatný souhlas a kontrola přesného main SHA před SIM release. Tento následný commit mění pouze dokumentaci a její SHA256, jeho vlastní CI ještě není doložena.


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

- 2026-12-08 — N14-01 vlastník schválil a dokumentační inventura provedena. [Matice R01–R19](N14_01_BASELINE.md), baseline 536176ccfa6150c802b6c9ee8296ccf15f8812fe; manifest/const/frontend 1.3.10, Latest standardní v1.3.10. Full 48164037220 318 OK/36 skipped, storage 48164037097 132/132, Core 48164037422 obě verze, load 48164037318 a hassfest success; catalog 48164037208 license/topics failure. Lokální klon nedostupný (DNS); použity GitHub zdroje/logy. 1/24 dokumentačně, 0/24 runtime. Ověřit nové CI přes skutečný commit v historii; další N14-02 dle pokynu vlastníka. Bez release/merge a bez změn runtime.

- N14-01 evidence commit [7989c8c](https://github.com/ales-keil/smart-energy-ai/commit/7989c8c5914b4da2001c9151154ef3fbb760dea6) ověřen na větvi (diff výhradně 4 dokumenty + SHA256). Nové CI tohoto evidence SHA při kontrole běží: storage 48165304979, full 48165304825, Core 48165304967, load 48165304819, Marketplace 48165304901. Žádný nový výsledek zatím nelze deklarovat. Tento navazující zápis je pouze dokumentace + SHA256; před N14-02 ověř uvedené runy i CI skutečného aktuálního HEAD. Žádný release, runtime ani změna verze.

- 2026-12-08 — vlastník žádá rozdělení do 10 bloků a práci po blocích. N14-01 evidence SHA 7989c8c: storage 48165304979, full 48165304825, Core 48165304967, load 48165304819 success, Marketplace 48165304901 failure; předchozí HEAD 0bb3fc3: storage 48165435303, full 48165434877, Core 48165434957, load 48165434948 success, Marketplace 48165435457 hassfest success/catalog failure (license/topics ověřeny v job logu). N14-01 technicky přijat s výhradami. [Plán §5](PLAN_ROZVOJE_1_4.md) nyní 01=01–04, 02=05–06, 03=07–08, 04=09–10, 05=11–12, 06=13–15, 07=16–17, 08=18–19, 09=20–21, 10=22–24; původní úseky a jejich testy zachovány. Pokyn k bloku autorizuje postupně jeho úseky, při chybě zastavit a opravit. 1/24, 0/10 uzavřeno. Další blok 01, zbývají 02–04; zatím nezahájeny. CI tohoto dokumentačního HEAD ověřit před dalším blokem. Bez změny runtime, verze, release nebo merge.

- 2026-12-08 — vlastník zadal celý blok 01. N14-02 [doklad](N14_02_SETTINGS.md): úplná prezentační mapa 42+24, aditivní API, starý persisted schema/OptionsFlow beze změny, testy round-trip/restart/validace, profily zatím návrh. Výchozí HEAD 4ad121c3a26e19f9ee34ea99c3f6eb19260ec1d0 full/storage/Core/load success; nový commit CI čeká. Celkem 2/24 provedeno, 1/24 technicky přijato, 0/10 bloků; pokračovat N14-03 po akceptaci 02, poté 04. Žádná změna verze nebo release.

- 2026-12-08 — N14-02 SHA 6621171: full 48167301858 success, 358/322 OK/36 skipped, čtyři nové testy OK; storage 48167301982, load 48167301756, Core 48167301735 oba success; Marketplace 48167301803 hassfest success/catalog failure license/topics. N14-02 technicky přijat s výhradami. N14-03 [doklad](N14_03_UI.md): skupiny a významové posuvníky, OFF/HH:MM, původní draft/save i režimové karty. Nové browser testy přidány; CI nového SHA zatím čeká. 3/24 provedeno, 2/24 technicky přijato, 0/10 bloků; další N14-04 po kontrole. Žádný release/merge.

- 2026-12-08 — N14-03 SHA 3e34778 full 48168359186 success (360/324 OK/36 skipped), storage 48168359625, Core 48168359685, load 48168359123 success; Marketplace 48168360174 hassfest success/catalog failure license/topics. N14-04 runtime commit 76836e318866490e74bc49e2bcded7bdc9c8dff7, CI full 48171065608, Core 48171065649, load 48171065561, storage 48171065592, Marketplace 48171065572; v navazujícím commitu předvolby citlivosti, browser test, chybějící kontext a dokumentace. Vlastní / odchylka_auto=false zachová dosavadní konfiguraci; autonomie je strop oprávnění, nikoli jejich automatické zapnutí. Nové 2 klíče, 12 doložených LIVE hranic, práh nejvýše ruční, staré revize/archivy kompatibilní. [Doklad N14-04](N14_04_AUTONOMY.md). 4/24 implementováno, 3/24 přijato, 0/10 bloků; ověřit CI obou SHA a případné chyby opravit před uzavřením 01. N14-05 až na pokyn vlastníka. Bez release, merge, fyzického ověření či změny verze.

- 2026-12-08 — Blok 01 / N14-01..04 technicky uzavřen s výhradami. Funkční SHA 76836e3: full 48171065608 success (366/330 OK/36 skipped), Core 48171065649, load 48171065561, storage 48171065592 success; Marketplace 48171065572 failure katalogu. Závěrečný funkční SHA 06bfb9403227b3acdfde93454dd17625dcf421af: full 48171464495 success (368 celkem, 332 OK, 36 skipped, 0 chyb), všech 7 testů test_autonomy_140 a browser test přesné hodnoty/předvoleb OK; storage 48171464583 success, load 48171464629 success, Core 48171464608 obě verze 2026.11.0/2026.12.0 success. Marketplace 48171464778: hassfest success, katalog failure výhradně license/topics dle logu. Skutečný fyzický LIVE provoz a přímý Marketplace upgrade z aktuálního tagu 1.3.10 neověřeny; Core smoke ověřuje čistou instalaci a skutečný upgrade z 1.3.0, kompatibilita staré SQLite konfigurace/archivu ověřena fixture testem. Autonomie je konzervativní strop stávajících oprávnění; adaptivní práh je opt-in nejvýše ruční hodnota, parametry 12 hranic/30 dní a 2× medián jsou technický návrh, dlouhodobá kalibrace neověřena. Šetrnost baterie až N14-11. Celkem 4/24 implementováno a technicky přijato s výhradami, 1/10 bloků uzavřen. Další N14-05..06 pouze na pokyn vlastníka a po ověření aktuálního HEAD. Tento zápis je jen dokumentace + kontrolní součty; bez vydání, merge, změny verze a fyzických zásahů.

- 2026-12-08 — vlastník schválil změnu N14-04: citlivost není běžný ovladač; automatické využití evidence nezávislé na profilu (profil nadále omezuje přepočet), ruční fallback v pokročilém, původní klíč odchylka_auto zachován pro revize bez ovladače. Posouzení dopadu na zbývající plán, zejména rezervu a deficit po nabití, přebytek jako podnět k optimalizaci, nikoli garantovaný ekonomický přínos. Každá doložená dokončená hranice posouzena a auditována, telefon dle existujícího opt-in pouze při nevyřešené potřebě přepočtu; automatický přepočet stále dle původních povolení, ostatní změny vstupů a ochrany zachovány. Fallback při nedostatku dat; nelze zaručit vymizení výjimek. Změna implementována, CI čeká. N14-05..06 zadány, až po technické kontrole této změny. Výchozí HEAD 88e82e98211c51b2ea0b0c0e3bfa751d7cbacffd full 48172089260, Core 48172089341, load 48172089229, storage 48172089296 success; katalog failure. Další N14-05 po kontrole nového SHA.

- 2026-12-08 — N14-04 korekce SHA 1f3c9551f7860594e950b55eeb8d625abe5dd29d: full 48173597412 success (370/334 OK/36 skipped), Core 48173597454 oba success, storage 48173597455, load 48173599566 success; Marketplace 48173597433 katalog failure pouze license/topics. N14-05 implementováno: společný AC strop 4600 W/4,6 kW pro AI a ruční nové povely, uložené původní hodnoty beze změny s varováním, plánovací vstup i předposlední transport chráněny, recovery neměněna. Měřený fyzický přetok grid nezávislý na SIM/LIVE/STOP (správná polarita a jednotky, max stáří 180 s); trvalé místní HA upozornění při překročení, stejné ID obnovováno každou aktualizaci, neplatná data nezruší alarm, stav v původní SQLite monitor tabulce přes restart. Návrat <=4600 potvrzeným měřením. Konfigurace >4600 samostatné varování; UI ukazuje požadavek a účinný strop. Strop povelu není garance fyzického exportu (FVE i baterie), bez automatického zásahu do cizího řízení. Testy test_export_limit_140, CI nového SHA čeká; N14-06 po akceptaci 05. Bez vydání/merge/verze.

- 2026-12-08 — N14-05 první SHA dc72ce0afa88589065069c67f24cdf9edd7a2a45: Core 48174634854, storage 48174634819, load 48174634787 success; full 48174634767 failure (375 testů, 1 selhání, 36 skipped) test_audit_failure_blocks_new_write_not_restore posílal 5000 W, nový guard před auditem odmítl bez STOP. Oprava: neočekávaný nadlimitní povel v LIVE vede k STOP/restore, audit explicitního odmítnutí, recovery zachována; původní audit-failure regresi ověřit na povolených 4600 W (nikoli obejít), nový samostatný test 4601 W/STOP/restore. Nový SHA CI čeká, N14-06 zatím nezahájen v runtime.
