from homeassistant.components.sensor import SensorEntity
from .const import VERSION
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from . import DOMAIN
from .mode_coordinator import MODES,LABELS

FIELDS={
'feasibility':('Podmínky návrhu',None),'last_alert':('Poslední upozornění',None),
'summer':('Bojler • návrh',None),'surplus_kw':('Letní přebytek','kW'),'water':('Teplota vody','°C'),
'heater_kw':('Příkon bojleru','kW'),'vehicle_soc':('SOC auta','%'),'wallbox':('Stav wallboxu',None),
'status':('Stav',None),
'actual':('Skutečný tok baterie',None),'soc':('Skutečné SOC','%'),'bms':('Limit BMS','kW'),
'battery':('Baterie měřeno','kW'),'grid':('Síť měřeno','kW'),'candidate_kw':('Návrh výkonu','kW'),
'next_action':('Další nebo probíhající akce',None),'export':('Poslední export v této relaci',None),
'live_mode':('Režim řízení',None),'live_phase':('Fáze LIVE',None),'live_status':('Stav LIVE',None),'model':('Zdroj modelu',None),'version':('Verze',None)}
def device():
    return {'identifiers':{(DOMAIN,'monitor')},'name':'Smart Energy AI','manufacturer':'Energie AI','model':'Deye','sw_version':VERSION}
async def async_setup_entry(hass,entry,async_add_entities):
    # Remove only verified obsolete entities belonging to this config entry.
    # Preserve the proposal sensor's unique ID so existing dashboards survive.
    from homeassistant.helpers import entity_registry as er
    registry=er.async_get(hass)
    retired={'execution','phase','missing_seconds','first_flow_delay_s','original_error','first_sim_error','sim','legacy','legacy_kw','agreement','paired'}
    for entity in er.async_entries_for_config_entry(registry,entry.entry_id):
        if entity.platform==DOMAIN and entity.domain=='sensor' and entity.unique_id in {DOMAIN+'_'+k for k in retired}:
            registry.async_remove(entity.entity_id)
    async_add_entities([Metric(entry.runtime_data,k) for k in FIELDS
        if entry.options.get({'summer':'summer','surplus_kw':'summer','water':'summer','heater_kw':'summer','vehicle_soc':'vehicle','wallbox':'wallbox'}.get(k,''),True)]+[ModeStatus(entry.runtime_data,k) for k in MODES])
class Metric(CoordinatorEntity,SensorEntity):
    _attr_has_entity_name=True
    _attr_device_info=device()
    def __init__(self,co,k):
        super().__init__(co)
        self.key=k
        self._attr_unique_id=DOMAIN+'_'+('sim_kw' if k=='candidate_kw' else k)
        self._attr_name,self._attr_native_unit_of_measurement=FIELDS[k]
    @property
    def native_value(self):
        if self.key.startswith('live_'):v=self.coordinator.live.public().get(self.key[5:])
        else:v=(self.coordinator.data or {}).get('row',{}).get(self.key)
        return v[:250] if isinstance(v,str) else v

class ModeStatus(CoordinatorEntity,SensorEntity):
    _attr_has_entity_name=True
    _attr_device_info=device()
    def __init__(self,co,k):
        super().__init__(co);self.key=k;self._attr_unique_id=DOMAIN+'_mode_status_'+k;self._attr_name=LABELS[k]+' – stav'
    @property
    def native_value(self):
        live=self.coordinator.live;data=live.data
        if live.restart_pending:return 'Čeká po restartu' if live.mode_config()['enabled'][self.key] else 'Vypnuto'
        if data['mode']=='STOP':return 'STOP / obnova' if data.get('snapshot') else 'STOP'
        if not live.mode_config()['enabled'][self.key]:return 'Vypnuto'
        if data['mode']=='LIVE':return data['phase'] if self.key in (data.get('action') or {}).get('owners',[]) else 'Čeká / není vlastník'
        return 'STOP'
