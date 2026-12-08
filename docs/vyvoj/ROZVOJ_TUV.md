# Budoucí rozvoj — TUV: dva bojlery, vytěžování FVE a cirkulace

Datum zadání: 2026-12-08. Stav: požadavek vlastníka evidován, návrh k upřesnění, **neimplementováno**. Navržená větev rozvoje 1.4.x (číslo a pořadí dosud neschváleno). Žádná změna vydané 1.3.10, Deye/Zappi, databáze nebo publikace.

## 1. Zadání a výchozí stav
- Vlastník má dva bojlery, teplotní čidlo v každém a cirkulační čerpadlo ovládané Sonoffem. Přesné spínací prvky obou bojlerů, schéma zapojení, případné čidlo vratné cirkulace a entity se upřesní před implementací; nepředpokládat konkrétní ID.
- Vydaná 1.3.10 již obsahuje volitelný letní režim (odhad přebytku pro jeden bojler): water, heater, heater_kw, water_target v nativním OptionsFlow a strings.json. Rozšířit tuto koncepci na samostatné dva zásobníky a řízení, nikoli vytvořit duplicitní konfiguraci nebo změnit současný odhad bez souhlasu.
- Cíl: dostupnost teplé vody, využití skutečně dostupné FVE, řízení nákladů a cirkulace bez zbytečných tepelných ztrát.

## 2. Návrh mapování v HA
| Zařízení | Nutné pro automatický ohřev / řízení | Volitelné |
|---|---|---|
| Bojler 1 | teplota (°C), samostatný ovládací switch/relé, jmenovitý příkon | měřený příkon/energie, objem, další čidla, fyzická zpětná vazba |
| Bojler 2 | totéž nezávisle | totéž |
| Cirkulační čerpadlo | Sonoff switch, nastavení časových oken a maximální doby běhu | čidlo vratné větve, měření příkonu, čidlo požadavku na vodu |
| Energie | stávající FVE, síť, baterie SOC/výkon, spotřeba, plán, HDO, ceny | limity fází dle dostupných měření |

Mapování výhradně v existující nativní HA konfiguraci, přehled v kartě Konfigurace napojení. Kontrolovat dostupnost, stáří a jednotky. Bez skutečného měření výkonu použít výslovně označený odhad jmenovitého příkonu s rezervou; skutečnou aktivaci a vypnutí nepotvrzovat pouze odhadem. Zachovat starou konfiguraci bez povinného zapnutí nového modulu.

## 3. Návrh režimů a nastavení
Každý bojler samostatně: povolit/zakázat automatiku, FVE přebytky, ekonomický/NT ohřev (volitelně), kombinace FVE + zajištění minimální teploty, ruční časově omezený požadavek. Režimy a pravidla placeného ohřevu schválí vlastník. Pro každý nastavit minimum, komfortní cíl, cíl přebytků, bezpečné maximum podle zařízení, hysterezi, příkon, prioritu, časová okna a minimální intervaly spínání. Nouzové dohřátí z gridu jen pokud výslovně povoleno. Hygienický režim dle výrobce a konkrétního zapojení; hodnoty a periodicitu neurčovat bez podkladů. Fyzický termostat a nezávislá tepelná ochrana zůstávají funkční.

## 4. Vytěžování FVE — návrh algoritmu
- Pracovat se společným energetickým rozpočtem, ne se dvěma nezávislými automatikami, které použijí stejný přebytek. Oddělit skutečný okamžitý přebytek od plánované výroby. Při nulovém exportu nepředpokládat automaticky dostupnou omezenou výrobu; potřebný údaj nebo bezpečný postup ověřit na konkrétním Deye.
- Zohlednit aktuální spotřebu, potvrzené běžící ohřevy, plánované nabíjení baterie/auta, požadovanou rezervu a limity soustavy. Nepočítat zapnuté spotřebiče dvakrát. Nikdy automaticky nevynucovat změnu režimu Deye/Zappi; žádné nové zápisy do jejich registrů v rámci TUV.
- Vybrat bojler podle uživatelem nastavené priority, nedostatku teploty a dostupného výkonu. Spustit první, ověřit stav a nový výkon; druhý pouze při zbylém výkonu a povoleném souběhu. Při nedostatku výkonu nejprve odpojit méně prioritní ohřev. Podporovat sekvenční ohřev i volitelný paralelní ohřev v rámci potvrzeného limitu.
- Časové potvrzení přebytku, hystereze výkonu a minimální zapnutí/vypnutí brání cvakání relé; bezpečnostní STOP má přednost. Při přechodu mraku, zahájení nabíjení auta či změně plánu přepočítat rozpočet. Nepřipustit trvalý odběr ze sítě nebo vybíjení baterie jen kvůli FVE ohřevu; výjimky pouze podle výslovně povoleného režimu a limitů. Konkrétní tolerance, priority vůči autu, baterii, prodeji a komfortu ponechat k rozhodnutí vlastníka.
- Ekonomický režim porovná alternativu NT/spot/prodej včetně ztrát a předpokládané teplotní potřeby; nepředstírat přesnou úsporu bez měření. Plán zohlední dostupnost TUV před požadovaným časem.

## 5. Cirkulace
Samostatný režim a karta. Časová okna (např. ráno/večer, hodnoty nastaví vlastník), ruční krátké spuštění, maximální běh a minimální pauza; pokud je čidlo vratky, ukončit po dosažení cíle, jinak časově. Povolení jen při dostupné teplé vodě z příslušného zásobníku / podle skutečné hydrauliky. Nepoužívat čerpadlo jako spotřebič na vytěžování přebytků, protože cirkulace může zvyšovat tepelné ztráty. Po restartu nevynucovat nepovolený běh, chybějící údaje nesmějí vést k neomezené cirkulaci.

## 6. UI, bezpečnost a diagnostika
- Volitelný modul TUV: samostatné karty Bojler 1, Bojler 2, Cirkulace, přehled dostupného výkonu a pořadí. První řádek stav + přepínač; teplota/cíl, příkon, stav relé, důvod zapnutí/vypnutí, plán, záznamy spotřeby. Nastavení ve stávajícím stylu (posuvník + přesný vstup, nápověda, PC/mobil). Žádné přestavění stávajících panelů.
- STOP / SIM / PRODUKCE společné s integrací: SIM nikdy neposílá příkazy relé. V PRODUKCI pouze výslovně aktivované, správně namapované zařízení. Chybná/zastaralá teplota, neznámý stav nebo nepotvrzený příkaz blokuje nový ohřev; bezpečný postup vypnutí a hlášení, nepředstírat fyzické potvrzení, zachovat manuální/termostatickou ochranu. Ověřit relé/stykač a elektrické dimenzování kvalifikovanou osobou; nepředpokládat, že Sonoff smí přímo spínat spirálu.
- Zaznamenávat teploty, přebytky, plán a odchylku, důvody odmítnutí, požadované a potvrzené spínání, spotřebu a odhad nákladů, běh cirkulace a chyby do existujícího auditu. Reálné měření oddělit od odhadu/SIM. Žádné nové paralelní úložiště bez schválení.

## 7. Navržené implementační bloky (až na pokyn vlastníka)
- [ ] TUV-01: upřesnit zapojení, HA mapování, bezpečnostní podmínky, priority, parametry a návrh karet.
- [ ] TUV-02: společný plán a algoritmus přebytků v SIM, sekvenční/paralelní rozpočet, ekonomika.
- [ ] TUV-03: bezpečné ovládání obou bojlerů a cirkulace, potvrzení stavů, STOP/restart, samostatné přepínače.
- [ ] TUV-04: UI, diagnostika a akceptace; simulovat mrak, změnu SOC/NT, auto připojené i nabíjející, souběh, poruchu čidla, relé offline, restart, dosažení maxima, cirkulaci bez teplé vody; regresně prokázat nezměněné chování existujících režimů, bez fyzických příkazů v SIM a bez povinného nového mapování při upgradu.
Každý blok vyžaduje souhlas s rozsahem. Normální release pouze na výslovný pokyn, bez samovolné změny publikačního mechanismu.

## 8. Otevřené vstupy před implementací
Objemy a příkony obou zásobníků, zda jsou v sérii/paralelně či oddělené a odkud bere cirkulace; která zařízení skutečně spíná Sonoff/stykač; entity čidel a switchů, případná měření výkonů a vratky; teploty a časové požadavky, priority při souběhu FVE/auto/baterie/prodej, povolení grid/NT a příkonové limity. Nevyžadovat tyto údaje nyní pro samotný zápis požadavku.
