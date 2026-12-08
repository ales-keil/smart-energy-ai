# Budoucí rozvoj — TUV: dva bojlery, vytěžování FVE a cirkulace

Datum zadání: 2026-12-08. Stav: požadavek vlastníka evidován, návrh k upřesnění, **neimplementováno**. Navržená větev rozvoje 1.4.x (číslo a pořadí dosud neschváleno). Žádná změna vydané 1.3.10, Deye/Zappi, databáze nebo publikace.

## 1. Zadání a výchozí stav
- Vlastník má dva bojlery, teplotní čidlo v každém a cirkulační čerpadlo ovládané Sonoffem. Bojler 1 je hlavní zdroj tepla a má provozní minimum 43 °C. Bojler 2 se v tomto režimu ohřívá přenosem tepla z bojleru 1 při zapnutém cirkulačním čerpadle. Nejde o dva nezávislé elektrické ohřevy. Přesné zapojení, spínací prvek B1, případné další zdroje, čidla a entity upřesnit před implementací; nepředpokládat konkrétní ID.
- Vydaná 1.3.10 již obsahuje volitelný letní režim (odhad přebytku pro jeden bojler): water, heater, heater_kw, water_target v nativním OptionsFlow a strings.json. Rozšířit tuto koncepci na dva tepelně propojené zásobníky a řízení B1 a čerpadla, nikoli vytvořit duplicitní konfiguraci nebo změnit současný odhad bez souhlasu.
- Cíl: dostupnost teplé vody, využití skutečně dostupné FVE, řízení nákladů a cirkulace bez zbytečných tepelných ztrát.

## 2. Návrh mapování v HA
| Zařízení | Nutné pro automatický ohřev / řízení | Volitelné |
|---|---|---|
| Bojler 1 | teplota (°C), samostatný ovládací switch/relé, jmenovitý příkon (výchozí 2000 W, editovatelný) | měřený příkon/energie, objem, další čidla, fyzická zpětná vazba |
| Bojler 2 | teplota (°C), ohřev přes cirkulační čerpadlo | objem, další čidla; nevyžadovat samostatné topné relé |
| Cirkulační čerpadlo | Sonoff switch, nastavení časových oken a maximální doby běhu | čidlo vratné větve, měření příkonu, čidlo požadavku na vodu |
| Energie | stávající FVE, síť, baterie SOC/výkon, spotřeba, plán, HDO, ceny | limity fází dle dostupných měření |

Mapování výhradně v existující nativní HA konfiguraci, přehled v kartě Konfigurace napojení. Kontrolovat dostupnost, stáří a jednotky. Bez skutečného měření výkonu použít výslovně označený odhad jmenovitého příkonu s rezervou; skutečnou aktivaci a vypnutí nepotvrzovat pouze odhadem. Zachovat starou konfiguraci bez povinného zapnutí nového modulu.

## 3. Návrh režimů a nastavení
Bojler 1: povolit/zakázat automatiku, FVE přebytky, prioritní FVE ohřev a mimořádný NT dohřev pouze dle §3b. Bojler 2: povolit/zakázat přenos tepla čerpadlem podle §3c. Původní návrh běžného ekonomického/NT/spot ohřevu se na základě rozhodnutí vlastníka ruší. Ani ruční časově omezený požadavek nesmí obejít schválení NT či povolený zdroj energie. Nastavit minimum B1 43 °C, komfortní cíl, cílové teploty, bezpečné maximum podle zařízení, hystereze, příkon B1 a čerpadla, časová okna a minimální intervaly spínání. Minimum B2 není zadáno. Nouzové dohřátí ze sítě výhradně v NT a až po individuálním ručním schválení dle §3b. Hygienický režim dle výrobce a konkrétního zapojení; hodnoty a periodicitu neurčovat bez podkladů. Fyzický termostat a nezávislá tepelná ochrana zůstávají funkční.

## 3a. Závazné doplnění vlastníka — nejvyšší priorita TUV v létě (2026-12-08)

**Požadavek:** v letním režimu musí být nejpozději k večeru alespoň jeden z obou bojlerů ohřátý na nejméně 55 °C podle platného měření. Vlastník chce samostatný přepínač „Prioritní ohřev bojleru“, při němž má TUV nejvyšší prioritu před ostatními plánovanými spotřebami energie, a to i za cenu nedodržení plánované energetické rezervy domácnosti. Nejde pouze o využití zbylého exportu po nabití baterie.

### Návrh funkční logiky (k upřesnění v TUV-01)
- Samostatný přepínač priority v letním režimu; při vypnutí beze změny běžné logiky vytěžování a stávajících priorit. Nastavitelný cílový čas večer (např. 18:00 nebo 19:00, zatím pouze příklad), cílová teplota podle zadání 55 °C. Elektrický ohřev plánovat pro B1; B2 je tepelně závislý na B1 a čerpadle, nikoli alternativní nezávislý zdroj. Splnění je OR: platná teplota B1 >= 55 °C NEBO platná teplota B2 >= 55 °C v cílovém čase; nevyžadovat ohřev obou. Nepovažovat dosažení cíle dopoledne za automaticky splněný večerní požadavek.
- Po celý den spočítat zbývající energii a dobu ohřevu (objem, teplota, příkon, odhad ztrát a odběru vody; po získání dat zpřesňovat). Rezervovat potřebné energetické okno a plánovat ohřev s časovou rezervou. Při poklesu teploty, výrobě pod očekáváním, změně spotřeby nebo dostupnosti bojleru znovu přepočítat plán. Nečekat až na večer, jestliže by se cíl nestihl.
- Při zapnuté prioritě přidělit potřebnou disponibilní FVE nejprve TUV, před plánovaným dobíjením domácí baterie, auta a plánovaným prodejem. Skutečná okamžitá neodložitelná spotřeba domácnosti a elektrické limity zůstávají zohledněny. Plánovaná rezerva energie pro večerní spotřebu domácnosti může být kvůli cíli TUV snížena až na nulu; explicitně ukázat dopad v kWh a důvod. Je to výjimka z běžného pravidla rezervy, nikoli vypnutí bezpečnostního minima baterie, BMS, ochrany měniče, limitů fází, termostatu nebo STOP. Vybíjení domácí baterie kvůli TUV se nepovoluje; plánovaná rezerva může ustoupit přesměrováním aktuální FVE, nikoli cíleným odběrem z baterie; neupravovat svévolně fyzické registry Deye/Zappi. Přednost realizovat v rámci společného plánovače a existující bezpečné koordinace, rozsah nezbytných změn řadiče nejprve odsouhlasit.
- Pokud předpověď nestačí, upozornit na ohrožení cíle; výjimečný NT dohřev lze navrhnout pouze při kritickém stavu podle §3b a vyžádat individuální schválení před spuštěním. Nedosažení 55 °C samo o sobě neopravňuje k placenému ohřevu. Pokud při povolených zdrojích, příkonu, době nebo dostupnosti zařízení nelze cíle dosáhnout, zobrazit „Cíl TUV ohrožen“ s odhadem teploty v cílovém čase, deficitem energie a důvodem; žádná falešná garance.
- Po splnění cíle a zajištění jeho udržení do večera uvolnit zbytek energie do běžného pořadí baterie/auto/prodej. Přenos tepla do B2 plánovat podle §3c tak, aby neohrozil minimum B1 ani večerní cíl. Přepočítat při odběru teplé vody nebo ztrátě platného měření.
- UI: přepínač priority, cíl v °C, termín, stav elektrického ohřevu B1 a přenosu do B2, aktuální teploty, odhad času dosažení cíle, zbývající kWh, stav splněno/plánováno/ohroženo, důvod přidělení priority a dopad na rezervu domácnosti. SIM pouze simuluje. V LIVE zachovat hardwarové a provozní ochrany.
- Akceptace: oba pod cílem a dostatek FVE; jeden již splňuje; ranní ohřev a odpolední odběr; prognóza nedostatku FVE; plánovaná rezerva domácnosti má přednost při vypnuté prioritě a ustoupí při zapnuté; souběh s plánem auta a prodeje; hardwarové minimum SOC nesmí ustoupit; placený dohřev povolen/zakázán; neplatná teplota, porucha relé, STOP a restart; dosažení 55 °C k cílovému času pouze z platného měření. Žádné skutečné fyzické příkazy v SIM.

## 3b. Závazné doplnění vlastníka — výhradně FVE, kritická hranice 43 °C a schvalovaný NT (2026-12-08)

**Rozhodnutí vlastníka:** běžný ohřev bojlerů pouze z aktuální výroby FVE. Výjimka jedině ve velmi kritickém stavu z nízkého tarifu (NT), nejprve upozornění a ruční schválení. Nejnižší povolená teplota 43 °C, večerní komfortní cíl alespoň jednoho bojleru 55 °C. Pravidlo má přednost před dřívějšími návrhy automatického NT, spotového nebo bateriového dohřevu. Prioritní ohřev může spotřebovat energii z FVE, která by jinak tvořila plánovanou rezervu domácnosti; nesmí kvůli tomu cíleně vybíjet baterii ani automaticky odebírat ze sítě.

### Návrh kritické logiky k potvrzení v TUV-01
- 43 °C je provozní minimum výhradně bojleru 1, nikoliv hygienická teplota zásobníku. Kritický stav vyhodnocovat podle B1 bez ohledu na teplotu B2. Samotná nízká teplota B2 není důvodem k placenému dohřevu.
- Při hrozbě poklesu pod 43 °C a nedostatečné očekávané FVE předem upozornit, aby bylo možné využít nejbližší dostupné okno NT. Nesplnění cíle 55 °C bez ohrožení minima znamená upozornění, nikoli automatický požadavek placeného dohřevu. Kritický stav vyhodnocovat podle platných měření a předpovědi; při nejistotě uvést důvod a neodesílat fyzický povel.
- Návrh jednotlivého schválení v HA (akční notifikace na telefon + stav a schválení/zamítnutí v kartě TUV): zobrazit teploty obou bojlerů, B1 jako zdroj ohřevu, důvod, navrženou cílovou teplotu, interval NT, očekávané kWh a náklady. Návrhový výchozí rozsah nouzového ohřevu pouze na obnovení minima 43 °C s nezbytnou hysterezí; případný vyšší schválený cíl a hysterezi upřesnit. Schválení jednorázové a časově omezené na konkrétní požadavek, bojler 1, cíl a platné NT; žádné trvalé povolení. Zamítnutí, nedoručená notifikace, žádná odpověď, vypršení platnosti nebo ztráta NT = žádný placený ohřev. Před spuštěním znovu ověřit potřebu, čidla, dostupnost NT a ochrany; při dosažení cíle, konci NT či STOP ukončit. Pokud FVE potřebu mezitím pokryje, zrušit nepotřebný dohřev. Změněný požadavek mimo schválený rozsah vyžaduje nové schválení.
- Odběr VT, spotový ohřev mimo NT a záměrný ohřev z baterie nejsou povoleny. Ani vyšší priorita, ruční spuštění, restart, neplatná teplota nebo nedostatek FVE toto pravidlo neobchází. Při výpadku měření zablokovat nový ohřev; u FVE režimu rychle omezit/vypnout při nepovoleném odběru a zdokumentovat krátké přechodové odchylky bez slibu nulového okamžitého importu. SIM nikdy nespíná relé.
- 43 °C je požadovaná nejnižší provozní teplota, fyzicky ji nelze garantovat bez zdroje, souhlasu a funkčního zařízení. Stav kritické teploty musí zůstat viditelný i při neschváleném dohřevu. Hygienickou ochranu TUV dle výrobce a konkrétního rozvodu řešit samostatně, 43 °C není hygienický cíl.
- Audit: záznam vzniku kritického stavu, upozornění, návrhu, souhlasu/zamítnutí, platnosti, přepočtu, skutečného NT, spínání, spotřeby a výsledku. Testy: dostatek FVE, nedosažení 55 při zachování 43, předpovězený a skutečný pokles pod 43, B1 pod 43 °C při teplém B2, B2 studený při B1 nad minimem, souhlas v NT, souhlas mimo NT, žádný souhlas/zamítnutí, vypršení, restart, návrat FVE, konec NT, žádný cílený odběr z baterie, nezměněné ostatní režimy.

## 3c. Závazné upřesnění vlastníka — B1 hlavní zásobník, B2 ohřívaný cirkulací (2026-12-08)

**Rozhodnutí vlastníka:** hranice 43 °C platí pouze pro bojler 1. Bojler 2 se nahřívá spuštěním cirkulačního čerpadla (Sonoff), které přenáší teplo z B1 do B2. Čidlo teploty je v každém zásobníku. Z toho vyplývá řízení jednoho elektrického ohřevu B1 a tepelného přenosu do B2, nikoli dvou nezávislých elektrických spotřebičů. Předchozí návrhy nezávislého ohřevu B2 jsou tím nahrazeny. Cíl alespoň jednoho zásobníku 55 °C k večeru, priorita TUV a schvalovaný kritický NT pouze pro B1 zůstávají.

### Návrh algoritmu přenosu (parametry k potvrzení)
- B1 ohřívat z FVE podle §3a a §3b. Cirkulaci pro nahřívání B2 spouštět pouze při platných teplotách obou zásobníků a dostatečném kladném rozdílu T1 - T2. B1 musí mít tepelnou rezervu nad 43 °C i pro předpokládaný pokles během přenosu; 43 °C není spínací teplota čerpadla. Pokud je aktuálně ohrožen večerní cíl, nepřenášet teplo tak, aby se situace zhoršila. Případný současný elektrický ohřev B1 a přenos do B2 zahrnout do bilance.
- Po spuštění sledovat T1, T2, potvrzený stav Sonoffu a dobu běhu. Ukončit při dosažení cíle B2, malém/nepříznivém rozdílu teplot, hrozícím poklesu B1 pod 43 °C (vypínat s rezervou), ohrožení večerního cíle, překročení limitu doby, chybě čidla, STOP či nepotvrzeném běhu. Hysterezi rozdílu a rezervu B1 nastavit podle naměřené tepelné dynamiky; konkrétní hodnoty dosud nezadány.
- Čerpadlo není zdroj tepla. Energie se přenáší ze zásoby B1, nikoli vytváří v B2. Při výpočtu započítat tepelné ztráty, objemy a příkon čerpadla, nepočítat druhou topnou spirálu. Cíl 55 °C nelze garantovat současným ochlazením obou zásobníků; rozhodovat podle platného měření a předpokládaného průběhu do večera. Při nedostatku FVE nesmí přenos vyvolat automatický placený dohřev B1. Kritický NT pouze dle §3b.
- Karta B2 zobrazuje teplotu, stav přenosu, důvod čekání, cíl (upřesnit) a odhad doby. Karta cirkulace ukazuje režim nahřívání B2, potvrzený stav a důvod vypnutí. Časové režimy komfortní cirkulace, pokud jsou na stejném okruhu skutečně možné, nesmějí obejít ochranu B1 a musí se potvrdit podle zapojení.
- Akceptace: B1 dostatečně teplý a B2 chladnější; oba stejně teplé; B1 chladnější než B2; B1 blízko 43 °C; B1 pod minimem, i pokud je B2 teplý; B2 dosáhne cíle; přenos ohrozí večerních 55 °C; FVE ohřev B1 a čerpadlo současně; výpadek čidla/Sonoffu, restart/STOP; žádný druhý elektrický ohřev ani neodsouhlasený NT.

## 3d. Závazné doplnění vlastníka — nastavitelnost a dynamické vytěžování B2 (2026-12-08)

**Rozhodnutí vlastníka:** všechny provozní hodnoty TUV musí být nastavitelné z UI, žádné pevně zakódované teploty, časové či výkonové prahy. Elektrický příkon hlavního bojleru je přibližně 2 kW (výchozí editovatelných 2000 W, nikoli ověřené měření). B2 slouží především k vytěžování FVE a má být zahrnut do dynamického plánování společně s B1 a čerpadlem. Výchozí hodnoty 43 °C pro minimum B1 a 55 °C pro večerní cíl jsou nastavitelnými provozními parametry; fyzické bezpečnostní meze, STOP a pravidlo schvalovaného NT nejsou uživatelsky obcházitelné.

### Parametry v nastavení (výchozí hodnoty a jednotky)
| Parametr | Výchozí hodnota / požadavek |
|---|---|
| Minimum B1 | 43 °C, editovatelné |
| Večerní komfortní cíl alespoň jednoho zásobníku | 55 °C, editovatelné |
| Termín večerního cíle | volba času, zatím neurčen |
| Maximální teploty B1 a B2, cílová teplota B2 | podle zařízení a požadavku vlastníka, editovatelné v bezpečném rozsahu |
| Jmenovitý elektrický příkon B1 | 2000 W, editovatelné; skutečný příkon z měření, je-li k dispozici |
| Objem B1 a B2, příkon čerpadla | editovatelné; dosud neznámé |
| Rozdíl T1-T2 pro start a stop čerpadla | dva editovatelné prahy v °C, hodnoty neurčeny |
| Tepelná rezerva nad minimem B1 pro přenos, hystereze teplot | editovatelné v °C, hodnoty neurčeny |
| Výkonová rezerva, tolerance přechodových odchylek, čas potvrzení přebytku, hystereze výkonu | editovatelné v W/s, bezpečně validované |
| Minimální doba běhu/pauzy a maximální doba běhu B1/čerpadla | editovatelné v s/min, STOP a ochranné vypnutí mají přednost |
| Cíl mimořádného NT dohřevu B1, platnost schválení, předstih upozornění | editovatelné, schválení nadále individuální a omezené na NT |
| Přepočet plánu, časová rezerva a parametry odhadu tepelného přenosu a ztrát | editovatelné; automaticky odhadované hodnoty označit a umožnit korekci |
| Povolit TUV, prioritní B1, vytěžování B2, časová okna a běžné priority | samostatné přepínače a příslušné volby |

Číselné nastavení ve stávajícím stylu posuvník + přesný vstup + jednotka + nápověda; časy odpovídajícím ovladačem. Validovat vztahy mezi minimem, cíli, maximem a hysterezí i bezpečný rozsah zařízení. Konfiguraci zahrnout do stávajících revizí, záloh a přepočtů. Dosud neznámé hodnoty neprezentovat jako naměřené nebo schválené; potvrdit v TUV-01. Při změně nastavení přepočítat plán, nepřepsat existující souhlas NT mimo jeho původní rozsah.

### Dynamické plánování B2 jako tepelného úložiště FVE
- B2 je flexibilní zásobník přebytků, bez povinného každodenního cíle nebo samostatné elektrické spirály. Plánovač průběžně hledá vhodné okno pro ohřev B1 z FVE a přenos tepla do B2, i souběžně, pokud to dovolí výkonový a tepelný rozpočet. B1 může být při vytěžování opakovaně dohříván z FVE a čerpadlo přenáší teplo do B2, aby se uvolnila tepelná kapacita B1 pro další dostupnou solární energii.
- Základní přednost: nastavené minimum B1 a večerní cíl alespoň jednoho zásobníku; další ohřev B2 až podle skutečných/předpovězených přebytků a volné tepelné kapacity. Po splnění prioritního cíle nepřidělovat B2 automaticky stejnou absolutní prioritu jako kritickému B1; běžné pořadí vůči baterii, autu a prodeji nastavitelné. B2 nesmí uměle vyvolat kritický NT požadavek ani spotřebovat energii schváleného nouzového ohřevu B1 na vytěžování.
- Počítat aktuální T1, T2, objemy, zbývající tepelnou kapacitu, přibližně 2kW příkon B1, průběh FVE a spotřeby domácnosti, plán baterie/auta/prodeje, očekávaný odběr a tepelné ztráty. Předpověď je plán, nikoli potvrzení dostupného výkonu: zapnutí B1 musí být ověřeno podle okamžitého dostupného výkonu a nastavených rezerv. Při nedostatku FVE omezit/vypnout elektrický ohřev bez neodsouhlaseného odběru ze sítě/baterie.
- Přepočítávat v nastavitelném intervalu i při významných změnách FVE, spotřeby, obou teplot, stavu čerpadla/relé, připojení nebo nabíjení auta a plánu. Učit se odhad skutečné rychlosti ohřevu B1, přenosu do B2 a ochlazování z platných měření; oddělit odhady a skutečné hodnoty, nepředstírat přesnost bez dat. Základní odhad elektrické energie pro B1: 2 kWh za hodinu nepřetržitého běhu při jmenovitých 2 kW, nikoli skutečně potvrzená spotřeba.
- V UI zobrazit plánované a skutečné intervaly ohřevu B1 a přenosu do B2, očekávané teploty, odhad využitých kWh FVE, zbývající tepelnou kapacitu a důvod každého přepočtu/spuštění/odkladu. Zachovat společné SIM/STOP/PRODUKCE a audit.
- Akceptace: změna všech provozních parametrů bez zásahu do kódu; změna příkonu změní výkonový rozpočet a dobu ohřevu; průběžný ohřev B1 a přenos B2 při přebytku, omezení při mraku nebo autu, dodržení minima B1 a večerního cíle, B2 plný, žádné FVE, nedostupná čidla, restart, zamítnutý NT; žádné nové fyzické příkazy v SIM. Nepřidávat nové funkce mimo TUV.

## 4. Vytěžování FVE — návrh algoritmu
- Pracovat se společným energetickým a tepelným rozpočtem B1, B2 a čerpadla. Oddělit skutečný okamžitý přebytek od plánované výroby. Při nulovém exportu nepředpokládat automaticky dostupnou omezenou výrobu; potřebný údaj nebo bezpečný postup ověřit na konkrétním Deye.
- Zohlednit aktuální spotřebu, potvrzené běžící ohřevy, plánované nabíjení baterie/auta, požadovanou rezervu a limity soustavy; při zapnuté prioritě TUV platí výjimka pro plánovanou rezervu a pořadí dle 3a. Nepočítat zapnuté spotřebiče dvakrát. Nikdy automaticky nevynucovat změnu režimu Deye/Zappi; žádné nové zápisy do jejich registrů v rámci TUV.
- Elektricky ohřívat B1 podle dostupné FVE a priority; B2 nahřívat pouze přenosem podle §3c. Případný souběh B1 a čerpadla ověřit společným rozpočtem; nepředpokládat druhé topné těleso.
- Časové potvrzení přebytku, hystereze výkonu a minimální zapnutí/vypnutí brání cvakání relé; bezpečnostní STOP má přednost. Při přechodu mraku, zahájení nabíjení auta či změně plánu přepočítat rozpočet. Nepřipustit trvalý odběr ze sítě nebo vybíjení baterie jen kvůli FVE ohřevu; jedinou výjimkou je individuálně schválený kritický NT dohřev dle §3b. Konkrétní tolerance a běžné priority mimo prioritní režim potvrdit s vlastníkem.
- Ekonomické vyhodnocení porovná využití FVE a prodej; náklady NT odhadne pouze pro mimořádný návrh ke schválení. Neplánovat běžné placené nebo spotové ohřevy; nepředstírat přesnou úsporu bez měření. Plán zohlední dostupnost TUV před požadovaným časem.

## 5. Cirkulace
Primární funkce čerpadla v tomto zadání je nahřívání B2 dle §3c. Samostatný režim a karta. Případné další funkce komfortní cirkulace pouze po potvrzení hydrauliky; časová okna (např. ráno/večer, hodnoty nastaví vlastník), ruční krátké spuštění, maximální běh a minimální pauza; pokud je čidlo vratky, ukončit po dosažení cíle, jinak časově. Povolení jen při dostupné teplé vodě z příslušného zásobníku / podle skutečné hydrauliky. Čerpadlo používat pro účelný přenos tepla do B2, nikoli jako umělou elektrickou zátěž na vytěžování přebytků; přenos může zvyšovat tepelné ztráty. Po restartu nevynucovat nepovolený běh, chybějící údaje nesmějí vést k neomezené cirkulaci.

## 6. UI, bezpečnost a diagnostika
- Volitelný modul TUV: samostatné karty Bojler 1, Bojler 2, Cirkulace, přehled dostupného výkonu a pořadí. První řádek stav + přepínač; teplota/cíl, příkon, stav relé, důvod zapnutí/vypnutí, plán, záznamy spotřeby. Nastavení ve stávajícím stylu (posuvník + přesný vstup, nápověda, PC/mobil). Žádné přestavění stávajících panelů.
- STOP / SIM / PRODUKCE společné s integrací: SIM nikdy neposílá příkazy relé. V PRODUKCI pouze výslovně aktivované, správně namapované zařízení. Chybná/zastaralá teplota, neznámý stav nebo nepotvrzený příkaz blokuje nový ohřev; bezpečný postup vypnutí a hlášení, nepředstírat fyzické potvrzení, zachovat manuální/termostatickou ochranu. Ověřit relé/stykač a elektrické dimenzování kvalifikovanou osobou; nepředpokládat, že Sonoff smí přímo spínat spirálu.
- Zaznamenávat teploty, přebytky, plán a odchylku, důvody odmítnutí, požadované a potvrzené spínání, spotřebu a odhad nákladů, běh cirkulace a chyby do existujícího auditu. Reálné měření oddělit od odhadu/SIM. Žádné nové paralelní úložiště bez schválení.

## 7. Navržené implementační bloky (až na pokyn vlastníka)
- [ ] TUV-01: upřesnit zapojení, HA mapování, bezpečnostní podmínky, priority, všechny editovatelné parametry dle 3d a návrh karet.
- [ ] TUV-02: dynamický společný plán a algoritmus přebytků v SIM, společný tepelný rozpočet B1/B2 a čerpadla dle 3c–3d, B2 jako flexibilní tepelné úložiště FVE, ekonomika a prioritní večerní cíl alespoň jednoho bojleru 55 °C dle 3a, provozní minimum B1 43 °C a výhradně FVE s mimořádným schvalovaným NT dle 3b.
- [ ] TUV-03: bezpečné ovládání elektrického ohřevu B1 a cirkulačního přenosu do B2, potvrzení stavů, STOP/restart, samostatné přepínače, upozornění a jednorázové schvalování kritického NT dohřevu.
- [ ] TUV-04: UI, diagnostika a akceptace; simulovat mrak, změnu SOC/NT, auto připojené i nabíjející, souběh, poruchu čidla, relé offline, restart, dosažení maxima, cirkulaci bez teplé vody; regresně prokázat nezměněné chování existujících režimů, bez fyzických příkazů v SIM a bez povinného nového mapování při upgradu.
Každý blok vyžaduje souhlas s rozsahem. Normální release pouze na výslovný pokyn, bez samovolné změny publikačního mechanismu.

## 8. Otevřené vstupy před implementací
Objemy obou zásobníků, potvrzení skutečného příkonu ohřevu B1 (výchozí odhad 2000 W) a příkon čerpadla, přesná hydraulika přenosu B1 → B2 a případné další využití cirkulace; entity obou čidel, relé B1 a Sonoffu čerpadla, případná měření výkonů a vratky; přesný večerní termín (55 °C alespoň v jednom bojleru je již zadáno), cíl B2, rozdíl teplot pro zapnutí/vypnutí čerpadla, tepelná rezerva nad minimem B1 43 °C, hysterezi a cílovou teplotu individuálně schváleného kritického NT dohřevu B1, detaily priorit v běžném režimu a příkonové limity. Nejvyšší priorita TUV a možnost vzdát se plánované domácí rezervy při zapnutém prioritním letním režimu jsou již rozhodnutí vlastníka, nikoli otevřený návrh. Nevyžadovat tyto údaje nyní pro samotný zápis požadavku.
