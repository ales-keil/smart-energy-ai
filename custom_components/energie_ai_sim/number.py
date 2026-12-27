"""Native numeric settings, no input_number helpers required."""
from homeassistant.components.number import NumberEntity,NumberMode
from .setting_entity import Setting
from .live import NUM
from .mode_coordinator import NUM as MODE_NUM
from .mode_entity import ModeSetting

async def async_setup_entry(hass,entry,async_add_entities):
    async_add_entities([Parameter(entry.runtime_data,key) for key in NUM]+[ModeNumber(entry.runtime_data,key) for key,v in MODE_NUM.items() if v[3]!='epoch'])

class Parameter(Setting,NumberEntity):
    _attr_mode=NumberMode.BOX
    def __init__(self,co,key):
        super().__init__(co,key);_,self._attr_native_min_value,self._attr_native_max_value=NUM[key];self._attr_native_step=0.1
        if key in ('grid_limit_w','grid_overlap_w'):
            self._attr_native_unit_of_measurement='W'
            self._attr_native_step=1
    @property
    def native_value(self):return self.value
    async def async_set_native_value(self,value):await self.set_value(value)

class ModeNumber(ModeSetting,NumberEntity):
    _attr_mode=NumberMode.BOX
    def __init__(self,co,key):
        super().__init__(co,key);_,self._attr_native_min_value,self._attr_native_max_value,self._attr_native_unit_of_measurement=MODE_NUM[key];self._attr_native_step=.1 if key=='charge_kw' else 1
    @property
    def native_value(self):return self.value
    async def async_set_native_value(self,value):await self.set_value(value)
