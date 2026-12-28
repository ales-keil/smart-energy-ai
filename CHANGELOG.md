# Historie verzí – Smart Energy AI

## 1.4.11 — 28. 12. 2026

- V historii upozornění a diagnostických exportech je vidět vypršení čekání na FAST. Při regulaci Grid lze rozlišit nesoulad registrů Deye a chybějící potvrzení změny limitů.

- Karta Předehřev auta připraví Zappi na FAST i při plném autě. V zimě chrání domácí baterii, v létě umožní využít energii nad rezervou. Klimatizaci zapni v aplikaci Mercedes. FAST může auto také nabíjet. Po použití předehřev vypni, řízení převezme aktuální plán. Po restartu zůstane uložená pouze sezóna.

- Diagnostika ukládá důvody STOP, potvrzení FAST i skutečný odběr auta, změny proudů a výkonů Deye a dopad přepočtu na probíhající akci. V prohlížeči logů je historie upozornění. Soukromý ZIP zachová očištěné podrobnosti chyb, veřejný report používá technické kódy.

- Nastavení obsahuje limit odběru ze sítě (18 000 W) a strop baterie při omezeném souběhu (5 000 W). Regulace se spustí až po překročení naměřeného odběru. Upraví nabíjení baterie, ponechá řízení auta beze změny a po stabilizaci postupně vrátí výkon. Před použitím ověřte limity podle své přípojky.

- Deye zachová použitelné časy a nastaví cílové SOC jen v nabíjecích programech. Ověří všechny programy před povolením Grid a potvrdí obnovu i po restartu. Volitelný maximální proud měniče omezuje výkon podle aktuálního napětí.

- Auto a domácí baterie mají samostatný konec nabíjení. Při dosažení cíle auta pokračuje platný program baterie. Po dokončení baterie může auto zůstat ve FAST. Při předání zůstává zachovaná původní záloha registrů.
- V NT se Low SOC 99 % vztahuje i na Auto FVE. Při potvrzeném vybíjení do auta se zastaví požadavek auta. Samotné vybíjení pro dům tento zásah nespustí.

- Zappi rozlišuje potvrzení FAST a skutečný odběr auta. Při trvajícím požadavku zůstává FAST i po 180 sekundách bez odběru. Před opakováním povelu řadič znovu kontroluje režim. Privátní diagnostika zaznamenává důvody STOP a hodnoty ze Zappi.

## 1.4.10 — 21. 12. 2026

- Baterie AI před spuštěním Grid vyžaduje nový odečet všech šesti časů Deye. Po spuštění znovu ověří, že časy zůstaly nastavené.
- Při potvrzeném návratu časů na původní hodnoty v NT proběhne bezpečné vypnutí a obnova. Opakování použije aktuální plán, oddělené zápisy a kontrolu po 75 sekundách.
- Nejvýše dvě opakování během NT, poté upozornění s názvy registrů. Kontrola příkonu, limity souběhu a ochrany při jiné změně zůstávají.

## 1.4.9 — 21. 12. 2026

- Při souběhu s autem se vedle šesti programů do 3 000 W omezuje i nabíjecí proud ze sítě podle napětí, BMS a kroku registru. Nižší původní limit zůstává.
- Po dobití auta se ověří STOP, obnoví uložený proud a znovu vyhodnotí právě platný plán. Bez platného registru A má přednost samotné auto.
- Diagnostika zaznamenává původní, požadované a odečtené hodnoty i potvrzení příkonu baterie čerstvým měřením.

## 1.4.8 — 21. 12. 2026

- Zapnuto umožňuje změny parametrů a napojení mimo dotčenou akci. Průvodce při konfliktu zachová výběr. Upřesněny popisky auta a diagnostika bojlerů.
- Deye při nabíjení dostává Low SOC a všech šest programových SOC 99 %. Cíl a čas zůstávají v plánu. Panel ukáže rozdíl po registrech, bezpečné možnosti opravy a respektuje doložené zaokrouhlování časů.
- Společné ovládání přidává jednorázový ohřev B1 a B2 nebo cirkulaci. Historie vynechá prodej pod 100 W. Graf SOC zobrazuje nízký tarif a hodnoty pod kurzorem.

Ukončení nabíjení auta už nečeká další tři minuty po potvrzeném STOP. Chybějící údaje o příkonu nebo zásuvce blokují závislou obnovu bez opakování potvrzeného povelu. Pokud při ukončení souběhu zůstává stejné zadání i nastavení Deye, nabíjení baterie může pokračovat bez zápisů.

Při souběhu zůstává limit 3 kW a kontrola skutečného příkonu. Rekonstrukce nočního incidentu 1.4.7 potvrdila, že bezpečné zaokrouhlení časů již samo o sobě nezastaví nabíjení. Fyzické ověření zůstává otevřené.

## 1.4.7 — 20. 12. 2026

Přímá editace napojení, až 15 modulů, přehled auta, stavová tlačítka a přetahování uzlů. Historie ukazuje spot a měřené činnosti. Oddělené SOC v detailu. Tři režimy bojlerů a volba druhé spirály.

Po změně režimu se rovnou aktualizuje časová osa. [Návod pro 1.4.7](docs/vyvoj/NAVOD_NAPOJENI.md) popisuje změny napojení za provozu, nastavení předpovědi výroby a ohřev vody.

## 1.4.6 — 20. 12. 2026

- Při výpadku HDO přijde zpráva na nastavený telefon i bez aktivního úkonu a ve STOP. Stejná zpráva se po restartu neopakuje. Chybějící rozvrh se rozlišuje od ztráty aktuálního tarifu.
- Úkony závislé na HDO počkají a po návratu dat se znovu vyhodnotí. Ruční časové nabíjení pokračuje i ve VT nebo bez HDO. Chyba jednotlivého úkonu sama nevypne celé řízení.
- Zappi má až tři pokusy po 180 sekundách na potvrzení režimu. Při ručním prodeji lze nastavit Low SOC nezávisle na koncovém SOC.

## 1.4.5 — 20. 12. 2026

**NT blok 06 – samostatné dokončení a regrese**

- Odstraněna překážka zapnutí způsobená starými pomocníky a druhé rozhodnutí historického řadiče. Aktivní rozhodnutí provádí pouze vlastní koordinátor. Zachováno ověření měření, BMS, registrů a obnovy.
- Odstraněny starý konfigurační profil, formulář, publikační workflow a názvy režimu simulace v aktuálním panelu. Historické formáty se pouze načtou; stabilní identita integrace a data zůstávají.
- Přímý upgrade z 1.4.4 zahrnut do HA CI. Standardní verze 1.4.5, bez meziverze.

**20. 12. 2026 – [NT blok 05, úplná veřejná diagnostika](docs/vyvoj/PLAN_STABILIZACE_NT_20261219.md)**

- Celých dostupných posledních 24 h bez stropu 2 MB nebo počtu záznamů; bezpečná projekce příkazů Deye, registrů, měření, plánů a variant. Manifest v2 s reálným pokrytím a kontrolními součty.
- Přenos po částech se závěrečným atomickým zveřejněním; stav uvádí počet logů, vzorků a přepočtů. Bez změny soukromého ZIP, verbosity, řízení či konfigurace.


**20. 12. 2026 – [produkční řízení, NT blok 04](docs/vyvoj/PLAN_STABILIZACE_NT_20261219.md)**

- Pouze Zapnout / STOP, bez potvrzení již vyřešené chyby a bez starého simulovaného či párového řadiče.
- Po restartu zachování poslední volby Zapnuto/STOP; automatické navázání po obnově a dostupnosti vstupů; zachování vlastních plánů, nastavení, historie a obnovy. Nové diagnostické záznamy již neporovnávají staré řízení.
- Odstranění neaktuálních srovnávacích entit a popisů z aktuální konfigurace.

**20. 12. 2026 – [souběh režimů, NT blok 03](docs/vyvoj/PLAN_STABILIZACE_NT_20261219.md)**

- Domácnost NT drží Low SOC 99 % a může současně provádět schválené nabíjení. Pro kontrolu cíle se používá původní rezerva, která se obnoví po skončení posledního vlastníka.
- Ruční prodej vyhrazuje řízení až při skutečném požadavku. Souběh auta zůstává omezen na 3 kW. Opravena předčasná obnova při krátkém zbývajícím okně a minutu zaokrouhleném odpočtu. Fyzický časovač Deye nepřesáhne společný konec.
- Nové kontroly souběhu, ručního prodeje, FVE, výpadku HDO a STOP bez změny UI a konfigurace.

**20. 12. 2026 – [oprava nabíjení NT](docs/vyvoj/PLAN_STABILIZACE_NT_20261219.md)**

- Schválené samostatné AI nabíjení pokračuje při výpadku HDO rozvrhu podle platných aktuálních NT senzorů. Samostatné nabíjení doběhne až k hranici časovače, pokud stále platí podmínky. Žádná nová konfigurace.
- Převzetí Deye s vypnutým Week či exportem, ověření připravených registrů těsně před Grid, potvrzení skutečného výkonu novým měřením a přesnější důvody ukončení. Obnova původních hodnot a fyzické limity zachovány.

**20. 12. 2026 – [kontrola NT](docs/vyvoj/PLAN_STABILIZACE_NT_20261219.md)**

- Výpadek aktuální výkupní ceny po schválení běžného nabíjení AI v NT sám o sobě nezastaví nabíjení. Vlastní plán a prodej si zachovávají kontrolu ceny. Ověření časovače a obnovy všech šesti programů proběhlo bez fyzického měniče.

**19. 12. 2026 • REQ-PROD-20261219** podle [upřesnění vlastníka](https://github.com/ales-keil/smart-energy-ai/issues/15).

- Konec nabíjení se zaokrouhluje dolů na minutu podle časovače Deye. Kolísání sekund odpočtu NT už nepřeruší stejný interval. Při drobném poklesu limitu výkonu se další pokus ve stejném okně spustí s rezervou. Diagnostika uvádí důvod ukončení.
- Příprava nabíjení pokračuje po potvrzení příslušného registru Deye. Stav ukazuje očekávanou hodnotu. Záloha aktivní transakce se nezobrazuje jako neúspěšná obnova.
- Zapnout jedním kliknutím spustí výpočet a kontrolu vstupů. STOP má přednost. Po restartu zůstává STOP a případná obnova zařízení. Staré návrhy se neaktivují.
- Potvrzení nabíjení vyžaduje měřený příkon baterie nad 100 W. Do té doby panel hlásí čekání. Při překročení stávajícího limitu pěti minut se uloží událost s výkony baterie a sítě.
- Auto NT, Domácnost NT a ruční řízení baterie zůstávají v integraci. Vypnutý samostatný přepínač Auto NT není potřeba. Domácnost NT může mít přednost před nabíjením.
- Interní doména a čtení starších záznamů zůstávají kvůli aktualizacím. Ověřit přechod z 1.4.4 a fyzické chování Deye a Zappi před vydáním. Lokální testy používají náhradu zařízení.

## 1.4.4 — 2026-12-18
- REQ-144-06. Diagnostika uvádí poslední úspěch a pokus, příští termín, důvod odkladu, ID a rozsah uloženého plánu i chráněné období. Veřejný report rozlišuje čekání na ceny a HDO i po pozdějším úspěchu.
- REQ-144-05. V základním nastavení je čas přepočtu, limity, ceny, cíl a výstrahy. Rozšířené volby lze rozbalit. Přepnutí do AI zachová manuální strategie.
- REQ-144-04. Jeden ovladač každého režimu v Automatizacích, společné limity instalace a provozu a jeden číselný editor nastavené TUV.
- REQ-144-03. Uložené intervaly, odhad SOC a skutečná měření v grafech. Při STOP zůstává plán viditelný jako neaktivní.
- REQ-144-02. Denní přepočet ponechá vlastní plán včetně pauz a doplní volný den. Schválený podmíněný zítřek AI se ověří podle skutečného stavu baterie i při vypnutém doplňování.
- REQ-144-01. Denní přepočet zbývajícího dne a zítřka v nastaveném čase, opakování po 5 minutách při neúplných datech, trvalé čekání a obnova potvrzeného plánu SIM. Restart LIVE zůstává v STOP.
- REQ-GITHUB-DIAG-20261218: ruční veřejný technický report za posledních 24 hodin z diagnostiky do samostatné větve `diagnostics`; pouze po potvrzení, lokální token, původní privátní ZIP beze změny. [Návod a akceptace](docs/vyvoj/REQ_GITHUB_DIAGNOSTIKA_20261218.md).

## 1.4.3 — 2026-12-12
- Vlastník schválil standardní vydání osmi bloků oprav po 1.4.2. Bez dalších funkčních změn při číslování.
- Bezpečný STOP, unikátní varianty a přesné uložení, vlastní plán a živé výkonové limity, dashboard s černým EQV, identita domácí statistiky, předpověď FVE, konzistentní diagnostický export.
- [Závěrečný audit](docs/vyvoj/FIX_143_BLOK_08_FINALNI_AUDIT.md): 572 testů / 536 OK / 36 skipped / 0 chyb, Core včetně přímého upgradu z vydané 1.4.2 na 2026.11.0, 2026.12.0 a 2026.12.2, storage/load a Hassfest OK. Katalog licence/topics; fyzický LIVE, externí síť a provozní replay neověřeny. Publikaci ověřit na Releases/latest po CI přesného main SHA.

## 1.4.2 — 2026-12-11
- Vlastník schválil vydání sedmi implementovaných bloků bez dalších funkčních oprav. Full 547/511 OK/36 skipped/0 chyb, Core, storage, load a Hassfest success na 5f933d6; katalog HACS licence/topics. Nálezy z [auditu](docs/vyvoj/HLUBKOVY_AUDIT_1_4_2.md) zůstávají odloženy; STOP může mít prodlevu, fyzický LIVE neověřen.
- REQ-141-03, blok 07: nativní Forecast.Solar a volitelný Open-Meteo, potvrzená lokalita a parametry jedné roviny, kalibrace a fallback ve stávající predikci AI, zobrazení v existujících kartách. [Záznam](docs/vyvoj/REQ_141_BLOK_07_POCASI_FVE.md), full 547/511/36/0 po posledním doplnění; síťová/fyzická akceptace otevřené.
- FIX-141-07, blok 06: očekávaná AC energie z vybrané DP trajektorie a denní bilance odděleně od ochranného nákupního stropu. [Záznam](docs/vyvoj/FIX_141_BLOK_06_EKONOMIKA.md).
- REQ-141-08, blok 05: vlastní časový návrh, vyhodnocení a výslovné potvrzení SIM/LIVE, zachování časů a živé bezpečnostní limity. [Záznam](docs/vyvoj/REQ_141_BLOK_05_VLASTNI_PLAN.md).
- FIX-141-02/06, blok 04: skutečný rozsah dnů, dvě metody hledání, současné grafy a bilance. [Záznam](docs/vyvoj/FIX_141_BLOK_04_VARIANTY.md).
- FIX-141-04, blok 03: stabilní grafové souhrny, zachování scrollu a přímý výběr i v dialogu variant; [záznam](docs/vyvoj/FIX_141_BLOK_03_SCROLL.md).
- FIX-141-05, blok 02: přesně schválená kompaktní statistika, domácí AC/DC FIFO evidence mimo obchodní ledger, trvalé pořadí sloupců a nápověda; [záznam](docs/vyvoj/FIX_141_BLOK_02_STATISTIKA.md).
- FIX-141-01, blok 01: detailnější lokální miniatura EQV, neonové kruhy, mobilní rozložení a testy výběru ikony; stav akceptace viz [záznam](docs/vyvoj/FIX_141_BLOK_01_ZIVA_MERENI.md). Bez dalších změn řadiče.

## 1.4.1 — 2026-12-09
- Baterie AI Vypnuto / Manuál / AI; skutečné varianty plánu i s neúplnou ekonomikou, měkká preference nabíjení.
- Číselné rozložení karet, samostatné napojení a read-only test, čtyři úrovně diagnostiky.
- Jednotná energetická statistika, neonové živé toky, spot Dnes/Zítra s NT, přímý výběr, skutečná historie s jedním grafem.
- Závěrečná technická akceptace 10/10 bloků a 11 FIX: SHA 36f8936, 515 testů (479 OK, 36 skipped, 0 chyb), přímé upgrady 1.3.0/1.3.10/1.4.0 na obou Core, PC/mobil a čitelnost tabulek ověřeny, fyzický LIVE a Marketplace UI/download neověřeny, katalog licence/topics. [Doklad](docs/vyvoj/FIX_140_BLOK_10_FINAL.md). Vlastník výslovně schválil standardní vydání bez dalších oprav; A01–A06 a dlouhodobý replay odloženy. [Hloubkový audit](docs/vyvoj/HLUBKOVY_AUDIT_PO_BLOKU_10.md). Auditovaný HEAD e360ba4: full/Core/storage/load/Hassfest úspěšné; katalog licence/topics. Vydání ověřit v Releases/latest.

## 1.4.0 — 2026-12-09
- Nové nastavení, adaptivní autonomie, exportní limit 4,6 kW, optimalizace prodeje, maximální nabíjení, noční statistiky, šetrnost a týdenní SOC.
- Ruční simulační varianty, výběr přesného plánu a učení preferencí.
- Volitelný dvoubojlerový modul B1 + cirkulace B2, čtyři režimy, individuální kritický NT, samostatné učení. Druhá nezávislá spirála odložena.
- Přímý upgrade z 1.3.0 i 1.3.10, zachování dat a nastavení. 464 testů (428 OK, 36 skipped) na funkčním SHA; opakovaná CI pro číslovací commit a main před publikací. Fyzický LIVE neověřen. [Audit](docs/vyvoj/N14_24_FINAL_AUDIT.md).
- Vlastník schválil standardní Latest release. Publikaci ověřit v GitHub Releases; žádné prerelease ani meziverze.

### Vývojové záznamy 1.4 (historické)
- N14-14: společný dialog ručního přepočtu, jeden graf Dnes/Zítra, karty a auditní přegenerování; uložení teprve N14-15.
- N14-13: omezené ruční generování variant s auditní sadou, deduplikací, zrušením a společnou metrikou; bez aktivace.
- N14-05: strop nových exportních povelů 4600 W a trvalé upozornění na skutečné překročení, konfigurace zachována.
- N14-04 korekce: automatické učení tolerance, ruční fallback v pokročilém, audit dopadu a upozornění na nevyřešenou potřebu přepočtu.
- N14-02: aditivní prezentační metadata pro rozdělení všech 66 parametrů; zachovány původní klíče, validace a revize. CI success (s katalogovou výhradou).
- N14-03: skupiny základní/pokročilé/AI, významové posuvníky původních voleb a společný OFF/HH:MM. CI success (s katalogovou výhradou).
- N14-04: strop samostatnosti AI, opt-in adaptivní SOC tolerance, předvolby a přesný práh; kompatibilita starších revizí a záloh. Funkční SHA 06bfb94: 368 testů, 332 OK, 36 skipped; storage/load/Core/hassfest success, katalog license/topics failure. Blok 01 technicky uzavřen s výhradami.


## 1.3.10 — 2026-12-08 (stabilizace, blok 10, technicky přijatý nevydaný kandidát)

- 2026-12-08 — finální funkční commit 3aca2d3e30d6352578f416a9e50635eaf9558346, úplná CI 48081570944 success (354 celkem, 318 OK, 36 skipped, 0 chyb, bez SQLite ResourceWarning). Storage 48081570520 132/132, Core 48081570393 oba success, load 48081570506 success, Hassfest 48081570382 success, veřejný katalog 8/10 (failure pouze licence/topics; rozhodnutí vlastníka zachováno). Všechny technické brány kandidáta pro SIM splněny; 30/30 implementováno a technicky přijato s výhradami. Fyzické LIVE, skutečný Marketplace UI, soukromé regresní podklady a výhrady v dokladu 30 zůstávají. Žádné vydání ani merge; samostatný souhlas a kontrola přesného main SHA před SIM release. Tento následný commit mění pouze dokumentaci a její SHA256, jeho vlastní CI ještě není doložena.

- Audit 28: ochrana před ztrátou/nahrazením aktivní SQLite, kompatibilní limit 64 MiB kanonického modelu, uzavírání spojení, konsolidace referenční matice.
- Validace 29: reálná syntetická storage zátěž 135,3 MiB SQLite, 32 000 logů, 64+64 revizí, 1000 plánů, konzistentní backup při 50 souběžných zápisech; plná CI bez SQLite ResourceWarning. Oba skutečné HA Core, Hassfest; katalog 8/10 (license/topics).
- Finální kontrola 30: částečná diagnostika při poškozeném zlib payloadu, sjednocení verze a pouze ruční vydání s povinnou technickou akceptací. 29 d827c81: storage 48080195850 (131/131), full 48080196375 (353/317 OK/36 skipped/0 chyb, bez SQLite ResourceWarning), oba skutečné HA Core 48080195868, load 48080195858 success; Hassfest success v 48080196108, katalog failure pouze license/topics. Opakovaná zátěž: DB 141922304 B, raw 135641856 B, packed 78947294 B, 32000 logů, 64+64 revizí, 1000 plánů, 50 souběžných zápisů, backup 18.472 s, export 24.135 s, extract 2.56 s, integrity 1.345 s, filtered 0.009 s, bounded 3.001 s/4433 řádků, report 0.106 s, 50 zápisů 0.040 s, restart 0.007 s. Úsek technicky přijat s fyzickými a katalogovými výhradami. Finální funkční SHA 3aca2d3e30d6352578f416a9e50635eaf9558346: storage 48081570520 success (132/132, test_damaged_compressed_log_still_exports_valid_evidence OK, SHA256 OK); Core 48081570393 oba success (2026.11.0/2026.12.0, skutečný v1.3.0 -> 1.3.10, 117 entit, 41 importovaných událostí, ověřená záloha, model/mapování/historie zachovány, restart bez duplicit); load 48081570506 success (141922304 B DB, 32000 -> 32050 logů, 64+64 revizí, 1000 plánů, raw 135641856 B, packed 78947294 B, backup 14.248 s, ZIP logů 15.393 s, extract 1.853 s, integrity 1.057 s, filtered 0.008 s, bounded 3.001 s/7146 řádků, report 0.105 s, writer 0.045 s, restart 0.008 s); Hassfest success v 48081570382, katalog 8/10 (failure pouze license/topics), plná CI 48081570944 success (354 celkem, 318 OK, 36 skipped, 0 chyb, bez SQLite ResourceWarning). 30/30 implementováno a technicky přijato s výhradami. Žádné vydání ani merge. Fyzický LIVE a skutečný Marketplace UI upgrade neověřeny; release nevytvořen.


## 1.3.9 — 2026-12-08 (stabilizace, blok 09, vývojová větev)

- Konzistentní online SQLite backup, ID revize modelu a konfigurace, audit ze stejného WAL snapshotu; SHA256 všech položek ZIP, prostorová rezerva a samostatná ověřená modelová záloha.
- Aktivní restore a rollback vrací konfiguraci a model novými revizemi, zachovává novější měření a historii, archivuje FIFO evidenci při nepozorované mezeře, nepřehrává fyzický journal. Ověření checkpointu/auditu před odstraněním markeru, vadný marker neblokuje přístup k nezávislé fyzické recovery.
- Skutečný publikovaný v1.3.0 -> aktuální kód na obou HA Core 2026.11.0/2026.12.0, 117 entit, zachování vlastních dat a ověřené zálohy, opakovaný restart bez reimportu; nové fault testy. Funkční commit b1483de: storage 48073696301 (128/128), full 48073696016 (351/315 OK/36 skipped), Core 48073696378 oba success. Číslovací commit 3515b8e: storage 48074845254, full 48074845204, oba skutečné Core 48074845623 success včetně přímého upgrade na 1.3.9. Žádný release. Fyzické zařízení a skutečný Marketplace UI upgrade neověřeny.


## 1.3.8 — 2026-12-08 (stabilizace, blok 08, vývojová větev)

- Samostatný ZIP logů 24 h/7/30 dní/vše, filtry, nouzový částečný export, kontrolní součty; ruční mazání pouze diagnostiky. Úplný diagnostický ZIP zachován.
- Skutečné velikosti DB, WAL, SHM, archivů, exportů a modelu, volné místo, komprese a počty, kontrola integrity, denní historie a graf 7/30/365; odhad růstu až z dostatku měření.
- Historie revizí a přepočtů, jména, diff, výběr skupin, náhled a CAS potvrzení, STOP-only restore bez obnovy fyzické transakce. Změněné mapování zvlášť přes nativní HA reload; přepočet pouze nezávazný kandidát.
- Funkční commit a47f35c: storage 48065064672, full 48065064459 (336/300 OK/36 skipped), oba HA Core 48065064492 success. Číslovací commit navíc kontroluje skutečný SQLite model, omezuje i nevyhovující řádky při hledání a testuje restore přes řadič a mobilní log UI. Kontrolní Nezveřejněno.

## 1.3.7 — 2026-12-08 (stabilizace, blok 07, vývojová větev)

- Učení DC kapacity ze skutečných SOC a výkonu, validace BMS, teplot a reportů, přírůstková AC/DC účinnost z fyzicky potvrzených LIVE úseků, min. 5 kWh v každém směru.
- Read-only Recorder, nezávislé fyzické vzorky FVE/domu, skutečné pokrytí, DST, archivace zdrojů, denní profily a trend. Samostatné chyby FVE a spotřeby, walk-forward backtest bez budoucích dat.
- Měřené odchylky AC a SOC, pasivní pětiminutový test, týdenní 95 %, noční fáze, společná adaptivita a opt-in notifikace. SIM bez fyzických příkazů. Naučené hodnoty, zdroje, kvalita a chyby v UI.
- Funkční commit 37b11b4: storage 48057458801, full 48057458697 (322/286 OK/36 skipped), oba HA Core 48057458857 success. Číslovací commit navíc zobrazuje čerstvost odchylky, doplněny testy skutečně ziskového scénáře a expirace. Kontrolní Nezveřejněno.

## 1.3.6 — 2026-12-08 (stabilizace, blok 06, vývojová větev)

- Ekonomický solver porovnán se skutečným referenčním 2.6.4; prodej přes půlnoc oceňuje schválené čtvrthodiny, minimum bez předčasného zaokrouhlení, neplatná účinnost/SOC/kapacita neplánují.
- Skutečné AC/DC účetnictví: uchování všech dnů, nové reporty, FIFO bez slučování rozdílných nákladů, mezery po kalendářních dnech, oddělené neoceněné toky a známé náklady bez alokace. Nejde o fakturační odečet.
- Denní a celkové finance, známé subtotály vs neznámé ceny, odhady původního/posledního plánu podle zdroje, kalendářní cashflow vs obchodní podmínka a FIFO marže. Dnes/zítra explicitní i bez plánu. Žádné zpětné účtování historických toků novými sazbami, ani import YAML.
- Funkční commit 599e708: storage 48050448339, plná CI 48050448282 (299/263 OK/36 skipped), oba HA Core 48050448259 success. Číslovací commit s drobnou prezentační úpravou čeká na CI. Nezveřejněno.

## 1.3.5 — 2026-12-08 (stabilizace, blok 05, vývojová větev)

- Celodenní grafy dnes/zítra z kalendářní historie, společné ceny Kč/MWh, oddělené měření a plány. Sanitizovaná inventura původního UI.
- Nastavitelné rozložení 4 pohledů, samostatné PC/mobil profily, změna šířky, pořadí, viditelnost a reset, uložení do revizí SQLite. STOP a kritické kontroly nelze skrýt. Profil společný pro administrátory instalace, nikoli uživatelské účty.
- Nastavení: posuvník a přesný vstup, nápověda, trvalá karta Konfigurace napojení s read-only validací živých zdrojů a odkazem na HA OptionsFlow. Nemění bezpečnostní meze.
- Funkční commit 508c251: storage 48046755552, plná CI 48046755583 (281/245 OK/36 skipped), oba HA Core 48046755788 success. Číslovací commit a test úplnosti čekají na CI. Nezveřejněno.

## 1.3.4 — 2026-12-08 (stabilizace, blok 04, vývojová větev)

- Kalendářní plán dnes/zítra, bezpečná extenze, vlastní časová osa a denní historie; audit přepočtů, deduplikace a replay. Úseky 10–12 technicky přijaty, finální CI 48036200765/48036200605/48036200642 success. Číslo sjednoceno následně s blokem 05; samostatný release nebyl vydán.

## 1.3.3 — 2026-12-08 (stabilizace, blok 03, vývojová větev)

- Revidované priority a bezpečné vlastnictví Deye/Zappi, ochrana souběhu a recovery, fault audit/watchdog a konzervativní limity. Dodaný přesný archiv 2.6.4 porovnán, záměrné rozdíly doloženy. Finální CI e6283cc 48040443149/48040443257/48040443309 success; zdrojová výhrada uzavřena c6b5f43. Samostatný release nebyl vydán.

## 1.3.2 — 2026-12-08 (stabilizace, blok 02, vývojová větev)

- Společný deterministický rámec rozhodování, nativní stavový automat, bezpečnostní brány a obnova pro SIM a LIVE; SIM efektový adaptér bez HA services a bez fyzického recovery souboru. Hypotetické registry pouze na oddělené kopii, skutečné měření a čas reportu se nemění.
- Stejný počáteční plán, adaptivní přepočet a ruční požadavek s bezpečným odložením. Kandidát z měření je odlišen od aktivního plánu. SIM zobrazuje i blokace výhradního vlastnictví; při konkurenci zůstává nezávazný kandidát, ne hypotetický povel.
- Testy parity sedmi režimů, bez fyzických zápisů ze SIM; shoda při totožných vstupních datech/stavu, nikoli garance shodného fyzického účinku. Funkční commit a9635dd prošel cílenými testy, kompletní CI (233 testů, 197 OK, 36 přeskočeno) a HA Core 2026.11.0 / 2026.12.0. Číslování 1.3.2 vyžaduje kontrolní rerun; nepublikováno.

## 1.3.1 — 2026-12-08 (stabilizace, blok 01, vývojová větev)

- Jedna SQLite databáze s komprimovanými deduplikovanými payloady, revizemi konfigurace a modelu, automatický záznam změn mapování HA a parametrů. Fyzický recovery checkpoint zůstává samostatný.
- Jednorázový převod vlastních dat 1.3.0, ověřená záloha, transakční marker a ochrana před tichým vytvořením ztracené databáze. Žádný import YAML 2.6.4.
- Databázové logy s nouzovou souborovou cestou, export a explicitní mazání; úplná obnova provozních tabulek ponechá nové revize a audit. Rozhraní pro selektivní obnovu revizí je zatím interní, UI v úseku 24.
- Funkční commit 7fa1797 prošel 25 cílenými testy, kompletní CI (223 testů, 187 OK, 36 přeskočeno) a HA Core 2026.11.0 / 2026.12.0. Číslování 1.3.1 vyžaduje kontrolní rerun; nepublikováno.

## 1.3.0 — 2026-12-07 (blok 11/11, testovací kandidát)

- Ochrana vadného pending bez recovery snapshotu, zachování originálního žurnálu, STOP při chybě auditu před novým fyzickým povelem; obnovovací cesta zachována.
- Zachování vlastní staré recovery konfigurace do dokončení obnovy, zákaz unload/změny mapování během zálohy.
- Doplněna metadata Marketplace, Hassfest a katalogová validace, skutečný HA Core smoke 2026.11.0/2026.12.0 včetně přímého upgradu vlastních schémat. CI zatím neověřeno.
- Závěrečný audit vůči referenční dokumentaci 2.6.4 a akceptační scénáře. Bez nových funkcí, bez vydání do potvrzení výsledků. Skutečné Deye/Zappi, telefon a instalace z Marketplace neověřeny.

## 1.2.9 — 2026-12-07 (blok 10/11, vývojová verze)

- Úplná a AI záloha bez centrálního STOP, včetně LIVE. SQLite snapshot a kopie modelu pod zámkem dat, následná komprese mimo zámek řadiče i zámek dat. STOP zůstává dostupný. Unikátní ZIP, SHA256, kontrola integrity a privátní oprávnění.
- Úplná obnova v SIM/STOP, model restore/reset bez aktivní transakce i v LIVE. Zálohy nemění režim ani fyzické příkazy; obnovený model přímo nenahrazuje schválený LIVE plán.
- Rollback při přerušení obnovy, blokace nedokončené obnovy, zachování kumulativních logů a fyzického recovery žurnálu. Diagnostika umožňuje správu záloh i bez prvního měření.
- Přidány regrese záloh za LIVE, STOP během zálohy, konzistence snapshotu, SIM obnova a UI. CI 47938807794 úspěšné (196 testů, 160 prošlo, 36 přeskočeno). Reálné HA a HW čekají.

## 1.2.8 — 2026-12-07 (blok 09/11, vývojová verze)

- Automatický adaptivní přepočet při změně budoucích cen, HDO, SOC, spotřeby, FVE a BMS; kontrola 30 s, odstup pokusů dle existujícího intervalu, samostatný přepínač.
- Ruční přepočet schváleného LIVE v panelu a nativním tlačítkem; uložený požadavek čeká na dokončení aktivní transakce, opakované pokusy 5 min, expirace 1 h. Zachování horizontu a aktivní pojistky. Po výpočtu opakovaná kontrola měření, bezpečnosti a atomická persistence plánu. Žádné samovolné spuštění LIVE.
- Učení z fyzických reportů, ochrana před duplikovanými/budoucími vzorky kapacity a chybnými jednotkami. Bilance pouze potvrzeného LIVE toku, dnešní průběžné výsledky, známé a neznámé náklady odděleny, pokrytí a mezery po obdobích. Telefonní oznámení po potvrzeném ukončení ručního prodeje.
- Nové regrese; CI 47936110379 úspěšné (192 testů, 156 prošlo, 36 přeskočeno). Reálné HA, HW, telefonní notifikace a Marketplace nejsou ověřeny.

## 1.2.7 — 2026-12-07 (blok 08/11, vývojová verze)

- Obousměrný přechod auto ↔ baterie přes bezpečnou obnovu a novou transakci; potvrzení všech šesti výkonových registrů před Grid, měřený DC limit nejvýše 3 kW a nižší schválený/BMS limit, 30 s souvislého potvrzení a nový report před FAST. Při souběhu se nejprve vypíná Grid; pak se čeká na potvrzený STOP. Bez garance okamžitého hardwarového/AC limitu.
- Domácnost NT: nejbližší potvrzený konec okna minus 5 min. Převzetí původního snapshotu Low SOC mezi domácností a autem bez mezilehlého obnovení při pokračující ochraně, s atomickým uložením. Výhradní prodej má přednost.
- Ruční prodej: aktuální čtvrthodina pro cenovou podmínku, ukončovací západka a reset při změně povolení, zachování bezpečného exportního rozsahu; ruční nabíjení vyžaduje ověřený BMS max limit a SOC.
- Regrese obou směrů souběhu, hranice 3000 W, mezera v pozorování, předání domácnosti a ukončení prodeje. Opakované CI bloku 08 47934784476 úspěšné, reálné HA a HW stále neověřeny.

## 1.2.6 — 2026-12-07 (blok 07/11, vývojová verze)

- Auto NT: nejbližší potvrzený konec okna, předstih STOP, omezení restartu podle skutečně zbývajícího NT; odpojení pro reset hystereze musí mít nový report.
- Auto FVE: zachováno řízení FAST podle SOC rezervy; startovací hystereze platí až do skutečného FAST. Plné auto a ukončené nabíjení nejsou nový požadavek startu.
- Nový FAST v NT/FVE/Grid: čerstvé fyzické měření, stejný režim a nepřerušené potvrzení bezpečné přípravy. Skutečný tok je zvlášť potvrzen novým měřením výkonu. Po 300 s bez toku STOP a bezpečná obnova, bez automatického LIVE.
- Obnova: 180 s průběžně ověřovaného STOP a výkonu do 100 W; nové známé reporty konektoru, režimu a výkonu. Neznámý stav či mezera pozorování resetuje časovač; původní Low SOC se neobnovuje před potvrzením. Doplněny diagnostické události a regresní testy.
- CI 47932523244 úspěšné (181 testů, 145 prošlo, 36 přeskočeno). Reálné zařízení a Marketplace zatím neověřeny; souběhy Deye a domácnost jsou blok 08.

## 1.2.5 — 2026-12-07 (blok 06/11, vývojová verze)

- Sedm samostatných karet režimů s přepínačem, stavem, informacemi pouze ke čtení a přechodem do konkrétního nastavení. Zachovány všechny čtyři panely a společná STOP tlačítka. Responzivní rozložení.
- Samostatné ukládání parametrů jednotlivých režimů; jen změněné hodnoty, zachování ostatních rozpracovaných změn, explicitní zrušení změn, kontrola potvrzeného readbacku. Prázdné číselné pole nelze uložit jako nulu.
- Nastavení dostupné při chybějícím měření, pokud běží řadič. Nativní entity používají stejnou validaci jako panel a dostávají oznámení o změně nezávisle na novém měření. Bez změny unique_id a fyzických řídicích algoritmů.
- Regrese samostatných formulářů, zamítnutí, zrušení, mobilního rozložení, vzájemně výlučných režimů auta a konfigurační blokace. CI 47930882729 úspěšné (174 testů, 138 prošlo, 36 přeskočeno). Domácnost NT nemá samostatné nastavitelné parametry; algoritmy 07–09 a zálohy bez STOP 10 zůstávají plánované.

## 1.2.4 — 2026-12-07 (blok 05/11, vývojová verze)

- Kumulativní rotace obou logů, unikátní ZIP exporty, odstraněna automatická retence SQLite při exportu. Export všech logů i při omezeném období měření, manifest nastavení, nouzový export bez DB.
- Podrobné DEBUG vstupy, fyzické registry, změny, výsledky rozhodnutí a cykly řadiče i ve STOP, opakované chyby; redakce běžných tajných klíčů a tokenů v nových kopiích. Nové logy mají omezená oprávnění; export je soukromý.
- Mazání diagnostických souborů po výslovném potvrzení administrátorem v každém režimu; chrání SQLite, model, nastavení, recovery, zálohy a historické archivy. Nové logování pokračuje. Pod 2 GiB varování, pod 512 MiB kritický Self-check. Zápisová chyba nesmí blokovat obnovu zařízení.
- Testy kumulace, redakce, izolovaného mazání a UI; CI 47929365689 úspěšné (173 testů, 137 prošlo, 36 přeskočeno). Skutečné HA a zařízení nejsou ověřeny.

## 1.2.3 — 2026-12-07 (blok 04/11, vývojová verze)

- Úplný Self-check po startu integrace, po startu HA, každých 5 minut a na vyžádání (panel / vlastní tlačítko / admin API). Kontrola zdrojů každých 30 sekund. Samostatná úloha funguje i při neúspěšném měření.
- Kontroly konfigurace a mapování, databáze a schématu, úložiště, modelu, obnovovacího žurnálu, řadiče, registrace komponent, sedmi modulů, plánovače, služeb a podmínek produkce; pouze čtení.
- Přehled závažnosti, důvodu, nápravy a konkrétních blokací produkce; záznam zahájení/dokončení do stávajícího auditu. Nouzová kontrola při selhání inicializace, pokud API běží.
- Kritické interní chyby blokují schválení a nové povely. Aktivní LIVE přejde do STOP, zachová obnovovací žurnál; bezpečná obnova není Self-checkem blokována. Bez automatického návratu do LIVE.
- Testy lifecycle, schématu, periodické kontroly, chybového stavu a obnovy. První CI selhalo v desktop testu (starý přesný text). Opraven kontrakt odpovědi a testy OK/ERROR, blokace LIVE a opětovné kontroly. Ruční Self-check funguje i bez načteného health stavu; zastaralá GET odpověď nepřepisuje ruční výsledek, diagnostika se aktualizuje nezávisle na novém vzorku. Výjimka při kontrole zdrojů blokuje nové fyzické povely do další úspěšné kontroly. Opakované Reálný HA/Marketplace a hardware stále čekají; retence a mazání diagnostiky patří do bloku 05.

## 1.2.2 — 2026-12-07 (blok 03/11, vývojová verze)

- Ruční výběr obecně pojmenovaných fyzických zdrojů s kontrolou typu, jednotek a rozsahů; konzervativní automatické návrhy, odmítnutí duplicitních nezávislých měření a vyloučení vlastních entit z nabídky.
- Uložení pouze změněných mapování a parametrů, výslovné odstranění volitelné vazby, zachování nedostupných mapování a fyzických aliasů. Doplňování chybějících zdrojů po částech.
- Provozní nastavení má po instalaci jediný editační vstup v panelu; počáteční limity odpovídají validátoru. Částečné API změny AI i ostatních automatizací již nepřepisují nezadané hodnoty výchozími. Při změně konfigurace se zneplatní náhled aktivace; nové schválení až po reloadu.
- Přidány regresní testy mapování, validace, persistence a znovunačtení uložených parametrů. CI bloku 02 po opravě starého testu prošlo; CI 1.2.2 zatím neověřeno. Skutečný HA/Marketplace a HW nadále neověřeny.

## 1.2.1 — 2026-12-07 (blok 02/11, vývojová verze)

- Číselné verzování bez RC/dev přípony. Nová instalace v samostatném profilu, bez volby párování a importu z Energie AI 2.x.
- Odstraněn import modelu, parametrů a uzavřených finančních dnů 2.x i ovládání importu v panelu. Historická data Smart Energy AI, konfigurace a vlastní schématové upgrady zachovány.
- Průvodce připouští vytvoření integrace i bez zatím dostupných povinných zdrojů; chybějící zdroje se hlásí a produkční režim je omezen dosavadními kontrolami.
- Existující párové konfigurace se po bezpečném startu normalizují na vlastní profil. Starý neuzavřený či poškozený fyzický obnovovací žurnál se nesmí zahodit; párové spuštění nových povelů přes HA API je zakázáno.
- Regrese nového samostatného profilu, nečtení starého modelu a mock lifecycle. Stav CI zaznamenat po skutečném výsledku. Reálný čistý HA Core/Marketplace a hardware nejsou zatím ověřeny.

## 1.2.0-rc.2 — 2026-12-07 (oprava blokující start HA)

- Interní konstanta `CONFIG_SCHEMA` přejmenována na `CONFIG_SCHEMA_VERSION` v balíčku, migraci a config flow. HA ji již nemůže vyhodnotit jako neplatnou YAML validační funkci. Čísla schémat 2/1, mapování, unique_id, adresáře a řídicí logika beze změny.
- Regresní test skutečného importu balíčku nyní kontroluje HA kontrakt `CONFIG_SCHEMA` před spuštěním. Na RC.1 reprodukuje selhání, na RC.2 prochází. 165 testů: 129 prošlo, 36 přeskočeno, žádné selhání. Fyzický HA dosud neověřen.
- CI: doplněna chybějící testovací závislost PyYAML 6.0.3 (předchozí vzdálený běh 128 úspěšných, 1 chyba importu, 36 přeskočeno). Bez změn runtime závislostí integrace.
- Aktualizujte bez odinstalace a restartujte HA. Ověřte `runtime.jsonl` a režim SIM.

## 1.2.0-rc.1 — 2026-12-07 (etapa 5/5, kandidát pro SIM)

- Zachováno pořadí čtyř desktopových panelů a šířka 1160 px. Samostatné úplné stavové zprávy, oddělené uzavřené statistiky 7 dní/celkem, stav ručního prodeje v nastavení, přehled BMS, učení a předpověď, kvalita finančního pokrytí, fyzické registry pouze ke čtení. Diagnostika, zálohy, logy a export zůstávají na jednom panelu.
- Přepočet a uložení SIM plánu a nezávazný read-only náhled (bez změny schváleného LIVE plánu, SQLite nebo modelu); manuální Self-Check úložiště/zdrojů s auditem. Samostatný STOP baterie vypíná AI a ruční nabíjení, nikoli Auto, Domácnost NT ani samostatný ruční prodej. Párový LIVE pouze STOP/obnova vlastního řadiče. Časová pojistka zůstává povinná v LIVE.
- CI workflow pro kontrolu SHA256, syntaxe, verzí, Python a Chromium regresí; po úspěšné CI na main vytváří neměnný tagovaný prerelease. Skutečné provedení Actions a vytvoření release se musí ověřit na GitHubu, nejde o doložený výsledek místního testu.
- CI: prostředí runneru připnuto na Ubuntu 24.04 kvůli kompatibilitě Playwright 1.57; první běh na Ubuntu 26.04 skončil při instalaci Chromium, ještě před testy.
- 165 testů celkem, 129 prošlo, 36 přeskočeno (chybí historické archivy), 0 selhání. Import skutečného integračního balíčku s mock HA, API preview/recalculate/self-check, izolace náhledu od úložiště a řadiče, browserové testy. Python a Node syntaxe OK. Nejde o potvrzení pixelové nebo úplné funkční shody s 2.6.4 ani fyzického LIVE; viz docs/ETAPA_5_AKCEPTACE.md.

## 1.2.0-dev.9 — 2026-12-07 (etapa 4/5: AI, plánování a ekonomika)

- Čerstvé ceny pro SIM, vlastní režimové rezervace, revalidace adaptivního kandidáta po výpočtu; žádná změna aktivní časové pojistky při nekompatibilním kandidátu. Notifikace obsahují rozdíl plánů a omezení četnosti během nabíjení podle 2.6.4.
- Read-only Recorder dle mapování a historických jednotek, 14 dní; živé učení bez vymýšlení chybějících dat. Bez nakonfigurovaného wallboxu modeluje celkový UPS odběr.
- Oprava duplicitních/zpětných měření FIFO a forecastu, ztráty nákladové báze po mezeře či obrácení toku, staré čtvrthodinové ceny a rozporného HDO; validace auditní části zálohy, kontrola žurnálu před rollbackem.
- Import uzavřených dnů bez překryvu, atomický rollback při neplatném druhém zdroji. 3 shodné referenční scénáře 2.6.4, 161 testů: 125 prošlo / 36 přeskočeno. Podrobnosti a omezení v docs/ETAPA_4_AI.md. Fyzický HA a úplná shoda neověřeny; pouze SIM.

## 1.2.0-dev.8 — 2026-12-07 (etapa 3/5: automatizace a bezpečnost)

- Přísnější potvrzení povelů, trvalá kompenzace nepotvrzeného FAST/Grid při STOP, přednost bezpečné obnovy. Revalidace zpřísněného cíle/výkonu před zápisem a v běhu.
- NT hystereze a potvrzené odpojení 60 s, FVE hystereze podle vlastněné akce, čas ručního prodeje až od převzetí bezpečné transakce.
- Sdílení Low SOC auta NT/Grid s domácností bez zbytečného zastavení; potvrzené předání ochrany domácnosti po STOP auta, původní hodnota zachována.
- 11 cílených regresních scénářů, včetně AI + Auto NT, priority prodeje, alarmu a restartu s kompenzačním povelem. Podrobné srovnání v docs/ETAPA_3_RIZENI.md. Plná shoda a fyzický HA nejsou doloženy; pouze SIM.

- 150 testů: 114 prošlo, 36 přeskočeno, žádný neúspěšný. Python/JS syntaxe OK. Dřívější ResourceWarning testovacích SQLite spojení trvá.

## 1.2.0-dev.7 — 2026-12-07 (etapa 2/5: instalace a migrace)

- HA config-entry schéma 1.1 → 2.1 přes `async_migrate_entry`; privátní atomická záloha původního data/options, idempotentní doplnění výchozích hodnot, zachování uloženého mapování, unique ID a stávajících parametrů. Neznámé schéma se odmítne.
- SQLite user_version 0 → 1: kontrola známých tabulek/sloupců, quick_check, konzistentní SQLite záloha včetně WAL, schéma v transakci. Čistá instalace vytvoří schéma 1 přímo. Historické záznamy, model a fyzický obnovovací žurnál se nepřepisují. Neznámé/poškozené schéma či chyba zálohy nezpůsobí destruktivní opravu.
- Průvodce zachová dosavadní konfiguraci, včetně dočasně nedostupných mapování a notifikační služby. Dnešní ceny povinné; nepoužité volitelné zdroje lze vypnout bez jejich přemapování. Konfigurace blokována i při nepotvrzeném povelu/poškozeném obnovovacím žurnálu.
- Ruční HDO: dva intervaly Od–Do pro pracovní dny a víkend, další intervaly volitelně; validace překryvů a půlnoci zachována. Ruční rozvrh pouze SIM. Registry: filtr domény, jednotek W/% a režimů Zappi. Výběr není ověření fyzického zápisu.
- Provozní log obsahuje začátek, výsledek, původní/cílové schéma, zálohu a chyby migrace. Zdrojová data zůstávají mimo GitHub.
- 139 testů: 103 prošlo, 36 přeskočeno. Soukromá zkouška kopie dodané SQLite: všech sedm tabulek beze změny, 224 vzorků zachováno, model a stav řadiče identické. Skutečný HA Core, plný konfigurační průvodce v HA a kompletní historická matice nejsou ověřeny; pouze SIM. Řízení zařízení beze změny.

## 1.2.0-dev.6 — 2026-12-07 (etapa 1/5: obnova sběru dat)

- Po dokončení startu HA spustit druhé načtení zdrojů; sledovat přechod namapovaných entit z nedostupnosti do dostupnosti a vyžádat refresh bez zápisu do zařízení. Periodické měření 30 s zůstává.
- Rozlišit první uložený vzorek bez SOC (ČEKÁ) od dostupného měření; logovat změny připravenosti i v NORMAL.
- Při běžném ukončení HA zachovat SIM nebo explicitní STOP. LIVE, nedokončená obnova či nepotvrzený povel stále vyžadují bezpečný STOP; žádný automatický start LIVE. Stavový text po restartu odpovídá uloženému STOP.
- Test reálného importu balíčku s náhradou HA API rozšířen o pozdní příchod senzorů a opakovaný restart v SIM. 129 testů: 93 prošlo, 36 přeskočeno. Soukromý replay historického měření s výpadkem a návratem zdrojů prošel samostatně; data nejsou v repozitáři. Skutečný HA zatím neověřen.

## 1.2.0-dev.5 — 2026-12-07 (testovací oprava pro SIM)

- Oprava skutečné kolize importu `datetime` s platformou `datetime.py` v `__init__.py`. Reprodukce na dev.4 vrací `TypeError: isinstance() arg 2 must be a type, a tuple of types, or a union`. Stejný scénář po importu všech šesti platforem na dev.5 projde, včetně GET status/control.
- Samostatný provozní audit od registrace API a startu config entry, nezávislý na SQLite. Identifikátor startu, verze HA/Python, fáze, délky, kontrola zdrojů, dostupnosti a stáří registrů, stav alarmů, model/SQLite/úložiště, cykly měření v DEBUG, chyby s tracebackem, reload/ukončení a příkazy API. Existující log povelů LIVE zachován. Startovací kontroly pouze čtou; nejsou fyzickým testem zařízení.
- `/config/energie_ai_sim_data/runtime.jsonl` + `.1`, `.2` (rotace cca 10 MiB na soubor). DEBUG je výchozí, dříve uložené NORMAL zůstává. Úplný diagnostický ZIP zahrne všechny dostupné provozní logy, i při volbě omezeného období dat. Nouzový `energie_ai_sim_startup_export.zip` bez otevření SQLite, pokud běžný export selže nebo nejsou data. Úplná záloha ukládá provozní logy jako audit, neobnovuje je přes aktuální logy.
- Upozornění HA na chybějící základní mapování pro plánování; Konfigurovat → Doplnit pouze chybějící nastavení, zachová dosavadní konfiguraci. Dočasně nedostupná namapovaná entita není chybějící nastavení. Chybějící vstup blokuje schválení plánu AI; další bezpečnostní podmínky LIVE zachovány. Kontrola není náhradou všech pravidel konkrétního režimu.
- Panel Diagnostika zobrazí stav backendu i bez měření; nové API health. Žádné automatické LIVE, žádné mazání dat. Přímá aktualizace kódu z dev.4/dev.3; úplná matice historických migrací zůstává otevřená.
- 129 testů: 93 prošlo, 36 přeskočeno (chybí historické replay vstupy); skutečný balíček s náhradou HA API v samostatném procesu, dva starty a unload v SIM, serializace po importu platforem, rotace a export, chyba disku, chybějící konfigurace. HA Core a fyzické zařízení nejsou ověřeny; průvodce na skutečném HA vyžaduje ověření. Pouze SIM.

## 1.2.0-dev.4 — 2026-12-07 (testovací kandidát)

- Souběh auta/baterie se společnou obnovovací transakcí, omezením všech šesti výkonů do 3 kW, měřeným potvrzením před FAST a kontrolou v běhu.
- Opt-in adaptivní LIVE přepočty a doplňování podle 2.6.4 s ochranou aktivního okna; vlastní mapování registrů kompatibilního Deye/Zappi; notifikace na mobil.
- Import uzavřených finančních dnů bez překryvu se zálohou; výběr období exportu a NORMAL/DEBUG. Nové ovládání v UI, skutečný LIVE plán, odpočet prodeje, zachovaná desktopová šířka.
- 89 offline testů prošlo, 36 přeskočeno (chybí historické podklady); fyzické HA, Deye a Zappi netestovány. Není doložena úplná 1:1 shoda. Podrobnosti v DEV_1_2_0.md.

## 1.2.0-dev.3 — 2026-12-07 (opravný kandidát pro SIM)

- Verze webové komponenty i URL jsou jedinečné, aby nový panel nekolidoval se starým registrovaným prvkem. Chyby API a čekání na první data jsou zobrazeny, panel umožňuje opakovaný pokus. Backend vrací příčinu neúspěšné inicializace/aktualizace v odpovědi 503, JSON je normalizován. Příčina konkrétního selhání na uživatelově HA dosud neověřena bez systémového logu.
- Vlastní STOP domácích automatizací a odblokování po STOP bez startu. Neobchází potvrzenou obnovu a ochrany LIVE.
- Grafy pro dnes a zítra s časovou a cenovou osou, rozšířená FIFO tabulka, technické statistiky úložiště/modelu/vzorků, výběr úplné zálohy k obnově.
- 78 offline testů prošlo, 36 přeskočeno bez historických archivů, z toho tři browserové scénáře s mock API. Skutečný HA a fyzické zařízení nebyly dostupné.
- Kandidát není 1:1 náhradou 2.6.4: souběh 3 kW, adaptivní aktualizace schváleného plánu, univerzální LIVE mapování a další body v DEV_1_2_0.md nejsou hotové.

## 1.2.0-dev.2 — 2026-12-07 (testovací kandidát)

- Kandidát byl následně zpřístupněn na main pro SIM, řídicí kód beze změny.

- Samostatné režimové moduly a společná brána vlastnictví, bezpečnosti, zápisu a obnovy. Sedm vlastních režimů, SIM všech režimů, experimentální samostatný LIVE se schválením. Rozhodovací modul 2.6.4 je podmínkou startu AI v LIVE.
- Vlastní přepínače, stavové senzory, čísla, datum/čas, STOP povely a ovládání ve čtyřech desktopových panelech; přepínače parametrů bez pomocníků.
- Úplná ZIP záloha provozní SQLite, modelu, logů, retenčních archivů a nastavení; ověřené kontrolní součty, pre-restore záloha a rollback. Žádné obnovení historického fyzického povelu. Stejné mapování HA je podmínka obnovy.
- Diagnostika rozhodnutí reference a samostatné brány, vlastníků, důvodů a návrhů obnovy; žádné fiktivní fyzické potvrzení v SIM. Ruční nabíjení oceňováno podle ověřeného NT/VT.
- 74 prošlo / 36 přeskočeno; skutečný HA a fyzické zařízení neověřeny. Konzervativní serializace místo souběhu 3 kW, bez úplné shody adaptivního plánu a přechodových stavů 2.6.4. Podrobnosti [DEV_1_2_0.md](DEV_1_2_0.md).

## 1.2.0-dev.1 — 2026-12-07 (pracovní větev; nevydáno)

- Ruční HDO, validace intervalů a DST, detekce a filtrování entit.
- Vlastní entity parametrů AI a atomická záloha/obnova/reset naučeného modelu.
- Přeneseny vybrané moduly 2.6.4 a čistý rozhodovací modul (zatím bez zapojení do aktivního řadiče). HDO 180 s.
- 50 offline testů prošlo, 36 přeskočeno. Plná funkční shoda 2.6.4 není dosažena. Podrobnosti [DEV_1_2_0.md](DEV_1_2_0.md).

## 1.1.2 — 2026-12-07

### Rozhraní a diagnostika
- Čtyři panely: Automatizace, Přehled a plán, Diagnostika, Nastavení automatizací. Zachována desktopová maximální šířka 1160 px. Neimplementované režimy 2.x zobrazeny pouze ke čtení, nikoli jako funkční přepínače.
- Pouze potvrzený režim STOP/SIM/LIVE je barevně zvýrazněn. LIVE náhled, text OSTRY PROVOZ, souhlas a schválení v samostatném dialogu; backendové bezpečnostní podmínky beze změny. STOP dostupný i v dialogu. Při aktualizaci náhledu se potvrzení vymaže.
- Diagnostické události a posledních 60 měření přesunuty do Diagnostiky; přímé generování ZIP s potvrzením nebo chybou. Zachován dosavadní exportní formát a retence.
- Zpřesněný graf, časové značky a pouze jeden pás v samostatném profilu. Opravené staré popisky 1.0.1 v průvodci.
- Jednorázový import modelu hledá nejprve novou cestu 2.6.4; existující vlastní model má vždy přednost.

### Ověření a omezení
- 40 dostupných offline testů prošlo, 36 přeskočeno bez původních diagnostických archivů; 1 browserový test proti mock HA API prošel. HA Core a fyzické zařízení netestovány. Nejde o úplný převod 2.6.4; ruční HDO, filtrování senzorů, vlastní entity všech režimů, kompletní řízení a další diagnostické nástroje zůstávají otevřené. Zámek LIVE je stále pouze pro 2.6.3.

## 1.1.1 — 2026-12-07

### Distribuce (doplnění 2026-12-07)
- Přidána metadata pro vestavěný Marketplace HA 2026.11+ (`hacs.json`) a návod instalace z GitHubu; kód integrace, doména a verze 1.1.1 beze změny. Instalace v reálném HA zatím neověřena.

### Opraveno
- LIVE-01: obnovování jednotlivých dostupných nabíjecích programů nezastaví nedostupný jiný program; neúplná záloha zůstává uložena, nepovolené zápisy při ztrátě vlastnictví jsou nadále blokovány.
- LIVE-02: při zahájení i pokračování akce kontrola pokrytí aktuálního HDO; konec nabíjení omezen platností rozvrhu, intervalem NT a odpočtem. Při přechodné chybě zůstává plán uložen.
- LIVE-03: průběžná kontrola aktuálnosti a rozsahů registrů Deye a opakovaná kontrola před zápisem. Zkrácené okno či snížený výkon vyvolá obnovu.
- LIVE-04: oddělená kontrola stáří dnešního a zítřejšího cenového zdroje pro LIVE. Chybějící ověřená aktuální cena blokuje akci.
- LIVE-05: záporná aktuální výkupní cena blokuje řízený prodej; původní optimalizátor zůstává nezměněný.
- Obnova po restartu se spouští před první aktualizací monitoringu a registrací UI. Příkazy se odmítají při unload; změna konfigurace ruší starý náhled.
- Oprava verze uloženého stavu při načtení 1.1.0, bez změny domény nebo cesty dat.

### Změněno
- Společné konstanty verze a bezpečnostních limitů; nový cache klíč panelu.
- Diagnostika: ID schváleného plánu, běhu, jednotlivého povelu, původní a požadovaná hodnota, potvrzení a latence, změny fáze, blokace a neúplná obnova. Schválený plán ukládán také do SQLite.
- Vzorky: paralelní SIM/LIVE identifikátory, stav a důvod, požadovaný a měřený výkon, odchylka, kvalita vstupů a aktuálnost; výpočet a učení z reálných měření zachovány.
- Retence: 90 dní v aktivní SQLite až po ručním úspěšném exportu a kontrole datovaného archivu. Model, bilance a obnovovací stav zachovány. Archivy se samy nemažou.
- Dokumentace, kumulativní historie, regresní testy a SHA256.

### Ověření a známá omezení
- 40/40 dostupných offline testů; dalších 36 přeskočeno bez původních diagnostických vstupů. HA Core a fyzický Deye neověřeny. První nasazení SIM, LIVE nadále experimentální.
- Bez nezávislé fyzické pojistky prodeje; při výpadku HA může prodej pokračovat a TOU se může opakovat. Zámek je kooperativní. EV/bojler/domácnost NT pouze pozorování.
- Bez změn optimalizátoru 2.6.3, UI rozložení a původního YAML balíčku.

## 1.1.0 — 2026-12-07
- Nativní experimentální řadič baterie LIVE, potvrzovaný náhled, STOP, uložení zálohy před zápisem, potvrzení registrů, obnova po restartu a kooperativní zámek pro 2.6.3.
- Samostatný model, měřená finanční bilance, lokální nastavení, přenos produkčního plánovače 2.6.3.
- Původní audit uváděl 64 offline testů s vlastními diagnostickými vstupy; nezávislá kontrola potvrdila 28 samostatných testů a odhalila LIVE-01 až LIVE-05.
- Dokumentace a původní testovací výstup v `docs/historie_1_1_0/`.

## 1.0.1 — před vydáním 1.1.0
- Čistě pozorovací SIM integrace, porovnání s plánem 2.x, vyhodnocení toku, odchylek SOC, přechodů plánu a export SQLite/CSV/JSONL.
- Konfigurační průvodce, volitelné senzory auta, bateriových modulů a letního režimu; žádné zápisy do měniče.
- Historická dokumentace v `docs/historie_1_0_1/`. Datum nebylo ve vstupních podkladech jednoznačně doloženo, nevymýšlí se.

- 2026-12-08 — N14-05 oprava 54fb0587ac06f11c5f19a6bf6871dd1848f8ffbd: full 48175193197 success (376/340 OK/36 skipped), Core 48175193052, storage 48175193279, load 48175193409 success; katalog 48175193233 failure. Nadlimitní transport STOP/restore, původní audit-failure regrese na platných 4600 W a samostatný test 4601 W prošly. N14-05 technicky přijat s výhradami. N14-06 implementován offline baseline replay, bez změny solveru/řízení; soukromý provozní ZIP nedostupný, syntetická data. CI nového SHA čeká. Doklad N14_06_PEAK_REPLAY.md. Stav 6/24 implementováno, 5/24 technicky přijato, blok 02 čeká CI; blok 03 nezahájen.

- 2026-12-08 — N14-06 první SHA 5da1cc741a06d7ce385859777b70613eb1b96925: full 48176152780 failure, 380 testů, 1 selhání/36 skipped. Syntetický scénář 12 kWh, SOC 60 %, s rezervou nevybral žádný prodej; původní předpoklad testu >0 nebyl splněn. Nejde o chybu změněného solveru (nebyl změněn); zachován explicitní test nulového prodeje a doplněn samostatný scénář 50 kWh/SOC 95 % bez dodatečné rezervy s očekáváním prodeje a izolované nevyužité čtvrthodiny. Opraven příznak pozorovaného netoku před prvním tokem (pozdější netok nesmí být počítán) a delta pouze při ekonomicky přípustné baseline. CI opravy čeká, blok 02 neuzavírat.

- 2026-12-08 — N14-06 funkční SHA 551aa48cb491a1694a789ce20deaec3fd5e2b5f8: full 48176697095 success (380/344 OK/36 skipped), storage 48176697039 success, load 48176696974 success, Core 48176697148 success (obě verze 2026.11.0/2026.12.0); Marketplace 48176697034 hassfest success, katalog failure výhradně license/topics dle logu. Syntetický scénář A 12 kWh/SOC 60 %/rezerva: všech osm porovnání 0 kWh/0 Kč, koncové SOC 40 %, pět drahých čtvrthodin nevybráno. B 50 kWh/SOC 95 % bez dodatečné rezervy: výchozí OPT a MAX_NT 4,6 kWh, obchodní tok 55,20 Kč, koncové SOC 80,2 %; obě nezáporné politiky 6,9 kWh, 57,50 Kč, SOC 75,2 %; všechny prodejní strategie při OPT stejný výsledek; izolovaná 12 Kč/kWh čtvrthodina nevyužita (sousední průměry 6,5 pod minimem 7). Rozdíl 2,30 Kč za dodatečných 2,3 kWh a nižší koncové SOC není prokázaný zisk. Pouze modelová data; reálný provozní ZIP nedostupný. N14-06 offline replay bez změny solveru, skutečná délka náběhu, fyzická bezpečnost 15min prodeje, dlouhodobá kalibrace a skutečný Marketplace upgrade neověřeny. Exportní alarm ověřen při chybějícím měření a restartu se zdravou DB; kombinovaná porucha DB + ztráta měření nebo nechronologické reporty nebyly samostatně otestovány. Celkem 6/24 implementováno a technicky přijato s výhradami, 2/10 bloků uzavřeny. Další blok 03 N14-07..08 výhradně na pokyn vlastníka a po kontrole nového HEAD. Bez release, merge, změny verze a fyzického zásahu.

- 2026-12-08 — N14-07 na pokyn vlastníka (blok 03). Výchozí SHA 6f2d2e0f9220b2f3dc93d4510458390f3672cb95 full 48177215027, Core 48177215477, storage 48177215079, load 48177215324 success; katalog failure 48177214741. Přidán jediný kompatibilní klíč sale_duration (30 min/AI/15 min, výchozí 30), pokročilý posuvník, staré revize doplněny přes existující NEW_DEFAULTS. Tentýž DP má pouze pro hypotetický kandidát rozšířenou volbu samostatné úplné čtvrthodiny nad minimem a zachová všechny původní dvojice; spojování sousedních oken, tie-break méně startů bez umělé minimální Kč hranice. Kandidát je oddělený od vykonatelného 30min plánu, explicitní analysis_only na plánu i oknech, valid_plan/action_for odmítají, žádná změna fyzické pojistky. AI prozatím modelový výběr podle stejného DP skóre, společná finanční metrika a realistický výkon navazují v N14-08. Zobrazení v náhledu/kandidátovi a audit ve stávající DB; timeout zachová baseline. Testy čekají CI. Fyzické 15min řízení nepovoleno (model/firmware, náběh, zápisy neověřeny). Bez release/merge/verze.

- 2026-12-08 — N14-07 SHA bc496762e9fc4f22c83507815ccea1f334eba550 full 48178249480 success (384/348 OK/36 skipped), Core 48178249378 obě verze success, storage 48178249552, load 48178249386 success; Marketplace 48178249495 hassfest success/katalog failure. N14-08 implementován: společná modelová metrika peněžní tok včetně veškerého NT nákupu (i rezerva) + předpokládaná úspora vlastní spotřeby na skutečném HDO rozvrhu + změna hodnoty využitelné zásoby nad 20 % za NT/eta. Počáteční zásoba odečtena; průtok DC a počet bloků/změn, cena degradace neznámá. Explicitní AI strategie porovnává přípustné kandidáty při stejné ekonomické politice a horizontu; strict den/horizont zůstávají povinné, neúplná metrika označena. Hypotetická analýza 30/15 s nastaveným výkonem a navíc 30/15 s odhadem aktuální BMS, skutečné spotřeby a predikce domu, krok/rozsah exportního registru a strop 4600 W; žádná budoucí záruka BMS, žádná aktivace experimentu. Vážený průměr dvojice podle kWh, timeout a neznámý HDO explicitní. Diagnostika v existujícím plánu/UI/trace, špičky a příčiny lokální nikoli prokázaný ušlý zisk. Původní účetnictví, 30min řadič a fyzické pojistky zachovány. CI čeká, N14-08 neuzavírat. Bez release/merge/verze.

- 2026-12-08 — blok 03 uzavřen s výhradami: funkční a2d49377ac5ce1e06dbb40f8f1b995c85731b19c i dokumentační 2bb2dded08e291a48ec35d7e14e15bc00c0429fc full/storage/load/Core success (391/355 OK/36 skipped), katalog známá failure. N14-09 implementován: nová okna mají samostatný schválený strop charge_command_ceiling_kw nezávislý na predikčním power; při novém startu maximum min(strop konfigurace/plánu, živá BMS, všech šest registrů), krok zaokrouhlen od minima dolů, ruční výkon zachován, kombinace auta <=3 kW. Ekonomická brána a konzervativní nákupní projekce účtují horní schválený strop za dobu, včetně rezervy při doplnění; může konzervativně odmítnout obchod. Staré schválené plány beze změny; aktivní transakci nezvyšujeme bez nové bezpečné hranice, při poklesu původní restore. Historie jen odhad, žádné nové teplotní hranice bez manuálu; BMS/alarms/NT/časové pojistky zachovány. Fyzicky neověřeno. CI čeká, N14-10 až po akceptaci. Bez release/merge/verze.

- 2026-12-09 — N14-09 SHA 3b044a216387920793afe97826b8618b33e4f2dd: full 48182742226 success (394/358 OK/36 skipped), Core 48182742096 success obě verze, storage 48182742110 success, load 48182742133 success, Marketplace 48182742158 failure známý katalog. N14-10 implementováno: noční preferenční cíl bez umělého zastavení na první úrovni, dvě fáze jako kontrolní body, nejvyšší bezpečný cíl 99 při povolených dvou fázích, známé výhodné dvojice i poledne; při neúplných cenách pouze povolená příprava zásoby (NT do99 / max NT, nikoli explicitně pouze plánovaný prodej, žádné vymyšlené prodeje, strict gate a boost zachovány). Statistika publikovaných ověřených cen v existujícím modelu 90 dní, deduplikace epoch, pouze úplné uzavřené dny, 15/30 min, 22–06/06–10/10–16/16–22, dvojice uvnitř dne, DST, chybějící den explicitně. UI přehled i diagnostika, historické ceny nejsou prodejní plán. Doplňující N14-09 účetní korekce: denní horní odhad nákupu a strict carry respektují původní schválený strop i po snížení nastavení. CI čeká, blok 04 nezavírat před výsledkem. Fyzické měření a uživatelova skutečná historie nedoloženy; skutečná teplota řešena BMS a existujícími alarmy. Žádné release/merge/verze.

- 2026-12-09 — blok 04 uzavřen s výhradami: funkční 13d416ba7c1650de0d0647e40699d0cb5d330eaf a dokumentační 4c3a8f73b0190fde731f0219ae60484247db78d7 full/storage/load/Core success (399/363 OK/36 skipped), katalog známá failure. N14-11 implementován: nezávislé LOW/MED/HIGH/EXTRA HIGH, LOW výchozí beze změny; vyšší profily porovnávají stejný horizont a ekonomiku s kandidátem bez obchodního prodeje a při výslovném rozpočtu i s menším průtokem. Technický návrh mapy: MED méně startů, HIGH menší prodejní kWh/hloubka, EXTRA HIGH menší celkový DC průtok; samostatný výslovný rozpočet kompromisu 0 Kč default, 0/1/3/2/3/1 podíl podle stupně, nepředstírá cenu degradace. Přípustnost: stejný horizont, kompletní společná metrika, přísná ekonomika, zachování připravenosti nočních a týdenních cílů, vlastní spotřeby a koncové zásoby. Žádné automatické nové SOC hranice, snížení nabíjecího výkonu či fyzické změny; EFC model = průtok/(2× kapacita), ne SOH. Nastavení opt-in, staré revize doplněny přes NEW_DEFAULTS, UI/diagnostika. N14-12 až po CI. Bez release/merge/verze.

- 2026-12-09 — N14-11 oprava cf7486aed578e32323b7ace2b7a3bf54fb3d1973 full 48243615173 success (402/366 OK/36 skipped), Core 48243615057 success obě verze, storage 48243615259, load 48243615140 success; katalog známá failure. N14-12 implementován: tyden95 zachován, nová explicitní weekly_policy (Dosavadní 95 % / noční NT a libovolné skutečné dosažení / noční NT a skutečný report v nočním NT), nastavitelné 95–99 %, interval 1–30 dní, lokální okno 22–06 default, původní režim 95/7/libovolný NT a any SOC beze změny. Evidence po dosažených celých prahových SOC 95..99 v existujícím modelu, reálné reporty, žádné SIM registry/stale, night evidence navíc HDO, zdroj energie nerozlišen. Noční výběr pouze potvrzené plánované NT fragmenty v okně; bez VT fallback, retry v dalším způsobilém fragmentu a povoleném přepočtu. Nové weekly-only akce po skutečném dosažení blokuje společný read-only gate v tick/start/send i SIM, bez změny schváleného plánu; běžné povolené NT do99 neblokuje. UI diagnostika a kompatibilní revize. Konkrétní model baterie a balancování nedoloženy; žádná výdrž nebo 100 %. CI čeká, bez release/merge/verze.

- 2026-12-09 — N14-14 d5b68419cd99d4f0d05ae19058583a12ad06a0cf: full 48264291587, Core 48264291776, storage 48264291732, load 48264291458 success; Marketplace 48264291605 failure (katalogová výhrada). N14-14 technicky přijat. N14-15 implementován: výslovný výběr přes run/snapshot/candidate ID, ověření hash obsahu a původní revize v SQLite, jedna volba na sadu, přesný plán bez nového výpočtu. Uložení pouze aktuální sada dané relace, samostatný povolený Baterie AI, beze změny vlastníka/módu/aktivní transakce, max 300 s a stejná čtvrthodina, SOC tolerance 1 p.b., dům/FVE 500 W dle existujícího adaptivního toku, přesné ceny/HDO/BMS/model/konfigurace/registry; změna znamená odmítnutí a nové generování, nikoli odklad. Přísná kontrola modelu může vyžadovat přegenerování po pravidelném učení. SIM uloží audit a hypotetický plán bez povelu, restart neobnovuje staré hypotetické řízení. LIVE existující checkpoint, rollback při nepotvrzení a STOP při chybě zápisu; opakovaný požadavek potvrzuje audit bez opětovné aktivace. Učení preferencí až blok 07. 15/24 implementováno, 14/24 přijato, 5/10 uzavřeno. CI N14-15 čeká; bez release/merge/verze.

- 2026-12-09 — blok 07 zadán. Baseline 412662c20e455f2e32ed97d9c6635cc48dbdb748 full 48266770064/Core 48266770194/storage 48266770220/load 48266770033 success; katalog 48266770127 známá výhrada. N14-16 implementován: atomický feedback při finálním accepted variant_selection (existující plan_runs/plan_variants + oddělený omezený stav v SQLite monitor), reference na přesnou nabídku, metriky, doporučení, výběr, kontext, volitelný důvod do 300 znaků, applied bez fyzického potvrzení, skutečný výsledek neznámý. Bez retroaktivního učení, bez dvojího feedbacku při retry, pouze srovnatelné kompromisy; jedna volba <=1 hlas, jedna příležitost za kontext/čtvrthodinu; nejvýše 60 vzorků/90 dní, min 5 ze 2 dnů, převaha >=60 % a odstup >=2 hlasy (interní pravidla, nikoliv pravděpodobnost). Kontext rozhodných nastavení/mapování/režimů; evidence SIM/LIVE společná jen jako volba uživatele. Výchozí učení zapnuto, globální UI a aplikace v N14-17. Revize preference součást stale guard; fyzický model nedotčen. CI čeká, 16/24 implementováno, 15/24 přijato, 6/10 uzavřeno. Bez release/merge/verze.

- 2026-12-09 — N14-16 adcbf57a37fdcab69c00228e5af901bcff699c3d: full 48267755953 success (427/391 OK/36 skipped), Core 48267755773 success, storage 48267755881/load 48267755818 success, katalog 48267755888 známá výhrada. N14-16 technicky přijat. N14-17 implementován: backend a9a5fc15308a568e86c283396d89c45a64283326 a následný UI/test/doklady. Společný přehled učení v Nastavení a Přehled/plán, automatický feedback bez checkboxu, nepovinný důvod v dialogu, globální toggle/reset pouze preference s revizí a auditovanou explicitní akcí; historie 20 posledních, kontextové hlasy bez procent jistoty, nastavená/naučená/použitá preference. Kopie modelu pro kandidáta/initial/preview/adaptivní plán a doplnění zítřka, oddělená od fyzického modelu, zaznamenaná pro replay; manuální override i explicitní šetření a LOW mají přednost. Naučený směr ovlivní jen úplné AI srovnání mezi již přípustnými 30min plány se stejnou hodnotou (1e-6 Kč), bez nižší přísné ekonomiky, úspory domu, koncové zásoby nebo připravenosti, bez dalšího čerpání rozpočtu. Postupná váha 0,1 až 1 dle počtu vzorků; může dlouho nic nezměnit, není nový kompromis ani automatické přepnutí strategie. Volby s dominancí nejsou důkaz. Reset zachová historii, fyziku i aktivní plán; plný datový backup obsahuje preference, samotný backup fyzikálního modelu ne. Replay generace znovu spočítá doporučení v uloženém kontextu (časové limity mohou ovlivnit výsledek), replay přijatého výběru vrací přesný uložený plán. N14-17 CI čeká, 17/24 implementováno, 16/24 přijato, 6/10 uzavřeno. Bez release/merge/verze.

- 2026-12-09 — blok 07: konečný funkční SHA a791e3d7a6fefa7a059538424d7a15059713768b; full 48270062142 success (431 celkem, 395 OK, 36 skipped, 0 failures), skutečný plánovač s naučeným kontextem, replay a FK fyzikálního modelu prošly; storage 48270061826/load 48270061800 success; hassfest success, katalog 48270061955 failure výhradně license/topics. Core 48270069592: smoke (2026.12.0) success, smoke (2026.11.0) success. N14-16..17 technicky přijaty s výhradami, 17/24, 7/10 bloků uzavřeno. Další blok 08 pouze na pokyn vlastníka. Omezení: skutečná použitelnost a četnost rovnocenných variant na živých datech neověřeny; preference pouze při AI prodejní strategii, bez nové ekonomické tolerance, žádné automatické zásahy mimo stávající řídicí logiku. Skutečné finanční výsledky se neodvozují z volby. Full data backup obsahuje preferenci, model-only fyziky nikoli. Bez release/merge/verze.

- 2026-12-09 — blok 08 zadán. Baseline 1f429b2e8949474e03f594badc84e85e1ba212c4 full 48270680783/Core 48270680742/storage 48270680502/load 48270680726 success, katalog 48270680695 známá výhrada. N14-18 428eb5fcaa5e78fd09ed0f507aeaba214c3d6948 full 48275493609 success (434/398 OK/36 skipped), Core 48275493659 obě success, storage 48275493564/load 48275493582 success, katalog 48275493614 failure. Volitelné rozšíření summer OptionsFlow, reuse water/heater/heater_kw/water_target/summer_soc/margin_kw. B1 43/55/2kW; neznámé objemy, maxima, B2 cíl, čas, přenos/ztráty, časování bez defaultu. Povolení samostatně, explicitní switch B1/pump, čidla, potvrzená hydraulika a agregovaná hranice měření, ověřená konfigurace; měřiče B1/čerpadla volitelné pouze při potvrzeném OFF, za běhu bez měření plán nedostupný. Vše v existujících options/revizích, žádná nová povinnost upgradu, žádné povely. N14-19 1bbafccf7eaad4c43f545e39f799dcef52446250 full 48276743620 success (440/404 OK/36 skipped), storage 48276743602/load 48276743601 success, Core 48276743545 při zápisu prvního výsledku ještě ověřit, katalog 48276743604 známá výhrada. Společný rozpočet TUV v SIM: samostatný nezávazný společný kandidát (analysis_only i na bateriových oknech, nepřepisuje aktivní SIM/LIVE), B1 elektrický, B2 pasivní přenos, čerpadlo zvlášť, ztráty/odběr, zachování energie, FVE rezervace odečtena právě jednou z dostupné výroby pro původní plánovač. Aktuální export a bez odběru/vybíjení, při neznámé měřicí hranici/stavu neplánovat, budoucí predikce podmíněná a historie domu konzervativní obálka (může zahrnovat historickou TUV; bez vymyšleného odečtu). B1 minimum a OR večerní cíl před B2; priorita před plánovanou rezervací baterie/auta a prodejem, nikoli před skutečným odběrem nebo ručně rezervovaným oknem. Budoucí auto scénář drží aktuální příkon, normální TUV při neznámém plánovaném odběru nealokovat. Model konzervativně nepřipustí obchodní nabíjení/prodej v celé TUV čtvrthodině; nedostatek cen nebo timeout označí neúplný plán. B1 kritický NT jen informativní příznak, žádný NT/VT/bateriový dohřev. 60s tepelné kroky, model parametrů bez reálného učení (N14-21); krátká časování pod krokem mohou konzervativně zabránit plánovanému běhu. Zpřesnění: samostatné potvrzení výkonu B1/čerpadla/souběhu, maxima z měření, priorita večerního cíle před přenosem, změny SOC a výkonů ruší cache. Audit a replay v plan_runs; jednoduchý přehled v existující letní kartě, detailní karty a skutečné ovládání N14-20/21. Nové testy skutečného solveru/replay a kompatibilního config roundtrip čekají na CI. 19/24 implementováno, 18/24 technicky přijato s výhradami, 7/10 uzavřeno. Bez release/merge/verze.

- 2026-12-09 — blok 08 konečný funkční SHA 8a3867055874c6c66ef590236a404fbd4f784cdb; full 48277556070 success (443 celkem, 407 OK, 36 skipped, 0 failures), všech 12 TUV config/simulation testů OK včetně reálného solveru, audit/replay, roundtrip konfigurace, energetické bilance, samostatného potvrzení výkonu, maxima, NT bez schválení, mraku/auta/bateriového vybíjení a STOP. Storage 48277556228/load 48277556123 success; hassfest success, katalog 48277556082 failure výhradně license/topics podle logu. Core 48277556104: smoke (2026.12.0) success, smoke (2026.11.0) success. N14-18..19 technicky přijaty s výhradami, 19/24, 8/10 bloků uzavřeno. Další blok 09 pouze na pokyn vlastníka. Otevřené vstupy pro N14-20/21: konkrétní mapování obou čidel a spínačů, objemy, maximální teploty, hydraulika, příkon čerpadla a dostupné měřiče, večerní termín, potvrzení nezávislých termostatů/ochran a skutečné chování přenosu. Vše konfigurovatelné bez vymyšlených defaultů; pokud údaje nejsou vyplněny, modul se neaktivuje. SIM společný model neaktivovatelný, bez zápisů. Priorita B1/OR před B2; budoucí auto a historická spotřeba pouze podmíněný konzervativní odhad. Žádné skutečné TUV učení, fyzické spínání ani NT schválení v tomto bloku; nezaměňovat projekci s garantovanou teplotou nebo fakturačním ziskem. Bez release/merge/verze.

- 2026-12-09 — doplnění vlastníka k TUV po bloku 08: viz [ROZVOJ_TUV §3g](ROZVOJ_TUV.md#3g-novější-rozhodnutí-vlastníka--2026-12-09). Rozhodnutí o rozsahu: aktuální 1.4 upravena čistá SIM cirkulace (B1+pump společně, start −10 °C, navržený stop −15 °C, oba editovatelné a ochranné minimum, W volitelné bez spekulativního odečtu), N14-20/21 rozšířeny o čtyři režimy B2, interlock a NT schválení s explicitním rozsahem cirkulace, učení i z manuálu. Nezávislá B2 spirála odložena do následujícího release na základě výslovně povoleného odkladu složitých změn; číslo release není stanoveno. Před N14-20 ověř CI korekce, skutečné zapojení a ochrany stále otevřené. Bez fyzických povelů, release nebo merge. Předchozí funkční HEAD 266c86c493f261400659eaf0e283877f7a769708 CI full 48278113394/Core 48278113682/storage 48278113379/load 48278113361 success, katalog 48278113509 známá výhrada; korekce čeká na CI.

- 2026-12-09 — blok 09 zadán. Baseline 07b82f7bcd2b426e12d623fff8fbe70bcbdd36bf full 48280597784/Core 48280597781/storage 48280597714/load 48280597799 success, katalog 48280597719 známá výhrada. N14-20 první implementace 5348a60d240350f9f8b728cb4022eff3ffa039c1 full 48282914050/Core 48282914161/storage 48282914213/load 48282914091 success, katalog 48282914267 failure. Čistá rozhodovací funkce a úzce typovaný switch transport pod Live.gate, SIM bez service, native/exclusive LIVE pouze s výslovným potvrzením nezávislého termostatu/interlocku/místního watchdogu, vlastnictví konkrétního relé zapsáno do live_state před ON, potvrzení novým reportem, stop pump před B1, restart STOP a obnovovací OFF, žádné převzetí cizího ON. Kritický NT B1 jen individuální token s přesným intervalem a časovým/energetickým stropem; scope B1/both, B1 musí být nad startem, časová a teplotní ochrana. Ruční požadavky omezené a nepřetrvávají restart/rearm, ruční B1 sám pump nespouští. Čtyři režimy backend, UI a učení N14-21. Následná korekce: skutečná HDO čerstvost a stabilní interval ID, předstih nabídky, žádné dvojí účtování bez W za běhu, ochrana již běžící transakce a normální bateriové rezervy, oddělené OFF při poruše čerpadla a časový fallback, blokace zálohy/změny mapování/aktivního výběru při TUV recovery. Cílené mock service/restart a HDO testy čekají CI. Omezení: skutečné lokální pojistky nejsou ověřeny; potvrzení vlastníka nenahrazuje fyzický test. TUV nepreemptuje již běžící Deye/Zappi transakci, budoucí plán v SIM nezávazný. 20/24 implementováno, 19/24 přijato, 8/10 uzavřeno, N14-20 vyžaduje CI korekce. Bez release/merge/verze.

- 2026-12-09 — N14-20 finální a5299bbd9f8d044c81a5b71dafa0331f8d6a1c20 full 48283736650 success (452/416 OK/36 skipped), mock skutečného switch transportu + restart a HDO token OK, Core 48283736539 oba success, storage 48283736690/load 48283736597 success, katalog 48283736464 známá výhrada. N14-20 technicky přijat s výhradami. N14-21 backend fed100b07f6240296aaba0b2838e900bc8b594f4 full 48284616178/Core 48284616161/storage 48284616191/load 48284616107 success, katalog 48284616246 failure. Evidence TUV v monitor SQLite oddělená od fyziky baterie, kvalifikované skutečné intervaly LIVE včetně manuálu a individuálního NT, 180 evidence/90 dní a 1440 history bodů/24 h; měřená vs odhadovaná AC energie odděleně, teplotní přenos a čistý ohřev/combined ztráty+odběr jsou odhady nikoli měřená účinnost. ≥5 vzorků ze 2 běhů/dnů pro odhad, medián; AI upraví odhad přenosu a pouze konzervativně zvýší ochranné prahy podle pozorovaného ochlazování; Teploty beze změny, pauza/reset TUV zachová historii/fyziku. V SIM se měří skutečná historie, neučí z hypotetických intervalů, společný plán respektuje B2 režim a B1 povolení, evidence pro replay. Parametry číselné v STOP přes HA options reload a revizi, zachovat mapování a bezpečnostní potvrzení. Karty B1/B2/cirkulace/AI a kritický NT, čtyřpolohový slider, skutečnost/nezávazný plán graf, měřená/odhad energie, explicitní ruční start/stop, NT schválení s cenou/rozsahem, nápovědy. Není zaručeno samostatné rozlišení tepelných ztrát a odběru bez měření vody; adaptace pouze v doložených mezích, ruční hodnoty fallback. Runtime B2 druhá spirála odložena dle §3g. Fyzické ověření Sonoff/termostat/interlock/watchdog není provedeno. Aktuální implementace zachovává existující běžící Deye/Zappi transakce; nepouští souběžný obchod. CI N14-21 UI čeká, 21/24 implementováno, 20/24 technicky přijato, 8/10 bloků uzavřeno. Bez release/merge/verze.

### 2026-12-09 — technická akceptace bloku 09 (N14-20/21)
- Funkční SHA `2a37808859d85a7491a473acc8ed11ccd414d7ca`; CI 48286882430: 461 testů, 425 OK, 36 přeskočeno, 0 selhání. Testy schválení NT (scope, odmítnutí, expirace) a nepotvrzeného OFF čerpadla prošly. Storage 48286882439, load 48286882459, HA Core 48286882413 (2026.11.0 a 2026.12.0), Hassfest 48286882503: success. Katalog marketplace stále failure výhradně license/topics; neřešeno bez schválení vlastníka.
- Akceptováno technicky s výhradami, nikoli fyzicky na Sonoff/Deye/Zappi. LIVE TUV vyžaduje potvrzené nezávislé termostaty, místní časovou pojistku/interlock a výhradní vlastnictví relé. HA nemůže garantovat vypnutí při výpadku komunikace. Ochrany mají přednost před minimální dobou běhu; běžný FVE ohřev bez úmyslného odběru ze sítě/baterie. Probíhající transakce Deye/Zappi se násilně nepřerušuje. NT energie/cena odhadem, nikoli garantované fakturační maximum. Učení tepelných ztrát a odběru společně; bez dalších měření nelze přesně rozlišit. SIM plán nezávazný. Nezávislá druhá spirála B2 odložena dle dohody do dalšího release.
- Stav 21/24 implementováno a technicky přijato s výhradami; bloky 01–09 uzavřeny (9/10). Další blok 10 N14-22..24: integrační regrese, přímý upgrade ze stabilní 1.3.10, diagnostika a závěrečný audit/předání. Pouze na pokyn vlastníka. Bez release, merge a změny verze.

- 2026-12-09 — blok 10 zahájen, N14-22. Výchozí SHA 529c33ef984a1e48a0c983c3b82dd6553fcf47ad: full 48287612862/Core 48287612923/storage 48287612917/load 48287612866 success, katalog 48287612852 známá výhrada. Manifest a Latest 1.3.10, skutečný tag v1.3.10 = 44801f71acf0b501bb4f82c63504b72396e10a54. Integrační audit odhalil TUV obcházející čekající ruční prodej/nabíjení (dosavadní blocked_now znal snapshot a některé fyzické stavy, ne native intent) a trvalý hold_b1 po dokončení jednorázového požadavku. Opraveno: stejný native intents bez vedlejšího účinku, explicitní ruční okno zachováno i při prioritě TUV; běžná TUV ustupuje čekajícímu autu/house, priorita TUV může nadále předběhnout plánovanou rezervu, nikdy již běžící snapshot/odběr. Po dokončení jednorázového požadavku nejprve potvrzený OFF a pak běžná automatika, žádné obnovení manuálu/NT. Kontrola hypotetického režimu s fyzickou recovery, zachování nastavení SIM i při chybě; společný plán validuje skutečný zvolený režim a kontext učení. Testy N14-22 (integrační priority, ukončení jednorázového požadavku a dosavadní regrese) čekají CI. N14-23 následně skutečný tag 1.3.10 -> aktuální zdroj, startup/backup/recovery; N14-24 matice R01–R19. Žádné vydání/merge/verze.

- 2026-12-09 — N14-22 technicky přijat s výhradami: finální 3649f36b07cdd3bb729e411d779ca5d8a9a497a5 full 48291002576 success (463/427 OK/36 skipped, po opravě fixture); Core 48291002794 oba success, storage 48291002719/load 48291002600 success, katalog 48291002632 známá výhrada. N14-23 doplněn skutečný přímý upgrade z připnutého vydaného v1.3.10 (44801f71acf0b501bb4f82c63504b72396e10a54) ve stávající testovací CI, vedle původního v1.3.0, bez změny publikačního mechanismu. Test ověří všech 66 původních hodnot, 10 nových defaultů, opt-in TUV, mapování, immutable revize/model/plan/variant/log, nedokončený požadavek cancelled, restart bez duplicit. Manifest zatím stejný 1.3.10, oddělené boot ID a přesný tag/nové klíče prokazují změnu kódu. Start/Self-check nově uvádí TUV konfiguraci, dostupnost vstupů a potvrzení ochran, TUV recovery je zahrnuta do startup guard a public/telemetrie. Obnova zablokována při TUV recovery; data restore/rollback oddělí předchozí tepelný endpoint, zachová kumulativní evidence TUV/preferencí a historii, zneplatní cache a ruční požadavky. Záloha obsahuje evidence v SQLite; provozní restore podle existující politiky nevrací zpět historii ani preference, obnovuje fyzický model a konfiguraci jako novou revizi. TUV runtime přepínače nejsou nové fyzické povely z archivu. Přidán test full backup/restore, preserve/reset-session/recovery. CI N14-23 čeká; N14-24 až po ověření. Bez release/merge/verze.

### 2026-12-09 — technická akceptace bloku 10 a závěrečný audit 1.4
- Funkční SHA dc3fd0c2913627884abbba0d1590773232c3efbc; plná CI 48291830127 success (464 testů, 428 OK, 36 skipped, 0 failures). 35 skipped vyžaduje ENERGIE_HANDOFF ZIP a 1 skutečný incident export; nejsou ověřeny. Storage 48291830174 success (133 testů), load 48291830219 success, Hassfest 48291830267 success, katalog failure výhradně license/topics. Core 48291830201 oba success: čistá instalace a přímý upgrade skutečných tagů v1.3.0 a v1.3.10 na aktuální zdroj, zachováno 66 původních hodnot + 10 nových defaultů, mapování/model/plan/variant/logy, TUV opt-in, pending cancelled, restart bez duplicit. Test úplné zálohy/obnovy včetně TUV evidence a izolace tepelného endpointu OK. Podrobnosti, matice R01–R19, replay, zátěž a omezení: [N14-24](N14_24_FINAL_AUDIT.md).
- 24/24 implementováno a technicky přijato s výhradami, 10/10 uzavřeno. Zbývá fyzické, fakturační, dlouhodobé a skutečné Marketplace ověření; 36 skipped, katalog license/topics, druhá spirála B2 odložena. Vývojový manifest/const/frontend a vydaný Latest nadále 1.3.10; žádný release, merge, tag ani změna publikačního mechanismu. Další krok pouze po výslovném pokynu vlastníka k vydání (navržené 1.4.0) a kontrole CI přesného dokumentačního HEAD. Zachovat stávající distribuční pravidla AGENTS.
