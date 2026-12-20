"""Actual HA 2026.12.2 options manager, native config flow and native service.
Only provider/network setup is replaced by a synthetic Estimate. No real address
or device commands; run inside the exact Home Assistant Core container."""
import asyncio
import datetime as dt
import json
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from homeassistant import bootstrap, config_entries, loader
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.components import forecast_solar

ROOT=Path(__file__).resolve().parents[1]
DOMAIN='energie_ai_sim'
ENTRY='0123456789abcdef0123456789abcdef'

async def main(folder):
    folder=Path(folder)
    shutil.copytree(ROOT/'custom_components'/DOMAIN,folder/'custom_components'/DOMAIN)
    storage=folder/'.storage';storage.mkdir()
    entry=dict(entry_id=ENTRY,version=2,minor_version=1,domain=DOMAIN,title='Smart Energy AI',
               data={},options={'paired':False,'entities':{},'minutes':5},source='user',unique_id=DOMAIN,
               disabled_by=None,pref_disable_new_entities=False,pref_disable_polling=False,
               subentries=[],discovery_keys={},created_at='2026-01-01T00:00:00+00:00',modified_at='2026-01-01T00:00:00+00:00')
    (storage/'core.config_entries').write_text(json.dumps(dict(version=1,minor_version=5,key='core.config_entries',data={'entries':[entry]})))
    hass=HomeAssistant(str(folder));loader.async_setup(hass);hass.config.skip_pip=True
    hass.config.latitude=50.;hass.config.longitude=14.
    hass.config_entries=config_entries.ConfigEntries(hass,{})
    await loader.async_get_custom_components(hass)
    assert await bootstrap.async_load_base_functionality(hass)
    # This focused flow harness intentionally has no web server or UI. Their
    # actual initialization is covered by the separate full Core smoke jobs.
    # Only mark those unrelated dependencies as loaded; the native solar
    # integration, flow manager, registry and service dispatch remain real.
    for component in ('http','frontend','panel_custom','persistent_notification'):
        hass.config.components.add(component)
    from custom_components.energie_ai_sim.solar_forecast import NativeSolar,KEY,valid_row
    from custom_components.energie_ai_sim.solar_setup import create_solar,plane
    t=dt.datetime(2026,12,11,10,tzinfo=dt.timezone.utc)
    points=[t+dt.timedelta(hours=i) for i in range(3)]
    def estimate():
        return SimpleNamespace(timezone='UTC',watts={x:2000 for x in points},wh_period={x:0 if i==0 else 2000 for i,x in enumerate(points)})
    async def fake_provider_setup(hass,entry):
        entry.runtime_data=SimpleNamespace(data=estimate(),last_update_success=True)
        # Built-in integrations in 2026.12.2 must return None on success.
        return None
    async def select(value):
        m=hass.config_entries.options
        r=await m.async_init(ENTRY)
        assert r['type'] is FlowResultType.MENU,r
        r=await m.async_configure(r['flow_id'],{'next_step_id':'solar'})
        assert r['step_id']=='solar',r
        return m,await m.async_configure(r['flow_id'],{'solar_source':value})
    try:
        # Keep actual HA config entries, flow validation, native subentry creation,
        # and service dispatch. Stub only provider setup/network and sensor polling.
        with patch.object(forecast_solar,'async_setup_entry',side_effect=fake_provider_setup):
            m,r=await select('new')
            assert r['step_id']=='solar_plane',r
            r=await m.async_configure(r['flow_id'],dict(location_mode='home',azimuth=180,tilt=15,tilt_unit='percent',kwp=12.3))
            assert r['step_id']=='solar_confirm',r
            r=await m.async_configure(r['flow_id'],dict(candidate='0',confirm=True,open_meteo=False))
            assert r['type'] is FlowResultType.CREATE_ENTRY,r
            own=hass.config_entries.async_get_entry(ENTRY)
            selected=own.options['solar_entry_id']
            native=hass.config_entries.async_get_entry(selected)
            assert native.domain=='forecast_solar' and native.data=={},native
            assert len(native.subentries)==1
            sub=next(iter(native.subentries.values()))
            assert dict(sub.data)==dict(azimuth=180,declination=9,modules_power=12300),sub
            assert own.options['minutes']==5 and 'latitude' not in own.options
            assert hass.services.has_service('forecast_solar','get_forecast')
            cache=NativeSolar()
            now=t.timestamp()
            await cache.refresh(hass,selected,now)
            assert cache.row['state']=='unavailable'
            native.runtime_data.data=estimate()
            await cache.refresh(hass,selected,now+30)
            assert valid_row({KEY:cache.row},now+30),cache.row
            assert len(cache.row['attributes']['slots'])==8,cache.row
            assert sum(cache.row['attributes']['slots'].values())*.25==4
            # Another native entry remains untouched; selection must not create duplicates.
            fixed=await create_solar(hass,plane(180,15,'percent',8),dict(latitude=50.1,longitude=14.1),False)
            assert fixed!=selected
            before=dict(native.data)
            m,r=await select(fixed)
            assert r['type'] is FlowResultType.CREATE_ENTRY and own.options['solar_entry_id']==fixed
            assert len(hass.config_entries.async_entries('forecast_solar'))==2 and dict(native.data)==before
            m,r=await select('off')
            assert r['type'] is FlowResultType.CREATE_ENTRY and 'solar_entry_id' not in own.options
            assert len(hass.config_entries.async_entries('forecast_solar'))==2
        # Use the actual entity registry and config entry manager; no physical devices.
        from custom_components.energie_ai_sim.connections import catalog,save
        from custom_components.energie_ai_sim.migration import standalone_options
        from unittest.mock import AsyncMock,Mock
        hass.states.async_set('sensor.ci_range_electric','216',{'unit_of_measurement':'km'})
        hass.states.async_set('sensor.ci_state_of_charge','71',{'unit_of_measurement':'%'})
        hass.states.async_set('sensor.ci_battery_15_min_cell_temperature','19',{'unit_of_measurement':'°C'})
        opts=standalone_options({},own.options)
        hass.config_entries.async_update_entry(own,options=opts)
        j=SimpleNamespace(options=opts,folder=folder,storage_fault=None)
        co=SimpleNamespace(gate=asyncio.Lock(),journal=j,entry_id=ENTRY,hass=hass,configuration_pending=False,
                           unsubscribe_sources=Mock(),listen=Mock(),async_refresh=AsyncMock())
        co.live=SimpleNamespace(data=dict(mode='LIVE'),gate=asyncio.Lock(),closing=False,corrupt=False,
             backup_busy=False,maintenance_fault=False,restart_pending=False,co=co,pending=None,generation=0,
             mode_config=lambda:dict(enabled={'house_nt':True}),persist=AsyncMock(),event=AsyncMock())
        form=catalog(hass,opts)
        bykey={row['key']:row for row in form['rows']}
        assert 'sensor.ci_range_electric' in bykey['carrange']['suggested']
        assert 'sensor.ci_battery_15_min_cell_temperature' in bykey['cell15']['suggested']
        await save(co,dict(revision=form['revision'],groups={'vehicle':True,'modules':True},count=15,
                    changes={'carsoc':'sensor.ci_state_of_charge','carrange':'sensor.ci_range_electric',
                             'cell15':'sensor.ci_battery_15_min_cell_temperature'}))
        assert own.options['entities']['carrange']=='sensor.ci_range_electric'
        assert own.options['module_count']==15 and co.live.data['mode']=='LIVE'
        assert co.live.persist.await_count==1 and co.async_refresh.await_count==1
        # Drive the actual full wizard into an ownership conflict, keep the form, then retry it.
        own.runtime_data=co
        co.live.data['action']={'owners':['auto_nt']}
        hass.states.async_set('sensor.ci_car_soc','52',{'unit_of_measurement':'%'})
        hass.states.async_set('sensor.ci_house_battery','60',{'unit_of_measurement':'%'})
        manager=hass.config_entries.options
        r=await manager.async_init(ENTRY)
        r=await manager.async_configure(r['flow_id'],dict(next_step_id='full'))
        pages=dict(init=dict(vehicle=True,modules=True,module_count=15,summer=False,wallbox=False,minutes=5),
                   sources=dict(hdo_source='entity'),core=dict(soc='sensor.ci_house_battery'),
                   vehicle=dict(carsoc='sensor.ci_car_soc'))
        for _ in range(16):
            if r.get('step_id')=='connection_retry':break
            assert r['type'] is FlowResultType.FORM and not r.get('errors'),r
            r=await manager.async_configure(r['flow_id'],pages.get(r['step_id'],{}))
        assert r['step_id']=='connection_retry' and 'Auto NT' in r['description_placeholders']['reason'],r
        assert own.options['entities']['carsoc']=='sensor.ci_state_of_charge'
        co.live.data.pop('action')
        r=await manager.async_configure(r['flow_id'],{})
        assert r['type'] is FlowResultType.CREATE_ENTRY,r
        assert own.options['entities']['carsoc']=='sensor.ci_car_soc' and co.live.data['mode']=='LIVE'
        assert own.options['entities']['carrange']=='sensor.ci_range_electric'
        print('PASS: live options wizard retries after local conflict without losing inputs',flush=True)
        print('PASS: live connection editor with real HA entity registry and option persistence',flush=True)
        print('PASS: real HA options + native Forecast.Solar flow, exact plane units, home/fixed locations, native service, selection/off, no external network',flush=True)
    finally:
        await hass.async_stop(force=True)

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder:asyncio.run(main(folder))
