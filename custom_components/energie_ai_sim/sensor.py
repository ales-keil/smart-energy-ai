from homeassistant.components.sensor import SensorEntity
from .const import VERSION
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from . import DOMAIN

FIELDS={
'execution':('Skutečné provedení 2.x',None),'phase':('Fáze řadiče 2.x',None),
'feasibility':('Podmínky návrhu SIM',None),'last_alert':('Poslední upozornění SIM',None),
'missing_seconds':('Čekání na tok','s'),'first_flow_delay_s':('První pozorovaný tok od začátku okna','s'),
'original_error':('Odchylka od prvního plánu 2.x','p. b.'),'first_sim_error':('Odchylka od prvního odhadu SIM','p. b.'),
'summer':('Bojler • návrh',None),'surplus_kw':('Letní přebytek','kW'),'water':('Teplota vody','°C'),
'heater_kw':('Příkon bojleru','kW'),'vehicle_soc':('SOC auta','%'),'wallbox':('Stav wallboxu',None),
'status':('Stav',None),'sim':('Návrh simulace',None),'legacy':('Plán 2.x',None),
'actual':('Skutečný tok baterie',None),'soc':('Skutečné SOC','%'),'bms':('Limit BMS','kW'),
'battery':('Baterie měřeno','kW'),'grid':('Síť měřeno','kW'),'sim_kw':('Návrh výkonu','kW'),
'legacy_kw':('Výkon plánu 2.x','kW'),'agreement':('Shoda plánů za 24 h','%'),
'paired':('Porovnatelné vzorky za 24 h',None),'error':('Poslední odchylka SOC za 24 h','p. b.'),
'next_action':('Další nebo probíhající akce',None),'export':('Poslední export v této relaci',None),
'live_mode':('Režim řízení',None),'live_phase':('Fáze LIVE',None),'live_status':('Stav LIVE',None),'model':('Zdroj modelu',None),'version':('Verze',None)}
def device():
    return {'identifiers':{(DOMAIN,'monitor')},'name':'Smart Energy AI','manufacturer':'Energie AI','model':'Deye SIM/LIVE','sw_version':VERSION}
async def async_setup_entry(hass,entry,async_add_entities):
    async_add_entities([Metric(entry.runtime_data,k) for k in FIELDS
        if entry.options.get({'summer':'summer','surplus_kw':'summer','water':'summer','heater_kw':'summer','vehicle_soc':'vehicle','wallbox':'wallbox'}.get(k,''),True)])
class Metric(CoordinatorEntity,SensorEntity):
    _attr_has_entity_name=True
    _attr_device_info=device()
    def __init__(self,co,k):
        super().__init__(co)
        self.key=k
        self._attr_unique_id=DOMAIN+'_'+k
        self._attr_name,self._attr_native_unit_of_measurement=FIELDS[k]
    @property
    def native_value(self):
        if self.key.startswith('live_'):v=self.coordinator.live.public().get(self.key[5:])
        else:v=(self.coordinator.data or {}).get('row',{}).get(self.key)
        return v[:250] if isinstance(v,str) else v
