# Závěrečný audit stabilizace 1.3.10

29 d827c81: storage 48080195850 (131/131), full 48080196375 (353/317 OK/36 skipped/0 chyb, bez SQLite ResourceWarning), oba skutečné HA Core 48080195868, load 48080195858 success; Hassfest success v 48080196108, katalog failure pouze license/topics. Opakovaná zátěž: DB 141922304 B, raw 135641856 B, packed 78947294 B, 32000 logů, 64+64 revizí, 1000 plánů, 50 souběžných zápisů, backup 18.472 s, export 24.135 s, extract 2.56 s, integrity 1.345 s, filtered 0.009 s, bounded 3.001 s/4433 řádků, report 0.106 s, 50 zápisů 0.040 s, restart 0.007 s. Úsek technicky přijat s fyzickými a katalogovými výhradami.

30: verze 1.3.10 sjednocena manifest/const/frontend/testy/CHANGELOG. Poškozený zlib payload převeden na ValueError; regresní test částečného log exportu zachová dobrý záznam i vadná data. Odstraněny automatické publikační cesty; ruční workflow vyžaduje main SHA, verzi, výslovný souhlas a offline/Core/Hassfest/load. Finální CI tohoto commitu ještě ověřit, žádný merge/release/tag.

Doklady [28](docs/STABILIZACE_28_AUDIT.md), [29](docs/STABILIZACE_29_VALIDATION.md), [30](docs/STABILIZACE_30_FINAL.md). Následující původní záznamy jsou historické; automatické vydání již není povoleno. Technická akceptace nezahrnuje fyzické LIVE, fakturační ověření, skutečné doručení notifikace, dlouhodobou predikci, obnovu zničené DB ani skutečný Marketplace UI. Soukromý referenční ZIP nebyl znovu dostupný; žádné tvrzení o nové úplné shodě 2.6.4.

---

> **Rozhodnutí vlastníka 8. 12. 2026:** Vydat v1.3.0 pro SIM přes vlastní repozitář, nikoliv zařazovat do veřejného katalogu. Licence zůstává beze změny. Topics a licence nejsou instalačními kontrolami Marketplace podle https://contributors.home-assistant.io/marketplace/reference/validation/ a https://contributors.home-assistant.io/marketplace/reference/repository-structure/. Katalogová validace zůstává plně zapnutá a její neúspěch není vydáván za úspěch. Technické brány: offline/browser CI 47941805034, Hassfest 47941805058 a obě skutečné Core smoke 47941805170 prošly (117 entit na 2026.11.0 i 2026.12.0, restart a přímý upgrade schémat). Bez fyzických zařízení. Vydání schváleno uživatelem; publish-sim.yml dovolí automaticky pouze číslovaný 1.3.0 prerelease po úspěchu všech těchto technických kontrol na přesném main SHA, bez změny existujícího tagu. Další verze vyžadují výslovný ruční vstup. Skutečná instalace přes Marketplace a fyzické LIVE zůstávají neověřeny.

> **Druhá validační kontrola:** Hassfest a brand/categories prošly; zůstaly pouze licence a topics repozitáře. Offline/browser 47941111937 prošlo. První skutečný Core smoke 47940496964 selhal ještě před načtením integrace na testovacím `core.config_entries` (chybějící `discovery_keys` na obou Core verzích). Opraven výhradně testovací záznam, přidána rychlá detekce ukončeného kontejneru. Vydání je blokováno do opakovaného ověření. Přidán ručně spouštěný `publish-sim.yml`, který vyžaduje souhlas s prerelease, přesnou numerickou verzi, main SHA a úspěch všech tří validačních workflow pro tentýž main commit. Žádné automatické vydání ani přepsání existujícího tagu.

> **Doplnění před vydáním:** Offline/browser CI 47940497039 úspěšné (198 testů, 162 prošlo, 36 přeskočeno). Hassfest našel pořadí klíčů a varování CONFIG_SCHEMA. Katalog našel chybějící topics, licenci a ikonu. Opravena technická metadata, config-entry-only schema a přidána vlastní ikona 256×256. Licence nebyla zvolena bez souhlasu vlastníka; topics nelze změnit dostupným konektorem. Katalogová akceptace a skutečný Core smoke zatím nedokončeny. Přímý odkaz Marketplace není totožný s přijetím do veřejného katalogu.

# 1.3.0 – závěrečný audit bloku 11 (7. 12. 2026)

**Stav: kandidát pro testování, nikoli stabilní produkční release.** Audit a opravy v pracovní větvi, nové CI zatím neověřeno. Blok 10 po opravě mocku prošel [CI 47938807794](https://github.com/ales-keil/smart-energy-ai/actions/runs/47938807794): 196 testů, 160 úspěšných, 36 přeskočených, 0 neúspěšných. PR #11 sloučen do main 3a40e270e5b071945425eeac3c861f7715312f27.

## Nálezy a opravy

- Nepotvrzený povel bez odpovídajícího recovery snapshotu v načteném live_state.json nesmí být považován za neškodný idle stav. Poškozený žurnál se zachová; STOP a ruční kontrola zařízení, nikoli automatická oprava původních hodnot.
- Selhání auditního zápisu před novým fyzickým povelem musí blokovat nový povel a převést řadič do STOP/restore. Obnovovací povely zůstávají dostupné podle existujících ochranných podmínek i při selhání auditu. Regrese ověřuje oba směry.
- U staršího vlastního config entry bez klíče paired zachovat potřebnou původní obnovovací cestu, pokud existuje stará nezakončená transakce. Po ukončení stále normalizovat na samostatnou integraci; žádný import provozních dat 2.6.4.
- Při online záloze nepovolit unload ani změnu mapování, aby se neměnil datový kontext běžící zálohy.
- Manifest: doplněn issue_tracker, hacs.json minimální HA 2026.11.0. Soubor hacs.json používá nativní Marketplace; instalace HACS není požadována. Přidány oficiálně doporučené kontroly Hassfest a HACS katalogu bez vypínání kontrol. Zdroj: https://contributors.home-assistant.io/marketplace/guides/integrations/ a /marketplace/guides/releases/.
- Přidán izolovaný Docker smoke pro skutečný HA Core 2026.11.0 a 2026.12.0: prázdné zdroje, start přes předem vytvořený config entry, skutečný entity registry, Self-check, restart a přímý upgrade vlastního konfiguračního schématu 1→2 a SQLite 0→1 s kontrolou zachování řádku. Test se nedotýká hardwaru; neověřuje samotný klikací instalační průvodce ani stažení z Marketplace. Výsledky teprve získat, nesmí se zaměňovat za úspěšný reálný provoz.

## Porovnání s dodaným referenčním ZIP 2.6.4 FINAL OPRAVENO

Při auditu znovu otevřeny README, ARCHITECTURE, AUDIT_FINAL, TEST_REPORT a DIAGNOSTICS z dodaného ZIPu. Referenční dokumentace deklaruje 478/478 lokálních testů; v tomto kroku se tyto testy znovu nespouštěly. Referenční balík není součástí nasazení integrace. Kontrola je funkční a cílená, nikoli prokázaná 1:1 ekvivalence všech algoritmů a UI.

| Oblast | Referenční požadavek / kontrola integrace |
|---|---|
| STOP a obnova | 2.6.4 nezávislé obnovování na modelu a solveru; integrace zachovává fyzický snapshot, ověření povelů a startup do STOP po LIVE. Doplněna ochrana vadného pending a auditu. |
| Auto a baterie | 3 kW, šest registrů, nový report, 30 s před FAST, 180 s STOP před obnovou; implementace 1.2.6–1.2.7 a dosavadní mock regrese. FVE není striktně přebytkové nabíjení, odpovídá principu rezervy SOC. |
| NT/HDO | Čerstvý tarif, nejbližší konec potvrzeného okna, ochrana před rozporem; samostatný ruční časový zdroj. |
| Domácnost a manuální režimy | Společný koordinátor, ochrana Low SOC, převzetí původního snapshotu, prodej s omezeními; fyzické předání nebylo ověřeno. |
| Plánování a učení | Přepočty, zachovaný schválený horizont, skutečné reporty a měřená bilance; přesná numerická shoda 1.3.0 na všech 478 referenčních scénářích neověřena. |
| Diagnostika a zálohy | Vlastní datová složka a logy, zachování kumulativní historie, online záloha, rollback; záměrně jiné formáty než 2.6.4. |
| UI a instalace | Vlastní entity, čtyři panely, žádný import YAML/2.x. Dosavadní desktop/mobile mock testy, skutečné HA smoke nové. |

## Závazné akceptační brány

1. Offline/browser CI včetně SHA256, Hassfest, katalog a skutečný Core smoke musí mít doložené výsledky. Selhání opravovat, nikoli skrývat.
2. Po úspěchu připravit číslovaný testovací prerelease 1.3.0 (GitHub prerelease flag, bez RC přípony), pouze po potvrzení vydání; nepřepisovat tag. Nativní Marketplace uživatel přidá z odkazu a povolí prerelease. Bez vydaného tagu není nová verze dostupná jako aktualizace.
3. Na čistém HA ověřit instalaci z Marketplace, celý průvodce včetně chybějících zdrojů, šest platforem, panel, diagnostiku, přímou aktualizaci vlastní podporované starší verze. Žádné ruční kopírování ani migrace z 2.6.4.
4. Na uživatelově zařízení nejprve SIM s reálnými daty, diagnostický ZIP po NT/VT cyklu a kontrole plánu. Deye/Zappi současně nesmí řídit jiný řadič při LIVE. Bez potvrzené fyzické obnovy, souběhu v obou směrech, výpadku komunikace, alarmů, telefonu a bilance nepovažovat za stabilní vydání.
5. Ověřit i dostupnost STOP při poruše modelu/logu, restart při aktivní transakci, bezpečný návrat registrů, reálné zpoždění Zappi/Deye. Žádný software nezaručí fyzické zastavení při nedostupnosti zařízení.

---

# Opravný audit 1.2.0-rc.2 – start HA

Systémový log skutečné instalace z 7. 12. 2026 prokazuje chybu `Unknown error calling energie_ai_sim CONFIG_SCHEMA – 'int' object is not callable` při validaci před `async_setup`. Interní verze schématu byla exportována pod vyhrazeným názvem. Přejmenování odstranilo kolizi bez migrace dat. Nová kontrola importu reprodukuje chybu RC.1, RC.2 prošla. 129 úspěšných testů, 36 přeskočeno. Skutečný HA start po opravě zatím nepotvrzen. Původní audit následuje.

# Audit 1.2.0-rc.1 – etapa 5/5

129/165 offline testů prošlo, 36 historických přeskočeno; žádné selhání. Provedeny i testy skutečného Python balíčku s HA API náhradou včetně nových endpointů, Chromium desktopu a izolace náhledu od modelu/DB/řadiče. Dřívější ResourceWarning SQLite v testech přetrvává. CI workflow je připravena, její vzdálený výsledek není totožný s lokálním během. Neoznačovat za FINAL před reálným HA a fyzickými testy. Viz docs/ETAPA_5_AKCEPTACE.md.

# Audit dev.9 – etapa 4/5

125/161 úspěšných, 36 přeskočeno, žádný neúspěšný. 3 porovnávací běhy stejného vstupu proti Pythonu 2.6.4 se shodou oken a ekonomiky. Opravené chyby a hranice průkaznosti v docs/ETAPA_4_AI.md. Skutečné HA/Deye/Zappi a telefon nebyly dostupné.

# Audit dev.8 – etapa 3/5

150 testů: 114 prošlo, 36 přeskočeno, 0 neúspěšných; Python a JavaScript syntaxe OK. Dřívější ResourceWarning testovacích SQLite spojení trvá.

Porovnány podmínky YAML 2.6.4 a referenční energy_coordination/controller s nativními režimy. Zjištěny mezery v kompenzaci nepotvrzeného povelu, zpřísnění cíle a předávání Low SOC. Opraveno a cíleně testováno; matice a známé rozdíly v docs/ETAPA_3_RIZENI.md. Změny schématu konfigurace/dat žádné. Testy s mock HA, bez fyzických povelů. Skutečné zařízení a úplná 1:1 shoda nejsou potvrzeny.

# Audit dev.7 – etapa 2/5

Porovnány zdrojové DDL z balíků 1.1.0, 1.1.1 a dev.6; stejné známé schéma, bez potřeby přepisovat záznamy. Testy: čistá SQLite, známý legacy formát, opakování migrace, neznámé schéma, chyba zálohy, chyba DDL s rollbackem, zachování obnovovacího žurnálu, config migration přes skutečný integrační modul s mock HA, HDO roundtrip a filtry registrů. Soukromý test na kopii dodané databáze: všech sedm tabulek a 224 vzorků identických, model a soubory řadiče beze změny. Původní soubor nebyl změněn. Žádné skutečné povely.

Omezení: plný HA Core a jeho validační průvodce nejsou dostupné, původní skutečné config entries všech vydání nejsou k dispozici. 36 historických testů přeskočeno. Dříve přítomná varování Python ResourceWarning v offline testech o nezavřených testovacích SQLite spojeních nebyla v této etapě komplexně odstraněna. Ruční HDO pouze SIM; správná fyzická funkce registru nelze zjistit jen z jednotky. Bezpečné řízení a shoda s 2.6.4 zůstávají etapou 3–5.

# Audit dev.6 – etapa 1/5

Reprodukce nad soukromými historickými daty: počáteční cyklus bez fyzických zdrojů a následný cyklus s platnými zdroji. Pozdní dostupnost ověřena také na skutečném importu integračního balíčku s náhradou HA transportu. Žádné skutečné povely. Nelze potvrdit, že pozdní dostupnost je jedinou příčinou dřívějšího výpadku; potřebujeme čerstvé runtime logy z HA.

# Audit 1.2.0-dev.5

## 1.2.0-dev.5 — 2026-12-07 (testovací oprava pro SIM)

- Oprava skutečné kolize importu `datetime` s platformou `datetime.py` v `__init__.py`. Reprodukce na dev.4 vrací `TypeError: isinstance() arg 2 must be a type, a tuple of types, or a union`. Stejný scénář po importu všech šesti platforem na dev.5 projde, včetně GET status/control.
- Samostatný provozní audit od registrace API a startu config entry, nezávislý na SQLite. Identifikátor startu, verze HA/Python, fáze, délky, kontrola zdrojů, dostupnosti a stáří registrů, stav alarmů, model/SQLite/úložiště, cykly měření v DEBUG, chyby s tracebackem, reload/ukončení a příkazy API. Existující log povelů LIVE zachován. Startovací kontroly pouze čtou; nejsou fyzickým testem zařízení.
- `/config/energie_ai_sim_data/runtime.jsonl` + `.1`, `.2` (rotace cca 10 MiB na soubor). DEBUG je výchozí, dříve uložené NORMAL zůstává. Úplný diagnostický ZIP zahrne všechny dostupné provozní logy, i při volbě omezeného období dat. Nouzový `energie_ai_sim_startup_export.zip` bez otevření SQLite, pokud běžný export selže nebo nejsou data. Úplná záloha ukládá provozní logy jako audit, neobnovuje je přes aktuální logy.
- Upozornění HA na chybějící základní mapování pro plánování; Konfigurovat → Doplnit pouze chybějící nastavení, zachová dosavadní konfiguraci. Dočasně nedostupná namapovaná entita není chybějící nastavení. Chybějící vstup blokuje schválení plánu AI; další bezpečnostní podmínky LIVE zachovány. Kontrola není náhradou všech pravidel konkrétního režimu.
- Panel Diagnostika zobrazí stav backendu i bez měření; nové API health. Žádné automatické LIVE, žádné mazání dat. Přímá aktualizace kódu z dev.4/dev.3; úplná matice historických migrací zůstává otevřená.
- 129 testů: 93 prošlo, 36 přeskočeno (chybí historické replay vstupy); skutečný balíček s náhradou HA API v samostatném procesu, dva starty a unload v SIM, serializace po importu platforem, rotace a export, chyba disku, chybějící konfigurace. HA Core a fyzické zařízení nejsou ověřeny; průvodce na skutečném HA vyžaduje ověření. Pouze SIM.

## Nadále otevřené

- Skutečné HA Core, konfigurace průvodce a hardware-in-the-loop; fyzické LIVE zůstává experimentální.
- 36 chybějících replay scénářů a úplná matice verzovaných migrací (GitHub #2).
- Startovací kontrola je diagnostická; `OK` u importu/registrace neznamená funkční fyzický povel. Případná chyba před importem Python balíčku je dostupná jen v HA logu.
- Runtime audit neukládá přístupové tokeny ani celé požadavky API. Obsahuje citlivé provozní údaje a tracebacky; neposílat veřejně.

# Kontrola 1.2.0-dev.3

> Dev.4: souběh 3 kW, adaptivní plán, mapování, mobilní notifikace, import a diagnostika implementovány s omezeními dle DEV_1_2_0.md. HA Core ani fyzický hardware neověřeny.


Opravný kandidát: 78 úspěšných offline testů, 36 přeskočených. Testováno znovunačtení panelu i při existující staré webové komponentě, chybová odpověď API a následná obnova dostupnosti, STOP domácnosti, odblokování bez startu a výběr archivu. Nejde o ověřený skutečný HA Core ani o důkaz příčiny výpadku na konkrétní instalaci. Žádné oslabení bezpečnostních limitů LIVE. Rozdíly a nedokončené funkce zůstávají v DEV_1_2_0.md.

# Pracovní audit 1.2.0-dev.1

> Vývojová větev dev.2: 110 testů, 74 úspěšných / 36 přeskočených. Dva browserové testy s mock HA API. Test skutečného HA a Deye/Zappi ani plná 1:1 shoda s 2.6.4 neprovedeny. Konzervativní odlišnosti, rizika a předpoklady jsou v DEV_1_2_0.md. Dev.2 byl zpřístupněn na main pro SIM.


Výsledek a otevřené podmínky vydání viz [DEV_1_2_0.md](DEV_1_2_0.md). Není ověřený samostatný řadič a nesmí být vydán jako hotová náhrada 2.6.4.

# Doplnění auditu 1.1.2 — 7. 12. 2026

Rozsah: desktopové UI, bezpečné potvrzení LIVE, soustředění stávající diagnostiky, přímé generování ZIP, oprava průvodce a cesta importu modelu. Bez změny algoritmu a bezpečnostního backendu LIVE. Konfigurace a datová složka zachovány. Testy v TESTY.txt. Částečný přenos rozhraní 2.6.4: Auto, domácnost NT, manuální režimy pouze sledování 2.x; nepředstírají řízení. Ruční HDO, výběr senzorů a samostatný LIVE bez 2.x nejsou součástí tohoto vydání. Reálný HA a zařízení nebyly k dispozici. Zámkový YAML je pouze pro 2.6.3.

# Smart Energy AI 1.1.1 — technická kontrola

## Rozsah

Výchozí 1.1.0 z dodaného ZIPu, jeho audit a následný nezávislý audit. Změny pouze v integraci a dokumentaci; původní optimalizační moduly a přídavný YAML 2.6.3 zůstávají obsahově beze změny. Doména, konfigurace, historie, model a datová složka zachovány.

| Nález | Oprava / důkaz |
|---|---|
| LIVE-01 | Oddělená částečná obnova, čekání na potvrzení nebo timeout; regresní test nedostupného programu a nepotvrzeného zápisu. |
| LIVE-02 | Kontrola HDO pokrytí při startu i pokračování, ukončení podle rozvrhu; test mezery před startem a za běhu. |
| LIVE-03 | Průběžná kontrola všech ovládacích registrů i před povely; test zastaralého registru. |
| LIVE-04 | Stáří denního zdroje <24 h, zítřejšího <36 h; test zastaralé ceny. |
| LIVE-05 | Záporná aktuální cena blokuje LIVE prodej; test kladného průměru a záporné čtvrthodiny. |
| Lifecycle | Obnova před diagnostikou, odmítnutí příkazů při ukončování, kontrola dokončení options. Test příkazů při closing, skutečný HA lifecycle neověřen. |
| Diagnostika | ID plánů/běhu/povelu, readback a latence, změny důvodů, LIVE plan snapshot, kvalita vstupů; test logu a exportu. |
| Retence | Ruční export s datovaným ověřeným archivem před úklidem 90 dní; test zachování smíšené historie a modelu. |
| Release | Kumulativní CHANGELOG, dokumentace, manifest, verze, SHA256; zachovány historické podklady. |

## Stav ověření

40 z 40 dostupných offline testů úspěšných (28 původních + 12 nových). Dalších 36 regresních testů přeskočeno bez `ENERGIE_HANDOFF` a `ENERGIE_NIGHT`; žádný výsledek se nevydává za skutečné měření. Předchozí audit a původní výsledky jsou v `docs/historie_1_1_0/`. Testy používají mocky služeb, nikoli zařízení. Podporovanou verzi HA Core nelze z tohoto prostředí potvrdit. Podrobný výstup je v TESTY.txt.

## Zbytková rizika a další postup

1. Nainstalovat 1.1.1 v SIM vedle 2.6.3; nepoužívat přídavný YAML pro sběr dat.
2. Ověřit HA načtení, senzory, panel, aktualizaci a restart; zachytit reálné diagnostické ZIPy 24–72 h včetně nočního NT a denního VT. Ověřit skutečnou kadenci hlášení senzorů a jednotky. Připojit i původní replay vstupy.
3. LIVE jen pod dohledem: ověřit dostupnost a readback všech registrů, postup STOP, náběh, BMS, reakci na ztrátu komunikace/zámku a restart. Před bezobslužným LIVE ověřit nezávislé časové omezení prodeje a opakování TOU. Kooperativní zámek nebrání cizím zapisovačům.
4. Až po datech řešit samostatné řízení EV a domácnosti NT; později automatický přepočet a bojler. Žádné další režimy v 1.1.1.

Retence a časové limity jsou konzervativní vývojová rozhodnutí pro stabilizaci, nikoliv změřený limit zařízení. Nezávislá fyzická pojistka není doplněna. Není garantováno, že přerušení komunikace zastaví měnič. Doporučený provoz této verze je SIM; instalace v reálném HA zatím neověřena.


- 2026-12-08 — Finální funkční SHA 3aca2d3e30d6352578f416a9e50635eaf9558346: storage 48081570520 success (132/132, test_damaged_compressed_log_still_exports_valid_evidence OK, SHA256 OK); Core 48081570393 oba success (2026.11.0/2026.12.0, skutečný v1.3.0 -> 1.3.10, 117 entit, 41 importovaných událostí, ověřená záloha, model/mapování/historie zachovány, restart bez duplicit); load 48081570506 success (141922304 B DB, 32000 -> 32050 logů, 64+64 revizí, 1000 plánů, raw 135641856 B, packed 78947294 B, backup 14.248 s, ZIP logů 15.393 s, extract 1.853 s, integrity 1.057 s, filtered 0.008 s, bounded 3.001 s/7146 řádků, report 0.105 s, writer 0.045 s, restart 0.008 s); Hassfest success v 48081570382, katalog 8/10 (failure pouze license/topics), plná CI 48081570944 success (354 celkem, 318 OK, 36 skipped, 0 chyb, bez SQLite ResourceWarning). 30/30 implementováno a technicky přijato s výhradami. Žádné vydání ani merge.


2026-12-08 — finální funkční commit 3aca2d3e30d6352578f416a9e50635eaf9558346, úplná CI 48081570944 success (354 celkem, 318 OK, 36 skipped, 0 chyb, bez SQLite ResourceWarning). Storage 48081570520 132/132, Core 48081570393 oba success, load 48081570506 success, Hassfest 48081570382 success, veřejný katalog 8/10 (failure pouze licence/topics; rozhodnutí vlastníka zachováno). Všechny technické brány kandidáta pro SIM splněny; 30/30 implementováno a technicky přijato s výhradami. Fyzické LIVE, skutečný Marketplace UI, soukromé regresní podklady a výhrady v dokladu 30 zůstávají. Žádné vydání ani merge; samostatný souhlas a kontrola přesného main SHA před SIM release. Tento následný commit mění pouze dokumentaci a její SHA256, jeho vlastní CI ještě není doložena.
