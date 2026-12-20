# Aktuální entity – samostatný provoz

Zdrojová měření a registry se mapují v konfiguraci integrace. Povinné jsou zdroje potřebné pro povolené režimy; Zappi, auto a bojlery jsou volitelné. Živý NT, jeho odpočet a platnost umožňují již schválené NT okno i při nedostupném budoucím rozvrhu; nový plán vyžaduje platné plánovací vstupy. Vlastní entity a panel vytvoří integrace automaticky. Vystavuje stav řízení, skutečný výkon, SOC, BMS, stav režimů a návrh výkonu. Staré srovnávací senzory jsou při aktualizaci odstraněny výhradně z registru této integrace; identifikátor zachovaného senzoru návrhu a ostatní vlastní entity zůstávají. Ovládání: Zapnout / STOP. Konkrétní pole viz konfigurace a [zdrojový seznam](custom_components/energie_ai_sim/fields.py).

## Historický popis vydaných verzí – neřídí se jím současný provoz

> **1.2.8:** Přidán vlastní `button` s unique_id `energie_ai_sim_live_recalculate`, dostupný pro samostatný LIVE s povolenou AI; `prepocet_vstupy` a `notify_sale_end` jsou nové booleovské parametry. API `live_recalculate` vrací `replan_pending`, `replan_result`, `adaptive_status` – potvrzení přijetí žádosti není potvrzením výpočtu. Existující unique_id beze změny. SIM tlačítko a náhled zůstávají oddělené.

> **1.2.7:** Beze změny ID entit. Souběh používá potvrzené registry Deye program 1–6 Power a Charging, skutečný výkon baterie ve W, Low SOC, Zappi mode, plug status a wallbox power. Cenový limit ručního prodeje používá čerstvý report aktuální čtvrthodiny v Kč/MWh. Chybějící údaje nesmějí být nahrazeny odhadem fyzického výkonu.

> **1.2.6:** Mapování SOC auta vyžaduje v LIVE ověřenou jednotku %, výkon wallboxu ve W; čerstvé reporty režimu Zappi, konektoru a skutečného výkonu jsou nezbytné k potvrzení bezpečného STOP. Přidaná informace API `car_flow_confirmed` označuje, že v aktuální transakci byl pozorován nový nabíjecí výkon. Neznámé stavy a zastaralé reporty nejsou dokladem bezpečné obnovy. Zachována ID všech vlastních entit.

> **1.2.5:** Existující entity a unique_id se nemění. Nativní přepínače režimů a nastavení používají stejný Live.command jako panel; po potvrzené změně se oznamuje aktualizace posluchačům i bez nového vzorku měření. Dostupnost respektuje změnu konfigurace, nedokončený příkaz, chybu a bezpečnostní podmínky LIVE. Při povoleném samostatném LIVE lze vypnout aktivní režim; povolení dalšího režimu podléhá existujícím kontrolám backendu. Nastavení hodnot v LIVE zůstává uzamčeno. Reálné HA entity a jejich ovládání budou ověřeny v akceptaci.

> **Aktualizace 1.2.1 – blok 02:** Samostatný profil bez importu parametrů, modelu a historie Energie AI 2.x. Starší popisy importu a párového profilu níže jsou historické; původní obnovovací žurnál zůstává chráněn. Vlastní entity a data Smart Energy AI se zachovávají. Aktuální požadavky viz [plán](PLAN_11_BLOKU.md).

# Doplnění 1.2.0-rc.1

Nová vlastní tlačítková entita STOP baterie a obnova (`unique_id=energie_ai_sim_stop_battery_modes`); ostatní unique_id a schémata zachována. BMS a registry v panelu jsou pouze čtení. Není-li fyzický registr v mapovaných vstupních datech (například proud ze sítě v samostatném profilu), zobrazuje se nedostupný, nikoli odhadnutá hodnota.

# Vstupy a entity — Smart Energy AI 1.1.1

> Dev.4: další vlastní parametry přepočtu, SOC odchylky, doplňování a notifikací, mapování registrů přes konfiguraci. V samostatném LIVE přepínače režimů pod bezpečnostní kontrolou; změna parametrů jen mimo LIVE (diagnostické volby lze měnit).


> Dev.2: kromě existujících vlastních parametrů AI vzniká 7 přepínačů režimů, 7 stavových senzorů, 16 číselných parametrů režimů, 4 datetime, 4 přepínače podmínek prodeje a 2 STOP tlačítka. Unique ID `energie_ai_sim_mode_enabled_<mode>`, `energie_ai_sim_mode_status_<mode>` a `energie_ai_sim_mode_parameters_<key>`; skutečná HA entity_id určí registry. V LIVE lze vlastní režim pouze vypnout, další zapnutí vyžaduje nové schválení. Datum/čas v panelu je místní čas prohlížeče; HA datetime entita používá časovou zónu. Viz DEV_1_2_0.md.


Přesné identifikátory z existujícího profilu se při nové instalaci předvyplní, pokud existují. Průvodce nabízí výběr jiných entit pro SIM. Pro LIVE je podporován pouze původní Deye profil, nikoli libovolná náhrada entity. Úplný slovník a vysvětlivky v `fields.py` a `translations/cs.json`.

| Vstup | Nutnost | Co vybrat |
|---|---|---|
| SOC baterie | Povinné | Skutečná baterie 0–100 %, nikoliv cíl nebo SOC auta |
| Rozvrh HDO | Povinné | `schedule` se začátky, konci, NT/VT a časovou zónou |
| Dnešní výkupní ceny | Povinné | Čtvrthodinová časová řada v Kč/MWh nebo Kč/kWh; ne pouze jedno číslo |
| BMS nabíjecí proud a napětí | Podmíněné | Pokud nejsou v atributech SOC, samostatné senzory limitu proudu A a napětí V (30–70 V); nula znamená zákaz nabíjení |
| Max. proud BMS, teplota | Volitelné | Zpřesnění výkonu, nižší z dostupných limitů |
| Baterie, síť, FVE, dům | Volitelné pro SIM, baterie/síť/dům povinné pro LIVE | Okamžité výkony W nebo kW; baterie + vybíjení, síť + odběr. LIVE vyžaduje původní W profil |
| Živý NT, odpočet a platnost HDO | Volitelné pro SIM, povinné LIVE | SIM může odvodit z rozvrhu; LIVE vyžaduje živé originální senzory |
| Zítřejší ceny | Volitelné | Při absenci kratší plánovací horizont |
| CENTRÁLNÍ STOP 2.x | Povinné pro párový profil | Stav původní automatizace, ne samotný STOP integrace |
| Plán 2.x, vlastník, stavy 2.x | Volitelné pro SIM porovnání; povinné původní bezpečnostní entity pro LIVE | Referenční plán s `ai.windows`, stav řadiče, auto, domácnost NT |
| Moduly baterie | Volitelné SIM, 22 známých alarmů/poruch povinných LIVE | Minimální teplota článku pro každý osazený modul; neosazený nevybírat |
| Wallbox/auto | Volitelné SIM, stav odpojení Zappi povinný LIVE | Příkon, kabel, stav wallboxu; SOC auta a jeho cíl jen pro odhad |
| Bojler | Volitelné | Teplota vody a příkon; pouze návrh přebytku, žádné ovládání |
| Místní parametry | Povinné pro samostatný SIM profil | Kapacita kWh, stropy výkonu, min. SOC, nákupní/výkupní ceny, účinnost, spotřeba |

V režimu LIVE se navíc kontroluje `number.deye_stridac_battery_low_soc`, `number.deye_stridac_export_surplus_power`, `switch.deye_stridac_export_surplus`, `select.deye_stridac_time_of_use`, `switch.deye_stridac_battery_grid_charging` a šest programů (`charging`, `time`, `power`, `soc`), kooperativní zámek 2.6.3 a bezpečné ukončení původních skriptů. Neobcházet chybějící entity náhradní konstantou.

Výstupní senzory integrace jsou read-only: režim a fáze LIVE, stav, SOC, BMS, skutečné toky, návrh simulace, referenční plán, shoda plánů, odchylka SOC, stav exportu a verze. Tlačítka Přepočítat simulaci a Export porovnání do ZIP. Volitelné entity auta/bojleru se zobrazují podle voleb. Není nutné vytvářet další helpery pro SIM.

## Dev.3
Přidána tlačítka STOP domácích automatizací (`stop_house_modes`) a Odblokovat po STOP bez startu (`unblock`). Odblokování je možné jen po potvrzené obnově bez chyby a vypne všechny vlastní režimy; převede řadič do SIM bez fyzických povelů.
