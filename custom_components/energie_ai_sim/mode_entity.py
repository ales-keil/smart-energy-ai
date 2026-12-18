"""Native entities backed by the common validated mode store."""
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.exceptions import HomeAssistantError
from .sensor import device
from .mode_coordinator import NAMES,LABELS
from . import DOMAIN

class ModeSetting(CoordinatorEntity):
    # Compatibility endpoints for HA automations. Respect existing registry choices.
    _attr_entity_registry_visible_default=False
    _attr_has_entity_name=True
    _attr_device_info=device()
    def __init__(self,co,key,group='parameters'):
        super().__init__(co);self.key=key;self.group=group
        self._attr_unique_id=DOMAIN+'_mode_'+group+'_'+key
        self._attr_name=LABELS[key] if group=='enabled' else key.split('_')[0]+' – '+NAMES[key]
    @property
    def value(self):return self.coordinator.live.mode_config()[self.group][self.key]
    @property
    def available(self):
        live=self.coordinator.live
        if live.closing or live.error or live.corrupt:return False
        if self.group=='enabled' and self.value and live.data['mode']=='LIVE':return bool(live.data.get('native'))
        if getattr(self.coordinator,'configuration_pending',False):return False
        if live.data['mode']=='LIVE':return self.group=='enabled' and bool(live.data.get('native')) and live.data.get('phase')!='restore' and not live.pending and not live.health_errors()
        return not live.data.get('snapshot') and (not live.pending or self.group=='enabled' and self.value)
    async def set_value(self,value):
        co=self.coordinator
        try:await co.live.command({'command':'set_mode_enabled' if self.group=='enabled' else 'set_mode_parameter','key':self.key,'value':value})
        except (ValueError,OSError) as exc:raise HomeAssistantError(str(exc)) from exc
        self.async_write_ha_state();await co.async_request_refresh()
