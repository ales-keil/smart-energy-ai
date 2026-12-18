"""Integration-owned parameters backed by the existing durable, validated LIVE settings."""
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.exceptions import HomeAssistantError
from .sensor import device
from .live import DEFAULT
from . import DOMAIN

class Setting(CoordinatorEntity):
    # Compatibility endpoints for HA automations. Respect existing registry choices.
    _attr_entity_registry_visible_default=False
    _attr_has_entity_name=True
    _attr_device_info=device()
    def __init__(self,co,key):
        super().__init__(co);self.key=key;self._attr_unique_id=DOMAIN+'_setting_'+key
        self._attr_name=key.replace('_',' ')
    @property
    def available(self):
        live=self.coordinator.live
        return not live.closing and not live.error and not live.corrupt and not getattr(self.coordinator,'configuration_pending',False) and not live.pending and live.data['mode']!='LIVE' and not live.data.get('snapshot')
    @property
    def value(self):return self.coordinator.live.settings().get(self.key,DEFAULT[self.key])
    async def set_value(self,value):
        co=self.coordinator
        try:await co.live.command({'command':'set_parameter','key':self.key,'value':value})
        except (ValueError,OSError) as exc:raise HomeAssistantError(str(exc)) from exc
        co.journal.local_settings=co.live.settings();co.journal.force=True
        self.async_write_ha_state();await co.async_request_refresh()
