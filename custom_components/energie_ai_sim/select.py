"""Native strategy settings, no input_select helpers required."""
from homeassistant.components.select import SelectEntity
from .setting_entity import Setting
from .live import SELECT

async def async_setup_entry(hass,entry,async_add_entities):
    async_add_entities([Parameter(entry.runtime_data,key) for key in SELECT])
class Parameter(Setting,SelectEntity):
    def __init__(self,co,key):super().__init__(co,key);self._attr_options=list(SELECT[key])
    @property
    def current_option(self):return self.value
    async def async_select_option(self,option):await self.set_value(option)
