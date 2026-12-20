# Stabilizace NT — 19.12.2026

Reference: Energie_AI_v2_6_4_FINAL_OPRAVENO(6).zip, core/nt_baterie.py 285–465; stabilization-1.3.x custom_components/energie_ai_sim/live.py 188–260. Bez nového rozvoje.

## Plán
1. Audit řízení Deye a blokací.
2. Oprava NT nabíjení a obnovy registrů.
3. Souběh baterie, domácnosti, EV a prodeje.
4. Odstranění SIM, restart a STOP.
5. Úplná diagnostika 24h, sanitizace veřejného exportu, manifest.
6. Regrese, replay, závěrečný audit a release.

## Blok 01 — výsledky statického porovnání
- 2.6.4 výslovně připouští řízení podle platných aktuálních NT senzorů při neplatném budoucím HDO rozvrhu; live.py:200 odmítá celý provoz. Oddělit plánování od provedení schváleného okna. Aktuální NT a zbývající čas musí být důvěryhodné.
- 2.6.4 want_charge pro AI vyžaduje aktivní charge, NT, zbývající čas, platné SOC pod cílem a nepřítomnost manuálního prodeje. live.py:205 navíc vyžaduje aktuální spot. Odstranit tuto závislost pro již schválené NT nabíjení; ověřit policy.runtime_block zvlášť. Prodej neměnit bez samostatného auditu.
- 2.6.4 nastavuje všech šest power/SOC a Grid, TOU Week, GRID on; časovač volitelný. live.py:229–245 vyžaduje časovač a budoucí HDO okno, minimálně 180 s. Obnovit referenční mechanismus po ověření spolehlivého ukončení a obnovy i po restartu; nepřidávat nový přepínač bez zadání.
- live.py:227 spojuje target<=SOC, target<LOW a power<0.1 do jednoho důvodu. Rozlišit diagnostiku; konflikt LOW=99 při NT domácnosti řešit koordinací vlastníka, nikoli slepým snížením LOW.
- Zachovat fyzické limity BMS, validitu SOC, rozsah/krok registrů, vlastnictví, STOP, zálohu a obnovu. 2.6.4 při ukončení nejprve zakáže Grid ve všech šesti programech, pak obnovuje snapshot.
- 2.6.4 omezuje baterii na 3 kW při požadavku auta nebo skutečném nabíjení. Ověřit v bloku 03.

Stav: statické porovnání uvedených úseků dokončeno, širší policy a aktuální incidentové logy neověřeny. Žádné runtime změny ani testy v tomto bloku. Příčina konkrétního incidentu není prokázána. Blok 02 musí doplnit testy výše uvedených rozdílů před vydáním.

## Blok 01 – ověření proti zdrojům, provoznímu exportu a testům, 20. 12. 2026

Vlastník požádal o zopakování prvního bloku. Tento zápis doplňuje původní statické porovnání. Výchozí větev `stabilization-1.3.x` na `aeab360`, vydaný tag `v1.4.4` na `1fd81b6`. Obě poskytnuté kopie ZIP 2.6.4 mají stejný SHA-256 `4e4ef96d880f1c6ccd4278f247b0b180c59d0da2011b804288785db26f9e6ccc`. Původní `core/nt_baterie.py` byl spuštěn odděleně na umělých stavech s oběma nastaveními časovače. Do integrace se žádný starý pomocník nepřidává.

### Co dokládá incident

V částečném exportu z 19. 12. je 32 přechodů nabíjení do přípravy, jediný přechod do běhu a 32 dokončených obnov. V jednom vzorku byl doložen skutečný tok do baterie nad 100 W. Ve stejné sekundě začala obnova. U 29 z 32 obnov nastal přechod během prvních deseti sekund minuty. Všech 73 provozních vzorků mělo NT a cenu, žádný neukázal nabíjení auta. Chybějící cena tedy nemá v tomto záznamu oporu jako vysvětlení. Export neobsahuje přesnou verzi kódu, hodnotu odpočtu v každém cyklu ani jednoznačné důvody ukončení. Surová měření, mapování a identifikátory se zde neukládají.

Pro srovnání jsem vzal čas začátku přípravy a obnovy každého pokusu, hranice příslušného plánu a konec NT. Časy jsem posunul společně do testovacího tarifu. SOC pod cílem a limit BMS zůstaly v každé dvojici stejné. Pro každý okamžik jsem zavolal `native_runtime.decision_frame` s odpočtem v sekundách a pak s odpočtem zaokrouhleným dolů na celé minuty. Porovnává se podmínka `nový konec + 5 s < původní konec`.

| Kód a odpočet | Zkrácení nad 5 s | Beze změny konce | Krátké okno při kontrole | Krátké už při startu |
| --- | ---: | ---: | ---: | ---: |
| v1.4.4 i 783cb4e, celé minuty | 29 | 2 | 1 | 0 |
| v1.4.4 i 783cb4e, sekundy | 0 | 31 | 1 | 0 |
| Vývojová větev, obě přesnosti | 0 | 30 | 1 | 1 |

Tento pokus dokládá mechanismus přerušení. Při okamžité aktualizaci odpočtu by u 17 dvojic starší kód mohl reagovat už v dřívějším cyklu. Z jednotlivých časů nelze určit všechny skutečné příčiny. [d09b3c2](https://github.com/ales-keil/smart-energy-ai/commit/d09b3c251b6d8dce62113cdc60767a6f4c23412a) už sjednotil konec s minutovým rozlišením Deye. Je z pozdější doby než export. Skutečné zkrácení o minutu musí zůstat rozpoznatelné.

### Ověřené rozdíly v řízení

| Oblast | Předloha 2.6.4 | Nativní řízení a závěr |
| --- | --- | --- |
| Rozvrh HDO | Schválené okno s čerstvým NT a odpočtem funguje i při chybějícím či prošlém rozvrhu. | Samotná absence zítřka nevadí při platném aktuálním intervalu. Chybějící, prošlý či poškozený rozvrh blokují `native_runtime.errors` i `live.action_for`. V bloku 02 odlišit nedostupnou předpověď od skutečného rozporu tarifu. |
| Ceny | Při běžném pevném nákupu se rozhoduje podle uloženého okna a `runtime_block`. | Opraven rozsah změny aeab360. Při provádění schváleného AI nabíjení smí chybět okamžitá výkupní cena. Vlastní plán a prodej si podle [pravidel vlastního plánu](FIX_143_BLOK_03_VLASTNI_PLAN.md) zachovávají kontrolu ceny. Přísná ekonomika dále ověřuje budoucí prodeje. Nový výpočet a zapnutí mají vlastní kontrolu cen v `planning_runtime.candidate` a `Live._command`. |
| Šest programů | Bez časovače 20 hodnot, všech šest Grid a cílové SOC. S časovačem 26 hodnot, šest časů, jen aktivní Grid má SOC 99 %. V obou případech se po STOP obnovila celá záloha. | `own_states` aktivuje časovač vždy. Řadič připraví všech šest výkonů, časy, TOU Week a hlavní přepínač. Jen programy Grid dostanou cílové SOC, u běžného plánu zaokrouhlené nahoru do 99 %. Neznáme skutečné nastavení původního časovače. |
| Předpoklady startu | Původní programy musí mít Disabled. Předloha dokázala přepnout TOU na Week. | `baseline` vyžaduje Week už před startem, zapnutý Export Surplus, výchozí export 0–20 W a Low SOC 20–99 %. `no_grid` brání převzetí i při již měřeném nabíjení nad 100 W. Rozlišit vlastníka, nabíjení z FVE a cizí řízení. |
| Výkon a stav | 2.6.4 pošle požadavek zaokrouhlený podle kroku. Nulový limit BMS start zastaví. | Zachovat minimum z konfigurace, schváleného stropu, BMS a registrů. Nulový BMS dnes může hlásit vadný krok. Cíl pod Low SOC sdílí zprávu s dosaženým cílem. V bloku 02 zpřesnit důvody. |
| Čas do konce | Po odečtení rezervy zbývající čas určuje platnost. Časovač má vlastní omezení rozložení. | Kontrola 180 s v `action_for` se opakuje i za běhu. Umí předčasně ukončit potvrzené nabíjení. Oddělit délku potřebnou ke startu od skutečného konce. |
| Domácnost a auto | Při prioritě auta platí strop 3 kW. | V testu vyhrála Domácnost NT nad samostatným nabíjením a žádala pouze Low SOC 99 %. Samo o sobě to nedokládá příčinu incidentu. Souběh patří do bloku 03. |
| Obnova | Nejprve Disabled, potom původní hodnoty. Potvrzení toku vyžaduje Battery Power pod −100 W. | Nový test postupně zadržel potvrzení každého ze šesti programů při restartu. Do nového hlášení nenastal závislý zápis. Po uvolnění se všech 26 hodnot obnovilo, STOP zůstal aktivní. Ověřeno na náhradě služeb HA. |

### Proč chybí část logů

Všechny tři proudy hlásí `partial=true`. Průchod stejných řádků přes `github_diagnostics.Parts` reprodukoval všech 27 souborů po bajtech. Po přidání dalšího řádku velikosti posledního jej každý proud odmítl. Z limitu 2 000 000 bajtů zbývalo u logů 113, u vzorků 709 a u výpočtů 2 418 bajtů. Hranice 240 000 bajtů pouze otevírá další část. Žádný proud nedosáhl 12 000 řádků. Původní report nerozlišuje všechny důvody ořezu. Z těchto dat nelze zjistit celkový počet řádků v databázi. Změna vývozu patří do bloku 05.

### Ověření a předání

- Výchozí CI 50524214652, 50524214700 a 50524214610 skončily na starém součtu `live.py`. Kontrolní součet opraven. Katalog 50524214625 odděleně hlásil licenci a témata repozitáře.
- První širší běh odhalil regresi `test_two_day_selected_tomorrow_uses_live_soc_hdo_and_price` po aeab360. Opravena podmínka v [live.py](../../custom_components/energie_ai_sim/live.py), původní test beze změny. [Deset nových testů](../../test_nt_audit.py) používá syntetické vstupy. Zahrnují i výpadek ceny po schválení, skutečné zkrácení okna, ztrátu NT s rozpracovaným zápisem a obnovu po restartu.
- Místně po opravě prošlo 101/101 cílených testů (`python -m unittest test_nt_audit test_production_start test_own_runtime_143 test_github_diagnostics test_native_120 test_priority_133 test_live_110`). Z 588 testů mimo prohlížeč prošlo 552 a 36 bylo přeskočeno. Chybějící místní Chromium zabránilo spuštění 37 testů panelu. Zátěž `tools/storage_load.py` prošla včetně restartu a souběžných zápisů.
- Další krok je blok 02 podle tabulky. Nejdřív opravit předčasné ukončení při 179 s a odlišit výpadek předpovědi od ztráty aktuálního NT od přípravy až po obnovu. Zachovat STOP, čerstvost měření, omezení BMS, obnovu a výhradní řízení. Bez změny verze, panelu či distribuce. Fyzické ověření Deye a Zappi zůstává otevřené.

### Výsledky [399ac8f](https://github.com/ales-keil/smart-energy-ai/commit/399ac8f3bc289b89fb614ecf2d765d50c372dea2)

| Ověření | Výsledek |
| --- | --- |
| [Kompletní CI včetně prohlížeče](https://github.com/ales-keil/smart-energy-ai/actions/runs/50553129446) | 625 testů, 589 úspěšných včetně 10 nových, 36 přeskočených bez soukromých archivů. Původní test vlastního plánu na zítra prošel. |
| [Úložiště](https://github.com/ales-keil/smart-energy-ai/actions/runs/50553129459) a [zátěž](https://github.com/ales-keil/smart-energy-ai/actions/runs/50553129468) | 134/134 úspěšných. Zátěž, souběžný zápis, integrita a restart prošly. |
| [Home Assistant Core](https://github.com/ales-keil/smart-energy-ai/actions/runs/50553129401) | Prošly Core 2026.11.0, 2026.12.0, 2026.12.2 a Forecast.Solar. Čistá instalace, restart a přímé aktualizace z 1.3.0, 1.3.10, 1.4.0 a 1.4.2. Bez fyzických zařízení. |
| [Kontrola katalogu](https://github.com/ales-keil/smart-energy-ai/actions/runs/50553129405) | Hassfest prošel. HACS hlásí stejné dva nedostatky jako před změnou, chybí licence a témata repozitáře. Beze změny distribuce. |

Dodatečná lokální kontrola běžícího okna potvrdila chybu na hranici 180 s. Při stálém NT, výkonu a SOC pod cílem v časech 181 a 180 sekund před koncem řadič zůstal v běhu, při 179 sekundách už zahájil obnovu. Samostatně jsem ověřil i chybějící rozvrh před přípravou, výpadek platnosti HDO za běhu, prioritu domácnosti a nový start bez cen. Žádné povely neopustily náhradu služeb HA.

**Soukromé archivní regrese mimo CI.** Pro `test_offline` a `test_101` se podařilo dohledat oba původní archivy. U nezměněných 36 testů prošlo 18, selhalo 15 kontrol a 3 testy skončily chybou. Na výchozím `aeab360` i na `d09b3c2` shodných 18 neúspěchů, už na tagu v1.4.4 jich bylo 5. Při samostatném diagnostickém pokusu s výslovně aktivovaným výpočtem v testovacím žurnálu prošlo 27 včetně nočního případu. To nemění původní výsledek 18/36. Otevřené rozdíly zahrnují předpoklad automatické simulace při startu, popisy starých polí, starý model, letní režim a zákaz i čtecí služby Forecast.Solar. Při bloku 04 a závěrečné regresi oddělit historická očekávání od platných kontrol. Neměnit výchozí STOP kvůli starému testu. Soukromá data zůstala mimo repozitář.


## Blok 02 – provedení schváleného nabíjení a obnova Deye, 20. 12. 2026

Vlastník upřesnil rozsah: po kontrole bloku 01 rovnou opravit nabíjení v bloku 02. Výchozí commit 593666f. Bez změny verze, distribuce, pomocníků, nastavení nebo panelů.

- Samostatná AI baterie provede schválené okno i při nedostupném, prošlém nebo částečně poškozeném rozvrhu HDO. Použije fyzický NT a čerstvý odpočet; případný dostupný aktuální rozpor se stále odmítne. Skutečný konec je nejdřívější z potvrzeného konce NT po odečtu stávající rezervy a konce schváleného okna, zaokrouhlený dolů na minutu. Výpadek rozvrhu sám neprodlužuje již zahájenou transakci. Nový výpočet a zapnutí dále potřebují platný rozvrh i ceny. Starý párový režim, prodej a koordinace ostatních spotřebičů si zachovávají kontrolu rozvrhu.
- Tři minuty jsou minimum pro zahájení samostatného nabití. Již připravované a potvrzené nabíjení pokračuje k původnímu konci, pokud se nezmění skutečný limit, SOC, tarif nebo jiné platné podmínky. Platí také pro samostatné ruční nabití. Vlastní plán se nemění.
- Nativní nabíjení může uložit vypnutý Time of Use a přepnout jej na Week, pokud měnič tuto volbu podporuje. Vypnutý Export Surplus nevyžaduje zapnutí exportu kvůli nabíjení. Do exportních registrů nabíjení nezapisuje. Ostatní ochrany a výchozí limit exportu zůstávají.
- Nabíjení z FVE doložené současným měřením přebytku v jednotkách W může pokračovat při převzetí baterie. Cizí aktivní Grid/Generator nebo import i nejasné měření během již probíhajícího nabíjení převzetí stále blokují.
- Zapsané časy, výkon, SOC, hlavní přepínač a Week jsou znovu ověřeny před povolením Grid. Zůstává stávající záloha všech 26 hodnot, postup zápis–potvrzení, omezení výkonu dle BMS a registrů. Obnova začíná zakázáním všech šesti Grid programů, včetně kompenzace nepotvrzeného příkazu po restartu. Před obnovou závislých hodnot se vyžadují nové zprávy všech šesti programů.
- Stav a důvod konce jsou jednoznačné. Nulový BMS, dosažený cíl, konflikt Low SOC, menší výkon a konec okna mají odlišnou zprávu. Pro potvrzení fyzického nabíjení je nutná nová zpráva Battery Power po povolení Grid. Pětiminutová lhůta se počítá od posledního nového potvrzujícího měření, nikoliv opakovaného čtení staré hodnoty.

### Opakovaný běh řadiče

Lokální rekonstrukce 424 časů cyklu ze skutečného exportu. Všechny časy posunuty do testovacího tarifu, jedno pevné schválené okno, SOC z nejbližšího předchozího vzorku, další stavové vstupy a potvrzení registrů řízeny náhradou HA. Odpočet je rekonstruovaný, nikoliv zaznamenaný v každém skutečném cyklu. Zvlášť pevný limit BMS a proměnlivý limit odvozený ze vzorků. Čtvrtá varianta má navíc výpadek rozvrhu během nabíjení. Nepublikovat soukromá měření ani surová data.

| Varianta | Starší kód před d09b3c2, starty | 593666f, starty | Po bloku 02, starty |
| --- | ---: | ---: | ---: |
| Celé minuty, stálý BMS | 2 | 1 | 1 |
| Sekundy, stálý BMS | 1 | 1 | 1 |
| Celé minuty, proměnlivý BMS | 13 | 2 | 2 |
| Výpadek rozvrhu, stálý BMS | nezkoušeno | nezkoušeno | 1 |

Po opravě začala obnova v prvním zaznamenaném testovacím cyklu po konci nastaveného časovače (1,59 s). Před opravou začínala přibližně 175 s před touto hranicí. U proměnlivého BMS zůstává jedna vynucená obnova a opětovná příprava na nižší výkon při skutečném poklesu limitu, v souladu se stávajícím testem `test_bms_drop_disables_then_retries_below_fluctuations`. Každý běh skončil s obnovenými 26 registry, nezměněným plánem a bez otevřené zálohy. Žádné skutečné zařízení nebylo ovládáno.

### Akceptace

- [20 nových testů](../../test_nt_charge.py), včetně reálného výpočtu nového plánu s tlačítkem Zapnout, ztráty HDO, potvrzení výkonu, přerušení před Grid, dosažení cíle, doběhu, STOP a obnovení po restartu. Rozsah cenové výjimky a chování starého párového režimu původní testy nadále ověřují. Žádný původní test nebyl změněn.
- Cílená sada 153/153. Širší lokální sada 608 testů, 572 úspěšných a 36 přeskočených. 37 prohlížečových testů čeká na CI, místní Chromium není k dispozici. Samostatně 36 historických testů se soukromými archivy: zůstává shodných 18 neúspěchů oproti výchozí větvi. Doplňková aktivace výpočtu v izolovaném testovacím žurnálu stále vede k 27/36 úspěchům; testy ani jejich očekávání se neupravují.
- Blok 02 implementován a lokálně ověřen. Fyzické ověření měniče a Zappi ani úplné přehrání skutečného incidentu není možné z dostupných dat. Přetrvávající koordinace domácnosti, EV a prodeje patří do bloku 03. Odstranění pozůstatků SIM a úplný export 24 h jsou bloky 04 a 05. Další postup podle plánu, žádné automatické vydání.


### CI pro [902a7b3](https://github.com/ales-keil/smart-energy-ai/commit/902a7b357185a365193df08fe0921747824609a4)

| Ověření | Výsledek |
| --- | --- |
| [CI včetně prohlížeče](https://github.com/ales-keil/smart-energy-ai/actions/runs/50579866355) | 645 testů, 609 úspěšných, 36 přeskočených bez soukromých archivů. Všech 20 nových testů prošlo. |
| [Storage](https://github.com/ales-keil/smart-energy-ai/actions/runs/50579866322) | 134/134 úspěšných. |
| [Zátěž úložiště](https://github.com/ales-keil/smart-energy-ai/actions/runs/50579866328) | Úspěch včetně souběžného zápisu, obnovy, integrity a restartu. |
| [Skutečný HA Core](https://github.com/ales-keil/smart-energy-ai/actions/runs/50579866401) | Core 2026.11.0, 2026.12.0, 2026.12.2 a Forecast.Solar prošly. |
| [Katalog](https://github.com/ales-keil/smart-energy-ai/actions/runs/50579866350) | Hassfest prošel. HACS má stále dva stejné nedostatky: repozitář bez licence a bez platných témat. |

Blok 02 implementován a technicky ověřen. Další blok je souběh baterie, domácnosti, EV a prodeje. Používat tento commit jako ověřený kódový základ. Následující zápis výsledků mění pouze dokumentaci a její kontrolní součty. Fyzickou zkoušku a vydání zatím nehlásit jako hotové.


## Blok 03 – souběh baterie, domácnosti, EV a prodeje, 20. 12. 2026

Základ c188c94. Porovnána funkční předloha ZIP (7), stejný SHA-256 jako ZIP (6): automatizace_fve.yaml kolem řádků 358–459, core/nt_baterie.py 454–475 a core/energy_coordination.py 39–111. Nejsou potřeba staré pomocníky ani změna konfigurace.

- Ochrana domácnosti v NT drží Low SOC 99 % i při současném nabíjení baterie. Původní hodnota se uchovává v jediné záloze; BMS a cíl se vyhodnocují proti původní rezervě. Dosažení cíle ukončí Grid a obnoví nabíjecí registry, ochrana domácnosti zůstává, dokud ji skutečně požaduje. Tím se reviduje původní konzervativní úplné vyloučení v prioritě 07. Skutečný konflikt s původním Low SOC nadále brání nabití.
- Při souběhu s autem zůstávají všechny stávající podmínky (povel i měření nejvýše 3 kW, nových šest potvrzení registrů, 30 s stabilního příkonu, potvrzený STOP a 180 s pro obnovu auta). Nabíjení z doloženého přebytku FVE při vypnutých Grid programech samo neblokuje auto. Před každým povolením Grid/FAST znovu ověřit připravené registry. Neprodlužovat schválené okno; při dřívějším konci společného okna zkrátit i fyzický časovač Deye. Rozlišit minimální dobu startu a doběh.
- Při odpočtu na celé minuty lze hranici ověřit publikovaným koncem a hodinovým senzorem, pokud se liší o méně než minutu. Skutečné zkrácení o minutu stále ukončí akci. Když předpověď chybí po zapnutí, potvrzené živé NT umožňuje pokračování ochrany domácnosti, auta NT a schváleného AI nabíjení. Ruční nabíjení a prodej stále vyžadují platný rozvrh. Nový výpočet a zapnutí zůstávají oddělené.
- Platný požadavek ručního prodeje zůstává výhradní a předchází mu obnova předchozího vlastníka. Pouhé zapnutí prodeje s budoucím časem nesmí blokovat právě platné nabíjení. Po ukončení prodeje se znovu posoudí aktuální požadavky podle plánu.
- Přidáno 13 syntetických scénářů v test_nt_coordination.py. Dvě staré sady očekávání upraveny pouze podle změny priority domácnosti a povoleného souběhu po výpadku předpovědi. Testy limitů 3 kW, STOP, obnovy, šesti potvrzení a cíle zachovány. Fyzický Deye/Zappi a úplný skutečný incident nelze touto sadou potvrdit. Žádné skutečné zařízení nebylo ovládáno.

- Cílené testy: 102/102 úspěšných. Kompletní lokální testy mimo prohlížeč: 621, z nich 585 úspěšných a 36 přeskočených bez soukromých archivů. 37 prohlížečových testů čeká na CI. Kontrolní součty a syntaxe ověřeny. CI a fyzické ověření jsou odlišné kroky.

### CI pro [dbf6cf2](https://github.com/ales-keil/smart-energy-ai/commit/dbf6cf254bd13893a85abeba740cbbdb569ff260)

| Ověření | Výsledek |
| --- | --- |
| [CI včetně prohlížeče](https://github.com/ales-keil/smart-energy-ai/actions/runs/50587072992) | 658 testů, 622 úspěšných, 36 přeskočených bez soukromých archivů. |
| [Úložiště](https://github.com/ales-keil/smart-energy-ai/actions/runs/50587072971) a [zátěž](https://github.com/ales-keil/smart-energy-ai/actions/runs/50587072984) | Oba běhy prošly. |
| [Home Assistant Core](https://github.com/ales-keil/smart-energy-ai/actions/runs/50587072993) | Core 2026.11.0, 2026.12.0, 2026.12.2 a Forecast.Solar prošly. |
| [Katalog](https://github.com/ales-keil/smart-energy-ai/actions/runs/50587073009) | Hassfest prošel. HACS hlásí stejné dva nedostatky: chybí licence a platná témata repozitáře. |

Blok 03 implementován a technicky ověřen. Fyzické ověření Deye/Zappi a vydání zůstávají otevřené. Pokračovat blokem 04. Následující commit mění jen dokumentaci a její kontrolní součty.

## Blok 04 – pouze produkční řadič a STOP (20. 12. 2026)

- Provozní API, konfigurace, panel a nové diagnostické vzorky nepoužívají režim SIM ani párový řadič. Odstraněny srovnávací entity, staré porovnávací notifikace a duplicitní volba pozastavení. Výpočty kandidátů, plánování, TUV předpověď, měření, historie a vlastní plány zůstávají. TUV výpočet přejmenován na forecast, starý trigger lze přehrát.
- Zapnout jedním kliknutím; stará již vyřešená chyba je varování, nikoli doživotní blokace. Při každém zapnutí se znovu ověří aktuální vstupy, úložiště, vlastnictví a nedokončené zápisy; bez nových potvrzovacích kroků. Fyzické alarmy a obnovovací mechanismus zachovány.
- Původní návrh bloku 04 při restartu přecházel do STOP; vlastník jej následně nahradil požadavkem na zachování posledního zvoleného režimu (doplnění níže). Historický neprodukční stav bez zápisů se archivuje lokálně a jeho plán se neschválí. Rozporný historický žurnál se zachová beze změny a neprovádí slepé zápisy. Případná existující fyzická transakce starého řadiče má výhradně cestu obnovy; žádné nové akce, do nové konfigurace až po obnově a znovunačtení integrace.
- Existující interní doména, identifikátory zachovaných entit, historická data a schéma SQLite zůstávají kvůli aktualizaci. Staré skryté konfigurační klíče pozastavení a srovnávacích upozornění se zachovávají v uložených revizích beze změny; provoz je nečte. První Core smoke na df4d6db odhalil zbytečně vytvořenou konfigurační revizi po jejich odstranění; opraveno zachováním původní konfigurace. Staré pomocné identifikátory pouze pro detekci konfliktu a obnovu. Historické instalační návody výslovně označeny jako archiv, ne jako aktuální pokyn.
- Nové regrese: archivace starého neprodukčního plánu, chybná kombinace s fyzickým snapshotem, přímé zapnutí po vyřešení chyby, obnova historických fyzických registrů bez nové akce, měření bez referenčního srovnání, odstranění pouze odpovídajících senzorů v registru. Předchozí scénáře STOP, nabíjení, prodeje, vlastního plánu a koordinace převedeny nebo ponechány v nativním provozu.
- Zvlášť spuštěných 36 historických testů se soukromými ZIPy: 7 úspěšných, 11 selhání a 18 chyb, převážně očekávání odstraněných polí/režimu, původního modelu nebo referenčního srovnávání. Bez změny kritéria úspěchu a bez obnovení SIM. V bloku 06 znovu oddělit skutečné přehrání měření a platné regrese od historických kontraktů. Žádná soukromá data se do GitHubu nepřidávají.

Stav: implementováno a technicky ověřeno na [05827a2](https://github.com/ales-keil/smart-energy-ai/commit/05827a297fee8561f914255070e1c58440956003). CI 628 úspěšných, 36 přeskočených; Core všechny tři verze, storage, zátěž a Hassfest zelené. Katalog známé výhrady licence/témat. Fyzická zařízení a archivní replay neověřeny, bez vydání. Následuje blok 05 – úplná diagnostika 24 hodin. Podrobnosti a odkazy v [předání](PREDANI.md).


## Doplnění bloku 04 – zachování režimu po restartu (20. 12. 2026)

Výslovný požadavek vlastníka: „Chci aby po restartu bylo v režimu jako před restartem.“ Nahrazuje dřívější požadavek/předpoklad vždy STOP. Čistá instalace je STOP, explicitní STOP a STOP po skutečné chybě zůstávají STOP. Předchozí nativní Zapnuto se zachová i při běžném vypnutí HA a výpadku. Po dobu načítání vstupů či obnovy se zobrazí Zapnuto – čekám po restartu; žádné nové fyzické povely, dokud není dokončen předchozí zápis/obnova a nesplní se již existující kontroly. Po obnově se automaticky aktivuje odložené úložiště, zachová se schválený plán včetně ručních bloků a dokončených oken a naváže běžné řízení. STOP během čekání zruší automatické navázání. Historický neprodukční stav a neplatný žurnál nikdy automaticky nespouštějí řízení. Žádné nové uživatelské nastavení ani potvrzení.

Testy: restart bez fyzické transakce, běžné ukončení HA, explicitní STOP, pozdě dostupné zdroje, opakovaný restart při čekání, STOP během čekání, obnova domácnost/baterie a nepotvrzený Grid před opětovným spuštěním, zachování vlastního plánu a skutečný setup Monitoru s odloženým SQLite (náhradní HA transport). Výsledky viz předání; fyzická zařízení nedostupná. Rozsah pouze doplnění bloku 04, blok 05 a release nezahájeny.

**Výsledky:** [bb7f782](https://github.com/ales-keil/smart-energy-ai/commit/bb7f782d5a1ac5bf7ae0434d7acf514be00f4b5c), 631 úspěšných regresních testů, 36 historických přeskočeno, skutečný Core 2026.11.0/12.0/12.2 včetně nového restartového scénáře, storage, zátěž a Hassfest prošly; katalog známé výhrady. Bez fyzické zkoušky a bez vydání. Při prvním upgradu ze starého kódu nelze zpětně odvodit již přepsaný stav STOP. Blok 05 je následující.


## Blok 05 – úplná diagnostika 24 hodin

**Příčina:** report 19. 12. 2026 označil všechny tři datové proudy partial. Logy 6 230 (1 999 887 B), měření 1 284 (1 999 291 B), výpočty plánu 79 (1 997 582 B). Časové pokrytí v exportu: logy 5 h 30 min, vzorky 10 h 27 min, výpočty 2 h 55 min. Uříznutí způsobily zejména dřívější 2 MB na každý proud, další omezení 12 000 řádků, 10 000 skenovaných logů a časové rozpočty. Celkový skutečný počet záznamů v uživatelově SQLite z již oříznutého reportu nelze zjistit.

- Ruční report čte všechny zachované záznamy v přesném UTC intervalu od stisku − 86400 s do stisku včetně hranic. Žádné omezení celkového objemu, počtu řádků nebo doby skenu; omezení rychlého interaktivního hledání logů se na export nevztahuje.
- Report v2: počet nalezených a vyexportovaných záznamů, skutečný první/poslední čas každého proudu, velikost, soupis souborů a SHA-256, počty chyb podle pevného kódu. Short history není důkaz ztracených dat. Nečasované soukromé řádky se nepublikují; stav partial a počty problémů zůstávají viditelné. Nečitelné záznamy neukončí průchod dalšími.
- Veřejná projekce doplněna o původní technické role registrů (nikoli konkrétní entity HA), hodnoty před povelem, zadané a potvrzené hodnoty, ID a latenci povelu, snapshot, měřené vstupy a fyzické registry, vlastníky, restart, volby režimů a uložené varianty přepočtů. Známé typy událostí jsou zachovány. Libovolné názvy, volný text, přihlašovací údaje a soukromé soubory nadále vyloučeny.
- Orientační velikost části 240 kB UTF-8; větší jednotlivý řádek zůstane celý v samostatné části. Při větším reportu se sanitizované části během přenosu čtou z dočasného adresáře na lokálním disku, postupně se zakládají Git trees s předchozím tree jako základem. Pouze jeden výsledný commit a aktualizace diagnostics ref bez force, až po všech částech. Chyba sítě nepublikuje nedokončený report. Dočasné soubory se uklidí při běžném dokončení i výjimce. Export nesoutěží o zámek úložiště během sítě. Soukromý ZIP, sběr, nastavení verbosity, režimy Zapnuto/STOP i řídicí logika beze změny. Tlačítko navíc vypíše skutečný počet logů, měření a přepočtů.
- Akceptace: [10 testů veřejné diagnostiky](../../test_github_diagnostics.py), z toho čtyři nové: syntetická SQLite s 12 502 logy, 12 502 vzorky a 92 přepočty překročí u všech proudů 2 MB bez ořezu; ověření součtů, hranic, SHA-256, poškozených i nečasovaných záznamů; sanitizace registrů, povelů a variant, navázání stromů a neúspěšný přenos, který nesmí změnit ref. Závěrečná místní sada 634 testů, 598 úspěšných, 36 historických přeskočeno bez soukromých archivů. 37 browser testů bude ověřeno v CI (místní Chromium není dostupné).
- Skutečný report z HA nebyl v tomto kroku publikován; data, která původní instalace nezaznamenala, ani oříznutou část starého reportu nelze rekonstruovat. Blok 06 = regresní audit a replay. Vydání pouze po souhlasu vlastníka.


### CI pro [9bcc71d](https://github.com/ales-keil/smart-energy-ai/commit/9bcc71db3562f60500bf4952c7d545605deccfb5)

| Ověření | Výsledek |
| --- | --- |
| [Kompletní regrese včetně panelu](https://github.com/ales-keil/smart-energy-ai/actions/runs/50610428816) | 671 testů: 635 úspěšných, 36 historických přeskočeno bez soukromých archivů. Velký report, sanitizace a dávkový Git přenos prošly. |
| [Core](https://github.com/ales-keil/smart-energy-ai/actions/runs/50610428787) | Core 2026.11.0, 2026.12.0, 2026.12.2, solární tok: všechny čtyři úlohy prošly (čistý setup, přímé upgrady, restart). |
| [Úložiště](https://github.com/ales-keil/smart-energy-ai/actions/runs/50610428790) a [zátěž](https://github.com/ales-keil/smart-energy-ai/actions/runs/50610428850) | 134/134 testů, zátěž prošla. |
| [Marketplace](https://github.com/ales-keil/smart-energy-ai/actions/runs/50610428836) | Hassfest prošel. Dříve známé dvě výhrady HACS: licence, témata. |

Blok 05 technicky ověřen. Uživatelský HA upload na skutečný GitHub nebyl proveden; fyzická zařízení nedostupná. Další krok blok 06. Bez vydání.


## Blok 06 – závěrečný audit a release 1.4.5, 20. 12. 2026

Vlastník výslovně žádá dokončení a publikaci. V aktivním kódu odstraněny detekce dřívějších helperů a dvojí rozhodnutí o baterii, automatický sběr starého profilu, historický formulář a nepoužívaná publikační cesta. Historická rozhodovací implementace zůstává pouze v offline nástrojích. Zachována kontrola skutečného zařízení, fyzických limitů, potvrzení registrů, STOP a obnovy. Režimy v panelu pouze Zapnout a STOP; restart zachovává volbu. Historické datové formáty, doména a uložené identifikátory jsou kvůli přímé aktualizaci zachovány. Pro aktuální návod platí dokumentace 1.4.5. Předchozí srovnávací zápisy tohoto plánu jsou historické důkazy, nikoli návod nebo aktivní podmínka.

Fyzický Deye/Zappi a plný původní incident nelze ověřit z izolované HA instalace ani z částečného logu. Nezaměňovat syntetické replay/regresní testy s přehráním skutečného incidentu. Stav vydání potvrdit podle přesného GitHub release.
