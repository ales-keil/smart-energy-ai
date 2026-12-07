from homeassistant.components.button import ButtonEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.exceptions import HomeAssistantError
from .sensor import device
from . import DOMAIN

async def async_setup_entry(hass,entry,async_add_entities):
    async_add_entities([Local(entry.runtime_data,export) for export in (False,True)]+[SelfCheck(entry.runtime_data),LiveRecalculate(entry.runtime_data)]+[ModeStop(entry.runtime_data,key) for key in ('stop_all_modes','stop_car_modes','stop_house_modes','stop_battery_modes','unblock')])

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
            try:await self.hass.async_add_executor_job(co.journal.export,co.live.settings()['export_obdobi'])
            except Exception as exc:raise HomeAssistantError('Export simulace selhal: '+str(exc)) from exc
        else:co.journal.force=True
        await co.async_refresh()

class ModeStop(CoordinatorEntity,ButtonEntity):
    _attr_has_entity_name=True
    _attr_device_info=device()
    _attr_icon='mdi:stop-circle-outline'
    def __init__(self,co,key):
        super().__init__(co);self.key=key;self._attr_unique_id=DOMAIN+'_'+key
        self._attr_name={'stop_all_modes':'CENTRÁLNÍ STOP – vše vypnout','stop_car_modes':'STOP auta','stop_house_modes':'STOP domácích automatizací','stop_battery_modes':'STOP baterie a obnova','unblock':'Odblokovat po STOP (bez startu)'}[key]
    @property
    def available(self):return not self.coordinator.live.closing
    async def async_press(self):
        co=self.coordinator
        try:await co.live.command({'command':self.key})
        except (ValueError,OSError) as exc:raise HomeAssistantError(str(exc)) from exc
        await co.async_request_refresh()

class SelfCheck(CoordinatorEntity,ButtonEntity):
    _attr_has_entity_name=True
    _attr_device_info=device()
    _attr_unique_id=DOMAIN+'_self_check'
    _attr_name='Spustit Self-check'
    _attr_icon='mdi:clipboard-check-outline'
    @property
    def available(self):return not self.coordinator.closed and not self.coordinator.live.closing
    async def async_press(self):
        try:await self.coordinator.full_check('button')
        except Exception as exc:raise HomeAssistantError('Self-check selhal: '+str(exc)) from exc


class LiveRecalculate(CoordinatorEntity,ButtonEntity):
    _attr_has_entity_name=True
    _attr_device_info=device()
    _attr_unique_id=DOMAIN+'_live_recalculate'
    _attr_name='Přepočítat LIVE plán'
    _attr_icon='mdi:calculator-variant'
    @property
    def available(self):
        live=self.coordinator.live
        return not live.closing and live.data['mode']=='LIVE' and live.native_profile() and live.mode_config()['enabled']['battery_ai'] and not live.error and not live.health_errors()
    async def async_press(self):
        try:await self.coordinator.live.command({'command':'live_recalculate'})
        except (ValueError,OSError) as exc:raise HomeAssistantError(str(exc)) from exc
