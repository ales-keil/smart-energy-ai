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

## 3a. Závazné doplnění vlastníka — nejvyšší priorita TUV v létě (2026-12-08)

**Požadavek:** v letním režimu musí být nejpozději k večeru alespoň jeden z obou bojlerů ohřátý na nejméně 55 °C podle platného měření. Vlastník chce samostatný přepínač „Prioritní ohřev bojleru“, při němž má TUV nejvyšší prioritu před ostatními plánovanými spotřebami energie, a to i za cenu nedodržení plánované energetické rezervy domácnosti. Nejde pouze o využití zbylého exportu po nabití baterie.

### Návrh funkční logiky (k upřesnění v TUV-01)
- Samostatný přepínač priority v letním režimu; při vypnutí beze změny běžné logiky vytěžování a stávajících priorit. Nastavitelný cílový čas večer (např. 18:00 nebo 19:00, zatím pouze příklad), cílová teplota podle zadání 55 °C. Volba preferovaného bojleru nebo automatického výběru podle dostupnosti, hydrauliky a potřebné energie; volba k potvrzení. Splnění je OR: platná teplota B1 >= 55 °C NEBO platná teplota B2 >= 55 °C v cílovém čase; nevyžadovat ohřev obou. Nepovažovat dosažení cíle dopoledne za automaticky splněný večerní požadavek.
- Po celý den spočítat zbývající energii a dobu ohřevu (objem, teplota, příkon, odhad ztrát a odběru vody; po získání dat zpřesňovat). Rezervovat potřebné energetické okno a plánovat ohřev s časovou rezervou. Při poklesu teploty, výrobě pod očekáváním, změně spotřeby nebo dostupnosti bojleru znovu přepočítat plán. Nečekat až na večer, jestliže by se cíl nestihl.
- Při zapnuté prioritě přidělit potřebnou disponibilní FVE nejprve TUV, před plánovaným dobíjením domácí baterie, auta a plánovaným prodejem. Skutečná okamžitá neodložitelná spotřeba domácnosti a elektrické limity zůstávají zohledněny. Plánovaná rezerva energie pro večerní spotřebu domácnosti může být kvůli cíli TUV snížena až na nulu; explicitně ukázat dopad v kWh a důvod. Je to výjimka z běžného pravidla rezervy, nikoli vypnutí bezpečnostního minima baterie, BMS, ochrany měniče, limitů fází, termostatu nebo STOP. Případná možnost využít již uloženou energii baterie nad bezpečnostním minimem se upřesní před implementací; neupravovat svévolně fyzické registry Deye/Zappi. Přednost realizovat v rámci společného plánovače a existující bezpečné koordinace, rozsah nezbytných změn řadiče nejprve odsouhlasit.
- Pokud předpověď nestačí, navrhnout včasný dohřev; zda uživatel povolí čerpání z baterie a/nebo placený odběr ze sítě, případně NT/nejlevnější spot před termínem, dosud nebylo rozhodnuto. Bez výslovného povolení nesmí prioritní režim svévolně spustit placený ohřev. Pokud při povolených zdrojích, příkonu, době nebo dostupnosti zařízení nelze cíle dosáhnout, zobrazit „Cíl TUV ohrožen“ s odhadem teploty v cílovém čase, deficitem energie a důvodem; žádná falešná garance.
- Po splnění cíle a zajištění jeho udržení do večera uvolnit zbytek energie do běžného pořadí baterie/auto/prodej. Druhý bojler pouze v rámci běžného vytěžování, pokud jeho ohřev není nutný pro splnění cíle. Přepočítat při odběru teplé vody nebo ztrátě platného měření. Nespínat zbytečně oba bojlery současně.
- UI: přepínač priority, cíl v °C, termín, vybraný bojler, aktuální teploty, odhad času dosažení cíle, zbývající kWh, stav splněno/plánováno/ohroženo, důvod přidělení priority a dopad na rezervu domácnosti. SIM pouze simuluje. V LIVE zachovat hardwarové a provozní ochrany.
- Akceptace: oba pod cílem a dostatek FVE; jeden již splňuje; ranní ohřev a odpolední odběr; prognóza nedostatku FVE; plánovaná rezerva domácnosti má přednost při vypnuté prioritě a ustoupí při zapnuté; souběh s plánem auta a prodeje; hardwarové minimum SOC nesmí ustoupit; placený dohřev povolen/zakázán; neplatná teplota, porucha relé, STOP a restart; dosažení 55 °C k cílovému času pouze z platného měření. Žádné skutečné fyzické příkazy v SIM.

## 4. Vytěžování FVE — návrh algoritmu
- Pracovat se společným energetickým rozpočtem, ne se dvěma nezávislými automatikami, které použijí stejný přebytek. Oddělit skutečný okamžitý přebytek od plánované výroby. Při nulovém exportu nepředpokládat automaticky dostupnou omezenou výrobu; potřebný údaj nebo bezpečný postup ověřit na konkrétním Deye.
- Zohlednit aktuální spotřebu, potvrzené běžící ohřevy, plánované nabíjení baterie/auta, požadovanou rezervu a limity soustavy; při zapnuté prioritě TUV platí výjimka pro plánovanou rezervu a pořadí dle 3a. Nepočítat zapnuté spotřebiče dvakrát. Nikdy automaticky nevynucovat změnu režimu Deye/Zappi; žádné nové zápisy do jejich registrů v rámci TUV.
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
- [ ] TUV-02: společný plán a algoritmus přebytků v SIM, sekvenční/paralelní rozpočet, ekonomika a prioritní večerní cíl alespoň jednoho bojleru 55 °C dle 3a.
- [ ] TUV-03: bezpečné ovládání obou bojlerů a cirkulace, potvrzení stavů, STOP/restart, samostatné přepínače.
- [ ] TUV-04: UI, diagnostika a akceptace; simulovat mrak, změnu SOC/NT, auto připojené i nabíjející, souběh, poruchu čidla, relé offline, restart, dosažení maxima, cirkulaci bez teplé vody; regresně prokázat nezměněné chování existujících režimů, bez fyzických příkazů v SIM a bez povinného nového mapování při upgradu.
Každý blok vyžaduje souhlas s rozsahem. Normální release pouze na výslovný pokyn, bez samovolné změny publikačního mechanismu.

## 8. Otevřené vstupy před implementací
Objemy a příkony obou zásobníků, zda jsou v sérii/paralelně či oddělené a odkud bere cirkulace; která zařízení skutečně spíná Sonoff/stykač; entity čidel a switchů, případná měření výkonů a vratky; přesný večerní termín (55 °C alespoň v jednom bojleru je již zadáno), výběr preferovaného bojleru, případné využití uložené energie baterie a placeného grid/NT dohřevu, detaily priorit v běžném režimu a příkonové limity. Nejvyšší priorita TUV a možnost vzdát se plánované domácí rezervy při zapnutém prioritním letním režimu jsou již rozhodnutí vlastníka, nikoli otevřený návrh. Nevyžadovat tyto údaje nyní pro samotný zápis požadavku.
