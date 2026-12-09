# Realizační plán oprav po 1.4.0 — uzavřené zadání vlastníka
Datum 2026-12-09. Vydaný základ v1.4.0, vývojová větev stabilization-1.3.x, HEAD před uzavřením zadání aff5d33b1f63c7c23fe2d46325150d1fc72da1b5. Číslo další verze stanoví vlastník až při vydání. Stav 10/10 bloků technicky uzavřeno s výhradami (01–10); fyzická akceptace nezjištěna. Evidence zadání a vizuální schválení dokončeny; to není implementace. Starší plány 1.3.x a 1.4.0 jsou historický kontext. Pracovat po jednom vyžádaném bloku; nezahajovat automaticky další a nevydávat bez pokynu.
 
## Povinné vstupy v pořadí
1. [AGENTS.md](../../AGENTS.md) a [PREDANI.md](PREDANI.md).
2. [ZAVAZNE_POZADAVKY.md](ZAVAZNE_POZADAVKY.md) a tento plán.
3. [Schválený vzhled a poslední korekce](UI_SCHVALENO_2026_12_09.md) a [SVG](ui-navrhy/prehled-schvaleno-nt.svg); originál v Library projektu pod názvem Neonový dashboard s tarify VT a NT.png, podrobnosti a omezení přenosu v dokumentu vzhledu.
4. [Audit 1.4.0](AUDIT_SHODY_1_4_0.md), [UI/diagnostika](ROZVOJ_UI_DIAGNOSTIKA.md), [Přehled](ROZVOJ_PREHLED_PLAN.md), [doplnění](ROZVOJ_PREHLED_DOPLNENI.md), [rozbor exportů](historie_pozadavku/2026-12-09_EXPORTY.md) a relevantní původní R01–R19, [TUV](ROZVOJ_TUV.md). Novější výslovné korekce mají přednost; staré obrázky jsou historické. Zkontrolovat aktuální HEAD, Latest, manifest, CI a skutečné zdroje.
 
## Deset pracovních bloků
| Blok | Obsah | Závazné ID | Stav |
|---|---|---|---|
| 01 | Výchozí audit, inventura dat a testů, návrh kompatibilních schémat | všechny | UZAVŘENO — technicky ověřeno s výhradami |
| 02 | Baterie AI Vypnuto / Manuál / AI, autonomie backendu | 02 | UZAVŘENO — technické CI ověřeno s výhradami |
| 03 | Skutečné varianty plánu, ekonomická neúplnost, výběr, preference | 01, 09 část | UZAVŘENO — technické CI ověřeno s výhradami |
| 04 | Rozložení, samostatné napojení, test a filtry | 03, 04 | UZAVŘENO — technické CI ověřeno s výhradami |
| 05 | Diagnostika LOW/MED/HIGH/DEBUG, stručnost, sloučení nástrojů | 05, 06 | UZAVŘENO — technické CI ověřeno s výhradami |
| 06 | Energetická evidence a jednotná statistika | 08, 07/11 data | UZAVŘENO — technické CI ověřeno s výhradami |
| 07 | Dynamické animované živé měření a stav, stručný plán bez kandidáta | 07, 10 | UZAVŘENO — technické CI ověřeno s výhradami |
| 08 | Spot Dnes/Zítra, NT, baterie/auto, přímý výběr a preference | 09 | UZAVŘENO — technické CI ověřeno s výhradami |
| 09 | Historický skutečný graf a kontextová mini tabulka | 11 | UZAVŘENO — technické CI ověřeno s výhradami |
| 10 | Celková regrese, akceptace vzhledu, přímý upgrade a příprava vydání | všechny | UZAVŘENO — technicky ověřeno s výhradami |

### 01 — inventura a bezpečný základ
Ověřit vydaný tag i aktivní větev, historii změn, skutečný runtime a CI. Sepsat mapu FIX-140-01..11 na soubory, testy, UI a datové zdroje, konflikty, rozhodnutí a závislosti; změřit základní regresi na reálném solveru, schema/storage, frontend a pokud dostupné HA Core. Reprodukovat 5→1 s chybějící ekonomií; dva stavy Baterie; kandidát fallback; ověřit možnost čtení historických samples, timestamps, kvalitu, účely importu a zpětnou kompatibilitu. Vyjasnit stávající mapování fyzických senzorů a volitelné moduly, ne vyžadovat soukromé údaje v Git. Navrhnout persistentní schéma preference intervalu, rozšíření ledgeru, historické dotazy, layout migraci, log levels; bez změny hard limitů. Výstup baseline a cílené akceptační scénáře. Další blok pouze po pokynu.
 
### 02 — Baterie AI
FIX-140-02. Třípolohový posuvník a odpovídající backend, Manuál = automatické plánování podle vlastních parametrů, AI = volí strategie v mezích povolení, Vypnuto = bezpečná obnova a žádné automatické povely této funkce. Uložit manuální hodnoty odděleně, kompatibilní migrace bool, nepovolit LIVE implicitně. Zobrazit účinné AI hodnoty a důvody; nezaměnit hlavní režim se samostatností, šetrností nebo STOP/SIM/LIVE. Test přechody, restart, stará konfigurace, koordinace auta/domácnosti, safety/recovery, SIM bez zápisu, skutečná změna strategie.
 
### 03 — varianty, výběr a preference
FIX-140-01, backend část FIX-140-09. Na společném snapshotu skutečně různé kombinace přípustných strategií a nastavení (1–10); absence ekonomiky neblokuje bezpečné alternativy, neznámé metriky označit, vysvětlit méně variant, dedup a test reálného solveru, nikoli jen mock. Úplná karta rozdílů a metrik, přesně vybraný plán, žádné tiché změny globálních parametrů, učení pouze po potvrzeném uložení. Prověřit stale guard na běžných změnách se zachováním bezpečnosti, rozlišit riziko z auditu od schválené změny; 15min pouze v bezpečně povolené vrstvě, ne uvolnit fyzický prodej bez ověření. Implementovat časově omezenou soft preferenci nabíjení baterie pro zvolený budoucí úsek, uložení/zrušení/důvod, expirace, žádný fyzický povel ani změna autorizace. UI samotného označení v bloku 08. Otestovat více variant, N=1/5/10, chybějící data, skutečný snapshot, uložené ID, STOP a bezpečnostní konflikty.
 
### 04 — rozložení a napojení
FIX-140-03/04. Číselné pořadí 1..N, přesun a automatické přečíslování, zachovat drag/šířku/viditelnost/PC-mobil. Nová záložka vedle Nastavení automatizací, test napojení read-only, přehled a filtry nenastavené povinné/volitelné/chybné. Reuse existující mapping_status a OptionsFlow, zachovat bezpečnou konfiguraci. Migrace identit karet a stránek, ochrana kritických položek. Test persistence/restart, číselné přesuny, PC/mobil, nepřipojené volitelné moduly, nedostupné povinné údaje, test bez zápisů.
 
### 05 — diagnostika
FIX-140-05/06. První pevná karta, skutečné čtyři úrovně LOW/MED/HIGH/DEBUG, sloučit Prohlížeč logů, Export pro rozbor, Správa modelu AI, Úplná záloha provozních dat do rozbalitelných skupin. Zachovat bezpečnostní audit, provozní vzorky nutné pro statistiku/historii/učení, ochrany, zálohy bez ohledu na úroveň; nepřidávat automatické mazání. Zkrátit Startovací kontrolu, Ekonomiku, Úložiště, Vysoké SOC, zbylé dlouhé tabulky mimo hlavní pohled, akce zachovat. Migrovat DEBUG/NORMAL. Test skutečně rozdílných logů, filtry, export/restore, restart, kritické chyby, STOP a UI.
 
### 06 — energetická data
FIX-140-08, podklady 07/11. Rozšířit existující ledger/úložiště o skutečné tarify, účel importu, spotřebu domu a volitelných modulů, denní kWh do/z baterie, výrobu a grid import/export; odlišit AC/DC, nezaměnit export přípojky s prodejem baterie. Účely prokazatelně přiřadit fyzickým transakcím; neznámé nerozlišeno. Dnešek průběžně, 7/30/celkem uzavřené dny, 1 a 60 dní zachovat v uzavřených souhrnech. Jedna tabulka = jeden řádek/období, všechny sloupce, mobil scroll. Kvalita a pokrytí, FIFO vs cashflow, nepřičítat UPS podruhé. Rozšířit historický sběr jen nutných skutečných signálů nezávisle na log levelu. Zpětná kompatibilita, historie a záloha. Test tarify/účel/souběhy/negative ceny/missing/DST/migrace, rozumné SQL náklady, součty, restart.
 
### 07 — živý přehled
FIX-140-07/10. Implementovat podle schváleného vizuálu kruhový graf toků s jemnými animovanými šipkami (včetně odděleného tepelného přenosu B1→B2 přes pumpu), BMS a vysoké SOC, miniatura EQV jako volitelná vizuální podoba. Na reálných hodnotách rozlišit kW/kWh, bez dvojí spotřeby, nakonfigurované nedostupné vs nepřítomné, dynamický layout, PC/mobil. Stav automatizací stručný, Baterie AI plán a řízení se zachováním tří tabulek a přepočtu, společná časová osa bez duplicit a bez kandidáta; žádné automatické fallbacky. Odstranit vyjmenované technické panely pouze z hlavního přehledu, funkce/audit zůstávají. Podmíněné budoucí akce nepředstírat jako skutečné. Screenshoty a funkční testy kombinací modulů, recovery/STOP, dostupnosti.
 
### 08 — aktuální plán a NT
FIX-140-09. Dnes/Zítra společná sekce, PC vedle sebe, mobil pod sebou, aktuální spot nezávisle na výběru, vybraný interval, průměr/max, NT překryv. Přímý klik/drag/dotyk v grafu, žádné viditelné posuvníky, stejné časové měřítko, stínování NT a samostatný NT pás, baterie/auto zarovnané podle skutečného plánu a HDO; zítřek bez ceny přiznat. Pouze aktuální SIM/LIVE plán, žádný původní ani kandidát. Preference z bloku 03 připojit na ovládání úseku. Test přesné hranice, 15min cenové sloty/DST, smíšený a neznámý tarif, chybějící plán, aktualizace měření bez ztráty výběru, myš/dotyk/klávesnice. Screenshot PC/mobil.
 
### 09 — historie
FIX-140-11. Jeden historický graf, výchozí poslední karta, datum, klik na minutu či drag na interval, mini tabulka nad označením. Skutečné jádro FVE/dům/baterie/síť/SOC dle relevance; auto, B1/B2/pumpa/nákup/prodej jako indikace skutečného běhu v mini tabulce, ne další grafy. Čas a kvalita měření, žádná vymyšlená historie ani přepis spotu, průměry vážené časem, začátek/konec, kWh s pokrytím. Čtecí ohraničené dotazy do stávající DB, využít samples a spolehlivé zdroje; agregace na serveru. Test prázdná/stará historie, díry, měření minuta/interval, DST, moduly, větší DB, PC/mobil, ochrana před ztrátou dat a bez zásahu do plánu.
 
### 10 — závěrečná akceptace
Provést souhrnnou regresi všech FIX a původních schválených R01–R19, porovnat implementaci se schváleným obrazem a scénáři včetně screenshotů PC/mobil, skutečně interaktivní výběr grafu, varianty reálného solveru a test upgrade z vydané 1.4.0 (a dříve podporovaných přímých verzí), zachování konfigurace/dat/záloh/modelu. Spustit dostupné offline, HA Core, Hassfest, zátěžové testy, CI; uvést přesná čísla a SHA, skutečné fyzické ověření zvlášť. Kritické nedostatky vrátit do příslušného bloku. Připravit changelog, dokumentaci, SHA256, konzistentní číslování a release pouze na výslovný pokyn, bez nové změny distribuce. Nepublikovat automaticky. Žádné nové vnější požadavky na uživatele bez důvodu.
 
## Rozsah mimo plán a známé výhrady
- TUV-NEXT-01 samostatná spirála B2: dříve povolený odklad, ne automaticky součást schválených 11 oprav. Zobrazování B2 a pumpy v UI není povolení nového hardwarového řízení.
- AUD-140-03/04/05: 15min fyzický prodej neověřen, stale guard riziko, týdenní HH:MM návrh. Prověřit v příslušných blocích, ne zavádět nesouvisející změny bez schválení. Přednost mají aktuální výslovná zadání.
- Zachovat maximální povolený nabíjecí výkon, 3 kW souběh EV, 4,6 kW smluvní limit, BMS/HDO, STOP/SIM/LIVE, výhradní vlastnictví, bezpečnou obnovu, ochrany bojlerů, schválené režimy, diagnostiku i data pro učení. Žádné fyzické povely v SIM, žádné vymyšlené hodnoty, nepoužívat návrh jako skutečný plán.
- Aktuální verze 1.4.0 není fyzicky akceptovaná. Doklady předchozí CI jsou historické; tento commit pouze dokumentace.
 
## Průběžný deník
| Datum | Blok | Stav | Důkaz / další krok |
|---|---|---|---|
| 2026-12-09 | Příprava | Zadání uzavřeno, vizuál schválen, 0/10 | Uložení dokumentace a obrazové rekonstrukce. Po pokynu vlastníka začít blok 01. |
| 2026-12-09 | 01 | Audit dokončen; nové charakterizační testy čekají na CI | [Baseline a návrh schémat](FIX_140_BLOK_01_BASELINE.md), test_post140_baseline.py; výchozí 989332a CI 48326978929: 464/428 OK/36 skipped, Core/storage/load success, katalog známé topics/license. 0/11 FIX implementováno; 0/10 uzavřeno do ověření nových testů. Další krok ověřit CI přesného commitu; teprve poté blok 02 na pokyn vlastníka. |
 
Po každém bloku zaznamenat přesné soubory, testy a výsledky, SHA/CI, stav FIX, výhrady a další krok do tohoto deníku a PREDANI.md. Pokud limit chatu, před přerušením zapsat přesný bod návratu. Nedeklarovat testy, které nebyly provedeny.

| 2026-12-09 | 01 | Uzavřeno s výhradami | SHA 1521ab7: full 48329813190 (466/430 OK/36 skipped/0 chyb), oba nové testy OK; Core 48329813233 oba OK, storage 48329813151 a load 48329813095 OK, Hassfest OK, katalog 48329813134 failure. 1/10 bloků, 0/11 FIX. Další 02 jen na pokyn. |

| 2026-12-09 | 02 | Implementace předána do CI | Tři polohy, kompatibilní uložení strategie, účinné strategie a existující bezpečnostní brány. Viz FIX_140_BLOK_02_BATERIE.md. Bez release; uzavření až po ověření. |

| 2026-12-09 | 02 | Technicky uzavřeno | SHA 1221259: full 48334926683 (473/437 OK/36 skipped/0 chyb), Core 48334926636 oba OK, storage 48334926769 a load 48334926730 OK, katalog 48334926710 failure. Fyzické ověření chybí. |
| 2026-12-09 | 03 | Implementace předána do CI | [FIX_140_BLOK_03_VARIANTY.md](FIX_140_BLOK_03_VARIANTY.md), nové hledání a preference. Neuzavřeno do ověření; žádný release. |

| 2026-12-09 | 03 | Technicky uzavřeno | SHA 70aeba0 full 48337732322: 480/444 OK/36 skipped/0 chyb, skutečný solver 1→1, 5→4, 10→4; 12 duplicit/3 zamítnutí z 19. Core 48337732008, storage 48337732016 a load 48337731976 OK; katalog 48337732013 failure. Fyzické ověření chybí. |
| 2026-12-09 | 04 | Implementace předána do CI | [FIX_140_BLOK_04_ROZLOZENI_NAPOJENI.md](FIX_140_BLOK_04_ROZLOZENI_NAPOJENI.md). Číselné pořadí, samostatná záložka, read-only test a filtry. Neuzavřeno do ověření, bez release. |

| 2026-12-09 | 04 | Technicky uzavřeno | SHA 89bab58 full 48347945730: 485/449 OK/36 skipped/0 chyb, nový browser 04 OK. Runtime stejný jako 05bdc33 (Core oba OK). Storage/load OK, katalog failure. |
| 2026-12-09 | 05 | Implementace předána do CI | [FIX_140_BLOK_05_DIAGNOSTIKA.md](FIX_140_BLOK_05_DIAGNOSTIKA.md). Čtyři úrovně, migrace NORMAL, kompaktní diagnostika. Bez release; ověřit regresi. |

| 2026-12-09 | 05 | Technicky uzavřeno | SHA 373204b full 48350128371: 492/456 OK/36 skipped/0 chyb, Core 48350128378, storage 48350128192/load 48350128286 OK, katalog 48350128284 failure. |
| 2026-12-09 | 06 | Implementace předána do CI | [FIX_140_BLOK_06_STATISTIKA.md](FIX_140_BLOK_06_STATISTIKA.md). Rozšířená evidence přípojky, fyzické toky, účel, jedna tabulka. Bez release; ověřit regresi. |

| 2026-12-09 | 06 | Technicky uzavřeno | SHA a249fca full 48368609449: 502/466 OK/36 skipped/0 chyb, Core 48368609467, storage 48368609463/load 48368609444 OK, katalog 48368609531 failure. |
| 2026-12-09 | 07 | Implementace předána do CI | [FIX_140_BLOK_07_DASHBOARD.md](FIX_140_BLOK_07_DASHBOARD.md). Neonové měření, BMS, stručný aktivní plán bez kandidáta. Bez release; ověřit regresi a vizuální akceptaci. |

| 2026-12-09 | 07 | Druhá regrese technicky uzavřena | 506/470 OK/36 skipped/0 chyb, SHA 61bd67b. [Snímek PC](ui-navrhy/dashboard-blok-07-pc-ci.jpg); podrobnosti v FIX_140_BLOK_07_DASHBOARD.md. |

| 2026-12-09 | 08 | Implementace předána do CI | [FIX_140_BLOK_08_SPOT.md](FIX_140_BLOK_08_SPOT.md). Přesné HDO, dva grafy, přímý výběr, měkká preference. Bez release; ověřit regresi. |

| 2026-12-09 | 08 | Technicky uzavřeno | 508/472 OK/36 skipped/0 chyb, SHA 8cc8afb, snímky PC/mobil a výhrady v FIX_140_BLOK_08_SPOT.md. |

| 2026-12-09 | 09 | Implementace předána do CI | [FIX_140_BLOK_09_HISTORIE.md](FIX_140_BLOK_09_HISTORIE.md). Čtecí API SQLite, minutový graf, detail intervalu, bez dalších grafů a bez povelů. |

| 2026-12-09 | 09 | Technicky uzavřeno, Core 48392452464 OK | 514/478 OK/36 skipped/0 chyb, SHA 74a66d8, skutečné screenshoty PC/mobil a výhrady v FIX_140_BLOK_09_HISTORIE.md. |

| 2026-12-09 | 10 | Zahájeno, doplněn test upgrade 1.4.0 | [Doklad](FIX_140_BLOK_10_FINAL.md), výchozí ba58ab4 full 514/478 OK/36 skipped; nový test čeká na CI. Bez release. |

| 2026-12-09 | 10 | Upgrade ověřen, souhrnná regrese a matice | SHA dffe177, full 514/478 OK/36 skipped, Core 48405955974 oba PASS včetně 1.4.0; nový souhrnný browser test čeká. |

| 2026-12-09 | 10 | Souhrnný browser prošel | SHA 15657c3 full 515/479 OK/36 skipped; snímky oříznuté testovacím hostem, formát -0 opraven, opakovat CI a vizuální akceptaci. |

| 2026-12-09 | 10 | Druhý browser prošel, úplné snímky | SHA 9599fbd full 515/479 OK/36 skipped; kontrast tabulky opraven, nový assert a plný backend timeline fixture, poslední CI čeká. |

| 2026-12-09 | 10 | Technicky uzavřeno, 10/10 | SHA 36f8936 full 48409523412 515/479 OK/36 skipped/0 chyb, Core 48409523629 oba PASS včetně v1.4.0, storage/load/Hassfest OK, katalog licence/topics. [Doklad a snímky](FIX_140_BLOK_10_FINAL.md). Bez release. |

## Nezávislý audit po bloku 10 — 2026-12-09
Vlastník požádal o hloubkovou analýzu. [Audit A01–A06](HLUBKOVY_AUDIT_PO_BLOKU_10.md), SHA 1460d2665f34c4e39dc12ba607d260348e939f12, poslední CI full 515/479 OK/36 skipped/0 chyb; Core/storage/load/Hassfest OK. Původní bloky technicky uzavřeny, nové nálezy otevřené; před release doporučena cílená oprava A01/A02 a účetnictví A03, ověřit A04–A06. Bez zásahu do runtime, verze nebo distribuce.

## Rozhodnutí vlastníka — 2026-12-09
Vydat dokončených 10/10 bloků jako standardní 1.4.1 bez dalších funkčních zásahů. A01–A06 a dlouhodobý replay odloženy. Vydání ověřit v GitHub Releases/latest.
