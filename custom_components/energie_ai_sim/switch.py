"""Native AI preference switches; not physical mode enables."""
from homeassistant.components.switch import SwitchEntity
from .setting_entity import Setting
from .live import BOOL

async def async_setup_entry(hass,entry,async_add_entities):
    async_add_entities([Parameter(entry.runtime_data,key) for key in BOOL])
class Parameter(Setting,SwitchEntity):
    @property
    def is_on(self):return self.value
    async def async_turn_on(self,**kwargs):await self.set_value(True)
    async def async_turn_off(self,**kwargs):await self.set_value(False)
