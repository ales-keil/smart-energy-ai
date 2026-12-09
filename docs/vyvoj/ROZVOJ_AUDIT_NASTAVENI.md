# Audit nastavení a návrh zjednodušení Smart Energy AI

> **Aktualizace vlastníka 2026-12-08:** novější rozhodnutí v [PLAN_ROZVOJE_1_4.md](PLAN_ROZVOJE_1_4.md) a v závěrečném upřesnění tohoto souboru mají přednost před rozpornými staršími návrhy. Historické návrhy nejsou nové zadání.

Datum 2026-12-08. Vlastník žádá prověřit všechny položky nastavení, zda je nutné je vystavovat uživateli, včetně tolerance odchylky. **Návrh k odsouhlasení; není implementace ani povolení mazat funkce, změnit výchozí hodnoty nebo vydat release.**

## Rozsah a zdroje
Statická inventura verze 1.3.10 na f6dbb03d9cd4c3619c961e9d3b801fdb232fb510: live.py NUM (19), SELECT (9), BOOL (14); mode_coordinator.py NUM (20) a BOOL (4) = 66 provozních klíčů, vedle zapnutí režimů, mapování a infrastruktury. Prohlédnuty panel.js, fields.py, config_flow.py, engine/ai_engine.py, energy_preferences.py, energy_plan_policy.py, energy_charge.py, energy_forecast.py, energy_adaptive.py, controller264.py, adaptive_runtime.py, automation_modes/car.py, sale.py, battery.py, native_runtime.py a dřívější dokumentace. Jde o audit uživatelské potřebnosti a statických vazeb, nikoli úplný důkaz nepoužívanosti, kombinatorický runtime test, audit fyzického zařízení nebo novou akceptaci.

## Koncepce
Základní stránka: samostatnost AI LOW/MED/HIGH/EXTRA HIGH, šetření baterie LOW/MED/HIGH/EXTRA HIGH, minimální požadovaný zisk, limity nabíjení/prodeje, minimální SOC a rezerva domácnosti, tarify a ekonomické podmínky, denní doplnění OFF/HH:MM, upozornění. Pokročilá část: původní strategie, technické parametry a ruční přepisy. AI: interní odhady a adaptivní rozhodování v povolených mezích, uživatelská konfigurace zůstává samostatná. Diagnostika samostatně. Režimy auto/ruční prodej/ruční nabíjení/TUV ve vlastních kartách; nemíchat cílové SOC auta a domácí baterie.
- Samostatný výběr cíle/intenzity ekonomické optimalizace se podle pozdějšího schválení vlastníka ruší z návrhu základního UI; ekonomická optimalizace je trvalý cíl. Stupně samostatnosti a šetření baterie jsou odlišné profily. Před realizací sestavit přesnou mapu účinných hodnot, zachovat uživatelská omezení a přiznat případné konflikty. Nelze pouze přejmenovat pět odlišných strategií na čtyři stupně. Zachovat přesné stávající hodnoty jako Vlastní, dokud uživatel vědomě nezvolí profil. Žádné automatické přepnutí po upgradu.
- Nezávislé bezpečnostní meze, BMS, STOP, vlastnictví, časové pojistky, schvalování, validace, výslovný souhlas nad 4,6 kW v budoucím Maximálním prodeji a kritický NT TUV nejsou součástí stupně samostatnosti a nesmí se jím obejít.
- Návrh upřednostňuje přesunutí z běžného UI a seskupení před mazáním backendu. Odstranění jednotlivého klíče vyžaduje doloženou nepotřebnost a souhlas vlastníka; zachovat možnosti API/HA entit, uložené konfigurace, revize, obnovu, historické plány a výpočty.

## Inventura 42 obecných klíčů
Legenda: Z = základní (někdy sloučený ovladač); P = pokročilé/ruční nastavení; A = návrh AI správy s původním parametrem jako dostupným fallbackem/limitem; D = diagnostika. Důvody vycházejí ze schématu a prohlédnutých cest; návrhy nejsou zatím schválené.

| Klíč | Výchozí | Návrh | Funkce a důvod |
|---|---:|---|---|
| kapacita | 50 kWh | P/A | Nominální/konfigurační základ odhadu využitelné kapacity; ai_engine.usable_capacity používá historii. Zobrazit nastavenou i naučenou, fyzický údaj zachovat. |
| nabijeni_kw | 12 kW | Z | Požadovaný strop nabíjení, nikoli automatická hodnota BMS. |
| prodej_kw | 4,6 kW | Z | Strop plánovaného prodeje; odlišný od sale_power ručního prodeje. |
| min_soc | 20 % | Z | Základní plánovací minimum, ne náhrada BMS/bezpečnostní meze. |
| nakup_cena | 3,5 Kč/kWh | Z | NT cena pro ekonomiku a evidenci nákupu. |
| ucinnost_cyklu | 85 % | A/P | Výchozí účinnost celého cyklu, model ji může zpřesnit; neplést s účinností jednoho směru. |
| min_cena | 7 Kč/kWh | Z | Minimální prodejní cena plánovače. |
| spotreba_kw | 0,7 kW | A/P | Pevný odhad či fallback bez měření/historie; zachovat ruční hodnotu. |
| dum_rezerva_soc | 10 p. b. | Z | Plánovací rezerva navíc; ukázat efektivní minimum a kWh, není totéž co min_soc. |
| hystereze_prodeje | 5 p. b. | P | Použitá v controller264.py, nejprve ověřit význam ve všech nativních/referenčních cestách; neodstranit. |
| pred_koncem_nt | 5 min | P | Předstih ukončení plánovaného nabíjení v NT; zachovat i při automatické optimalizaci. |
| nocni_cil_soc | 95 % | P | Cíl nočního nabíjení při příslušné strategii. Zobrazit jen v kontextu dvou fází, případně zahrnout do profilu po ověření ostatních použití. |
| nocni_rezerva_min | 30 min | P/A | Časová rezerva druhé noční fáze; možná adaptivní optimalizace v ověřených mezích, ne automatické odstranění. |
| min_vysledek_kc | 10 Kč | Z | Ekonomická minimální podmínka v přísných režimech; zobrazit kontextově. OPT/MAX_NT nemají stejnou tvrdou podmínku. |
| ucinnost | 90 % | A/P | Účinnost jednoho směru v controller264.py; není duplicitou účinnosti cyklu. |
| prepocet_interval | 15 min | A/P | Interval omezuje periodické a vstupní přepočty; v AI režimu může být řízený profilem, zachovat hranice a fallback. |
| cena_vt | 6 Kč/kWh | Z | Cena VT pro ekonomiku/bilanci. |
| odchylka_soc | 5 p. b. | A/P | Práh SOC při platných kontrolních bodech a detekci změny vstupů; nesmazat funkci. Skrýt ze základní stránky; AI návrh adaptivního prahu podle měřené chyby, důvěry, rizika a ekonomického dopadu, s mezemi a fallbackem. Přesná mapa a ochrana proti příliš velkému prahu vyžaduje schválení a test. |
| auto_doplnit_minuta | 870 (14:30) | Z | Jediný společný OFF/HH:MM ovladač s auto_doplnit. |
| ekonomika | OPT | A/P | Čtyři odlišné ekonomické politiky: denní/horizontová nezápornost, optimalizace hodnoty zásoby, max NT. Ponechat všechny čtyři ruční volby v pokročilém nastavení; v adaptivní ekonomice AI porovnává přípustné varianty, nikdy neobchází závaznou podmínku. |
| vykon_rezim | Dosavadní nastavení | A/P | Pevný/BMS/adaptivní odhad, legacy používá bms_plan. Základní AI profil, pokročilá volba; fyzická BMS ochrana vždy. |
| strategie_nabijeni | Dosavadní nastavení | Z/P | 5 odlišných cílů, souvisí s ekonomikou; profil cíle a možnost přesné volby. |
| strategie_prodeje | Dosavadní nastavení | A/P | 5 voleb včetně AI preference porovnávající až 4 varianty; AI může vybírat, zachovat ruční varianty. |
| rezerva_rezim | Dosavadní nastavení | A/P | Pevná/dynamická/kombinovaná rezerva; automatický odhad nesmí změnit uživatelskou minimální ochranu. |
| spotreba_rezim | Dosavadní nastavení | A/P | Historie, trend, pevný odhad; aktuální forecast používá fallback a různé zdroje. |
| odchylka_rezim | Pouze upozornit | A/P | NOTIFY/REPLAN/MAJOR, MAJOR a REPLAN stejná SOC hranice, rozdíl zejména výkon. Seskupit s adaptivitou, ruční override dostupný. |
| logovani | DEBUG | D | DEBUG/NORMAL v diagnostice; při vývoji neměnit uloženou úroveň. |
| export_obdobi | Vše | D | Rozsah diagnostického exportu, nikoli retence; nepatří do hlavních strategií. |
| rezerva_dum | true | Z | Sloučit s kartou rezervy, možnost vypnout plánovanou přídavnou rezervu zachovat. |
| bms_plan | true | A/P | Překryv s vykon_rezim pouze v legacy větvi, nikoli prokázaná úplná duplicita. Skrýt při nerelevantním režimu, nemazat. |
| nt_do99 | true | P | Povolení doplňkového nabíjení v NT; odlišné od pravidelného týdne 95 % a nočního cíle. Zahrnout do strategie až po odsouhlasení. |
| nocni_dve_faze | true | P | Dvě noční fáze, společně s cílem a časovou rezervou. |
| tyden95 | false | P | Uživatelova zvláštní preference pravidelného dosažení 95 %, nezapínat automaticky bez souhlasu. |
| test_nabijeni | false | A/P | Pasivní test za podmínek MAX_SALE a skutečných měření; návrh součást učení, nezpůsobovat fyzické testy a neměnit opt-in bez souhlasu. |
| prepocet_behem | false | A/P | Přepočet při nabíjení; zachovat provozní brány a omezení. |
| prepocet_po | false | A/P | Přepočet po nabíjení; součást profilu adaptivity, původní volba dostupná. |
| prepocet_vstupy | true | A/P | Přepočet po změně cen/SOC/FVE/domu/BMS; profil, nikoli zrušení. |
| auto_doplnit | true | Z | Sloučit s časem do OFF/HH:MM, zachovat samostatnou sémantiku od adaptivity. |
| notify_plan | false | Z | Typ telefonní notifikace: změny plánu. |
| notify_odchylka | false | Z | Typ notifikace: odchylka; není automatická u všech reakcí. |
| notify_navrat | false | P | Typ notifikace: návrat k plánu; pokročilá volba nebo rozbalení kategorie. |
| notify_sale_end | true | Z | Typ notifikace: ukončení prodeje. |

### Odchylka – konkrétní doporučení
Nezobrazovat jako povinnou základní položku. Mechanismus je potřebný: plán proti skutečnosti, rozhodnutí o přepočtu a detekce změny vstupů. Základní režim AI může podle schváleného profilu spravovat citlivost, interval a reakci; bez dostatečných dat použít stávající nastavených 5 p. b. nebo skutečně uloženou hodnotu. Zachovat možnost ručního nastavení 1–50 p. b. a vysvětlení efektivního prahu. Dřívější návrh samostatného hlavního posuvníku tolerance v ROZVOJ_STRATEGIE_UI.md je alternativa nebo pokročilý ovladač, ne nutná základní položka. Nezaměnit SOC práh s výkonovou odchylkou. AI nesmí potlačovat bezpečnostní reakce nebo měnit schválené cíle/okna. Přesný adaptivní algoritmus zatím není navržen ani implementován.

## Inventura 24 parametrů konkrétních režimů
| Klíč | Výchozí | Návrh | Důvod |
|---|---:|---|---|
| auto_nt_target | 80 % | karta auta | Cíl NT |
| auto_nt_hysteresis | 5 p. b. | P | Hranice opětovného startu po dosažení cíle |
| auto_nt_stop | 5 min | P | Předstih před koncem NT, ochranný parametr |
| auto_nt_restart | 20 min | P | Minimální zbývající čas NT pro restart |
| auto_fve_target | 80 % | karta auta | Cíl FVE |
| auto_fve_min | 50 % | karta auta | Rezerva domácí baterie pro FVE auto |
| auto_fve_hysteresis | 10 p. b. | P | Rozdíl mezi startem/stop, součet s minimem <=100 |
| auto_grid_target | 80 % | karta auta | Cíl Grid |
| sale_low_soc | 20 % | P | Dočasný Low SOC; zachovat odlišnost od konečného SOC a bezpečnostního minima |
| sale_power | 4600 W | karta prodeje | Požadovaný výkon, budoucí potvrzení nad 4,6 kW |
| sale_after | 20 W | P | Export po ukončení 0–20 W, bezpečnost a obnova |
| sale_min_soc | 20 % | karta prodeje | Podmínka ukončení při SOC |
| sale_min_price | 7000 Kč/MWh | karta prodeje | Podmínka ceny; UI může ukázat Kč/kWh (přesný převod), backend zachovat |
| sale_minutes | 60 min | karta prodeje | Doba trvání |
| sale_from | 0 (nenastaveno) | karta prodeje | Počátek časového okna, datum/čas |
| sale_to | 0 (nenastaveno) | karta prodeje | Konec okna |
| charge_from | 0 (nenastaveno) | karta ručního nabíjení | Počátek okna |
| charge_to | 0 (nenastaveno) | karta ručního nabíjení | Konec okna |
| charge_target | 99 % | karta ručního nabíjení | Cíl domácí baterie |
| charge_kw | 3 kW | karta ručního nabíjení | Požadovaný výkon; BMS a souběh omezují |
| sale_soc_limit | true | karta prodeje | Zobrazit společně s hodnotou SOC, volitelný limit |
| sale_price_limit | false | karta prodeje | Společně s cenou, OFF nebo hodnota |
| sale_duration_limit | false | karta prodeje | Společně s délkou, OFF nebo hodnota |
| sale_window | false | karta prodeje | Společně s intervalem, OFF nebo od/do |

Tři cíle auta neslučovat na jedinou uloženou hodnotu, pouze zobrazit podle aktivního režimu. Každý režim samostatná karta a přepínač; zachovat vzájemnou výlučnost auta. U prodeje alespoň jedna platná ukončovací podmínka, neodstranit kontrolu Low SOC, SOC, BMS, ceny, času, návratu exportu. Ceny v běžném UI jednotně Kč/kWh s přesným převodem na stávající Kč/MWh, nativní jednotky senzoru neměnit. Sloučení zobrazení neznamená sloučení významů nebo odstranění klíčů.

## Konfigurace napojení mimo 66 parametrů
- Průvodce: alerts/paused, wallbox/vehicle/modules/summer, minutes (1–15 min vzorkování), hdo_source a ruční rozvrh, invert_grid/invert_battery, mapování, služba telefonu, zařízení a registry. Vzorkování není interval plánovacího přepočtu. Přesunout do technické konfigurace pouze prezentačně, ne měnit. Zobrazovat jen relevantní skupiny podle zařízení, zachovat existující OptionsFlow a nativní výběr entit, read-only kontrolu stavu.
- Povinné SOC, HDO rozvrh, ceny; BMS A/V/max proud/teplota, měření baterie/sítě/FVE/domu, tarif/platnost/odpočet/zítřejší ceny, wallbox power/plug/status, SOC auta, až 10 teplot modulů, volitelné water/heater. Registry a ruční HDO jsou konfigurační fakta, nikoli rozhodnutí AI. Nenahrazovat stupni LOW/HIGH. Volitelné mapování má explicitní důsledky při absenci.
- Instalace limits obsahuje stejných 8 základních parametrů kapacity/nabíjení/prodeje/min SOC/ceny NT/účinnosti cyklu/min ceny/spotřeby; OptionsFlow je již neduplikuje. Stávající letní parametry heater_kw=2, water_target=55, summer_soc=80, margin_kw=0.2 a mapování jsou pouze odhad B1; budoucí TUV podle samostatného ROZVOJ_TUV.md, žádné svévolné odstranění nebo změna současného režimu.

## Postup před implementací
1. Rozdělení Z/P/A/D a přesun ekonomického režimu do pokročilého nastavení schváleny; odsouhlasit přesné mapování samostatnosti a šetrnosti. Určit skutečné mapování profilů a přesná kritéria adaptivity, nikoli skrývat rozdílné bezpečnostní nebo ekonomické politiky pod stejným názvem.
2. Nejprve prezentační zjednodušení s přesným round-trip všech 66 hodnot; pokročilé volby a ruční fallback zachovat. Po upgradu nezměnit žádné uložené nastavení, režim, plán, data ani model. Poté pouze po schválení případné adaptivní algoritmy.
3. Prokázat mapování všech klíčů, všechny původní volby, hranice, draft/save/cancel, revize, restart, backup/restore, existující plánovací a ekonomické výsledky, PC/mobil a bezpečnost SIM/STOP/LIVE. Při změně algoritmů doplnit testy predikční chyby, stability prahu, nedostatku dat a limitů. Žádný nový release bez pokynu.

Bez provedení runtime změn; přesný návrh profilů, adaptivní tolerance a počet viditelných ovladačů k odsouhlasení.


## Rozhodnutí vlastníka 2026-12-08
Rozdělení na základní, pokročilé a automaticky AI spravované parametry schváleno jako koncepce. Přesná mapa profilů a algoritmy nadále k odsouhlasení. Doplnit šetrný bateriový profil a rozšířit existující týdenní vysoké nabití podle [ROZVOJ_BATERIE_SETRENÍ.md](ROZVOJ_BATERIE_SETRENÍ.md). Žádná implementace dosud.


## Závazné rozhodnutí vlastníka — ekonomický režim (2026-12-08, novější než původní návrhy)
Vlastník potvrdil: odstranit rozbalovací ekonomický režim ze základního nastavení, nikoli jeho funkce. Ve všech stupních šetrnosti vždy maximalizovat očekávaný ekonomický výsledek v povolených mezích; nezavádět zvláštní stupnici ekonomické optimalizace ani samostatný základní výběr cíle soběstačnost/vyváženě/zisk. Samostatnost AI určuje oprávněný rozsah automatických rozhodnutí, ne kvalitu či intenzitu hledání výhodných cen. Šetrnost určuje meze provozu a váhu odhadovaného opotřebení, nikoli umělé snížení kvality optimalizace. Maximální prodejní cena samotná není totéž co čistý výsledek; posuzovat nákup, účinnost, úsporu vlastní spotřeby, tržby, rezervu a náklad cyklu.
- Základní: dva stupňové posuvníky Samostatnost AI a Šetření baterie, minimální požadovaný zisk, ostatní uživatelské cíle/limity a dříve schválené ovladače. Pokročilé: všechny dosavadní detailní parametry pro ladění, včetně čtyř ekonomických politik (Nezáporný výsledek; Nezáporný výsledek – celý horizont; Optimalizace včetně hodnoty zásoby; Maximální využití NT a prodeje). Stupňový ovladač má zobrazovat skutečné významové názvy, nikoli vymyšlené pořadí ziskovosti.
- V adaptivním režimu AI porovnává povolené ekonomické varianty na společném horizontu a společné srovnatelné metrice. Rozlišit peněžní tok, hodnotu zásoby, úsporu vlastní spotřeby a odhad opotřebení. Neporovnávat nesouměřitelné interní skóre jako stejný zisk. Pokud je nastaven minimální požadovaný zisk či závazná denní/horizontová nezápornost, volba jiné varianty nesmí obejít tuto podmínku; nejprve filtr přípustnosti, potom maximalizace. Bez přípustného obchodu žádný nucený obchod. Zachovat explicitně povolenou údržbu a uživatelské priority jako oddělené účely, ne maskovat jejich náklady jako zisk.
- Po upgradu zachovat stávající ekonomický režim, konfiguraci a význam všech klíčů; adaptivní výběr až po vědomé volbě. Ukázat uživatelský režim, AI zvolenou variantu a skutečně použitou, důvody a porovnání kandidátů. Respektovat časový limit výpočtu, nedokončené varianty viditelně označit; neslibovat dokázané globální optimum bez důkazu. Přesná metrika, mapování stupňů a testy musí být součástí implementačního bloku, zatím pouze zadání. Žádné vydání ani zásah do fyzických řadičů.


## Doporučení vlastníka pro lepší efektivitu (2026-12-08)
Vlastník upozorňuje, aby zjednodušení nastavení a adaptivní řízení neztratily dosud společně navrženou logiku. Následně výslovně upřesnil, že jde především o jeho doporučení pro lepší efektivitu, nikoli nový rigidní zákaz optimalizace. Vycházet z dosavadních strategií, ekonomických podmínek, priorit, učení a testů; preferovat využití a účelné zdokonalení již funkčních mechanismů před jejich zbytečným nahrazením. Návrhy na zjednodušení a nové AI profily hodnotit podle skutečného ekonomického výsledku, využití FVE/NT, ochrany baterie, stability plánování a uživatelské srozumitelnosti. Detailní parametry mají nadále sloužit k ladění. Doporučení nezakazuje účelné úpravy algoritmu, pokud mají doložený přínos a jsou v odsouhlaseném rozsahu; nezavádí nové publikační podmínky ani povinnost zachovat každý interní detail navždy. Stávající pravidla AGENTS.md a již schválené cíle/bezpečnostní limity zůstávají platné. Při dalším návrhu porovnat účinnost s dosavadním chováním na shodných vstupech a vysvětlit případné změny. Pouze evidence doporučení, žádná změna kódu ani vydání.


## Navazující doporučení vlastníka — cenové špičky
Prioritně prověřit a zlepšit využití nejvýnosnějších prodejních intervalů podle [ROZVOJ_CENOVE_SPICKY.md](ROZVOJ_CENOVE_SPICKY.md). Nezvyšovat zisk fiktivním výpočtem ani obcházením omezení. Nevyžaduje nový základní posuvník ekonomiky.


- Schválené pokročilé nastavení: třípolohový posuvník Optimalizace délky prodeje (30 min / AI / 15 min). Význam a podmínky v [ROZVOJ_CENOVE_SPICKY.md](ROZVOJ_CENOVE_SPICKY.md), oddíl Schválený bod 3. Zachovat stávající 30min režim při aktualizaci, kratší fyzický prodej až po ověření.


- Další rozvoj: [Simulace plánování a výběr variant pro učení AI](ROZVOJ_SIMULACE_VARIANT.md), dostupná přímo v plánovači; nezatěžovat základní nastavení dalšími technickými ovladači.


- Upřesnění vlastníka: simulaci variant otevírat existujícím ručním „Přepočítat plán“, zadat počet, generovat, vybrat a uložit konkrétní plán. Žádné samostatné tlačítko simulace; automatické přepočty zachovat. Viz ROZVOJ_SIMULACE_VARIANT.md.


- Vlastník schválil vizuální podobu simulačního dialogu s grafy a kartami variant. Doplnit Přegenerovat plány, Uložit vybraný plán a automatické učení z úspěšného uložení, bez povinného checkboxu při každém výběru. Viz ROZVOJ_SIMULACE_VARIANT.md.


## Novější upřesnění vlastníka — výkon/SOC/limit exportu/TUV
Šetrnost nemění maximální povolený nabíjecí výkon ani sama nesnižuje horní SOC; preference vysokého nočního nabití, statistické ranní/večerní špičky. Limit ČEZ 4,6 kW, AI nikdy vyšší požadavek, upozornění při ručním zadání nad limit a návrh trvalého upozornění při naměřeném překročení; žádné jednorázové schvalování každého běžného prodeje. Všechny teplotní meze obou bojlerů nastavitelné a manuální ohřev pouze B1. Viz [PLAN_ROZVOJE_1_4.md](PLAN_ROZVOJE_1_4.md) a aktualizovaná podrobná zadání. Starší rozporné návrhy jsou překonány.
