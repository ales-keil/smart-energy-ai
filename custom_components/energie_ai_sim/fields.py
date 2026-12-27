"""Field id, internal planner key, Czech label and contextual help."""
from .engine import nt_baterie as n
from .compare import POWER,PRICE
FIELDS={
'core':[
('soc',n.SOC,'SOC baterie (%)','Skutečné nabití celé baterie z Deye, 0–100 %. Nepoužívej cílové SOC ani SOC auta. Měření musí být mladší než 5 minut.'),
('schedule',n.HDO_SCHEDULE,'Rozvrh HDO','Senzor s atributem schedule. Každý úsek má start, end s časovou zónou a tariff NT nebo VT. Samotný přepínač tarifu nestačí.'),
('price',PRICE,'Dnešní výkupní ceny','Čtvrthodinové ceny v Kč/MWh nebo Kč/kWh. Atributy mají čas začátku intervalu a číselnou cenu. Samotná aktuální cena nestačí.')],
'bms':[
('amps','sensor.smart_energy_ai_internal_charge_limit','Povolený nabíjecí proud BMS (A)','Potřebný, pokud SOC nemá atribut BMS Charging Current. Vyber povolený limit, nikoli právě tekoucí proud. Nula znamená zákaz nabíjení.'),
('volts','sensor.smart_energy_ai_internal_battery_voltage','Napětí baterie (V)','Potřebné, pokud SOC nemá BMS Voltage. Celé nízkonapěťové úložiště Deye, podporováno 30–70 V. Bez údajů BMS zůstane pouze měření.'),
('maxamps','sensor.smart_energy_ai_internal_max_charge_limit','Horní limit nabíjení BMS (A)','Další omezení proudu. Použije se nižší dostupný limit.'),
('temp','sensor.deye_stridac_battery_temperature','Teplota baterie (°C)','Pro odhad nabíjecího výkonu za chladu. Bez ní je odhad méně přesný.')],
'meters':[
('battery',POWER['battery'],'Výkon baterie (W nebo kW)','Kladný při vybíjení, záporný při nabíjení. Bez něj nelze ověřit skutečné chování baterie.'),
('grid',POWER['grid'],'Výkon sítě (W nebo kW)','Celkový tok na přípojce. Kladný odběr, záporná dodávka. Bez něj se nevyhodnotí přetok.'),
('pv',POWER['pv'],'Výroba FVE (W nebo kW)','Celkový okamžitý výkon panelů. Nevybírej denní energii v kWh.'),
('house',POWER['house'],'Spotřeba domu (W nebo kW)','Deye Load / UPS. Pro odhad spotřeby domu.'),
('car',POWER['car'],'Nabíjení auta (W nebo kW)','Aktuální příkon wallboxu. Pomáhá určit prioritu auta. Bez elektromobilu nech prázdné.')],
'tariffs':[
('nt',n.NT,'Aktuální nízký tarif','Zapnuto = NT. Bez vybrané entity se tarif odvodí z rozvrhu. Rozpor s měřením zastaví plánování.'),
('expiry',n.HDO_VALID,'Platnost rozvrhu do','Datum a čas konce platnosti. Bez entity se použije konec posledního intervalu.'),
('duration',n.DUR,'Zbývající čas NT','Odpočet do konce právě probíhajícího NT. Bez entity se odvodí z rozvrhu.'),
('tomorrow','sensor.tomorrow_sell_electricity_15min_order','Zítřejší ceny','Pro plán na další den. Stejné jednotky jako dnes. Podporuje číslo i dvojici pořadí a cena. Bez dat se horizont zkrátí.')],
'modules':[
 ('cell'+str(i),('sensor.fve_deye_battery4_battery_5' if i==5 else 'sensor.deye_stridac_battery_'+str(i))+'_min_cell_temperature','Modul '+str(i)+' • nejnižší teplota článku (°C)','Pro přesnější odhad v chladu. Vyber minimum článků tohoto modulu. Neosazené moduly nech prázdné.') for i in range(1,16)]
}
from .setting_limits import NUM as _LIMITS
_LIMIT_LABELS={
'kapacita':('Kapacita baterie (kWh)','Celé úložiště, nikoli kapacita v Ah.'),
'nabijeni_kw':('Strop nabíjení (kW)','Nastavené maximum měniče. BMS může výkon dále omezit.'),
'prodej_kw':('Strop prodeje (kW)','Povolený výkon dodávky do sítě pro modelový výpočet.'),
'min_soc':('Minimální SOC (%)','Základní rezerva baterie.'),
'nakup_cena':('Nákup NT (Kč/kWh)','Celková nákupní cena v nízkém tarifu.'),
'ucinnost_cyklu':('Účinnost cyklu (%)','Kolik procent energie zbude po nabití a vybití.'),
'min_cena':('Minimální cena prodeje (Kč/kWh)','Cenová podmínka pro plán prodeje.'),
'spotreba_kw':('Odhad spotřeby domu (kW)','Průměrný příkon domácnosti.')}

PARAMS={k:(*_LIMITS[k],*labels) for k,labels in _LIMIT_LABELS.items()}

FIELDS['wallbox']=[FIELDS['meters'].pop(),('plug','sensor.myenergi_zappi_24038085_plug_status','Připojení kabelu','Volitelné. Textový stav Zappi, například Charging. U jiných wallboxů rozhoduje hlavně měřený příkon.'),('wallstatus','sensor.myenergi_zappi_24038085_status','Stav wallboxu','Volitelné. Pro deník, například čekání nebo nabíjení.')]
FIELDS['vehicle']=[('carsoc','sensor.el999hb_state_of_charge','SOC','Povinné · sensor.…_state_of_charge (%)'),('cartarget','input_number.auto_cilove_soc','Cíl nabití auta (%)','Volitelné. Pomocník nebo číselný senzor s požadovaným SOC vozidla.')]
FIELDS['vehicle'] += [
    ('caractive', 'binary_sensor.smart_energy_ai_internal_charging_active', 'Nabíjení aktivní', 'Volitelné · binary_sensor.…_charging_active'),
    ('carstatus', 'sensor.smart_energy_ai_internal_charging_status', 'Stav nabíjení', 'Volitelné · sensor.…_charging_status'),
    ('carpower', 'sensor.smart_energy_ai_internal_charging_power', 'Nabíjecí výkon', 'Volitelné · sensor.…_charging_power'),
    ('carrange', 'sensor.smart_energy_ai_internal_range_electric', 'Dojezd', 'Volitelné · sensor.…_range_electric'),
    ('carend', 'sensor.smart_energy_ai_internal_end_of_charge', 'Konec nabíjení', 'Volitelné · sensor.…_end_of_charge'),
    ('carprogram', 'sensor.smart_energy_ai_internal_selected_charge_program', 'Nabíjecí program', 'Volitelné · sensor.…_selected_charge_program'),
]
FIELDS['summer']=[('water','sensor.smart_energy_ai_internal_water','Teplota bojleru 1','Čidlo B1 v °C. Hlídá cíl a chrání B1 před vychladnutím.'),('heater','sensor.smart_energy_ai_internal_heater_power','Příkon B1','Volitelný měřič W nebo kW. Ne denní spotřeba v kWh.')]
FIELDS['summer'] += [
    ('water2','sensor.smart_energy_ai_internal_water2','Teplota bojleru 2','Po dosažení cíle B2 skončí cirkulace nebo ohřev druhou spirálou.'),
    ('heater_switch','switch.smart_energy_ai_internal_heater_switch','Spirála bojleru 1','Spínač ohřevu B1. Při cirkulaci musí být potvrzeno zapnutí.'),
    ('pump_switch','switch.smart_energy_ai_internal_transfer_switch','Čerpadlo nebo spirála B2','Výstup B2. V panelu zvol, zda spíná čerpadlo, nebo druhou spirálu.'),
    ('pump_power','sensor.smart_energy_ai_internal_transfer_power','Příkon B2','Volitelný měřič výkonu čerpadla nebo spirály B2 ve W či kW.'),
]
FIELDS['meters'] += [
    (f'grid_l{i}', f'sensor.deye_stridac_external_power_l{i}', f'Grid L{i} (W nebo kW)',
     'Volitelné měření odběru fáze. Zapoj všechny tři fáze se stejnou polaritou jako celkový Grid.')
    for i in range(1,4)]
MAPPED={k:e for items in FIELDS.values() for k,e,_,_ in items}

# Historical diagnostic input keys, read-only compatibility; never mapped to HA.
HISTORICAL_INPUTS={'amps': 'sensor.sim_charge_a', 'volts': 'sensor.sim_voltage_v', 'maxamps': 'sensor.sim_max_a', 'water': 'sensor.sim_water', 'heater': 'sensor.sim_heater', 'water2': 'sensor.sim_water2', 'heater_switch': 'switch.sim_tuv_b1', 'pump_switch': 'switch.sim_tuv_pump', 'pump_power': 'sensor.sim_tuv_pump_power'}

def archived_inputs(raw):
    for role,old in HISTORICAL_INPUTS.items():
        if old in raw and MAPPED[role] not in raw:
            raw[MAPPED[role]]=raw[old]
    return raw
