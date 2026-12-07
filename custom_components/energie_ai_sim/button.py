from homeassistant.components.button import ButtonEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.exceptions import HomeAssistantError
from .sensor import device
from . import DOMAIN

async def async_setup_entry(hass,entry,async_add_entities):
    async_add_entities([Local(entry.runtime_data,export) for export in (False,True)])

class Local(CoordinatorEntity,ButtonEntity):
    _attr_has_entity_name=True
    _attr_device_info=device()
    def __init__(self,co,export):
        super().__init__(co)
        self.export=export
        self._attr_unique_id=DOMAIN+('_export' if export else '_refresh')
        self._attr_name='Export porovnání do ZIP' if export else 'Přepočítat simulaci'
        self._attr_icon='mdi:archive-arrow-down' if export else 'mdi:calculator'
    async def async_press(self):
        co=self.coordinator
        if self.export:
            try:await self.hass.async_add_executor_job(co.journal.export)
            except Exception as exc:raise HomeAssistantError('Export simulace selhal: '+str(exc)) from exc
        else:co.journal.force=True
        await co.async_refresh()
