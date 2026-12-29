# REQ-SOUBEH-PREDEHREV-20261222 — schválený plán oprav po 1.4.10
22.12.2026; doplněno 23.12.2026. 28. 12. 2026 dokončeno 8/8 a vydáno jako [1.4.11](https://github.com/ales-keil/smart-energy-ai/releases/tag/v1.4.11). Fyzické ověření otevřené. Nahrazuje předchozí čtyřblokový plán. Analýza logů již proběhla; neopakovat ji jako samostatný blok. Neporovnávat s 2.6.4. Pouze nativní integrace, bez simulace a starých helperů.

## 01 — Zappi: řízení přechodových stavů
- [x] Jednotný stavový automat požadavek → čekání → potvrzení režimu → případné čekání na odběr → provoz. Rozlišit potvrzení FAST a skutečné nabíjení.
- [x] Neposílat FAST/STOP, pokud již platí požadovaný režim; neduplikovat čekající povely. Sjednotit timeouty, návrh 180 s pro potvrzení režimu ověřit při implementaci. Během čekání nepovažovat přechodový stav či nulový odběr za poruchu.
- [x] Před vyhodnocením timeoutu znovu načíst stav; potvrzený FAST nesmí bez platného důvodu přejít do STOP. Oddělit timeout režimu a odběru. Bez cyklení FAST/STOP; bezpečnostní STOP má přednost.
- [x] Každý STOP musí mít konkrétní důvod a vstupní hodnoty dle bloku 05; základní logování zavést již v tomto bloku.

- [x] Dva nezávislé timeouty: potvrzení FAST (návrh 180 s) a zahájení odběru po potvrzení FAST (návrh dalších 180 s). Druhý časovač začíná až potvrzením FAST. Po jeho uplynutí logovat konkrétní stav, ověřit připojení, SOC a požadavek; samotný nulový odběr není důvod STOP, zejména při předehřevu. Oba timeouty ověřit při implementaci.

### Blok 01 · 27. 12. 2026 · REQ-ZAPPI-01-20261227

Povel FAST čeká na čerstvé potvrzení režimu. Při nepotvrzeném režimu platí dosavadní nejvýše tři pokusy po 180 s. Dalších 180 s na odběr běží od potvrzení FAST. Po této době zůstává při platném požadavku FAST i při 0 W. Řadič zaznamená čekání jednou a dál sleduje výkon. Bezpečnostní STOP má přednost, včetně zrušení dosud nepotvrzeného FAST. [Testy](../../test_zappi_transitions.py) a [předání](PREDANI.md). Ověření na instalaci zůstává otevřené.

## 02 — Souběh EV a domácí baterie
- [x] Společný arbitr řízení Deye/Zappi, současné požadavky plánu baterie a EV nesmí být vzájemně výlučné. Zachovat ruční schválený plán.
- [x] Ukončení jedné akce nesmí zastavit druhou. Zabránit vybíjení domácí baterie do EV v NT (výjimka letní předehřev). Zabránit konfliktům vlastníků registrů, obnovovat pouze hodnoty již nepotřebné jinou akcí.
- [x] Kontrolovat připojení EV, aktuální/cílový SOC EV i domácí baterie, skutečný a požadovaný výkon. EV odpojeno nebo SOC >= cíl: bez speciálního limitu souběhu, výjimka aktivní předehřev.

- [x] Chyba Deye nesmí automaticky ukončit EV a chyba Zappi nesmí automaticky ukončit nabíjení baterie; nezávislé bezpečnostní ochrany zachovat.

### Blok 02 · 27. 12. 2026 · REQ-SOUBEH-02-20261227

Společná transakce uchovává původní hodnoty každého registru. Při ukončení EV zůstane kompatibilní program Grid zapnutý. Po potvrzeném STOP se vrací proud a nastaví výkon z aktuálního plánu. Při skončení baterie zůstává oprávněný FAST a ochrana Low SOC. Platí také pro změny pořadí startu. Nezávislé časové hranice, kontrola obou SOC, dostupnosti a výkonů. Změny plánování registrů v bloku 03 a regulace Grid v bloku 04 zůstávají otevřené. Předehřev včetně letní výjimky je předmětem bloku 06 a dosud není aktivní. [Scénáře](../../test_coexistence.py) · [předání](PREDANI.md).

## 03 — Deye: správné nastavení a ověření
- [x] Grid Charging, Grid Charging Current A, maximální nabíjecí proud pokud dostupný, Time of Use, Program 1–6 Charging/Power/SOC/čas, Low SOC. Aktivovat Grid v platném TOU programu a nastavit odpovídající cílový SOC; neměnit nesouvisející časy/SOC. Ověřit mapování, jednotky a zpětné čtení.
- [x] Výkonový limit souběhu promítnout do všech šesti TOU Power a odpovídajících proudů podle skutečného napětí, zaokrouhlení dolů, BMS a HW limitů. Při skončení omezení obnovit standardní hodnoty podle aktuálního plánu, nikoli slepě starý snapshot.
- [x] Logovat původní, požadované a potvrzené hodnoty, chyby zápisu, obnovu a vlastníky.

- [x] Před prvním zápisem trvale uložit původní hodnoty všech měněných registrů; záloha přežije restart HA. Rozlišovat původní zálohu, požadované hodnoty aktivní akce a skutečné hodnoty. Během akce porovnávat požadované se skutečnými, nikoli se zálohou. Při nesouladu znovu načíst registry, zjistit příčinu a bezpečně se pokusit o nápravu; neukončovat automaticky celou akci. Po ukončení obnovit původní hodnoty, pokud je nepotřebuje jiná aktivní akce, ověřit obnovu a až potom odstranit zálohu.
- [x] Ověřit chronologické pořadí, duplicity a časovou platnost všech šesti TOU programů; nevhodnou konfiguraci dočasně upravit a následně obnovit. U NT nabíjení zajistit správný začátek a konec podle HDO; ruční plán respektovat samostatně.

### Blok 03 · 27. 12. 2026 · REQ-DEYE-03-20261227

[Řízení TOU](../../custom_components/energie_ai_sim/deye_program.py) kontroluje šest časů, respektuje platný rozvrh a přiděluje cíl pouze programům Grid v okně. Před povolením vyžaduje nové odečty a při obnově znovu ověřuje hodnoty. Volitelný Max Charging Current je hardwarový strop pro všech šest výkonů i výpočet Grid Charging Current. Nemění se preventivně. Spouštění a uvolnění regulace podle měřeného Grid a dočasné snížení druhého proudu při této regulaci patří do 04. [Testy](../../test_deye_program.py) · [předání](PREDANI.md).

## 04 — Nastavitelné výkonové limity
- [x] Dva posuvníky ve W: maximální nabíjecí výkon domácí baterie při omezeném souběhu a maximální celkový příkon Grid. Vlastník 27. 12. 2026 zvolil výchozí Grid 18 000 W a baterii 5 000 W. Před nasazením ověřit podle přípojky a jednotlivých fází. Zachovat nastavení při aktualizaci.
- [x] Load UPS (dům + wallbox bez dvojího započtení), nabíjení baterie, FVE, skutečný Grid, ztráty, rezerva, fázové limity a BMS. Speciální omezení souběhu aktivovat až při skutečně naměřeném překročení Grid limitu, nikoli preventivně podle maximálního či předpokládaného výkonu EV. EV má vyšší prioritu než domácí baterie. Při překročení a aktivním požadavku připojeného EV omezit nejprve baterii na minimum standardního výkonu, limitu souběhu a dostupné Grid rezervy. Používat skutečný odběr EV i při předehřevu nebo vlastním omezení auta. Obecný Grid limit platí i bez EV, v rozsahu regulovatelného nabíjení domácí baterie; nejde o garantovaný limit celého odběru.
- [x] Grid regulace ovládá výhradně nabíjení domácí baterie, případně až na 0 W. Pokud to nestačí, pouze zaznamenat přetrvávající překročení limitu a upozornit; nikdy kvůli Grid limitu nesnižovat výkon EV ani neposílat STOP. Nezávislé bezpečnostní ochrany a běžné ukončení EV zůstávají zachovány. Hystereze a stabilizace, po poklesu skutečného odběru postupně obnovovat výkon podle měřené rezervy; neomezený požadavek využít pouze pro stabilní obnovu, nikoli jako spouštěč omezení. Bezpečné chování při nedostupných měřeních. Zohlednit výkon v plánovači.

- [x] Proudové limity A (Grid Charging Current a případný Max Charging Current) ponechat beze změny až do skutečně naměřeného překročení nastaveného Grid limitu. Nepřepisovat je preventivně podle okamžitého BMS limitu ani při pouhém souběhu. BMS a nezávislé ochrany respektovat. Pouze při aktivní Grid regulaci dočasně snížit odpovídající A a všech šest TOU Power; po skončení obnovit původní A a standardní výkon dle aktivního plánu. EV nikdy neregulovat.

### REQ-GRID-04-20261227 · implementováno na vývojové větvi

[Řízení Grid](../../custom_components/energie_ai_sim/grid_control.py) · [testy](../../test_grid_control.py) · [stav ověření](PREDANI.md). Při rovnosti s limitem se regulace nespustí. Návrat vyžaduje čerstvá měření a potvrzení registrů. Volitelné L1–L3 zpřesňují rezervu po překročení celkového limitu. Fyzické ověření zbývá.

## 05 — Diagnostika a logování (povinné)
- [x] Každé rozhodnutí: konkrétní strojově čitelný reason_code, srozumitelný popis, vyhodnocená podmínka a vstupní hodnoty, výsledná akce, čas, verze, run/plan/command ID, vlastník a fáze.
- [x] FAST/STOP: požadovaný a skutečný režim, důvod, připojení, SOC a cíl EV, skutečný odběr, uplynulý čas a timeout, potvrzení a latence. Každý STOP včetně obnovy, centrálního STOP a bezpečnostního zásahu musí být vysvětlitelný. Nikdy nezaměnit potvrzení FAST za chybu bez konkrétního důvodu.
- [x] Deye: původní/požadované/potvrzené W a A, všech šest TOU programů, SOC, čas, konflikty, obnova. Souběh: Load UPS, EV, baterie, FVE, Grid, výpočet rezervy a uplatněný limit. Samostatný důvod ukončení EV/baterie. Přepočet plánu: změny a dopad na aktivní akce.
- [x] Odstranit ztrátu technických důvodů při exportu: žádné nahrazování konkrétních důvodů hodnotou other. Neočekávaná výjimka: typ, bezpečně očištěný popis, místo vzniku a traceback v privátní diagnostice; veřejný export zachová konkrétní bezpečné technické kódy a hodnoty bez tajných či osobních údajů.
- [x] Historie všech notifikací v diagnostice: čas, důvod, kompletní text v privátní historii, bezpečný veřejný export. Historie dostupná i po zmizení notifikace v HA. Ověřit logy lokálně i v exportu na GitHub.

- [x] Logovat původní zálohu, požadované a skutečné hodnoty, konkrétní rozdíly, pokusy o nápravu, výsledek obnovy a důvod každé změny A včetně skutečného Grid odběru.

### REQ-DIAG-05-20261227 · implementováno na vývojové větvi

[Záznam rozhodnutí](../../custom_components/energie_ai_sim/decision_evidence.py) · [obsluha historie](../../DIAGNOSTIKA.md) · [export](../../custom_components/energie_ai_sim/github_diagnostics.py) · [scénáře](../../test_decision_evidence.py) · [výsledky](PREDANI.md). Veřejný export ověřujeme na zkušebních datech přes testovací rozhraní GitHubu. Provozní data vlastníka nezveřejňujeme. Ověření na fyzických zařízeních zůstává otevřené.

## 06 — Předehřev auta
- [x] Jednoduchá karta: Zapnuto/Vypnuto, stav Zappi, uložená volba Letní/Zimní. Bez časovače, kalendáře, AI plánování a ovládání klimatizace; vlastník ji spouští ručně v aplikaci Mercedes.
- [x] Zapnuto + EV připojeno: FAST nezávisle na NT/VT a cílovém SOC (i 100 %), nezastavovat při nulovém odběru. Odpojeno: neaktivovat FAST, po připojení vyhodnotit znovu.
- [x] Letní: FVE → domácí baterie → Grid, respektovat min SOC. Zimní: FVE → Grid, zabránit vybíjení domácí baterie do EV. Oba režimy respektují Grid limit a podmíněný limit souběhu; předehřev je požadavek EV i při plném SOC. Zachovat plánované nabíjení domácí baterie, pokud výkon dovolí.
- [x] Vypnutí předá řízení aktuálnímu plánu, nikoli bezpodmínečný STOP. Centrální STOP a ochrany mají přednost. Logovat aktivaci/deaktivaci, sezónu, regulaci a STOP. Po restartu se předehřev sám nezapne.

### REQ-PREHEAT-06-20261228 · implementováno na vývojové větvi

[Karta](../../custom_components/energie_ai_sim/frontend/panel.js) · [ruční požadavek a předání](../../custom_components/energie_ai_sim/preheat.py) · [testy](../../test_preheat.py) · [ověření](PREDANI.md). Výchozí volbou je Zimní. Sezóna zůstává uložená, požadavek zanikne při STOP nebo restartu. Fyzické ověření toků na Deye a Zappi zůstává otevřené.

## 07 — Povinné regresní testy
- [x] Již STOP/FAST bez opakovaného povelu; potvrzení FAST po 35/70/150 s v rámci platného timeoutu, timeout s konkrétním důvodem, pozdní potvrzení, nulový odběr, bezpečnostní STOP, žádné cyklení.
- [x] EV odpojeno, SOC pod/rovno/nad cílem; pouze EV, pouze baterie, obě současně; ukončení každé nezávisle; přepočet plánu, konec NT, restart HA.
- [x] Souběh pod/nad Grid limitem, dostatek FVE, změny Load UPS, bez dvojího započtení, překročení i bez EV, nedostupná měření, fázové/BMS limity.
- [x] Všech šest TOU výkonů, aktivní Grid program, proudy, potvrzení zápisu, obnova, konflikty vlastníků.
- [x] Předehřev při 100 %, nulový odběr, odpojení/připojení, letní/zimní zdroj, min SOC, souběh, vypnutí při běžném EV plánu, centrální STOP.
- [x] Ověřit konkrétní důvody STOP a chyb v privátním i veřejném exportu a historii notifikací.

- [x] Test skutečného nízkého odběru EV ve FAST (vlastní limit auta, předehřev), žádné preventivní omezení baterie pod Grid limitem, překročení skutečného Grid limitu, priorita EV, postupná obnova výkonu; při překročení i s baterií na 0 W pouze log a upozornění, žádná regulace EV ani STOP kvůli Grid limitu. Test nezávislého časovače odběru po pozdním potvrzení FAST a nulového odběru bez automatického STOP.

- [x] Regrese nočního selhání 23.12.: vlastní změny TOU nesmí vyvolat falešný nesoulad proti původní záloze; test pořadí a duplicit TOU, hranic NT, restartu během akce/obnovy, nezávislosti EV a baterie, nezměněných A pod Grid limitem a obnovy A po regulaci.

### REQ-REGRESE-07-20261228 · 28. 12. 2026

[Noční regrese](../../test_night_regression.py) přidávají 17 scénářů. Testy používají nativní řadič, jeho skutečný žurnál a izolovanou náhradu služeb HA. Hodnoty z měřidel dodává test. Výsledky platí pro software. Na instalaci zbývá ověřit reakci střídače, wallboxu a auta. [Výsledky a odkazy na běhy](PREDANI.md).

| Požadavek | Ověření a navazující testy |
| --- | --- |
| Přechody FAST a STOP | [Zappi](../../test_zappi_transitions.py) pokrývá 35, 70 a 150 s. Nově také potvrzení po opakování v čase 185 s, dalších 180 s pro odběr, alarm a pozdní FAST po vypršení všech tří pokusů. |
| SOC, souběh a přepočet | SOC 79, 80 a 81 % při cíli 80 %, odpojené auto a [samostatné ukončení obou požadavků](../../test_coexistence.py). Ruční přepočet počká na dokončení aktivní transakce, poté se přijme nový plán. |
| Síť a výkon | [Grid](../../test_grid_control.py), fáze, neaktuální měření, BMS 70 A a společná spotřeba domu s wallboxem. Odběr 18 000 W nevyvolá regulaci. Při 18 001 W se v testovaném souběhu uplatní nejvýše 5 000 W pro baterii. |
| Deye a vlastnictví | [Programy](../../test_deye_program.py) a ověření všech šesti výkonů. Zásah do času během zápisu proudů a chybějící potvrzení po 180 s mají odlišný důvod. V obou případech zůstává FAST. |
| Předehřev | [Sezóny a předání](../../test_preheat.py), plné EV při nízkém odběru s FVE a pokračování letního předehřevu přes konec NT až do centrálního STOP. |
| Diagnostika | [Export a historie](../../test_decision_evidence.py), porovnání soukromého ZIP a veřejné projekce, výpadek mobilní služby, náhradní oznámení a zachování příčiny po restartu. |
| Nízký a nulový odběr | FAST při 0 a 320 W. Při překročení limitu i bez nabíjení domácí baterie přijde jediné upozornění. Bez omezení EV. Při návratu ověřeno stupňování výkonu všech šesti programů nejvýše po 500 W. |
| Noční selhání z 23. 12. | Neuspořádané a duplicitní časy, vlastní dočasné hodnoty bez falešné poruchy, restart během souběhu i obnovy, navrácení proudů a původních časů. [Kontroly hranic NT](../../test_nt_coordination.py) doplňuje konec NT při aktivní regulaci. |

## 08 — Závěrečná kontrola a vydání
- [x] Regresní testy, HA Core/CI, instalace/aktualizace, zachování ostatních funkcí a dashboardů. Rozlišit offline důkazy a fyzickou akceptaci na zařízení; netvrdit fyzické ověření bez důkazů.
- [x] Aktualizovat dokumentaci, předávací protokol a stav bloků na GitHubu. Žádné vydání s nevyřešenou kritickou chybou; release pouze na výslovný pokyn vlastníka.

### REQ-1411-RELEASE-20261228 · 28. 12. 2026

[Smart Energy AI 1.4.11](https://github.com/ales-keil/smart-energy-ai/releases/tag/v1.4.11) je od 28. 12. 2026 standardní Latest. [Publikace](https://github.com/ales-keil/smart-energy-ai/actions/runs/52269777563) a kontrola tagu potvrdily shodu s [main](https://github.com/ales-keil/smart-energy-ai/commit/1f797909f7b354aea00ebedbecb33cb13b56c1f0). Přímá aktualizace z 1.4.10 prošla ve třech verzích HA Core. [Předání a výsledky](PREDANI.md) uvádějí i otevřenou kontrolu fyzických toků a výhrady katalogu HACS. Všech osm bloků je uzavřeno v rozsahu vývoje a publikace.
