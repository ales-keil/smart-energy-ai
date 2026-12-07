"""Smart Energy AI 1.1: independent observation and opt-in native battery control."""
import asyncio, json, logging, time, math
from collections.abc import Mapping
from datetime import timedelta,datetime
from pathlib import Path
from aiohttp import web
from homeassistant.components import frontend,panel_custom
from homeassistant.components.http import HomeAssistantView,StaticPathConfig
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from .adapter import mapping,MAPPED
from .const import VERSION
from .compare import REF,STOP,n
from .monitoring import compact,clock
from .live import Live,EXTRA,OWNER
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.components import persistent_notification

DOMAIN='energie_ai_sim'
PANEL='energie-ai-sim'
URL='/energie_ai_sim_assets_v120dev4'
COMPONENT='energie-ai-sim-panel-v120dev4'
LOG=logging.getLogger(__name__)
PLATFORMS=['sensor','button','number','select','switch','datetime']

def plain(v):
    if isinstance(v,float) and not math.isfinite(v):return None
    if isinstance(v,Mapping):return {str(k):plain(x) for k,x in v.items()}
    if isinstance(v,(list,tuple,set)):return [plain(x) for x in v]
    if isinstance(v,datetime):return v.isoformat()
    return v

def make_journal(base,opts):
    from .journal import Journal
    return Journal(base,opts)

class Monitor(DataUpdateCoordinator):
    def __init__(self,hass,entry,journal):
        super().__init__(hass,LOG,name=DOMAIN,config_entry=entry,update_interval=timedelta(seconds=30))
        self.journal=journal
        self.mapping=mapping(entry.options)
        self.gate=asyncio.Lock()
        self.events=[]
        self.closed=False

    @callback
    def listen(self):
        watched={self.mapping[k]:k for k in (n.NT,n.DUR,n.HDO_SCHEDULE,n.HDO_VALID,REF,STOP,n.ENABLE,'sensor.energie_vlastnik_deye') if k in self.mapping}
        @callback
        def changed(event):
            if self.closed:return
            key=watched[event.data['entity_id']]
            def describe(st):
                if st is None:return {}
                result={'state':st.state}
                a=st.attributes
                if key==REF:
                    result['phase']=a.get('faze')
                    result['reason']=plain(a.get('odchylka'))
                    plan=plain(a.get('ai'))
                    if st.state not in ('unknown','unavailable') and not a.get('nahled') and isinstance(plan,dict) and isinstance(plan.get('windows'),list):
                        result['plan']=compact(plan)
                elif key==n.HDO_SCHEDULE:
                    result['schedule']=plain(a.get('schedule'))
                return result
            before=describe(event.data.get('old_state'))
            after=describe(event.data.get('new_state'))
            if before==after:return
            stop=self.hass.states.get(self.mapping.get(STOP,STOP))
            self.events.append(dict(ts=event.time_fired.timestamp(),key=key,entity=event.data['entity_id'],before=before,after=after,stopped=stop is None or stop.state!='off'))
            self.hass.async_create_task(self.async_request_refresh())
        return async_track_state_change_event(self.hass,list(watched),changed)

    def collect(self,extra=False):
        states={}
        sources=dict(self.mapping)
        if extra:
            from .device_profile import aliases
            sources.update({k:k for k in EXTRA if k not in sources})
            # Standalone mapping only; legacy ownership probes must use the actual IDs.
            if not self.journal.options.get('paired',True):
                sources.update(aliases(self.journal.options))
                for key in MAPPED.values():
                    if key not in self.mapping:sources.pop(key,None)
                sources.update({k:k for k in (STOP,REF,OWNER)})
        for key,entity in sources.items():
            st=self.hass.states.get(entity)
            if st is None:continue
            attrs=dict(st.attributes)
            if key=='sensor.nt_baterie_plan':attrs={k:attrs[k] for k in ('ai','nahled','spolecny_plan','faze','odchylka','vlastni_prodej') if k in attrs}
            states[key]=dict(state=st.state,attributes=plain(attrs),reported=getattr(st,'last_reported',st.last_updated).timestamp(),changed=st.last_changed.timestamp())
        return states

    async def _async_update_data(self):
        async with self.gate:
            states=self.collect()
            # Read physical registers for reference SIM; mapped measurements keep priority.
            physical={k:v for k,v in self.collect(extra=True).items() if k not in states and k not in MAPPED.values()}
            t=time.time()
            batch=list(self.events)
            result=await self.hass.async_add_executor_job(self.journal.tick,states,t,batch,physical)
            del self.events[:len(batch)]
            pending=result.pop('pending',[])
            if pending and not self.closed:
                try:
                    for ident,stamp,message in pending:
                        persistent_notification.async_create(self.hass,clock(stamp)+' · '+message,title='Energie AI · SIMULACE',notification_id='energie_ai_sim_'+ident)
                    await self.hass.async_add_executor_job(self.journal.delivered,[x[0] for x in pending])
                except Exception:
                    LOG.exception('Nepodařilo se uložit místní upozornění SIM')
            result['missing']=[self.mapping.get(k,k) for k in self.mapping if k not in states]
            return result

class View(HomeAssistantView):
    url='/api/energie_ai_sim/status'
    name='api:energie_ai_sim:status'
    requires_auth=True
    def __init__(self,hass):self.hass=hass
    async def get(self,request):
        if not request['hass_user'].is_admin:raise web.HTTPForbidden()
        co=self.hass.data.get(DOMAIN,{}).get('monitor')
        if not co or not co.last_update_success or not co.data:
            error=getattr(co,'last_exception',None) if co else None
            setup=self.hass.data.get(DOMAIN,{}).get('setup_error')
            return web.json_response({'version':VERSION,'error':str(error or setup or 'Čekám na první měření / integrace není inicializována')},status=503,headers={'Cache-Control':'no-store'})
        return web.json_response(plain(dict(co.data,live=co.live.public())),headers={'Cache-Control':'no-store'},dumps=lambda x:json.dumps(x,default=str,allow_nan=False))

class ControlView(HomeAssistantView):
    url='/api/energie_ai_sim/control'
    name='api:energie_ai_sim:control'
    requires_auth=True
    def __init__(self,hass):self.hass=hass
    def monitor(self,request):
        if not request['hass_user'].is_admin:raise web.HTTPForbidden()
        co=self.hass.data.get(DOMAIN,{}).get('monitor')
        if co is None or co.closed:raise web.HTTPServiceUnavailable(text=self.hass.data.get(DOMAIN,{}).get('setup_error') or 'Integrace není inicializována')
        return co
    async def get(self,request):
        try:co=self.monitor(request)
        except web.HTTPServiceUnavailable as exc:
            return web.json_response({'version':VERSION,'error':exc.text},status=503,headers={'Cache-Control':'no-store'})
        return web.json_response(plain(co.live.public()),headers={'Cache-Control':'no-store'},dumps=lambda x:json.dumps(x,default=str,allow_nan=False))
    async def post(self,request):
        co=self.monitor(request)
        try:
            body=await request.json()
            if not isinstance(body,dict):raise ValueError('Neplatný požadavek')
            if body.get('command')=='diagnostics_export':
                # Independent of the control gate: export never sends a device command.
                try:
                    path=await self.hass.async_add_executor_job(co.journal.export,co.live.settings()['export_obdobi'])
                except Exception as exc:
                    LOG.exception('Export diagnostiky selhal')
                    return web.json_response({'error':str(exc)},status=500)
                return web.json_response({'path':path},headers={'Cache-Control':'no-store'})
            result=await co.live.command(body)
            co.journal.runtime_mode=result['mode']
            co.journal.local_settings=co.live.data.get('settings')
            co.journal.mode_config=co.live.mode_config()
            return web.json_response(plain(result),headers={'Cache-Control':'no-store'},dumps=lambda x:json.dumps(x,default=str,allow_nan=False))
        except (ValueError,TypeError,KeyError) as exc:
            return web.json_response({'error':str(exc)},status=400)

async def async_setup(hass,config):
    hass.data.setdefault(DOMAIN,{})
    await hass.http.async_register_static_paths([StaticPathConfig(URL,str(Path(__file__).parent/'frontend'),False)])
    hass.http.register_view(View(hass))
    hass.http.register_view(ControlView(hass))
    return True

async def reload_entry(hass,entry):
    await hass.config_entries.async_reload(entry.entry_id)

async def async_setup_entry(hass,entry):
    try:
        journal=await hass.async_add_executor_job(make_journal,hass.config.config_dir,dict(entry.options))
        co=Monitor(hass,entry,journal)
        co.live=await hass.async_add_executor_job(Live,co,journal.folder)
    except Exception as exc:
        hass.data[DOMAIN]['setup_error']=f'{type(exc).__name__}: {exc}'
        LOG.exception('Inicializace Smart Energy AI selhala')
        raise
    hass.data[DOMAIN].pop('setup_error',None)
    journal.runtime_mode=co.live.data['mode']
    journal.local_settings=co.live.data.get('settings')
    journal.mode_config=co.live.mode_config()
    # Recovery is independent of database refresh and optional frontend setup.
    entry.runtime_data=co
    hass.data[DOMAIN]['monitor']=co
    await co.live.start()
    async def shutdown(event):
        # Best effort only; persisted recovery intent is authoritative after reboot.
        try:await asyncio.wait_for(co.live.command({'command':'stop'}),timeout=15)
        except Exception:LOG.exception('STOP during HA shutdown failed')
    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP,shutdown))
    entry.async_on_unload(co.listen())
    try:
        await co.async_refresh()
    except Exception:
        LOG.exception('První diagnostický výpočet selhal; obnova zůstává aktivní')
    try:
        await panel_custom.async_register_panel(hass,webcomponent_name=COMPONENT,frontend_url_path=PANEL,sidebar_title='Smart Energy AI',sidebar_icon='mdi:chart-timeline-variant',module_url=URL+'/panel.js',require_admin=True)
    except Exception:
        LOG.exception('Registrace panelu selhala; řadič zůstává aktivní')
    try:
        await hass.config_entries.async_forward_entry_setups(entry,PLATFORMS)
    except Exception:
        LOG.exception('Registrace entit selhala; řadič zůstává aktivní, zkontrolujte HA log')
    entry.async_on_unload(co.async_add_listener(lambda:None))
    entry.async_on_unload(entry.add_update_listener(reload_entry))
    return True

async def async_unload_entry(hass,entry):
    live=entry.runtime_data.live
    async with live.gate:
        if live.data.get('snapshot') or live.data['mode']=='LIVE' or live.corrupt:
            LOG.error('Nejdříve STOP a potvrzená obnova Smart Energy AI; odmítám unload')
            return False
        live.closing=True
    ok=await hass.config_entries.async_unload_platforms(entry,PLATFORMS)
    if not ok:
        live.closing=False
        if live.task and live.task.done():live.task=hass.async_create_task(live.loop())
        return False
    if live.task:
        live.task.cancel()
        try:await live.task
        except asyncio.CancelledError:pass
    if ok:
        entry.runtime_data.closed=True
        try:frontend.async_remove_panel(hass,PANEL)
        except KeyError:pass
        hass.data[DOMAIN].pop('monitor',None)
    return ok
