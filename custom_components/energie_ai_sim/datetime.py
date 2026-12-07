"""Scheduled manual windows as native HA datetime entities."""
from datetime import datetime,timezone
from homeassistant.components.datetime import DateTimeEntity
from .mode_entity import ModeSetting
from .mode_coordinator import NUM

async def async_setup_entry(hass,entry,async_add_entities):
    async_add_entities([Window(entry.runtime_data,k) for k,v in NUM.items() if v[3]=='epoch'])
class Window(ModeSetting,DateTimeEntity):
    @property
    def native_value(self):return datetime.fromtimestamp(self.value,timezone.utc)
    async def async_set_value(self,value):
        if value.tzinfo is None:raise ValueError('Čas musí obsahovat časovou zónu')
        await self.set_value(value.timestamp())
