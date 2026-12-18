# REQ-144-04 • Inventura konfigurace 18. 12. 2026

Rozsah zahrnuje trvale uložené volby a mapování. Jednorázové příkazy, potvrzení, měření, výběr návrhu a dočasná pole průvodce nejsou další úložiště nastavení. U předpovědi se do integrace ukládá odkaz na zdroj. Polohu, sklon, orientaci a výkon nového zdroje spravuje jeho vlastní integrace.

- Sedm režimů se ovládá na kartách Automatizace. Místo sedmi opakovaných ovladačů jsou v nastavení stavové údaje. STOP a bezpečnostní zásahy zůstávají dostupné. Baterie má jeden ovladač pro povolení a volbu Manuál nebo AI.
- Osm limitů při instalaci i provozu vychází ze setting_limits.NUM. Staré údaje v options slouží při inicializaci. Přednost mají uložené settings. Souběžně otevřený starý průvodce nesmí přepsat změny.
- U aktivní platné TUV zůstává jediný běžný číselný editor v panelu. Průvodce slouží pro založení, opravu, souhlasy a připojení. Z původních 40 polí je 39 provozních či modelových. tuv_transient_s je pouze historická validovaná hodnota. Její změna by nevytvořila ochrannou prodlevu. Nezavádět nový časovač bez zadání.
- Zachováno rozhraní automatizací HA. Entity setting a mode používají stejný příkaz a hodnotu jako panel. Nové entity těchto tříd jsou standardně skryté, volbu viditelnosti u stávajících registrů nepřepisujeme. Nejde o nové kopie dat. Dříve zpřístupněné entity lze dál ovládat.
- Neslučovat hodnoty AI, manuálu a fyzické limity, minimální SOC a přídavnou rezervu, účinnost cyklu a směru, čas cen a odstup adaptivních pokusů, strategii obchodu a samostatnost přepočtu ani samostatné cíle NT, FVE a Grid. Odlišné jednotky výkonu i ceny zůstávají zachované.
- Pro blok 05 zachovat na základní obrazovce čas s vypnutím, limity, ceny, ekonomický cíl a upozornění. Strategie, model, učení a specializované moduly rozbalovat podle režimu. Připojení patří do HA. Rozvržení bloku 05 zatím neimplementováno.

Zdrojové soubory v custom_components/energie_ai_sim zahrnují live.py, mode_coordinator.py, setting_limits.py, settings_presentation.py, frontend/panel.js, config_flow.py, fields.py, device_profile.py, tuv_config.py, tuv_control.py, tuv_simulation.py, storage_runtime.py a platformy number, select, datetime a switch. V tabulkách jsou výchozí hodnoty ze schémat. Průvodce může nabídnout detekované moduly. Pomlčka značí bez vlastní fyzikální jednotky. U mapování se ukládá identifikátor entity.

## Plánování, baterie, oznámení a diagnostika

| Název | Klíč | Jednotka | Účinek | Zdroj | Výchozí | Výskyt | Rozhodnutí |
|---|---|---|---|---|---|---|---|
| Samostatnost AI | `ai_autonomy` | — | Vlastní = původní volby. LOW = žádný automatický adaptivní přepočet; MED = potvrzená odchylka SOC po okně; HIGH navíc změny vstupů a přepočet po nabíjení; EXTRA HIGH navíc během nabíjení. Stupeň pouze omezuje jednotlivá povolení, nezapíná je. Ruční přepočet, denní doplnění a telefonní upozornění jsou nezávislé. | settings | Vlastní | Parametry baterie + HA select | Ponechat |
| Šetření baterie | `battery_saving` | — | LOW: původní optimalizace. MED: méně prodejních startů; HIGH: menší prodejní průtok a méně hluboké vybití; EXTRA HIGH: menší celkový průtok. Nikdy nesnižuje nabíjecí výkon ani horní SOC. Přípustný kompromis určuje samostatný rozpočet, výchozí 0 Kč. | settings | LOW | Parametry baterie + HA select | Ponechat |
| Max. nabíjení (kW) | `nabijeni_kw` | kW | Horní mez nabíjecího výkonu. Nový AI plán využívá maximální povolený výkon podle aktuální BMS, registrů a souběhu auta; historie je pouze odhad průběhu. | settings | 12 | Parametry baterie + HA number | Spojit schéma s instalací |
| Max. prodej (kW) | `prodej_kw` | kW | Uložený požadavek pro AI v kW; smluvní strop ČEZ 4,6 kW je nepřekročitelný pro nové povely. BMS a ostatní podmínky mohou výkon dále snížit. | settings | 4.6 | Parametry baterie + HA number | Spojit schéma s instalací |
| Min. SOC (%) | `min_soc` | % | Dolní SOC pro plánování; nezávislé bezpečnostní meze zůstávají. | settings | 20 | Parametry baterie + HA number | Spojit schéma s instalací |
| Rezerva domu (p. b.) | `dum_rezerva_soc` | p. b. | Rezerva SOC pro vlastní spotřebu domu. | settings | 10 | Parametry baterie + HA number | Ponechat |
| Rezerva pro dům | `rezerva_dum` | — | Zahrne rezervu baterie pro domácnost. | settings | ano | Parametry baterie + HA switch | Ponechat |
| Cena NT (Kč/kWh) | `nakup_cena` | Kč/kWh | Celková nákupní cena NT za kWh. | settings | 3.5 | Parametry baterie + HA number | Spojit schéma s instalací |
| Cena VT (Kč/kWh) | `cena_vt` | Kč/kWh | Celková nákupní cena VT za kWh. | settings | 6 | Parametry baterie + HA number | Ponechat |
| Min. cena prodeje (Kč/kWh) | `min_cena` | Kč/kWh | Minimální cena pro plánovaný prodej za kWh. | settings | 7 | Parametry baterie + HA number | Spojit schéma s instalací |
| Min. výsledek (Kč) | `min_vysledek_kc` | Kč | Minimální ekonomický výsledek obchodního cyklu v Kč. | settings | 10 | Parametry baterie + HA number | Ponechat |
| Denní přepočet plánu | `auto_doplnit` | — | Povolí denní přepočet v nastavený čas. | settings | ano | Parametry baterie + HA switch | Jeden čas s polohou vypnuto |
| Čas denního přepočtu | `auto_doplnit_minuta` | min dne | Přesný čas denního přepočtu v pražském čase. Vypnuto ponechá poslední čas. | settings | 870 | Parametry baterie + HA number | Jeden čas s polohou vypnuto |
| Telefon – změna plánu | `notify_plan` | — | Telefonní upozornění na změnu plánu. | settings | ne | Parametry baterie + HA switch | Ponechat |
| Telefon – odchylka SOC | `notify_odchylka` | — | Telefonní upozornění na nevyřešenou nutnost prověřit nebo přepočítat plán a potvrzenou odchylku výkonu. Běžné SOC odchylky se evidují bez upozornění. | settings | ne | Parametry baterie + HA switch | Ponechat |
| Telefon – ukončení ručního prodeje | `notify_sale_end` | — | Telefonní upozornění na ukončení ručního prodeje. | settings | ano | Parametry baterie + HA switch | Ponechat |
| Týdenní 95 % | `tyden95` | — | Zapne vysoké SOC v nastaveném intervalu. Dosavadní režim zachovává 95 % / 7 dní; rozšířený režim vyberte v pokročilém nastavení. | settings | ne | Parametry baterie + HA switch | Ponechat |
| Vysoký cíl SOC (%) | `weekly_target_soc` | % | Cíl rozšířeného režimu, 95–99 %. Zaokrouhluje se nahoru na celé procento; dosavadní režim stále používá 95 %. | settings | 99 | Parametry baterie + HA number | Ponechat |
| Ekonomický režim | `ekonomika` | — | Ekonomické podmínky přijetí obchodního cyklu. | settings | Optimalizace včetně hodnoty zásoby | Parametry baterie + HA select | Ponechat |
| Povolený kompromis šetření (Kč / horizont) | `battery_saving_budget` | Kč / horizont | Nejvyšší uživatelem povolený rozdíl modelové ekonomické hodnoty za celý počítaný horizont. LOW 0, MED třetina, HIGH dvě třetiny, EXTRA HIGH celý rozpočet. Výchozí 0 Kč. Nejde o cenu degradace; přísná ekonomická minima, připravenost a zásoba zůstávají chráněny. | settings | 0 | Parametry baterie + HA number | Ponechat |
| Optimalizace délky prodeje | `sale_duration` | — | 30 min: dosavadní bloky. AI: srovnání 30 a 15 min, 15 min: kandidát po čtvrthodinách včetně spojování. Kratší varianty jsou pouze modelové, účinné řízení zůstává 30 min do ověření měniče. | settings | 30 min | Parametry baterie + HA select | Ponechat |
| Strategie nabíjení | `strategie_nabijeni` | — | Výběr způsobu plánování nabíjení. | settings | Dosavadní nastavení | Parametry baterie + HA select | Ponechat |
| Hystereze prodeje (%) | `hystereze_prodeje` | % | Rozdíl SOC pro vyhodnocování prodejní podmínky. | settings | 5 | Parametry baterie + HA number | Ponechat |
| Ukončit před NT (min) | `pred_koncem_nt` | min | Časový předstih konce plánovaného nabíjení před koncem NT. | settings | 5 | Parametry baterie + HA number | Ponechat |
| Noční cíl (%) | `nocni_cil_soc` | % | První cílové SOC nočního nabíjení; při dvou fázích se může dobít výše až na 99 % bez umělého čekání. Skutečné dosažení závisí na BMS, NT, cenách a ekonomice. | settings | 95 | Parametry baterie + HA number | Ponechat |
| Dobíjení v NT | `nt_do99` | — | Umožní doplňkové nabíjení během NT dle strategie. | settings | ano | Parametry baterie + HA switch | Ponechat |
| Dvoufázové nabíjení | `nocni_dve_faze` | — | Umožní rozdělit noční plán do dvou fází. | settings | ano | Parametry baterie + HA switch | Ponechat |
| Režim vysokého SOC | `weekly_policy` | — | Dosavadní 95 %: původní libovolný NT. Noční NT: vybírá pouze zadané noční okno v NT. První nová volba uzná i skutečně dosažené SOC z FVE či jiného zdroje; druhá uzná SOC pouze v potvrzeném nočním NT, nikoliv důkaz zdroje energie. | settings | Dosavadní 95 % | Parametry baterie + HA select | Ponechat |
| Interval vysokého SOC (dní) | `weekly_interval_days` | dní | Interval od posledního skutečného dosažení cíle, v uplynulých dnech po 24 hodinách. Dosavadní režim 7 dní. | settings | 7 | Parametry baterie + HA number | Ponechat |
| Noční okno od (min od půlnoci) | `weekly_start_minute` | min od půlnoci | Začátek nočního okna v místním čase HA, minuty od půlnoci (1320 = 22:00). | settings | 1320 | Parametry baterie + HA number | Ponechat |
| Noční okno do (min od půlnoci) | `weekly_end_minute` | min od půlnoci | Konec nočního okna v místním čase HA, minuty od půlnoci (360 = 06:00). Žádný automatický VT fallback. | settings | 360 | Parametry baterie + HA number | Ponechat |
| Telefon – návrat k plánu | `notify_navrat` | — | Telefonní upozornění na návrat k plánu. | settings | ne | Parametry baterie + HA switch | Ponechat |
| Záložní tolerance SOC (p. b.) | `odchylka_soc` | p. b. | Technická záložní tolerance 1–50 p. b. Výchozí 5; běžně neměnit. AI posuzuje dopad na zbývající plán a automaticky využívá doložená LIVE měření. | settings | 5 | Parametry baterie + HA number | Ponechat |
| Kapacita baterie (kWh) | `kapacita` | kWh | Využitelná kapacita celé baterie v kWh. | settings | 50 | Parametry baterie + HA number | Spojit schéma s instalací |
| Účinnost cyklu (%) | `ucinnost_cyklu` | % | Účinnost celého cyklu nabití a vybití. | settings | 85 | Parametry baterie + HA number | Spojit schéma s instalací |
| Účinnost směru (%) | `ucinnost` | % | Účinnost jednoho směru převodu energie. | settings | 90 | Parametry baterie + HA number | Ponechat |
| Odhad spotřeby (kW) | `spotreba_kw` | kW | Pevný průměrný odběr domu v kW. | settings | 0.7 | Parametry baterie + HA number | Spojit schéma s instalací |
| Noční rezerva (min) | `nocni_rezerva_min` | min | Časová rezerva nočního nabíjení. | settings | 30 | Parametry baterie + HA number | Ponechat |
| Odhad výkonu | `vykon_rezim` | — | Zdroj odhadu výkonu; skutečné bezpečnostní limity platí stále. | settings | Dosavadní nastavení | Parametry baterie + HA select | Ponechat |
| Strategie prodeje | `strategie_prodeje` | — | Volba souvislého prodeje nebo cenových špiček. | settings | Dosavadní nastavení | Parametry baterie + HA select | Ponechat |
| Rezerva | `rezerva_rezim` | — | Způsob výpočtu rezervy pro vlastní spotřebu. | settings | Dosavadní nastavení | Parametry baterie + HA select | Ponechat |
| Předpověď spotřeby | `spotreba_rezim` | — | Způsob předpovědi odběru z pevné hodnoty či historie. | settings | Dosavadní nastavení | Parametry baterie + HA select | Ponechat |
| BMS odhad | `bms_plan` | — | Využije dostupné údaje BMS při plánování. | settings | ano | Parametry baterie + HA switch | Ponechat |
| Pasivní měření nabíjení | `test_nabijeni` | — | Pasivní sledování skutečného nabíjení pro měření. | settings | ne | Parametry baterie + HA switch | Ponechat |
| Interval přepočtu (min) | `prepocet_interval` | min | Odstup adaptivních přepočtů při změně vstupů a během nabíjení. Denní opakování má samostatných 5 minut. | settings | 15 | Parametry baterie + HA number | Ponechat |
| AI řízená tolerance SOC | `odchylka_auto` | — | Historický kompatibilní klíč; odchylku nyní AI vyhodnocuje automaticky. Uložená hodnota zůstává kvůli revizím. | settings | ne | Historické revize + HA switch | Jen kompatibilita |
| Reakce na odchylku SOC | `odchylka_rezim` | — | Pouze upozornit = bez přepočtu kvůli odchylce. Obě přepočítávající volby mají stejný práh SOC; významná odchylka omezuje hlavně reakci na odchylku výkonu. Telefonní upozornění je samostatný přepínač. Přepočty stále podléhají bezpečnostním a časovým podmínkám. | settings | Pouze upozornit | Parametry baterie + HA select | Ponechat |
| Přepočet během nabíjení | `prepocet_behem` | — | Povolí periodický přepočet během nabíjení. | settings | ne | Parametry baterie + HA switch | Ponechat |
| Přepočet po nabíjení | `prepocet_po` | — | Povolí přepočet po nabíjení. | settings | ne | Parametry baterie + HA switch | Ponechat |
| Přepočet po změně cen, SOC, HDO a spotřeby | `prepocet_vstupy` | — | Povolí adaptivní přepočet po změně vstupů. | settings | ano | Parametry baterie + HA switch | Ponechat |
| Úroveň záznamu | `logovani` | — | LOW: chyby, varování a důležité změny. MED: také běžné provozní souhrny. HIGH: podrobné rozhodnutí a cykly. DEBUG: plné vstupy. Úroveň nemění skutečná měření, účetnictví, revize, bezpečnostní audit ani učení. | settings | MED | Diagnostika + HA select | Ponechat |
| Rozsah exportu | `export_obdobi` | — | Rozsah exportu, nikoli doba uchování dat. | settings | Vše | Diagnostika + HA select | Ponechat |

## Režimy, ruční požadavky a auto

| Název | Klíč | Jednotka | Účinek | Zdroj | Výchozí | Výskyt | Rozhodnutí |
|---|---|---|---|---|---|---|---|
| Auto NT | `enabled.auto_nt` | — | Povoluje režim, podléhá prioritám a blokacím. | mode_config | ne | Automatizace + HA switch | Sloučit na kartu, nastavení jen stav |
| Auto FVE | `enabled.auto_fve` | — | Povoluje režim, podléhá prioritám a blokacím. | mode_config | ne | Automatizace + HA switch | Sloučit na kartu, nastavení jen stav |
| Auto Grid | `enabled.auto_grid` | — | Povoluje režim, podléhá prioritám a blokacím. | mode_config | ne | Automatizace + HA switch | Sloučit na kartu, nastavení jen stav |
| Domácnost NT | `enabled.house_nt` | — | Povoluje režim, podléhá prioritám a blokacím. | mode_config | ne | Automatizace + HA switch | Sloučit na kartu, nastavení jen stav |
| Baterie – nabití manuál | `enabled.manual_charge` | — | Povoluje režim, podléhá prioritám a blokacím. | mode_config | ne | Automatizace + HA switch | Sloučit na kartu, nastavení jen stav |
| Baterie – prodej manuál | `enabled.manual_sale` | — | Povoluje režim, podléhá prioritám a blokacím. | mode_config | ne | Automatizace + HA switch | Sloučit na kartu, nastavení jen stav |
| Baterie AI | `enabled.battery_ai` | — | Povoluje režim, podléhá prioritám a blokacím. | mode_config | ano | Automatizace + HA switch | Sloučit na kartu, nastavení jen stav |
| Cílové SOC auta | `parameters.auto_nt_target` | % | Cílové SOC auta při nabíjení v NT. | mode_config | 80 | Parametry režimu + HA number | Ponechat |
| Hystereze auta | `parameters.auto_nt_hysteresis` | % | Pokles pod cíl nutný pro nový start. | mode_config | 5 | Parametry režimu + HA number | Ponechat |
| Vypnout před koncem NT | `parameters.auto_nt_stop` | min | Předstih vypnutí wallboxu před koncem NT. | mode_config | 5 | Parametry režimu + HA number | Ponechat |
| Minimum pro restart | `parameters.auto_nt_restart` | min | Minimální zbývající čas NT pro nový start. | mode_config | 20 | Parametry režimu + HA number | Ponechat |
| Cílové SOC auta | `parameters.auto_fve_target` | % | Cílové SOC auta z FVE. | mode_config | 80 | Parametry režimu + HA number | Ponechat |
| Minimální SOC Deye | `parameters.auto_fve_min` | % | Minimální SOC domácí baterie pro FVE režim. | mode_config | 50 | Parametry režimu + HA number | Ponechat |
| Hystereze Deye | `parameters.auto_fve_hysteresis` | % | Rozdíl mezi povolením a ukončením FVE; součet s minimem nejvýše 100 %. | mode_config | 10 | Parametry režimu + HA number | Ponechat |
| Cílové SOC auta | `parameters.auto_grid_target` | % | Cílové SOC auta ze sítě. | mode_config | 80 | Parametry režimu + HA number | Ponechat |
| Low SOC při prodeji | `parameters.sale_low_soc` | % | Dočasný Low SOC; původní hodnota se bezpečně obnoví. | mode_config | 20 | Parametry režimu + HA number | Ponechat |
| Výkon prodeje | `parameters.sale_power` | W | Uložený požadavek ručního prodeje ve W. Nad 4600 W se zobrazí varování a nový povel se omezí; není to potvrzení skutečného přetoku. | mode_config | 4600 | Parametry režimu + HA number | Ponechat |
| Výkon po ukončení | `parameters.sale_after` | W | Export po ukončení, bezpečnostně 0–20 W. | mode_config | 20 | Parametry režimu + HA number | Ponechat |
| Konečné SOC | `parameters.sale_min_soc` | % | Ukončovací SOC při povoleném limitu. | mode_config | 20 | Parametry režimu + HA number | Ponechat |
| Minimální cena | `parameters.sale_min_price` | Kč/MWh | Minimální cena prodeje v Kč/MWh. | mode_config | 7000 | Parametry režimu + HA number | Ponechat |
| Délka prodeje | `parameters.sale_minutes` | min | Maximální trvání prodeje při povoleném limitu. | mode_config | 60 | Parametry režimu + HA number | Ponechat |
| Začátek prodeje | `parameters.sale_from` | epoch | Začátek časového okna prodeje. | mode_config | 0 | Parametry režimu + HA datetime | Ponechat |
| Konec prodeje | `parameters.sale_to` | epoch | Konec časového okna prodeje. | mode_config | 0 | Parametry režimu + HA datetime | Ponechat |
| Začátek nabíjení | `parameters.charge_from` | epoch | Začátek okna ručního nabíjení. | mode_config | 0 | Parametry režimu + HA datetime | Ponechat |
| Konec nabíjení | `parameters.charge_to` | epoch | Konec okna ručního nabíjení. | mode_config | 0 | Parametry režimu + HA datetime | Ponechat |
| Cílové SOC baterie | `parameters.charge_target` | % | Cílové SOC baterie při ručním nabíjení. | mode_config | 99 | Parametry režimu + HA number | Ponechat |
| Nabíjecí výkon | `parameters.charge_kw` | kW | Požadovaný výkon ručního nabíjení; při souběhu s autem platí nižší bezpečnostní limit. | mode_config | 3 | Parametry režimu + HA number | Ponechat |
| Použít limit SOC | `parameters.sale_soc_limit` | — | Zapne ukončení při nastaveném SOC. | mode_config | ano | Parametry režimu + HA switch | Ponechat |
| Použít cenový limit | `parameters.sale_price_limit` | — | Zapne ukončení při ceně pod limitem. | mode_config | ne | Parametry režimu + HA switch | Ponechat |
| Použít délku | `parameters.sale_duration_limit` | — | Zapne ukončení po nastavené době. | mode_config | ne | Parametry režimu + HA switch | Ponechat |
| Použít časové okno | `parameters.sale_window` | — | Omezí prodej na zvolené časové okno. | mode_config | ne | Parametry režimu + HA switch | Ponechat |
| Strategie Baterie AI | `parameters.battery_ai_policy` | — | Manuál používá uložené strategie, AI volí adaptivní nabíjení a AI prodej. | mode_config | manual | Automatizace | Společně s enabled.battery_ai |
| Strop povelu exportu | `export_guard.LIMIT_W` | W | Omezení nového povelu AI i manuálu. Skutečný tok je měření. | kód | 4600 | Stav exportu | Pouze čtení |

## Teplá voda

| Název | Klíč | Jednotka | Účinek | Zdroj | Výchozí | Výskyt | Rozhodnutí |
|---|---|---|---|---|---|---|---|
| Minimum B1 (°C) | `tuv_b1_min` | °C | Dolní mez teploty B1 a ochrana proti vychlazení | HA options | 43 | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Maximum B1 (°C) | `tuv_b1_max` | °C | Horní mez ohřevu B1 | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Minimum B2 (°C) | `tuv_b2_min` | °C | Dolní teplotní mez B2 v modelu | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Maximum B2 (°C) | `tuv_b2_max` | °C | Horní teplota B2 pro cirkulaci | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Cíl B2 (°C) | `tuv_b2_target` | °C | Cíl přenosu do B2 | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Večerní termín (minuta dne) | `tuv_evening_minute` | minuta dne | Termín dosažení večerního cíle | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Objem B1 (l) | `tuv_b1_l` | l | Převod energie a změny teploty B1 | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Objem B2 (l) | `tuv_b2_l` | l | Převod energie a změny teploty B2 | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Příkon čerpadla (W) | `tuv_pump_w` | W | Příkon čerpadla bez měření | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Rozdíl start (°C) | `tuv_delta_on` | °C | Požadovaný rozdíl B1 a B2 při startu | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Rozdíl stop (°C) | `tuv_delta_off` | °C | Minimální rozdíl při pokračování přenosu | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Rezerva B1 (°C) | `tuv_transfer_reserve` | °C | Zvyšuje dolní mez vypnutí čerpadla nad minimum B1 | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Start pod maximem (°C) | `tuv_pump_start_below_max` | °C | Odstup od maxima B1 pro spuštění | HA options | 10 | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Stop pod maximem (°C) | `tuv_pump_stop_below_max` | °C | Odstup od maxima B1 pro zastavení | HA options | 15 | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Teplotní hystereze (°C) | `tuv_temp_hysteresis` | °C | Odstup od cíle pro opětovné zapnutí | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Výkonová hystereze (W) | `tuv_power_hysteresis_w` | W | Výkonová rezerva proti častému spínání | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Potvrzení výkonu (s) | `tuv_power_confirm_s` | s | Požadované trvání přebytku před startem | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Tolerance přechodu (s) | `tuv_transient_s` | s | Pouze validace staršího pole. Neprodlužuje běh v LIVE | HA options | bez hodnoty | Průvodce při založení či opravě | Přesunout do kompatibility |
| Min. běh B1 v simulaci (s) | `tuv_b1_min_run_s` | s | Minimální běh B1 pouze v simulaci | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Pauza B1 (s) | `tuv_b1_pause_s` | s | Nejkratší odstávka B1 před restartem | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Max. běh B1 (s) | `tuv_b1_max_run_s` | s | Časová ochrana B1 | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Min. běh čerpadla v simulaci (s) | `tuv_pump_min_run_s` | s | Minimální běh čerpadla pouze v simulaci | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Pauza čerpadla (s) | `tuv_pump_pause_s` | s | Nejkratší odstávka čerpadla | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Max. běh čerpadla (s) | `tuv_pump_max_run_s` | s | Časová ochrana čerpadla | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Kritický NT cíl B1 (°C) | `tuv_nt_target` | °C | Teplotní cíl po schválení NT | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Max. doba NT souhlasu (min) | `tuv_nt_approval_min` | min | Časový strop souhlasu NT | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Předstih upozornění (min) | `tuv_nt_notice_min` | min | Předstih nabídky NT | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Ruční cíl B1 (°C) | `tuv_manual_target` | °C | Ukončení ručního ohřevu při dosažení cíle | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Ruční max. čas (min) | `tuv_manual_max_min` | min | Nejdelší ruční požadavek | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Přepočet (min) | `tuv_replan_min` | min | Platnost simulace TUV | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Rezerva termínu (min) | `tuv_lead_min` | min | Časový předstih v modelu TUV | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Tepelný přenos (kW) | `tuv_transfer_kw` | kW | Odhad energie předané z B1 do B2 | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Tepelné ztráty B1 (kW) | `tuv_loss_b1_kw` | kW | Odhad chladnutí B1 | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Tepelné ztráty B2 (kW) | `tuv_loss_b2_kw` | kW | Odhad chladnutí B2 | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Odběr tepla (kW) | `tuv_draw_kw` | kW | Odhad odběru tepla z vody | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Odhad účinnosti (%) | `tuv_efficiency` | % | Přepočet elektrické energie na teplo | HA options | bez hodnoty | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Příkon B1 (kW) | `heater_kw` | kW | Příkon ohřevu B1 při výpočtu přebytku | HA options | 2 | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Večerní cíl (°C) | `water_target` | °C | Večerní cílová teplota | HA options | 55 | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| SOC pro běžný ohřev (%) | `summer_soc` | % | Mez SOC pro běžný ohřev z FVE | HA options | 80 | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Výkonová rezerva (kW) | `margin_kw` | kW | Rezerva při výpočtu dostupného přebytku | HA options | 0.2 | Průvodce při založení či opravě, potom panel TUV v STOP | Sloučit číselné editory |
| Povolit modul TUV | `tuv_enabled` | — | Povolit modul TUV | HA options | ne | Průvodce TUV | Ponechat |
| Souhlas s LIVE pro TUV | `tuv_live_confirmed` | — | Souhlas s LIVE pro TUV | HA options | ne | Průvodce TUV | Ponechat |
| Priorita při kritické potřebě a komfortu | `tuv_priority` | — | Priorita při kritické potřebě a komfortu | HA options | ne | Průvodce TUV | Ponechat |
| Počáteční povolení B2 | `tuv_b2_enabled` | — | Počáteční povolení B2 | HA options | ne | Průvodce TUV | Po založení režim B2 na kartě |
| Počáteční AI místo teplot | `tuv_adaptive` | — | Počáteční AI místo teplot | HA options | ne | Průvodce TUV | Po založení režim B2 na kartě |
| Potvrzení zahrnutí do měření domu | `tuv_house_includes` | — | Potvrzení zahrnutí do měření domu | HA options | ne | Průvodce TUV | Ponechat |
| Potvrzení hydraulických ochran | `tuv_hydraulic_confirmed` | — | Potvrzení hydraulických ochran | HA options | ne | Průvodce TUV | Ponechat |
| Povolené časové úseky simulace | `tuv_windows` | — | Povolené časové úseky simulace | HA options | prázdné | Průvodce TUV | Ponechat |
| Pořadí baterie a přebytků | `tuv_priority_order` | — | Pořadí baterie a přebytků | HA options | battery_first | Průvodce TUV | Ponechat |
| Povolení B1 | `tuv_b1_enabled` | — | Provozní povolení ohřevu | Stav řadiče | ano | Karta B1 | Ponechat |
| Režim B2 | `tuv_b2_mode` | — | Volí cirkulaci, manuál, teploty nebo AI | Stav řadiče | dle počáteční volby | Karta B2 | Ponechat |

## Integrace a připojení

| Název | Klíč | Jednotka | Účinek | Zdroj | Výchozí | Výskyt | Rozhodnutí |
|---|---|---|---|---|---|---|---|
| Doručování incidentů | `alerts` | — | Doručování incidentů | HA options | ano | Konfigurace HA | Ponechat |
| Historické porovnání 2.x | `paired` | — | Historické porovnání 2.x | HA options | ne | Konfigurace HA | Pevně vypnuto v samostatném profilu |
| Historické načítání modelu | `read_model` | — | Historické načítání modelu | HA options | ne | Konfigurace HA | Pevně vypnuto v samostatném profilu |
| Pozastavení integrace | `paused` | — | Pozastavení integrace | HA options | ne | Konfigurace HA | Ponechat |
| Mapování wallboxu | `wallbox` | — | Mapování wallboxu | HA options | ne | Konfigurace HA | Ponechat |
| Mapování auta | `vehicle` | — | Mapování auta | HA options | ne | Konfigurace HA | Ponechat |
| Teploty modulů | `modules` | — | Teploty modulů | HA options | ne | Konfigurace HA | Ponechat |
| Letní přebytky a přístup k TUV | `summer` | — | Letní přebytky a přístup k TUV | HA options | ne | Konfigurace HA | Ponechat |
| Interval výpočtu kandidáta žurnálu | `minutes` | min | Interval výpočtu kandidáta žurnálu | HA options | 5 | Konfigurace HA | Ponechat |
| Zdroj rozvrhu HDO | `hdo_source` | — | Zdroj rozvrhu HDO | HA options | entity | Konfigurace HA | Ponechat |
| Obrácení znaménka sítě | `invert_grid` | — | Obrácení znaménka sítě | HA options | ne | Konfigurace HA | Ponechat |
| Obrácení znaménka baterie | `invert_battery` | — | Obrácení znaménka baterie | HA options | ne | Konfigurace HA | Ponechat |
| Cíl oznámení | `notify_service` | — | Cíl oznámení | HA options | prázdné | Konfigurace HA | Ponechat |
| Intervaly NT pracovních dnů | `hdo_workdays` | — | Intervaly NT pracovních dnů | HA options | prázdné | Konfigurace HA | Ponechat |
| Intervaly NT o víkendu | `hdo_weekend` | — | Intervaly NT o víkendu | HA options | prázdné | Konfigurace HA | Ponechat |
| Časové pásmo ručního HDO | `hdo_timezone` | — | Časové pásmo ručního HDO | HA options | HA | Konfigurace HA | Ponechat |
| Odkaz na zdroj predikce FVE | `solar_entry_id` | — | Odkaz na zdroj predikce FVE | HA options | prázdné | Konfigurace HA | Ponechat |
| SOC baterie (%) | `entities.soc` | % | Skutečné nabití celé baterie z Deye, 0–100 %. Nepoužívej cílové SOC ani SOC auta. Měření musí být mladší než 5 minut. | HA options | bez výběru | Mapování core | Ponechat v HA |
| Rozvrh HDO | `entities.schedule` | — | Senzor s atributem schedule. Každý úsek má start, end s časovou zónou a tariff NT nebo VT. Samotný přepínač tarifu nestačí. | HA options | bez výběru | Mapování core | Ponechat v HA |
| Dnešní výkupní ceny | `entities.price` | — | Čtvrthodinové ceny v Kč/MWh nebo Kč/kWh. Atributy mají čas začátku intervalu a číselnou cenu. Samotná aktuální cena nestačí. | HA options | bez výběru | Mapování core | Ponechat v HA |
| Povolený nabíjecí proud BMS (A) | `entities.amps` | A | Potřebný, pokud SOC nemá atribut BMS Charging Current. Vyber povolený limit, nikoli právě tekoucí proud. Nula znamená zákaz nabíjení. | HA options | bez výběru | Mapování bms | Ponechat v HA |
| Napětí baterie (V) | `entities.volts` | V | Potřebné, pokud SOC nemá BMS Voltage. Celé nízkonapěťové úložiště Deye, podporováno 30–70 V. Bez údajů BMS zůstane pouze měření. | HA options | bez výběru | Mapování bms | Ponechat v HA |
| Horní limit nabíjení BMS (A) | `entities.maxamps` | A | Další omezení proudu. Použije se nižší dostupný limit. | HA options | bez výběru | Mapování bms | Ponechat v HA |
| Teplota baterie (°C) | `entities.temp` | °C | Pro odhad nabíjecího výkonu za chladu. Bez ní je odhad méně přesný. | HA options | bez výběru | Mapování bms | Ponechat v HA |
| Výkon baterie (W nebo kW) | `entities.battery` | W nebo kW | Kladný při vybíjení, záporný při nabíjení. Bez něj nelze ověřit skutečné chování baterie. | HA options | bez výběru | Mapování meters | Ponechat v HA |
| Výkon sítě (W nebo kW) | `entities.grid` | W nebo kW | Celkový tok na přípojce. Kladný odběr, záporná dodávka. Bez něj se nevyhodnotí přetok. | HA options | bez výběru | Mapování meters | Ponechat v HA |
| Výroba FVE (W nebo kW) | `entities.pv` | W nebo kW | Celkový okamžitý výkon panelů. Nevybírej denní energii v kWh. | HA options | bez výběru | Mapování meters | Ponechat v HA |
| Spotřeba domu (W nebo kW) | `entities.house` | W nebo kW | Deye Load / UPS, stejná měřicí hranice jako ve 2.x. Pro odhad spotřeby. | HA options | bez výběru | Mapování meters | Ponechat v HA |
| Aktuální nízký tarif | `entities.nt` | — | Zapnuto = NT. Bez vybrané entity se tarif odvodí z rozvrhu. Rozpor s měřením zastaví plánování. | HA options | bez výběru | Mapování tariffs | Ponechat v HA |
| Platnost rozvrhu do | `entities.expiry` | — | Datum a čas konce platnosti. Bez entity se použije konec posledního intervalu. | HA options | bez výběru | Mapování tariffs | Ponechat v HA |
| Zbývající čas NT | `entities.duration` | — | Odpočet do konce právě probíhajícího NT. Bez entity se odvodí z rozvrhu. | HA options | bez výběru | Mapování tariffs | Ponechat v HA |
| Zítřejší ceny | `entities.tomorrow` | — | Pro plán na další den. Stejné jednotky jako dnes. Podporuje číslo i dvojici pořadí a cena. Bez dat se horizont zkrátí. | HA options | bez výběru | Mapování tariffs | Ponechat v HA |
| CENTRÁLNÍ STOP 2.x | `entities.stop` | — | Povinné v profilu 2.x. Slouží k porovnání a bezpečnému předání řízení; vlastní SIM pokračuje i při STOP 2.x. | HA options | bez výběru | Mapování legacy | Jen historický profil |
| Uložený plán 2.x | `entities.ref` | — | Nutné jen pro výpočet shody. Vyber senzor s atributem ai.windows. Náhled se ignoruje. | HA options | bez výběru | Mapování legacy | Jen historický profil |
| Kdo řídí Deye | `entities.owner` | — | Text vlastníka zařízení pro porovnání. | HA options | bez výběru | Mapování legacy | Jen historický profil |
| Stav baterie 2.x | `entities.controller` | — | Slovní stav původního řadiče. | HA options | bez výběru | Mapování legacy | Jen historický profil |
| Stav auta 2.x | `entities.auto` | — | Slovní stav nabíjení auta. | HA options | bez výběru | Mapování legacy | Jen historický profil |
| Stav domácnosti NT | `entities.home` | — | Slovní stav ochrany baterie domácnosti. | HA options | bez výběru | Mapování legacy | Jen historický profil |
| Modul 1 • nejnižší teplota článku (°C) | `entities.cell1` | °C | Pro přesnější odhad v chladu. Vyber minimum článků tohoto modulu. Neosazené moduly nech prázdné. | HA options | bez výběru | Mapování modules | Ponechat v HA |
| Modul 2 • nejnižší teplota článku (°C) | `entities.cell2` | °C | Pro přesnější odhad v chladu. Vyber minimum článků tohoto modulu. Neosazené moduly nech prázdné. | HA options | bez výběru | Mapování modules | Ponechat v HA |
| Modul 3 • nejnižší teplota článku (°C) | `entities.cell3` | °C | Pro přesnější odhad v chladu. Vyber minimum článků tohoto modulu. Neosazené moduly nech prázdné. | HA options | bez výběru | Mapování modules | Ponechat v HA |
| Modul 4 • nejnižší teplota článku (°C) | `entities.cell4` | °C | Pro přesnější odhad v chladu. Vyber minimum článků tohoto modulu. Neosazené moduly nech prázdné. | HA options | bez výběru | Mapování modules | Ponechat v HA |
| Modul 5 • nejnižší teplota článku (°C) | `entities.cell5` | °C | Pro přesnější odhad v chladu. Vyber minimum článků tohoto modulu. Neosazené moduly nech prázdné. | HA options | bez výběru | Mapování modules | Ponechat v HA |
| Modul 6 • nejnižší teplota článku (°C) | `entities.cell6` | °C | Pro přesnější odhad v chladu. Vyber minimum článků tohoto modulu. Neosazené moduly nech prázdné. | HA options | bez výběru | Mapování modules | Ponechat v HA |
| Modul 7 • nejnižší teplota článku (°C) | `entities.cell7` | °C | Pro přesnější odhad v chladu. Vyber minimum článků tohoto modulu. Neosazené moduly nech prázdné. | HA options | bez výběru | Mapování modules | Ponechat v HA |
| Modul 8 • nejnižší teplota článku (°C) | `entities.cell8` | °C | Pro přesnější odhad v chladu. Vyber minimum článků tohoto modulu. Neosazené moduly nech prázdné. | HA options | bez výběru | Mapování modules | Ponechat v HA |
| Modul 9 • nejnižší teplota článku (°C) | `entities.cell9` | °C | Pro přesnější odhad v chladu. Vyber minimum článků tohoto modulu. Neosazené moduly nech prázdné. | HA options | bez výběru | Mapování modules | Ponechat v HA |
| Modul 10 • nejnižší teplota článku (°C) | `entities.cell10` | °C | Pro přesnější odhad v chladu. Vyber minimum článků tohoto modulu. Neosazené moduly nech prázdné. | HA options | bez výběru | Mapování modules | Ponechat v HA |
| Nabíjení auta (W nebo kW) | `entities.car` | W nebo kW | Aktuální příkon wallboxu. Pomáhá určit prioritu auta. Bez elektromobilu nech prázdné. | HA options | bez výběru | Mapování wallbox | Ponechat v HA |
| Připojení kabelu | `entities.plug` | — | Volitelné. Textový stav Zappi, například Charging. U jiných wallboxů rozhoduje hlavně měřený příkon. | HA options | bez výběru | Mapování wallbox | Ponechat v HA |
| Stav wallboxu | `entities.wallstatus` | — | Volitelné. Pro deník, například čekání nebo nabíjení. | HA options | bez výběru | Mapování wallbox | Ponechat v HA |
| Nabití vozidla (%) | `entities.carsoc` | % | Volitelné. SOC trakční baterie auta. Bez něj se dosažení cíle auta neodhaduje. | HA options | bez výběru | Mapování vehicle | Ponechat v HA |
| Cíl nabití auta (%) | `entities.cartarget` | % | Volitelné. Pomocník nebo číselný senzor s požadovaným SOC vozidla. | HA options | bez výběru | Mapování vehicle | Jen historický profil |
| Teplota vody (°C) | `entities.water` | °C | Volitelné. Bez aktuální teploty se ukáže jen dostupný přebytek, bez doporučení topit. | HA options | bez výběru | Mapování summer | Ponechat v HA |
| Skutečný příkon bojleru (W nebo kW) | `entities.heater` | W nebo kW | Volitelné. Umožní rozpoznat již běžící ohřev. Bez měření je návrh jen orientační. | HA options | bez výběru | Mapování summer | Ponechat v HA |
| Teplota B2 (°C) | `entities.water2` | °C | Výslovně vyber správnou entitu; bez potvrzené konfigurace nevznikne plán. | HA options | bez výběru | Mapování summer | Ponechat v HA |
| Relé / stykač B1 | `entities.heater_switch` | — | Výslovně vyber správnou entitu; bez potvrzené konfigurace nevznikne plán. | HA options | bez výběru | Mapování summer | Ponechat v HA |
| Sonoff čerpadlo B1 → B2 | `entities.pump_switch` | — | Výslovně vyber správnou entitu; bez potvrzené konfigurace nevznikne plán. | HA options | bez výběru | Mapování summer | Ponechat v HA |
| Měřený příkon čerpadla (W/kW) | `entities.pump_power` | W/kW | Výslovně vyber správnou entitu; bez potvrzené konfigurace nevznikne plán. | HA options | bez výběru | Mapování summer | Ponechat v HA |

## Fyzické registry

| Název | Klíč | Jednotka | Účinek | Zdroj | Výchozí | Výskyt | Rozhodnutí |
|---|---|---|---|---|---|---|---|
| deye stridac program 1 charging | `device_registers.select.deye_stridac_program_1_charging` | entity_id | Registr měniče pro řízení a obnovu | HA options | select.deye_stridac_program_1_charging | Registry HA reg_0 | Ponechat v HA |
| deye stridac program 2 charging | `device_registers.select.deye_stridac_program_2_charging` | entity_id | Registr měniče pro řízení a obnovu | HA options | select.deye_stridac_program_2_charging | Registry HA reg_1 | Ponechat v HA |
| deye stridac program 3 charging | `device_registers.select.deye_stridac_program_3_charging` | entity_id | Registr měniče pro řízení a obnovu | HA options | select.deye_stridac_program_3_charging | Registry HA reg_2 | Ponechat v HA |
| deye stridac program 4 charging | `device_registers.select.deye_stridac_program_4_charging` | entity_id | Registr měniče pro řízení a obnovu | HA options | select.deye_stridac_program_4_charging | Registry HA reg_3 | Ponechat v HA |
| deye stridac program 5 charging | `device_registers.select.deye_stridac_program_5_charging` | entity_id | Registr měniče pro řízení a obnovu | HA options | select.deye_stridac_program_5_charging | Registry HA reg_4 | Ponechat v HA |
| deye stridac program 6 charging | `device_registers.select.deye_stridac_program_6_charging` | entity_id | Registr měniče pro řízení a obnovu | HA options | select.deye_stridac_program_6_charging | Registry HA reg_5 | Ponechat v HA |
| deye stridac program 1 time | `device_registers.time.deye_stridac_program_1_time` | entity_id | Registr měniče pro řízení a obnovu | HA options | time.deye_stridac_program_1_time | Registry HA reg_6 | Ponechat v HA |
| deye stridac program 2 time | `device_registers.time.deye_stridac_program_2_time` | entity_id | Registr měniče pro řízení a obnovu | HA options | time.deye_stridac_program_2_time | Registry HA reg_7 | Ponechat v HA |
| deye stridac program 3 time | `device_registers.time.deye_stridac_program_3_time` | entity_id | Registr měniče pro řízení a obnovu | HA options | time.deye_stridac_program_3_time | Registry HA reg_8 | Ponechat v HA |
| deye stridac program 4 time | `device_registers.time.deye_stridac_program_4_time` | entity_id | Registr měniče pro řízení a obnovu | HA options | time.deye_stridac_program_4_time | Registry HA reg_9 | Ponechat v HA |
| deye stridac program 5 time | `device_registers.time.deye_stridac_program_5_time` | entity_id | Registr měniče pro řízení a obnovu | HA options | time.deye_stridac_program_5_time | Registry HA reg_10 | Ponechat v HA |
| deye stridac program 6 time | `device_registers.time.deye_stridac_program_6_time` | entity_id | Registr měniče pro řízení a obnovu | HA options | time.deye_stridac_program_6_time | Registry HA reg_11 | Ponechat v HA |
| deye stridac program 1 power | `device_registers.number.deye_stridac_program_1_power` | entity_id | Registr měniče pro řízení a obnovu | HA options | number.deye_stridac_program_1_power | Registry HA reg_12 | Ponechat v HA |
| deye stridac program 2 power | `device_registers.number.deye_stridac_program_2_power` | entity_id | Registr měniče pro řízení a obnovu | HA options | number.deye_stridac_program_2_power | Registry HA reg_13 | Ponechat v HA |
| deye stridac program 3 power | `device_registers.number.deye_stridac_program_3_power` | entity_id | Registr měniče pro řízení a obnovu | HA options | number.deye_stridac_program_3_power | Registry HA reg_14 | Ponechat v HA |
| deye stridac program 4 power | `device_registers.number.deye_stridac_program_4_power` | entity_id | Registr měniče pro řízení a obnovu | HA options | number.deye_stridac_program_4_power | Registry HA reg_15 | Ponechat v HA |
| deye stridac program 5 power | `device_registers.number.deye_stridac_program_5_power` | entity_id | Registr měniče pro řízení a obnovu | HA options | number.deye_stridac_program_5_power | Registry HA reg_16 | Ponechat v HA |
| deye stridac program 6 power | `device_registers.number.deye_stridac_program_6_power` | entity_id | Registr měniče pro řízení a obnovu | HA options | number.deye_stridac_program_6_power | Registry HA reg_17 | Ponechat v HA |
| deye stridac program 1 soc | `device_registers.number.deye_stridac_program_1_soc` | entity_id | Registr měniče pro řízení a obnovu | HA options | number.deye_stridac_program_1_soc | Registry HA reg_18 | Ponechat v HA |
| deye stridac program 2 soc | `device_registers.number.deye_stridac_program_2_soc` | entity_id | Registr měniče pro řízení a obnovu | HA options | number.deye_stridac_program_2_soc | Registry HA reg_19 | Ponechat v HA |
| deye stridac program 3 soc | `device_registers.number.deye_stridac_program_3_soc` | entity_id | Registr měniče pro řízení a obnovu | HA options | number.deye_stridac_program_3_soc | Registry HA reg_20 | Ponechat v HA |
| deye stridac program 4 soc | `device_registers.number.deye_stridac_program_4_soc` | entity_id | Registr měniče pro řízení a obnovu | HA options | number.deye_stridac_program_4_soc | Registry HA reg_21 | Ponechat v HA |
| deye stridac program 5 soc | `device_registers.number.deye_stridac_program_5_soc` | entity_id | Registr měniče pro řízení a obnovu | HA options | number.deye_stridac_program_5_soc | Registry HA reg_22 | Ponechat v HA |
| deye stridac program 6 soc | `device_registers.number.deye_stridac_program_6_soc` | entity_id | Registr měniče pro řízení a obnovu | HA options | number.deye_stridac_program_6_soc | Registry HA reg_23 | Ponechat v HA |
| deye stridac time of use | `device_registers.select.deye_stridac_time_of_use` | entity_id | Registr měniče pro řízení a obnovu | HA options | select.deye_stridac_time_of_use | Registry HA reg_24 | Ponechat v HA |
| deye stridac battery grid charging | `device_registers.switch.deye_stridac_battery_grid_charging` | entity_id | Registr měniče pro řízení a obnovu | HA options | switch.deye_stridac_battery_grid_charging | Registry HA reg_25 | Ponechat v HA |
| deye stridac battery low soc | `device_registers.number.deye_stridac_battery_low_soc` | entity_id | Registr měniče pro řízení a obnovu | HA options | number.deye_stridac_battery_low_soc | Registry HA reg_26 | Ponechat v HA |
| deye stridac export surplus power | `device_registers.number.deye_stridac_export_surplus_power` | entity_id | Registr měniče pro řízení a obnovu | HA options | number.deye_stridac_export_surplus_power | Registry HA reg_27 | Ponechat v HA |
| deye stridac export surplus | `device_registers.switch.deye_stridac_export_surplus` | entity_id | Registr měniče pro řízení a obnovu | HA options | switch.deye_stridac_export_surplus | Registry HA reg_28 | Ponechat v HA |
| deye stridac battery 1 alarm | `device_registers.binary_sensor.deye_stridac_battery_1_alarm` | entity_id | Blokace při alarmu nebo chybě | HA options | binary_sensor.deye_stridac_battery_1_alarm | Registry HA reg_29 | Ponechat v HA |
| deye stridac battery 1 fault | `device_registers.binary_sensor.deye_stridac_battery_1_fault` | entity_id | Blokace při alarmu nebo chybě | HA options | binary_sensor.deye_stridac_battery_1_fault | Registry HA reg_30 | Ponechat v HA |
| deye stridac battery 2 alarm | `device_registers.binary_sensor.deye_stridac_battery_2_alarm` | entity_id | Blokace při alarmu nebo chybě | HA options | binary_sensor.deye_stridac_battery_2_alarm | Registry HA reg_31 | Ponechat v HA |
| deye stridac battery 2 fault | `device_registers.binary_sensor.deye_stridac_battery_2_fault` | entity_id | Blokace při alarmu nebo chybě | HA options | binary_sensor.deye_stridac_battery_2_fault | Registry HA reg_32 | Ponechat v HA |
| deye stridac battery 3 alarm | `device_registers.binary_sensor.deye_stridac_battery_3_alarm` | entity_id | Blokace při alarmu nebo chybě | HA options | binary_sensor.deye_stridac_battery_3_alarm | Registry HA reg_33 | Ponechat v HA |
| deye stridac battery 3 fault | `device_registers.binary_sensor.deye_stridac_battery_3_fault` | entity_id | Blokace při alarmu nebo chybě | HA options | binary_sensor.deye_stridac_battery_3_fault | Registry HA reg_34 | Ponechat v HA |
| deye stridac battery 4 alarm | `device_registers.binary_sensor.deye_stridac_battery_4_alarm` | entity_id | Blokace při alarmu nebo chybě | HA options | binary_sensor.deye_stridac_battery_4_alarm | Registry HA reg_35 | Ponechat v HA |
| deye stridac battery 4 fault | `device_registers.binary_sensor.deye_stridac_battery_4_fault` | entity_id | Blokace při alarmu nebo chybě | HA options | binary_sensor.deye_stridac_battery_4_fault | Registry HA reg_36 | Ponechat v HA |
| deye stridac battery alarm | `device_registers.binary_sensor.deye_stridac_battery_alarm` | entity_id | Blokace při alarmu nebo chybě | HA options | binary_sensor.deye_stridac_battery_alarm | Registry HA reg_37 | Ponechat v HA |
| deye stridac battery fault | `device_registers.binary_sensor.deye_stridac_battery_fault` | entity_id | Blokace při alarmu nebo chybě | HA options | binary_sensor.deye_stridac_battery_fault | Registry HA reg_38 | Ponechat v HA |
| fve deye stridac battery 10 alarm | `device_registers.binary_sensor.fve_deye_stridac_battery_10_alarm` | entity_id | Blokace při alarmu nebo chybě | HA options | binary_sensor.fve_deye_stridac_battery_10_alarm | Registry HA reg_39 | Ponechat v HA |
| fve deye stridac battery 10 fault | `device_registers.binary_sensor.fve_deye_stridac_battery_10_fault` | entity_id | Blokace při alarmu nebo chybě | HA options | binary_sensor.fve_deye_stridac_battery_10_fault | Registry HA reg_40 | Ponechat v HA |
| fve deye stridac battery 5 alarm | `device_registers.binary_sensor.fve_deye_stridac_battery_5_alarm` | entity_id | Blokace při alarmu nebo chybě | HA options | binary_sensor.fve_deye_stridac_battery_5_alarm | Registry HA reg_41 | Ponechat v HA |
| fve deye stridac battery 5 fault | `device_registers.binary_sensor.fve_deye_stridac_battery_5_fault` | entity_id | Blokace při alarmu nebo chybě | HA options | binary_sensor.fve_deye_stridac_battery_5_fault | Registry HA reg_42 | Ponechat v HA |
| fve deye stridac battery 6 alarm | `device_registers.binary_sensor.fve_deye_stridac_battery_6_alarm` | entity_id | Blokace při alarmu nebo chybě | HA options | binary_sensor.fve_deye_stridac_battery_6_alarm | Registry HA reg_43 | Ponechat v HA |
| fve deye stridac battery 6 fault | `device_registers.binary_sensor.fve_deye_stridac_battery_6_fault` | entity_id | Blokace při alarmu nebo chybě | HA options | binary_sensor.fve_deye_stridac_battery_6_fault | Registry HA reg_44 | Ponechat v HA |
| fve deye stridac battery 7 alarm | `device_registers.binary_sensor.fve_deye_stridac_battery_7_alarm` | entity_id | Blokace při alarmu nebo chybě | HA options | binary_sensor.fve_deye_stridac_battery_7_alarm | Registry HA reg_45 | Ponechat v HA |
| fve deye stridac battery 7 fault | `device_registers.binary_sensor.fve_deye_stridac_battery_7_fault` | entity_id | Blokace při alarmu nebo chybě | HA options | binary_sensor.fve_deye_stridac_battery_7_fault | Registry HA reg_46 | Ponechat v HA |
| fve deye stridac battery 8 alarm | `device_registers.binary_sensor.fve_deye_stridac_battery_8_alarm` | entity_id | Blokace při alarmu nebo chybě | HA options | binary_sensor.fve_deye_stridac_battery_8_alarm | Registry HA reg_47 | Ponechat v HA |
| fve deye stridac battery 8 fault | `device_registers.binary_sensor.fve_deye_stridac_battery_8_fault` | entity_id | Blokace při alarmu nebo chybě | HA options | binary_sensor.fve_deye_stridac_battery_8_fault | Registry HA reg_48 | Ponechat v HA |
| fve deye stridac battery 9 alarm | `device_registers.binary_sensor.fve_deye_stridac_battery_9_alarm` | entity_id | Blokace při alarmu nebo chybě | HA options | binary_sensor.fve_deye_stridac_battery_9_alarm | Registry HA reg_49 | Ponechat v HA |
| fve deye stridac battery 9 fault | `device_registers.binary_sensor.fve_deye_stridac_battery_9_fault` | entity_id | Blokace při alarmu nebo chybě | HA options | binary_sensor.fve_deye_stridac_battery_9_fault | Registry HA reg_50 | Ponechat v HA |
| myenergi zappi 24038085 charge mode | `device_registers.select.myenergi_zappi_24038085_charge_mode` | entity_id | Režim wallboxu | HA options | select.myenergi_zappi_24038085_charge_mode | Registry HA reg_51 | Ponechat v HA |

## Rozložení a preference

| Název | Klíč | Jednotka | Účinek | Zdroj | Výchozí | Výskyt | Rozhodnutí |
|---|---|---|---|---|---|---|---|
| Pořadí karet na PC | `layout.profiles.desktop` | — | Pořadí karet na PC | SQLite | výchozí | Rozložení | Ponechat |
| Pořadí karet na telefonu | `layout.profiles.mobile` | — | Pořadí karet na telefonu | SQLite | výchozí | Rozložení | Ponechat |
| Pořadí sloupců statistik | `layout.energy_stats_columns` | — | Pořadí sloupců statistik | SQLite | ENERGY_COLUMNS | Statistiky | Ponechat |
| Miniatura auta | `layout.vehicle_icon` | — | Miniatura auta | SQLite | generic nebo starší místní volba | Přehled | Ponechat |
| Učení z vybraných variant | `user_plan_preferences_v1.enabled` | — | Učení z vybraných variant | SQLite | ano | Preference | Ponechat |
| Učení z měření TUV | `tuv_learning_v1.enabled` | — | Učení z měření TUV | SQLite | ano | TUV | Ponechat |
| Měkká preference časového úseku bez oprávnění k řízení | `charge_interval_preference_v1` | — | Měkká preference časového úseku bez oprávnění k řízení | SQLite | žádná | Graf spotu | Ponechat |

## Důkaz přechodu z verze 1.4.3

Použity jednotlivé soubory z tagu v1.4.3. U všech 93 souborů Pythonu pod custom_components byla ověřena shoda SHA-256 s vydaným soupisem. Zkouška proběhla v samostatných procesech nad dočasnou SQLite, mimo uživatelův Home Assistant.

1. Původní Journal a storage_runtime.activate vytvořily revizi s testovací konfigurací TUV, vypnutým doplňováním, zachovanou minutou 877, účinnostmi 87 a 92 %, prodejem 7 kW a manuálním požadavkem 8000 W. Cíle auta byly 67, 74 a 90 %. Byla uložena kontrolní kopie nastavení, režimů, config_cache a čísla revize a následně zapsán save_checkpoint pro SIM.
2. Nová implementace otevřela tutéž databázi, s výchozími hodnotami jako vstupem aktivace a totožnými options. Porovnání serializovaných hodnot včetně čísla revize 1 prošlo.
3. Další spuštění nového kódu zachovalo tutéž revizi i hodnoty. 52 nastavení, 25 parametrů a 7 přepínačů. Uložené požadavky nad limitem nemění omezení nových povelů 4600 W.

Související testy v repozitáři jsou test_settings_inventory_144.py, test_settings_140.py, test_ui_112.py, test_tuv_config_140.py a test_tuv_ui_140.py. Přímý test 1.4.3 se týká úložiště a nastavení. Neověřuje fyzické povely ani provoz konkrétní domácnosti.
