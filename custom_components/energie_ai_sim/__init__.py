"""Smart Energy AI 1.1: independent observation and opt-in native battery control."""
import asyncio, json, logging, time, math, sys, traceback
from collections.abc import Mapping
from datetime import timedelta, datetime as DateTimeType
from pathlib import Path
from importlib.metadata import version as package_version, PackageNotFoundError
from aiohttp import web
from homeassistant.components import frontend,panel_custom
from homeassistant.components.http import HomeAssistantView,StaticPathConfig
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.helpers import config_validation as cv
from .adapter import mapping,MAPPED
from .const import VERSION, CONFIG_SCHEMA_VERSION
from .config_check import missing_settings, LABELS as CONFIG_LABELS
from .runtime_audit import RuntimeAudit, storage_checks, source_checks, runtime_checks, summarize_checks, emergency_export, clear_diagnostics
from .compare import REF,STOP,n
from .monitoring import compact,clock
from .live import Live,EXTRA,OWNER
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.components import persistent_notification

DOMAIN='energie_ai_sim'
CONFIG_SCHEMA=cv.config_entry_only_config_schema(DOMAIN)
PANEL='energie-ai-sim'
URL='/energie_ai_sim_assets_v1403'
COMPONENT='energie-ai-sim-panel-v1403'
LOG=logging.getLogger(__name__)
PLATFORMS=['sensor','button','number','select','switch','datetime']
SELF_CHECK_INTERVAL=300  # independent full check every five minutes

def plain(v):
    if isinstance(v,float) and not math.isfinite(v):return None
    if isinstance(v,Mapping):return {str(k):plain(x) for k,x in v.items()}
    if isinstance(v,(list,tuple,set)):return [plain(x) for x in v]
    if isinstance(v,DateTimeType):return v.isoformat()
    return v

def make_journal(base,opts):
    from .journal import Journal
    from .migration import standalone_options
    journal=Journal(base,opts)
    # Preserve the physical recovery path until its recorded transaction is resolved.
    state_path=journal.folder/'live_state.json'
    recovery=False
    if opts.get('paired',True) and state_path.exists():
        try:
            saved=json.loads(state_path.read_text(encoding='utf-8'))
            recovery=not isinstance(saved,dict) or (not saved.get('native') and bool(saved.get('snapshot') or saved.get('pending') or saved.get('mode')=='LIVE'))
        except (OSError,ValueError,TypeError):recovery=True
    if not recovery:journal.options=standalone_options({},opts)
    return journal

class Monitor(DataUpdateCoordinator):
    def __init__(self,hass,entry,journal):
        super().__init__(hass,LOG,name=DOMAIN,config_entry=entry,update_interval=timedelta(seconds=30))
        self.journal=journal
        self.mapping=mapping(journal.options)
        self.gate=asyncio.Lock()
        self.events=[]
        self.closed=False
        self.configuration_pending=False
        self.entry_id=entry.entry_id
        self._missing_config=None
        self.audit=hass.data[DOMAIN]["audit"]
        self._check_signature=None
        self._update_error=None
        self._measurement_ready=None
        self.check_gate=asyncio.Lock()
        self.health_task=None
        self.health_checked_monotonic=None
        self._health_blockers=['Čekám na úplný Self-check']
        self._storage_checks=[]
        self._disk_status=None
        self._runtime_checks=[]
        self._source_checks=[]
        self._export_signature=None
        self._export_storage_error=None
        from .solar_forecast import NativeSolar
        self.solar=NativeSolar()

    @callback
    def check_configuration(self):
        """Report missing configuration once per change, independently of measurement success."""
        missing=missing_settings(self.journal.options,self.hass.states.get)
        if missing!=self._missing_config:
            self._missing_config=missing
            ident='energie_ai_sim_config_'+self.entry_id
            if missing:
                labels=', '.join(CONFIG_LABELS[k] for k in missing)
                LOG.warning('Smart Energy AI %s: chybí nastavení pro plánování: %s',VERSION,labels)
                persistent_notification.async_create(self.hass,
                    'Chybí nastavení pro plánování: **'+labels+'**. Měření může pokračovat. '
                    '[Otevřít konfiguraci](/config/integrations/integration/energie_ai_sim) → Konfigurovat → Doplnit chybějící nastavení. '
                    'Pokud probíhá LIVE nebo obnova, nejprve bezpečně dokonči STOP.',
                    title='Smart Energy AI – doplnit nastavení',notification_id=ident)
            else:
                persistent_notification.async_dismiss(self.hass,ident)
                LOG.info('Smart Energy AI %s: základní mapování vstupů vyplněno',VERSION)
        return [CONFIG_LABELS[k] for k in missing]

    @callback
    def listen(self):
        watched={self.mapping[k]:k for k in (n.NT,n.DUR,n.HDO_SCHEDULE,n.HDO_VALID,REF,STOP,n.ENABLE,'sensor.energie_vlastnik_deye') if k in self.mapping}
        # Source integrations may finish setup after our first refresh. Watch
        # configured sources for availability transitions, not every power change.
        sources=set(self.mapping.values())
        @callback
        def changed(event):
            if self.closed:return
            entity=event.data['entity_id']
            old=event.data.get('old_state');new=event.data.get('new_state')
            available=lambda st:st is not None and st.state not in ('unknown','unavailable')
            recovered=entity in sources and not available(old) and available(new)
            if recovered:
                LOG.info('Smart Energy AI: zdroj je opět dostupný: %s',entity)
            if entity not in watched:
                if recovered:self.hass.async_create_task(self.async_request_refresh())
                return
            key=watched[entity]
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
            if before==after:
                if recovered:self.hass.async_create_task(self.async_request_refresh())
                return
            stop=self.hass.states.get(self.mapping.get(STOP,STOP))
            self.events.append(dict(ts=event.time_fired.timestamp(),key=key,entity=event.data['entity_id'],before=before,after=after,stopped=stop is None or stop.state!='off'))
            self.hass.async_create_task(self.async_request_refresh())
        return async_track_state_change_event(self.hass,sorted(sources | set(watched)),changed)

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
        from .solar_forecast import KEY
        if self.solar.row is not None:states[KEY]=plain(self.solar.row)
        return states

    def production_blockers(self):
        blockers=[*self._health_blockers,*summarize_checks(self._source_checks)['blockers']]
        if self.journal.revisions is None or self.journal.storage_fault:
            blockers.append(self.journal.storage_fault or 'Nové SQLite úložiště čeká na bezpečnou aktivaci')
        if self.health_checked_monotonic is not None and time.monotonic()-self.health_checked_monotonic>2*SELF_CHECK_INTERVAL:
            blockers.append('Úplný Self-check je zastaralý')
        return list(dict.fromkeys(blockers))

    def publish_checks(self):
        self.audit.checks=self._storage_checks+self._runtime_checks+self._source_checks
        summary=summarize_checks(self.audit.checks)
        blockers=self.production_blockers()
        status='ERROR' if blockers and self.health_checked_monotonic is not None else summary['status']
        self.audit.self_check.update(status=status,counts=summary['counts'],blockers=blockers)

    async def _check_sources(self, first=False):
        try:checks=source_checks(self.journal.options,self.hass.states.get,time.time())
        except Exception as exc:
            LOG.exception('Kontrola připravenosti selhala')
            checks=[dict(name='Vstupní zdroje',status='ERROR',detail=str(exc),action='Ověř konfiguraci; viz log.',blocking=True)]
            await self.audit.record(self.hass,'self_check_error','ERROR',error=str(exc),traceback=traceback.format_exc())
        signature=[(c['name'],c['status']) for c in checks]
        if first or signature!=self._check_signature:
            self._check_signature=signature
            await self.audit.record(self.hass,'source_checks','WARNING' if any(c['status'] in ('ERROR','WARNING','ČEKÁ') for c in checks) else 'INFO',checks=checks)
        self._source_checks=checks
        self.publish_checks()

    async def audit_checks(self, first=False):
        async with self.check_gate:
            await self._check_sources(first)

    async def full_check(self,trigger='manual'):
        async with self.check_gate:
            started=time.monotonic()
            await self.audit.record(self.hass,'self_check_start',trigger=trigger)
            try:self._storage_checks=await self.hass.async_add_executor_job(storage_checks,self.audit.folder)
            except Exception as exc:self._storage_checks=[dict(name='Úložiště',status='ERROR',detail=str(exc),action='Ověř disk a SQLite.',blocking=True)]
            try:
                from .storage_report import report
                # Measurement/history is advisory and never delays device writes under the gate.
                self.audit.storage_report=await self.hass.async_add_executor_job(lambda:report(self.audit.folder,sample=True))
            except Exception as exc:self.audit.storage_report={'available':False,'issues':[str(exc)]}
            try:self._runtime_checks=runtime_checks(self,time.time(),plain)
            except Exception as exc:
                LOG.exception('Úplný Self-check selhal')
                self._runtime_checks=[dict(name='Self-check runtime',status='ERROR',detail=str(exc),action='Ověř log a konfiguraci.',blocking=True)]
            await self._check_sources(first=True)
            checks=self._storage_checks+self._runtime_checks+self._source_checks
            summary=summarize_checks(checks)
            # Source-check execution failures are dynamic; a successful source cycle clears them.
            summary['blockers']=summarize_checks(self._storage_checks+self._runtime_checks)['blockers']
            # A damaged model blocks AI production, not unrelated modes.
            try:ai_enabled=self.live.mode_config()['enabled']['battery_ai']
            except (ValueError,TypeError,KeyError):ai_enabled=True
            if ai_enabled:
                summary['blockers'] += ['AI model: '+r['detail'] for r in self._storage_checks if r['name']=='AI model' and r['status']=='ERROR']
            previous=self._health_blockers
            self._health_blockers=list(dict.fromkeys(summary['blockers']))
            self.health_checked_monotonic=time.monotonic()
            self.audit.self_check.update(checked_at=time.time(),trigger=trigger,interval_s=SELF_CHECK_INTERVAL,
                duration_s=round(time.monotonic()-started,3))
            self.publish_checks()
            await self.audit.record(self.hass,'self_check_complete','ERROR' if self.production_blockers() else 'WARNING' if summary['status']!='OK' else 'INFO',
                trigger=trigger,summary=self.audit.self_check,checks=checks)
            disk=next((r for r in self._storage_checks if r['name']=='Úložiště'),None)
            if disk and disk['status']!=self._disk_status:
                self._disk_status=disk['status']
                try:
                    ident='energie_ai_sim_disk_'+self.entry_id
                    if disk['status'] in ('WARNING','ERROR'):
                        persistent_notification.async_create(self.hass,disk['detail']+'; exportuj potřebné logy a podle potřeby ručně smaž diagnostické soubory.',title='Smart Energy AI – volné místo',notification_id=ident)
                    else:persistent_notification.async_dismiss(self.hass,ident)
                except Exception:LOG.exception('Upozornění na volné místo selhalo')
            if self._health_blockers!=previous:
                try:
                    ident='energie_ai_sim_health_'+self.entry_id
                    if self._health_blockers:
                        persistent_notification.async_create(self.hass,'Produkční řízení je blokováno: '+ '; '.join(self._health_blockers)+'\\nOtevři Smart Energy AI → Diagnostika.',title='Smart Energy AI – Self-check',notification_id=ident)
                    else:persistent_notification.async_dismiss(self.hass,ident)
                except Exception:LOG.exception('Upozornění Self-check selhalo')
            return self.audit.public()

    async def health_loop(self):
        while not self.closed:
            await asyncio.sleep(SELF_CHECK_INTERVAL)
            if self.closed:return
            try:await self.full_check('periodic')
            except asyncio.CancelledError:raise
            except Exception as exc:
                self._health_blockers=['Úplný Self-check selhal: '+str(exc)]
                self.audit.self_check.update(status='ERROR',blockers=self.production_blockers())
                LOG.exception('Periodický Self-check selhal')
                await self.audit.record(self.hass,'self_check_error','ERROR',trigger='periodic',error=str(exc),traceback=traceback.format_exc())

    async def _async_update_data(self):
        start=time.monotonic()
        try:
            result=await self._update_measurements()
        except Exception as exc:
            if self._update_error!=str(exc):LOG.exception('Aktualizace měření selhala')
            await self.audit.record(self.hass,'measurement_error','ERROR',error=str(exc),traceback=traceback.format_exc())
            self._update_error=str(exc)
            raise
        if self._update_error:
            await self.audit.record(self.hass,'measurement_recovered',previous_error=self._update_error)
            self._update_error=None
        r=result.get('row',{})
        ready=r.get('soc') is not None
        if ready!=self._measurement_ready:
            self._measurement_ready=ready
            await self.audit.record(self.hass,'measurement_readiness','INFO' if ready else 'WARNING',
                ready=ready,soc=r.get('soc'),bms=r.get('bms'),tariff=r.get('tariff'),price=r.get('price'),missing=result.get('missing'))
            await self.audit.stage(self.hass,'Dostupnost měření','OK' if ready else 'ČEKÁ',
                'SOC načten; ostatní zdroje viz jednotlivé kontroly' if ready else 'SOC zatím není k dispozici; čekám na zdroje')
        await self.audit.record(self.hass,'measurement_cycle','DEBUG',elapsed_s=round(time.monotonic()-start,3),
            status=r.get('status'),guard=r.get('guard'),soc=r.get('soc'),bms=r.get('bms'),tariff=r.get('tariff'),price=r.get('price'),
            battery=r.get('battery'),grid=r.get('grid'),house=r.get('house'),pv=r.get('pv'),car=r.get('car'),
            mode=self.live.data['mode'],phase=self.live.data['phase'],sim=r.get('sim'),reason=r.get('reason'),notes=r.get('notes'),plan_id=r.get('plan_id'),live_plan_id=r.get('live_plan_id'),missing=result.get('missing'),automation_sim=r.get('automation_sim'))
        return result

    async def publish_export_limit(self,states,t):
        from .export_guard import observe,configuration
        try:
            row=await self.hass.async_add_executor_job(self.journal.observe_export_limit,states,t)
            self._export_storage_error=None
        except Exception as exc:
            # Monitoring remains available even when history/storage is broken.
            row=observe(states,t,self.journal.options,self.journal.export_alert_state)
            self.journal.export_alert_state=dict(row,transition=None)
            if self._export_storage_error!=str(exc):LOG.exception('Exportní upozornění: nelze uložit stav do SQLite')
            self._export_storage_error=str(exc)
        cfg=configuration(self.live.settings(),self.live.mode_config())
        status=dict(configuration=cfg,measurement=row)
        try:
            ident='energie_ai_export_limit_'+self.entry_id
            if row['active'] is True:
                value=row['measured_w'] if row['quality']=='fresh' else row['last_export_w']
                detail=(f'Naměřený export {value:.0f} W překročil smluvní limit ČEZ 4600 W.' if value is not None else 'Poslední měření překročilo limit ČEZ 4600 W.')
                if row['quality']!='fresh':detail+=' Aktuální měření není platné; návrat pod limit nepotvrzen.'
                persistent_notification.async_create(self.hass,detail+' Upozornění trvá do potvrzeného návratu. Zahrnuje FVE i baterii.',title='Smart Energy AI – překročení limitu ČEZ',notification_id=ident)
            elif row['quality']=='fresh':persistent_notification.async_dismiss(self.hass,ident)
            config_id='energie_ai_export_configuration_'+self.entry_id
            if cfg['above_auto'] or cfg['above_manual']:
                persistent_notification.async_create(self.hass,f"Uložené požadavky: AI {cfg['requested_auto_kw']} kW, ruční {cfg['requested_manual_w']} W. Smluvní limit ČEZ je 4,6 kW; nový požadavek bude omezen. Uložené hodnoty nebyly přepsány.",title='Smart Energy AI – nadlimitní nastavení exportu',notification_id=config_id)
            else:persistent_notification.async_dismiss(self.hass,config_id)
            signature=(row['active'],row['quality'],cfg['requested_auto_kw'],cfg['requested_manual_w'])
            if signature!=self._export_signature or row.get('transition'):
                await self.audit.record(self.hass,'contract_export_limit','WARNING' if row['active'] or cfg['above_auto'] or cfg['above_manual'] else 'INFO',**status)
                self._export_signature=signature
        except Exception:LOG.exception('Publikace upozornění na limit ČEZ selhala')
        return status

    async def _update_measurements(self):
        async with self.gate:
            try:self.check_configuration()
            except Exception:LOG.exception('Kontrola konfigurace selhala')
            await self.audit_checks()
            await self.solar.refresh(self.hass,self.journal.options.get('solar_entry_id'),time.time())
            states=self.collect()
            # Read physical registers for reference SIM; mapped measurements keep priority.
            physical={k:v for k,v in self.collect(extra=True).items() if k not in states and k not in MAPPED.values()}
            t=time.time()
            export_limit=await self.publish_export_limit(states,t)
            batch=list(self.events)
            await self.audit.record(self.hass,'measurement_inputs','DEBUG',mode=self.live.data['mode'],states=states,physical=physical,changes=batch)
            result=await self.hass.async_add_executor_job(self.journal.tick,states,t,batch,physical)
            result['export_limit']=export_limit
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
            return web.json_response({'version':VERSION,'error':str(error or setup or 'Čekám na první měření / integrace není inicializována'),'config_missing':[CONFIG_LABELS[k] for k in (getattr(co,'_missing_config',None) or [])]},status=503,headers={'Cache-Control':'no-store'})
        try:return web.json_response(plain(dict(co.data,live=co.live.public(),config_missing=[CONFIG_LABELS[k] for k in (co._missing_config or [])])),headers={'Cache-Control':'no-store'},dumps=lambda x:json.dumps(x,default=str,allow_nan=False))
        except Exception as exc:
            LOG.exception('Čtení stavu měření selhalo')
            await co.audit.record(self.hass,'status_read_error','ERROR',error=str(exc),traceback=traceback.format_exc())
            return web.json_response({'version':VERSION,'error':str(exc)},status=503,headers={'Cache-Control':'no-store'})

class HistoryView(HomeAssistantView):
    url='/api/energie_ai_sim/history'
    name='api:energie_ai_sim:history'
    requires_auth=True
    def __init__(self,hass):self.hass=hass;self.gate=asyncio.Lock()
    async def get(self,request):
        if not request['hass_user'].is_admin:raise web.HTTPForbidden()
        co=self.hass.data.get(DOMAIN,{}).get('monitor')
        if not co or co.closed:return web.json_response({'error':'Historie není dostupná'},status=503,headers={'Cache-Control':'no-store'})
        if self.gate.locked():return web.json_response({'error':'Probíhá čtení historie; zkus znovu'},status=429,headers={'Cache-Control':'no-store'})
        from .energy_history import query
        try:
            day=request.query.get('date')
            start=request.query.get('start');end=request.query.get('end')
            start=int(start) if start is not None else None
            end=int(end) if end is not None else None
            async with self.gate:
                result=await self.hass.async_add_executor_job(query,co.journal,day,start,end,time.time())
            return web.json_response(plain(result),headers={'Cache-Control':'no-store'})
        except (ValueError,TypeError,OverflowError) as exc:
            return web.json_response({'error':str(exc)},status=400,headers={'Cache-Control':'no-store'})
        except Exception:
            LOG.exception('Čtení historie energie selhalo')
            return web.json_response({'error':'Historii nelze načíst; ověř stav SQLite nebo obnovy'},status=503,headers={'Cache-Control':'no-store'})

class HealthView(HomeAssistantView):
    url='/api/energie_ai_sim/health'
    name='api:energie_ai_sim:health'
    requires_auth=True
    def __init__(self,hass):self.hass=hass
    async def get(self,request):
        if not request['hass_user'].is_admin:raise web.HTTPForbidden()
        store=self.hass.data.get(DOMAIN,{})
        audit=store.get('audit');co=store.get('monitor')
        result=audit.public() if audit else {'version':VERSION,'stages':{},'checks':[]}
        if co and hasattr(co,'production_blockers'):
            result.setdefault('self_check',{})['blockers']=co.production_blockers()
            if result['self_check']['blockers'] and co.health_checked_monotonic is not None:result['self_check']['status']='ERROR'
        result['setup_error']=store.get('setup_error')
        result['measurement_error']=getattr(co,'_update_error',None)
        result['config_missing']=[CONFIG_LABELS[k] for k in (getattr(co,'_missing_config',None) or [])]
        if co is not None and getattr(co,'journal',None) is not None:
            try:
                from .mapping_status import mapping_status
                result['mapping_status']=mapping_status(co.journal.options,self.hass.states.get,time.time(),self.hass.services.has_service,co.live.mode_config() if getattr(co,'live',None) is not None else None)
            except Exception as exc:
                result['mapping_status']={'error':str(exc)}
        return web.json_response(plain(result),headers={'Cache-Control':'no-store'})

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
        try:
            from .dashboard_view import saved_view
            saved=await saved_view(co.live) if hasattr(co.live,'data') else None
            payload=plain(dict(co.live.public(),saved_plan=saved))
            if hasattr(co.live,'data'):
                from .daily_plan import diagnostic
                try:
                    payload['daily_status']=await diagnostic(co.live,saved,time.time())
                except Exception:
                    payload['daily_status']={'state':'unavailable'}
            try:
                from .preference_runtime import status
                payload['preference_learning']=await self.hass.async_add_executor_job(status,co.journal,co.live.settings(),co.live.mode_config(),time.time())
            except Exception:
                payload['preference_learning']={'available':False,'reason':'Přehled preferencí není dostupný'}
            try:
                from .charge_preference import status as charge_status
                payload['charge_preference']=await self.hass.async_add_executor_job(charge_status,co.journal,co.live.mode_config(),time.time())
            except Exception:
                payload['charge_preference']={'status':'unavailable','reason':'Evidence preference nabíjení není dostupná'}
        except Exception as exc:
            LOG.exception('Čtení stavu řadiče selhalo')
            await co.audit.record(self.hass,'control_read_error','ERROR',error=str(exc),traceback=traceback.format_exc())
            return web.json_response({'version':VERSION,'error':str(exc)},status=503,headers={'Cache-Control':'no-store'})
        return web.json_response(payload,headers={'Cache-Control':'no-store'},dumps=lambda x:json.dumps(x,default=str,allow_nan=False))
    async def post(self,request):
        if not request['hass_user'].is_admin:raise web.HTTPForbidden()
        try:body=await request.json()
        except (ValueError,TypeError):return web.json_response({'error':'Neplatný JSON'},status=400)
        # Credentials must never reach the general api_command audit or its error handler.
        if isinstance(body,dict) and body.get('command')=='github_diagnostics_send':
            if body.get('confirm') != 'public_24h':
                return web.json_response({'error':'Potvrď veřejné odeslání posledních 24 hodin.'},status=400)
            from .github_diagnostics import upload,UploadError
            store=self.hass.data.get(DOMAIN,{})
            audit=store.get('audit');co=store.get('monitor')
            if audit is None:
                return web.json_response({'error':'Diagnostika není inicializována'},status=503)
            running=store.get('github_diagnostics_task')
            if running is not None and not running.done():
                return web.json_response({'error':'Odesílání už probíhá'},status=409)
            token=body.get('token','')
            now=time.time()
            current=None
            if co is not None and not co.closed:
                try:
                    current=plain({'mode':co.live.data.get('mode'),'phase':co.live.data.get('phase'),
                        'plan':co.live.data.get('plan'),'adaptive_runtime':co.live.data.get('adaptive_runtime'),
                        'adaptive_status':co.live.data.get('adaptive_status'),
                        'simulation':co.journal.simulation_context,'settings':co.live.settings(),
                        'inputs':co.collect(extra=True)})
                except Exception:
                    current=None
            async def send():
                if current is not None:
                    from .dashboard_view import saved_view
                    from .daily_plan import diagnostic
                    try:
                        current['daily_status']=await diagnostic(co.live,await saved_view(co.live),now)
                    except (AttributeError,KeyError,TypeError,ValueError,OSError):
                        current['daily_status']={'state':'unavailable'}
                try:
                    result=await self.hass.async_add_executor_job(upload,audit.folder,token,now,current)
                except UploadError as exc:
                    return {'error':str(exc)},400
                except Exception:
                    # No tracebacks/response bodies: they could contain credentials.
                    return {'error':'Odeslání diagnostiky selhalo. Zkus znovu.'},502
                try:
                    await audit.record(self.hass,'github_diagnostics_sent',partial=result['partial'],bytes=result['bytes'])
                except Exception:
                    pass  # remote commit already exists
                return result,200
            task=asyncio.ensure_future(send())
            store['github_diagnostics_task']=task
            result,status=await asyncio.shield(task)
            return web.json_response(result,status=status,headers={'Cache-Control':'no-store'})
        if isinstance(body,dict) and body.get('command') in ('logs_search','logs_export'):
            audit=self.hass.data.get(DOMAIN,{}).get('audit')
            if audit is None:return web.json_response({'error':'Diagnostika není inicializována'},status=503)
            from .diagnostic_logs import search,export_logs
            try:
                if body['command']=='logs_search':
                    result=await self.hass.async_add_executor_job(search,audit.folder,body.get('period','24 hodin'),body.get('level',''),body.get('stream',''),body.get('query',''))
                else:
                    result=await self.hass.async_add_executor_job(export_logs,audit.folder,body.get('period','24 hodin'))
                    await audit.record(self.hass,'logs_export_complete',period=result['period'],partial=result['partial'],records=result['records'])
                return web.json_response(plain(result),headers={'Cache-Control':'no-store'})
            except ValueError as exc:return web.json_response({'error':str(exc)},status=400)
            except Exception as exc:
                LOG.exception('Čtení/export logů selhal')
                return web.json_response({'error':str(exc)},status=500)
        if isinstance(body,dict) and body.get('command')=='diagnostics_clear':
            if body.get('confirm')!='diagnostics_clear':return web.json_response({'error':'Vyžadováno výslovné potvrzení mazání diagnostiky'},status=400)
            audit=self.hass.data.get(DOMAIN,{}).get('audit')
            if audit is None:return web.json_response({'error':'Diagnostika není inicializována'},status=503)
            try:
                result=await self.hass.async_add_executor_job(clear_diagnostics,audit.folder)
                await audit.record(self.hass,'diagnostics_cleared','WARNING',**result)
                return web.json_response(plain(result),headers={'Cache-Control':'no-store'})
            except Exception as exc:
                await audit.record(self.hass,'diagnostics_clear_error','ERROR',error=str(exc),traceback=traceback.format_exc())
                return web.json_response({'error':str(exc)},status=500)
        if isinstance(body,dict) and body.get('command')=='diagnostics_export':
            store=self.hass.data.get(DOMAIN,{})
            audit=store.get('audit');co=store.get('monitor')
            if audit is not None and (co is None or co.closed):
                try:
                    await audit.record(self.hass,'emergency_export_requested','WARNING')
                    path=await self.hass.async_add_executor_job(emergency_export,audit.folder)
                    return web.json_response({'path':path,'partial':True},headers={'Cache-Control':'no-store'})
                except Exception as exc:
                    LOG.exception('Nouzový export selhal')
                    return web.json_response({'error':str(exc)},status=500)
        if isinstance(body,dict) and body.get('command')=='self_check':
            store=self.hass.data.get(DOMAIN,{})
            audit=store.get('audit');co=store.get('monitor')
            if audit is not None and (co is None or co.closed):
                try:checks=await self.hass.async_add_executor_job(storage_checks,audit.folder)
                except Exception as exc:checks=[dict(name='Úložiště',status='ERROR',detail=str(exc))]
                checks.append(dict(name='Inicializace',status='ERROR',detail=store.get('setup_error') or 'Integrace není inicializována',blocking=True,action='Ověř HA log, konfiguraci a nouzový export.'))
                from .storage_report import report
                try:audit.storage_report=await self.hass.async_add_executor_job(report,audit.folder)
                except Exception as exc:audit.storage_report={'available':False,'issues':[str(exc)]}
                audit.checks=checks
                audit.self_check=dict(summarize_checks(checks),checked_at=time.time(),trigger='manual_partial',interval_s=SELF_CHECK_INTERVAL)
                await audit.record(self.hass,'self_check_complete','ERROR',trigger='manual_partial',checks=checks)
                return web.json_response(plain(audit.public()),headers={'Cache-Control':'no-store'})
        co=self.monitor(request)
        try:
            if not isinstance(body,dict):raise ValueError('Neplatný požadavek')
            cmd=str(body.get('command',''))[:100]
            # Central STOP must latch before any diagnostic IO.
            if cmd not in ('stop','stop_all_modes'):
                await co.audit.record(self.hass,'api_command',command=cmd,request=body)
            if body.get('command')=='diagnostics_export':
                # Independent of the control gate: export never sends a device command.
                try:
                    path=await self.hass.async_add_executor_job(co.journal.export,co.live.settings()['export_obdobi'])
                except Exception as exc:
                    LOG.exception('Export diagnostiky selhal')
                    await co.audit.record(self.hass,'export_error','ERROR',error=str(exc),traceback=traceback.format_exc())
                    try:
                        path=await self.hass.async_add_executor_job(emergency_export,co.audit.folder)
                        return web.json_response({'path':path,'partial':True},headers={'Cache-Control':'no-store'})
                    except Exception:
                        LOG.exception('Nouzový export selhal')
                        return web.json_response({'error':str(exc)},status=500)
                await co.audit.record(self.hass,'export_complete',path=Path(path).name)
                return web.json_response({'path':path},headers={'Cache-Control':'no-store'})
            if cmd=='self_check':
                result=await co.full_check('manual')
                result['measurement_error']=co._update_error
                result['config_missing']=[CONFIG_LABELS[k] for k in (co._missing_config or [])]
                try:
                    from .mapping_status import mapping_status
                    result['mapping_status']=mapping_status(co.journal.options,self.hass.states.get,time.time(),self.hass.services.has_service,co.live.mode_config() if getattr(co,'live',None) is not None else None)
                except Exception as exc:
                    result['mapping_status']={'error':str(exc)}
                return web.json_response(plain(result),headers={'Cache-Control':'no-store'})
            if cmd in ('revision_history','revision_detail','revision_label','revision_preview','revision_restore','plan_run_detail'):
                from . import revision_runtime as revisions
                if cmd=='revision_history':
                    result=await self.hass.async_add_executor_job(revisions.history,co.journal,body.get('before'),body.get('run_before'),body.get('mode',''),body.get('status',''))
                elif cmd=='revision_detail':
                    result=await self.hass.async_add_executor_job(revisions.revision_detail,co.journal,body.get('revision'))
                elif cmd=='plan_run_detail':
                    result=await self.hass.async_add_executor_job(revisions.detail,co.journal,body.get('run_id'))
                elif cmd=='revision_label':
                    async with co.live.gate:
                        if co.closed or co.live.closing or co.live.backup_busy:raise ValueError('Probíhá jiná operace')
                        result=await self.hass.async_add_executor_job(revisions.label,co.journal,body.get('revision'),body.get('label'))
                        await co.audit.record(self.hass,'revision_label',revision=result['id'],label=result['label'])
                elif cmd=='revision_preview':
                    result=await self.hass.async_add_executor_job(revisions.preview,co.journal,body.get('revision'),body.get('groups'),body.get('expected'))
                else:
                    result=await revisions.apply(co.live,body)
                return web.json_response(plain(result),headers={'Cache-Control':'no-store'})
            if cmd=='layout_save':
                from .storage_runtime import save_layout
                async with co.live.gate:
                    if co.closed or co.live.closing or co.live.backup_busy:raise ValueError('Úložiště je právě zaneprázdněno')
                    result=await self.hass.async_add_executor_job(save_layout,co.journal,body.get('layout'),body.get('expected'))
                return web.json_response(plain(result),headers={'Cache-Control':'no-store'})
            if cmd in ('variant_generate','variant_cancel'):
                from .variant_generation import start, cancel_job
                result=await start(co,body) if cmd=='variant_generate' else cancel_job(co,body.get('job_id'))
                return web.json_response(plain(result),headers={'Cache-Control':'no-store'},dumps=lambda x:json.dumps(x,default=str,allow_nan=False))
            if cmd in ('preferences_status','preferences_config'):
                from .preference_runtime import status,configure
                async with co.live.gate:
                    if co.closed or co.live.closing or co.live.backup_busy:raise ValueError('Probíhá jiná operace')
                    settings=co.live.settings();cfg=co.live.mode_config();now=time.time()
                    if cmd=='preferences_status':
                        result=await self.hass.async_add_executor_job(status,co.journal,settings,cfg,now,True)
                    else:
                        result=await self.hass.async_add_executor_job(configure,co.journal,settings,cfg,body,now,co.live.data['mode'])
                        if result['changed']:
                            co.variant_batch=None;co.live.preview=None;co.live.generation+=1
                return web.json_response(plain(result),headers={'Cache-Control':'no-store'})
            if cmd in ('charge_preference_status','charge_preference_set','charge_preference_cancel'):
                from .charge_preference import status,configure
                async with co.live.gate:
                    if co.closed or co.live.closing or co.live.backup_busy or co.live.corrupt or co.live.error or getattr(co,'configuration_pending',False):
                        raise ValueError('Řadič nebo úložiště není připraveno')
                    cfg=co.live.mode_config();now=time.time()
                    if cmd=='charge_preference_status':
                        result=await self.hass.async_add_executor_job(status,co.journal,cfg,now)
                    else:
                        action='set' if cmd=='charge_preference_set' else 'cancel'
                        result=await self.hass.async_add_executor_job(configure,co.journal,cfg,dict(body,action=action),now,co.live.data['mode'])
                        co.variant_batch=None;co.live.preview=None;co.live.generation+=1;co.journal.force=True
                    active=co.live.simulator if co.live.data['mode']=='SIM' else co.live if co.live.data['mode']=='LIVE' else None
                    report=(active.data.get('plan') or {}).get('charge_interval_preference') if active else None
                    if result.get('status')=='active' and report and report.get('id')==result['preference']['id']:
                        result['plan_report']=report
                return web.json_response(plain(result),headers={'Cache-Control':'no-store'})
            if cmd=='tuv_parameters':
                from .tuv_parameters import update
                result=await update(co.live,body)
                return web.json_response(plain(result),headers={'Cache-Control':'no-store'})
            if cmd=='tuv_control':
                from .tuv_control import command
                result=await command(co.live,body)
                return web.json_response(plain(result),headers={'Cache-Control':'no-store'})
            if cmd=='variant_save':
                from .variant_selection import save
                result=await save(co,body)
                return web.json_response(plain(result),headers={'Cache-Control':'no-store'},dumps=lambda x:json.dumps(x,default=str,allow_nan=False))
            if cmd=='stop':
                co.variant_batch=None
                from .variant_generation import cancel_job
                job=getattr(co,'variant_job',None)
                if job:cancel_job(co,job['id'])
            if cmd=='simulation_preview':
                async with co.live.gate:
                    if co.closed or co.live.closing:raise ValueError('Integrace se ukončuje')
                    raw=co.collect(extra=True);settings=co.live.settings();cfg=co.live.mode_config()
                result=await self.hass.async_add_executor_job(co.journal.audited_preview_plan,raw,time.time(),settings,cfg)
                await co.audit.record(self.hass,'simulation_preview_complete',windows=len(result['plan'].get('windows',[])))
                return web.json_response(plain(result),headers={'Cache-Control':'no-store'},dumps=lambda x:json.dumps(x,default=str,allow_nan=False))
            if cmd=='simulation_recalculate':
                async with co.live.gate:
                    from .simulation_runtime import request_recalculation
                    from .planning_history import new_id
                    request_id=new_id();requested_at=time.time()
                    raw=co.collect(extra=True);settings=co.live.settings();cfg=co.live.mode_config()
                    if co.live.closing or co.live.data['mode']!='SIM' or co.live.data.get('snapshot') or co.live.pending or co.live.corrupt or co.live.error:
                        reason='Ruční přepočet SIM pouze v simulaci bez obnovy a chyby'
                        await self.hass.async_add_executor_job(co.journal.request_candidate,raw,requested_at,settings,cfg,request_id,'rejected',reason)
                        raise ValueError(reason)
                    await self.hass.async_add_executor_job(co.journal.request_candidate,raw,requested_at,settings,cfg,request_id)
                    try:queued=await request_recalculation(co.live,requested_at,request_id)
                    except Exception as exc:
                        await self.hass.async_add_executor_job(co.journal.cancel_candidate,request_id,time.time(),str(exc));raise
                await co.async_refresh()
                if not co.last_update_success or not co.data:raise ValueError('Přepočet simulace selhal; viz diagnostika')
                await co.audit.record(self.hass,'simulation_recalculate_complete',request_id=request_id,plan_id=co.data['row'].get('plan_id'),status=co.data['row'].get('status'),adaptive_queued=queued)
                return web.json_response(plain(dict(co.data,live=co.live.public(),replan_pending=queued)),headers={'Cache-Control':'no-store'},dumps=lambda x:json.dumps(x,default=str,allow_nan=False))
            if cmd in ('preview','arm') and not co.live.native_profile():
                raise ValueError('Párový režim je ukončen. Dokonči případnou obnovu a znovu načti integraci.')
            result=await co.live.command(body)
            if cmd in ('stop','stop_all_modes'):
                await co.audit.record(self.hass,'api_command',command=cmd,request=body)
            co.journal.runtime_mode=result['mode']
            co.journal.local_settings=co.live.settings()
            co.journal.mode_config=co.live.mode_config()
            co.audit.level=co.live.settings().get('logovani','DEBUG')
            await co.audit.record(self.hass,'api_command_complete',command=cmd,mode=result['mode'])
            return web.json_response(plain(result),headers={'Cache-Control':'no-store'},dumps=lambda x:json.dumps(x,default=str,allow_nan=False))
        except (ValueError,TypeError,KeyError) as exc:
            await co.audit.record(self.hass,'api_command_rejected','WARNING',error=str(exc),traceback=traceback.format_exc())
            return web.json_response({'error':str(exc)},status=400)
        except Exception as exc:
            LOG.exception('Příkaz API selhal')
            await co.audit.record(self.hass,'api_command_error','ERROR',error=str(exc),traceback=traceback.format_exc())
            return web.json_response({'error':str(exc)},status=500)

async def async_setup(hass,config):
    store=hass.data.setdefault(DOMAIN,{})
    audit=store['audit']=RuntimeAudit(hass.config.config_dir)
    try:ha_version=package_version('homeassistant')
    except PackageNotFoundError:ha_version='neznámá'
    await audit.record(hass,'integration_start',python=sys.version.split()[0],ha_version=ha_version)
    try:
        await hass.http.async_register_static_paths([StaticPathConfig(URL,str(Path(__file__).parent/'frontend'),False)])
        hass.http.register_view(View(hass))
        hass.http.register_view(ControlView(hass))
        hass.http.register_view(HealthView(hass))
        hass.http.register_view(HistoryView(hass))
        await audit.stage(hass,'API a statické soubory','OK','Registrováno; nejedná se o fyzický test')
    except Exception as exc:
        LOG.exception('Registrace API selhala')
        await audit.stage(hass,'API a statické soubory','ERROR',str(exc))
        await audit.record(hass,'startup_error','ERROR',traceback=traceback.format_exc())
        raise
    return True

async def reload_entry(hass,entry):
    audit=hass.data.get(DOMAIN,{}).get('audit')
    if audit:await audit.record(hass,'reload_requested')
    await hass.config_entries.async_reload(entry.entry_id)

async def async_migrate_entry(hass,entry):
    """HA calls this before setup. Never touch the live recovery journal."""
    from .migration import migrate_options, config_backup
    audit=RuntimeAudit(hass.config.config_dir)
    major=entry.version;minor=getattr(entry,'minor_version',1)
    await audit.record(hass,'config_migration_start',from_schema=major,from_minor=minor,to_schema=CONFIG_SCHEMA_VERSION)
    if major==CONFIG_SCHEMA_VERSION and minor==1:return True
    if major!=1 or minor!=1:
        await audit.record(hass,'config_migration_error','ERROR',error='Nepodporované schéma konfigurace')
        return False
    try:
        updated=migrate_options(entry.data,entry.options)
        backup=await hass.async_add_executor_job(config_backup,audit.folder,dict(entry.data),dict(entry.options),major,minor)
        hass.config_entries.async_update_entry(entry,options=updated,version=CONFIG_SCHEMA_VERSION,minor_version=1)
        await audit.record(hass,'config_migration_complete',from_schema=major,to_schema=CONFIG_SCHEMA_VERSION,backup=backup)
        return True
    except Exception as exc:
        LOG.exception('Migrace konfigurace selhala')
        await audit.record(hass,'config_migration_error','ERROR',error=str(exc),traceback=traceback.format_exc())
        return False

async def async_setup_entry(hass,entry):
    store=hass.data[DOMAIN]
    previous=store.get('audit')
    audit=store['audit']=RuntimeAudit(hass.config.config_dir)
    if previous and 'API a statické soubory' in previous.stages:audit.stages['API a statické soubory']=previous.stages['API a statické soubory']
    try:ha_version=package_version('homeassistant')
    except PackageNotFoundError:ha_version='neznámá'
    await audit.record(hass,'entry_start',python=sys.version.split()[0],ha_version=ha_version,paired=entry.options.get('paired',True),config_version=getattr(entry,'version',None))
    try:
        journal=await hass.async_add_executor_job(make_journal,hass.config.config_dir,dict(entry.options))
        journal.audit=audit
        await audit.stage(hass,'Datový žurnál','OK','Vytvořen objekt; integrita SQLite se ověřuje samostatně')
        from .mode_coordinator import MODES
        await audit.stage(hass,'Moduly automatizací','OK',', '.join(MODES)+'; import a vytvoření koordinátoru dokončeny')
        co=Monitor(hass,entry,journal)
        co.live=await hass.async_add_executor_job(Live,co,journal.folder)
        if journal.options!=dict(entry.options) and not co.live.corrupt:
            from .migration import config_backup
            await hass.async_add_executor_job(config_backup,journal.folder,dict(entry.data),dict(entry.options),entry.version,getattr(entry,'minor_version',1))
            hass.config_entries.async_update_entry(entry,options=journal.options)
            await audit.record(hass,'standalone_config_normalized',paired=False)
        await audit.stage(hass,'Řadič','ERROR' if co.live.error else 'OK',co.live.error or co.live.data['mode'])
    except Exception as exc:
        hass.data[DOMAIN]['setup_error']=f'{type(exc).__name__}: {exc}'
        LOG.exception('Inicializace Smart Energy AI selhala')
        await audit.stage(hass,'Inicializace','ERROR',str(exc))
        await audit.record(hass,'startup_error','ERROR',traceback=traceback.format_exc())
        raise
    hass.data[DOMAIN].pop('setup_error',None)
    journal.runtime_mode=co.live.data['mode']
    journal.local_settings=co.live.data.get('settings')
    journal.mode_config=co.live.mode_config()
    # Recovery is independent of database refresh and optional frontend setup.
    entry.runtime_data=co
    hass.data[DOMAIN]['monitor']=co
    try:
        journal.local_settings=co.live.settings()
        audit.level=journal.local_settings.get('logovani','DEBUG')
    except (ValueError,TypeError,KeyError):
        LOG.exception('Uložené nastavení řadiče není platné; logování zůstává DEBUG')
        await audit.stage(hass,'Nastavení řadiče','ERROR',traceback.format_exc())
    # Do not let a storage upgrade overwrite an unresolved physical journal.
    if not co.live.corrupt and not co.live.data.get('snapshot') and not co.live.data.get('tuv_owned') and not co.live.pending and not co.live.data.get('native_cancelled_writes') and co.live.data.get('phase')!='restore' and not journal.restore_fault:
        try:
            from .storage_runtime import activate
            settings,modes,revision=await hass.async_add_executor_job(activate,journal,co.live.settings(),co.live.mode_config())
            co.live.data.update(settings=settings,mode_config=modes,config_revision=revision)
            if getattr(journal,'safety_migration',False):
                co.live.data.update(mode='STOP',phase='idle')
                co.live.status='STOP – historický limit po prodeji opraven na 20 W'
                journal.runtime_mode='STOP'
                await audit.record(hass,'safety_sale_after_upgrade','WARNING',revision=revision)
            journal.local_settings=settings;journal.mode_config=modes
            audit.level=settings.get('logovani','DEBUG');audit.db_active=True
            await audit.stage(hass,'SQLite revize','OK','Aktivní revize '+str(revision))
        except Exception as exc:
            journal.storage_fault='Aktivace SQLite: '+str(exc)
            await audit.stage(hass,'SQLite revize','ERROR',journal.storage_fault)
    else:
        journal.storage_fault=journal.restore_fault or 'Nejdříve dokončete obnovu zařízení a znovu načtěte integraci'
        await audit.stage(hass,'SQLite revize','WARNING',journal.storage_fault)
    await co.live.start()
    await audit.stage(hass,'Běh řadiče','ERROR' if co.live.error else 'OK',co.live.error or ('Obnova čeká' if co.live.data.get('snapshot') or co.live.data.get('tuv_owned') else 'Úloha spuštěna'))
    async def shutdown(event):
        await audit.record(hass,'ha_shutdown',mode=co.live.data['mode'],recovery_pending=bool(co.live.data.get('snapshot') or co.live.data.get('tuv_owned')))
        # Best effort only; persisted recovery intent is authoritative after reboot.
        # Preserve a read-only SIM or explicit STOP across routine HA restarts.
        # Never resume LIVE: active or pending control must still recover.
        if co.live.data['mode']=='LIVE' or co.live.data.get('snapshot') or co.live.data.get('tuv_owned') or co.live.pending:
            try:await asyncio.wait_for(co.live.command({'command':'stop'}),timeout=15)
            except Exception:LOG.exception('STOP during HA shutdown failed')
    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP,shutdown))
    entry.async_on_unload(co.listen())
    async def sources_started(event):
        if co.closed:return
        await audit.record(hass,'ha_started_refresh')
        await co.async_refresh()
        await co.full_check('ha_started')
    # The initial refresh often runs before Deye, HDO and price sensors exist.
    # Do a second refresh after Home Assistant has completed startup.
    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED,sources_started))
    try:
        co.check_configuration()
        await co.async_refresh()
        first_ok=bool(co.last_update_success and co.data)
        first_ready=first_ok and co.data.get('row',{}).get('soc') is not None
        await audit.stage(hass,'První měření','OK' if first_ready else 'ČEKÁ' if first_ok else 'ERROR',
            'SOC načten' if first_ready else 'Vzorek bez SOC; čekám na zdroje' if first_ok else str(getattr(co,'last_exception',None) or 'Bez dat'))
    except Exception:
        LOG.exception('První diagnostický výpočet selhal; obnova zůstává aktivní')
        await audit.stage(hass,'První měření','ERROR',traceback.format_exc())
    try:
        await panel_custom.async_register_panel(hass,webcomponent_name=COMPONENT,frontend_url_path=PANEL,sidebar_title='Smart Energy AI',sidebar_icon='mdi:chart-timeline-variant',module_url=URL+'/panel.js',require_admin=True)
        await audit.stage(hass,'Frontend','OK','Panel registrován')
    except Exception:
        LOG.exception('Registrace panelu selhala; řadič zůstává aktivní')
        await audit.stage(hass,'Frontend','ERROR',traceback.format_exc())
    try:
        await hass.config_entries.async_forward_entry_setups(entry,PLATFORMS)
        await audit.stage(hass,'Platformy entit','OK',', '.join(PLATFORMS)+'; předání HA dokončeno')
    except Exception:
        LOG.exception('Registrace entit selhala; řadič zůstává aktivní, zkontrolujte HA log')
        await audit.stage(hass,'Platformy entit','ERROR',traceback.format_exc())
    entry.async_on_unload(co.async_add_listener(lambda:None))
    entry.async_on_unload(entry.add_update_listener(reload_entry))
    try:
        # Reproduce real platform import ordering before declaring API ready.
        json.dumps(plain(co.live.public()),default=str,allow_nan=False)
        await audit.stage(hass,'Serializace API po načtení platforem','OK','Stav řadiče lze serializovat')
    except Exception:
        LOG.exception('Závěrečná kontrola inicializace selhala')
        await audit.stage(hass,'Závěrečná kontrola','ERROR',traceback.format_exc())
    try:await co.full_check('startup')
    except Exception as exc:
        co._health_blockers=['Startovací Self-check selhal: '+str(exc)]
        audit.self_check.update(status='ERROR',blockers=co.production_blockers())
        await audit.record(hass,'self_check_error','ERROR',trigger='startup',error=str(exc),traceback=traceback.format_exc())
    background=getattr(hass,'async_create_background_task',None)
    co.health_task=background(co.health_loop(),'smart_energy_ai_self_check') if background else hass.async_create_task(co.health_loop())
    failed=any(x['status']=='ERROR' for x in audit.stages.values()) or any(x['status']=='ERROR' for x in audit.checks)
    await audit.record(hass,'startup_complete','WARNING' if failed else 'INFO',mode=co.live.data['mode'],elapsed_s=round(time.time()-audit.started,3),status='DEGRADED' if failed else 'INITIALIZED',recovery_pending=bool(co.live.data.get('snapshot') or co.live.data.get('tuv_owned')))
    return True

async def async_unload_entry(hass,entry):
    live=entry.runtime_data.live
    audit=entry.runtime_data.audit
    await audit.record(hass,'unload_requested',mode=live.data['mode'])
    async with live.gate:
        if live.data.get('snapshot') or live.data.get('tuv_owned') or live.data['mode']=='LIVE' or live.pending or live.backup_busy or live.corrupt:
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
        if entry.runtime_data.health_task:
            entry.runtime_data.health_task.cancel()
            try:await entry.runtime_data.health_task
            except asyncio.CancelledError:pass
        try:frontend.async_remove_panel(hass,PANEL)
        except KeyError:pass
        hass.data[DOMAIN].pop('monitor',None)
        await audit.record(hass,'unload_complete')
    return ok
