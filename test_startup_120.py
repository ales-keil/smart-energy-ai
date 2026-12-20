"""Exercise actual package import semantics with a minimal HA API shim, not a HA Core install."""
import subprocess,sys,textwrap,unittest,tempfile,json,zipfile,logging,asyncio
from pathlib import Path
from types import SimpleNamespace
from datetime import datetime,timezone
from unittest.mock import patch
from test_live_110 import fixtures,epoch,FakeCo
from energie_ai_sim.runtime_audit import RuntimeAudit,storage_checks,source_checks,summarize_checks,audit_snapshot,emergency_export,append_log,clear_diagnostics
from energie_ai_sim.config_check import missing_settings
from energie_ai_sim.journal import Journal
from energie_ai_sim.data_backup import maintenance
from energie_ai_sim.live import DEFAULT
from energie_ai_sim.mode_coordinator import DEFAULT as MODE_DEFAULT

class Startup(unittest.TestCase):
 def test_actual_package_import_platform_collision_and_serialization(self):
    script='''
import sys,types,importlib,datetime,asyncio,json,tempfile
from pathlib import Path
# Import integration by actual package path, never replace its package object.
def mod(name,**values):
    m=types.ModuleType(name);m.__path__=[];m.__dict__.update(values);sys.modules[name]=m
    if '.' in name:
        parent,key=name.rsplit('.',1);setattr(sys.modules[parent],key,m)
    return m
mod('homeassistant');mod('homeassistant.components');mod('homeassistant.helpers')
# The real registry only removes retired sensors belonging to this integration/entry.
removed_entities=[]
entries=[types.SimpleNamespace(platform='energie_ai_sim',domain='sensor',unique_id='energie_ai_sim_sim',entity_id='sensor.old_sim'),
         types.SimpleNamespace(platform='energie_ai_sim',domain='sensor',unique_id='energie_ai_sim_sim_kw',entity_id='sensor.proposal'),
         types.SimpleNamespace(platform='other',domain='sensor',unique_id='energie_ai_sim_sim',entity_id='sensor.other')]
registry=types.SimpleNamespace(async_remove=lambda key:removed_entities.append(key))
mod('homeassistant.helpers.entity_registry',async_get=lambda hass:registry,async_entries_for_config_entry=lambda reg,entry_id:entries if entry_id=='test' else [])
mod('homeassistant.helpers.config_validation',config_entry_only_config_schema=lambda domain:lambda cfg:cfg)
for name in ('frontend','panel_custom','persistent_notification'):mod('homeassistant.components.'+name)
mod('homeassistant.components.http',HomeAssistantView=type('View',(),{}),StaticPathConfig=lambda *a:a)
class Coordinator:
    def __init__(self,*args,**kwargs):self.hass=args[0];self.data=None;self.last_update_success=False;self.last_exception=None
    async def async_refresh(self):
        try:self.data=await self._async_update_data();self.last_update_success=True
        except Exception as exc:self.last_exception=exc;self.last_update_success=False
    def async_add_listener(self,*args):return lambda:None
    async def async_request_refresh(self):await self.async_refresh()
mod('homeassistant.helpers.update_coordinator',DataUpdateCoordinator=Coordinator,CoordinatorEntity=type('Entity',(),{'__init__':lambda self,co:setattr(self,'coordinator',co)}))
mod('homeassistant.const',EVENT_HOMEASSISTANT_STOP='stop',EVENT_HOMEASSISTANT_STARTED='started')
mod('homeassistant.core',callback=lambda f:f)
mod('homeassistant.helpers.event',async_track_state_change_event=lambda *a:None)
mod('homeassistant.exceptions',HomeAssistantError=ValueError)
for name,cls in [('datetime','DateTimeEntity'),('sensor','SensorEntity'),('button','ButtonEntity'),('number','NumberEntity'),('select','SelectEntity'),('switch','SwitchEntity')]:
    mod('homeassistant.components.'+name,**{cls:type(cls,(),{}),'NumberMode':types.SimpleNamespace(BOX='box')})
pkg=importlib.import_module('custom_components.energie_ai_sim')
# HA async_process_component_config invokes CONFIG_SCHEMA if exported.
# Numeric schema version must not be exposed as the HA YAML validator.
if hasattr(pkg,'CONFIG_SCHEMA'):
    assert callable(pkg.CONFIG_SCHEMA), 'HA CONFIG_SCHEMA must be callable, never an internal version'
    pkg.CONFIG_SCHEMA({})
for platform in pkg.PLATFORMS:importlib.import_module(pkg.__name__+'.'+platform)
assert isinstance(pkg.datetime,types.ModuleType)
assert pkg.plain(datetime.datetime(2026,1,1))=='2026-01-01T00:00:00'
assert pkg.plain({'values':[float('nan'), 1, 'ok']})=={'values':[None,1,'ok']}
# Actual GET view and state serialization after platform imports.
class Live:
    def public(self):return {'mode':'STOP','stamp':datetime.datetime(2026,1,1)}
co=types.SimpleNamespace(live=Live(),closed=False,last_update_success=True,data={'row':{'soc':21}},_missing_config=[])
hass=types.SimpleNamespace(data={pkg.DOMAIN:{'monitor':co}})
request={'hass_user':types.SimpleNamespace(is_admin=True)}
async def main():
    for view in (pkg.ControlView,pkg.View):
        response=await view(hass).get(request)
        assert response.status==200,response.text
        json.loads(response.text)
asyncio.run(main())
# Full lifecycle: real integration setup + real journal/Live with simulated HA transport.
from test_live_110 import fixtures
from types import SimpleNamespace as NS
from unittest.mock import patch
from time import time
async def lifecycle():
    now=time();raw,opts=fixtures(now)
    opts=dict(opts,paired=True) # real configured roles, devices arrive late
    with tempfile.TemporaryDirectory() as d:
        calls=[];views=[];notices=[];events_by_name={};available={};watch={}
        def listen_once(name,fn):events_by_name[name]=fn;return lambda:None
        def track(hass,entities,fn):watch.update(entities=entities,fn=fn);return lambda:None
        pkg.async_track_state_change_event=track
        def state_obj(d):
            stamp=datetime.datetime.fromtimestamp(d['reported'],datetime.timezone.utc)
            return NS(state=d['state'],attributes=d.get('attributes',{}),last_reported=stamp,last_updated=stamp,last_changed=stamp)
        async def nothing(*a,**kw):pass
        async def executor(fn,*args):return fn(*args)
        async def platforms(entry,names):
            for name in names:
                platform=importlib.import_module(pkg.__name__+'.'+name)
                await platform.async_setup_entry(hass,entry,lambda entities:calls.extend(list(entities)))
        async def unload(*a):return True
        async def service(*a,**kw):raise AssertionError('device write in SIM')
        hass=NS(data={},config=NS(config_dir=d),http=NS(async_register_static_paths=nothing,register_view=views.append),states=NS(get=available.get),services=NS(async_call=service,has_service=lambda d,s:True),async_add_executor_job=executor,async_create_task=asyncio.create_task,async_create_background_task=lambda c,n:asyncio.create_task(c),bus=NS(async_listen_once=listen_once),config_entries=NS(async_forward_entry_setups=platforms,async_unload_platforms=unload))
        pkg.panel_custom.async_register_panel=nothing;pkg.frontend.async_remove_panel=lambda *a:None
        pkg.persistent_notification.async_create=lambda *a,**kw:notices.append(kw)
        pkg.persistent_notification.async_dismiss=lambda *a:None
        entry=NS(options=opts,data={},entry_id='test',version=1,minor_version=1,async_on_unload=lambda f:None,add_update_listener=lambda f:lambda:None)
        def update_entry(entry,**updates):
            for key,value in updates.items():setattr(entry,key,value)
        hass.config_entries.async_update_entry=update_entry
        assert await pkg.async_migrate_entry(hass,entry)
        assert entry.version==2 and entry.options['entities']==opts['entities']
        assert await pkg.async_migrate_entry(hass,entry)
        assert len(list((Path(d)/'energie_ai_sim_data/backup').glob('config_before_schema_*')))==1
        future=NS(version=99,minor_version=1,data={},options={})
        assert not await pkg.async_migrate_entry(hass,future)
        assert await pkg.async_setup(hass,{})
        for _ in range(2):
            available.clear()
            assert await pkg.async_setup_entry(hass,entry)
            assert removed_entities and set(removed_entities)=={'sensor.old_sim'},removed_entities
            assert entry.runtime_data.last_update_success,repr(entry.runtime_data.last_exception)
            assert entry.runtime_data.live.data['mode']=='STOP'
            assert entry.options['paired'] is False
            assert 'stop' not in entry.options['entities']
            assert entry.runtime_data.audit.stages['Serializace API po načtení platforem']['status']=='OK',entry.runtime_data.audit.stages
            response=await pkg.HealthView(hass).get(request);payload=json.loads(response.text)
            assert payload['log_writable'] and entry.runtime_data.data['row']['soc'] is None
            assert payload['self_check']['trigger']=='startup' and payload['self_check']['checked_at']
            assert entry.runtime_data.health_task and not entry.runtime_data.health_task.done()
            assert entry.runtime_data.audit.stages['První měření']['status']=='ČEKÁ'
            available.update({k:state_obj(v) for k,v in raw.items() if not k.startswith(('input_','script.','sensor.energie_','sensor.nt_baterie_plan','sensor.smart_energy_ai_legacy_interlock'))})
            await events_by_name['started'](None)
            assert entry.runtime_data.data['row']['soc']==40,entry.runtime_data.data['row']['status']
            assert entry.runtime_data.audit.stages['Dostupnost měření']['status']=='OK'
            class Request(dict):
                async def json(self):return self.payload
            req=Request(request);req.payload={'command':'self_check'}
            response=await pkg.ControlView(hass).post(req)
            assert response.status==200,response.text
            assert any(c['name']=='SQLite' and c['status']=='OK' for c in json.loads(response.text)['checks'])
            assert json.loads(response.text)['self_check']['trigger']=='manual'
            assert any(c['name']=='Ovládací služby HA' for c in json.loads(response.text)['checks'])
            co=entry.runtime_data
            from energie_ai_sim.live import CHARGING
            register=CHARGING[0]
            assert register in watch['entities']
            with patch.object(co.live,'preparing_charge',return_value=True),patch.object(co.live,'pending',dict(entity=register,value='Grid')),patch.object(co.live,'_wake',asyncio.Event()):
                def signal(value):
                    watch['fn'](NS(data={'entity_id':register,'old_state':NS(state='Disabled'),'new_state':NS(state=value)}))
                signal('Disabled')
                assert not co.live._wake.is_set()
                signal('Grid')
                assert co.live._wake.is_set() and co.live.pending['entity']==register
            with patch.object(pkg,'storage_checks',return_value=[dict(name='SQLite',status='ERROR',detail='test fault',blocking=True)]):
                health=await co.full_check('test_fault')
                assert any('SQLite' in x for x in health['self_check']['blockers'])
                try:await co.live.command({'command':'preview'});assert False,'Self-check did not block activation'
                except ValueError as exc:assert 'Self-check' in str(exc)
                assert co.live.data['mode']=='STOP'
            await co.full_check('test_recovery')
            assert not any('SQLite' in x for x in co.production_blockers())
            with patch.object(pkg,'source_checks',side_effect=RuntimeError('test source check failed')):
                await co.audit_checks()
                assert any('test source check failed' in x for x in co.production_blockers())
                assert co.audit.self_check['status']=='ERROR'
                assert co.live.data['mode']=='STOP'
            await co.audit_checks()
            assert not any('test source check failed' in x for x in co.production_blockers())
            with patch.object(pkg.asyncio,'sleep',side_effect=[None,asyncio.CancelledError()]):
                try:await co.health_loop()
                except asyncio.CancelledError:pass
            assert co.audit.self_check['trigger']=='periodic'
            # Public GitHub export is manual, independent of the control gate;
            # never include the credential in the generic command audit.
            from custom_components.energie_ai_sim import github_diagnostics as gh
            secret='github_pat_'+'x'*36
            req.payload={'command':'github_diagnostics_send','token':secret}
            with patch.object(gh,'upload') as send:
                response=await pkg.ControlView(hass).post(req);assert response.status==400
                send.assert_not_called()
            req.payload['confirm']='public_24h'
            nonadmin=Request({'hass_user':NS(is_admin=False)});nonadmin.payload=req.payload
            with patch.object(gh,'upload') as send:
                try:await pkg.ControlView(hass).post(nonadmin);assert False,'admin required'
                except pkg.web.HTTPForbidden:pass
                send.assert_not_called()
            with patch.object(co.audit,'record',wraps=co.audit.record) as audit:
                with patch.object(gh,'upload',return_value={'ok':True,'partial':False,'bytes':100}) as send:
                    response=await pkg.ControlView(hass).post(req)
                    assert response.status==200,response.text
                    assert send.call_args.args[1]==secret
                    snapshot=send.call_args.args[3]
                    assert snapshot['daily_status']['mode']=='STOP'
                    assert 'daily_status' in gh.project(snapshot)
                    assert secret not in repr(snapshot)
                    assert secret not in response.text and secret not in repr(audit.call_args_list)
                    assert co.live.data['mode']=='STOP'
                with patch.object(gh,'upload',side_effect=RuntimeError(secret)):
                    response=await pkg.ControlView(hass).post(req)
                    assert response.status==502 and secret not in response.text
            # Cleanup must require confirmation and not touch any persistent data.
            req.payload={'command':'diagnostics_clear'}
            response=await pkg.ControlView(hass).post(req);assert response.status==400
            req.payload={'command':'diagnostics_clear','confirm':'diagnostics_clear'}
            with patch.object(pkg,'clear_diagnostics',return_value=dict(removed=1,bytes=100,files=['runtime.jsonl'],failures=[])) as clear:
                response=await pkg.ControlView(hass).post(req);assert response.status==200,response.text
                assert json.loads(response.text)['removed']==1
                clear.assert_called_once_with(co.audit.folder)
            assert co.journal.path.exists() and co.live.data['mode']=='STOP'
            with co.journal.storage.transaction() as db:
                assert db.execute("SELECT 1 FROM runtime_events WHERE event='diagnostics_cleared'").fetchone()
            from test_live_110 import epoch
            t=epoch(2);fixed,_=fixtures(t)
            available.update({k:state_obj(v) for k,v in fixed.items() if not k.startswith(('input_','script.','sensor.energie_','sensor.nt_baterie_plan','sensor.smart_energy_ai_legacy_interlock'))})
            req.payload={'command':'plan_preview'}
            before=entry.runtime_data.live.data.copy()
            with patch.object(pkg.time,'time',return_value=t):
                response=await pkg.ControlView(hass).post(req)
                assert response.status==200,response.text
                assert json.loads(response.text)['plan']['windows']
                assert entry.runtime_data.live.data==before
                req.payload={'command':'simulation_recalculate'}
                response=await pkg.ControlView(hass).post(req)
                assert response.status==400,response.text
                assert entry.runtime_data.live.data==before
            available.update({k:state_obj(v) for k,v in raw.items() if not k.startswith(('input_','script.','sensor.energie_','sensor.nt_baterie_plan','sensor.smart_energy_ai_legacy_interlock'))})
            soc_entity=opts['entities']['soc'];assert soc_entity in watch['entities']
            watch['fn'](NS(data={'entity_id':soc_entity,'old_state':None,'new_state':available[soc_entity]}))
            await asyncio.sleep(.01)
            await events_by_name['stop'](None)
            assert entry.runtime_data.live.data['mode']=='STOP'
            assert await pkg.async_unload_entry(hass,entry)
            assert co.health_task.done()
        from energie_ai_sim.storage_runtime import active_storage
        storage=active_storage(Path(d)/'energie_ai_sim_data')
        with storage.transaction() as db:
            events=[storage.get(db,digest) for digest, in db.execute("SELECT payload_hash FROM runtime_events WHERE stream='runtime.jsonl' AND import_key IS NULL ORDER BY seq")]
        assert sum(e['event']=='startup_complete' for e in events)==2
        assert sum(e['event']=='unload_complete' for e in events)==2
        assert calls
        assert sum(e['event']=='ha_started_refresh' for e in events)==2
        assert any(e['event']=='measurement_readiness' and e.get('ready') for e in events)
        # A true native LIVE journal can survive a crash with a physical
        # snapshot. Setup defers SQLite until that snapshot is resolved, then
        # activates storage and resumes automatically without user reload.
        from custom_components.energie_ai_sim.live import LOW
        from custom_components.energie_ai_sim.mode_coordinator import DEFAULT as cfg,clean
        from custom_components.energie_ai_sim.device_profile import aliases
        import copy
        old=entry.runtime_data.live
        modes=copy.deepcopy(cfg);modes['enabled']={k:k=='house_nt' for k in modes['enabled']}
        t=epoch(8);fixed,_=fixtures(t) # VT after the previously owned NT window
        available.clear()
        available.update({k:state_obj(v) for k,v in fixed.items() if not k.startswith(('input_','script.','sensor.energie_','sensor.nt_baterie_plan','sensor.smart_energy_ai_legacy_interlock'))})
        old.data.update(mode='LIVE',native=True,mode_config=clean(modes),phase='run',snapshot={LOW:'25'},action={'mode':'native','kind':'house','owners':['house_nt'],'values':{LOW:99}},plan={'windows':[],'reason':'saved'},plan_id='saved',device_registers=aliases(entry.options))
        with patch.object(pkg.time,'time',return_value=t):
            await old.persist()
            assert await pkg.async_setup_entry(hass,entry)
            co=entry.runtime_data
            assert co.live.public()['mode']=='LIVE'
            for _ in range(10):
                async with co.live.gate:await co.live.tick()
                if co.live.data['mode']=='LIVE':break
            assert co.live.data['mode']=='LIVE',(co.live.status,co.production_blockers())
            assert not co.live.restart_pending and not co.live.data['snapshot']
            assert co.journal.revisions is not None and not co.storage_deferred
            assert co.live.data['plan_id']=='saved'
            await co.live.command({'command':'stop'})
            assert await pkg.async_unload_entry(hass,entry)
            # A prior explicit STOP with an interrupted restoration must
            # activate the database too, but never activate control.
            co.live.data.update(mode='STOP',phase='restore',snapshot={LOW:'25'},action={'mode':'native','kind':'house','owners':['house_nt'],'values':{LOW:99}})
            await co.live.persist()
            assert await pkg.async_setup_entry(hass,entry)
            co=entry.runtime_data
            for _ in range(10):
                async with co.live.gate:await co.live.tick()
                if not co.storage_deferred and not co.live.data['snapshot']:break
            assert co.live.data['mode']=='STOP' and not co.live.restart_pending
            assert co.journal.revisions is not None and not co.storage_deferred
            assert await pkg.async_unload_entry(hass,entry)
asyncio.run(lifecycle())
'''
    run=subprocess.run([sys.executable,'-c',textwrap.dedent(script)],cwd=Path(__file__).parent,capture_output=True,text=True)
    self.assertEqual(run.returncode,0,run.stdout+run.stderr)
 def test_log_before_database_rotation_and_export(self):
    with tempfile.TemporaryDirectory() as d:
        audit=RuntimeAudit(d);audit.write('entry_start');self.assertFalse((audit.folder/'comparison.sqlite').exists())
        with patch('energie_ai_sim.runtime_audit.MAX_BYTES',1):
            audit.write('startup_stage');audit.write('startup_complete');audit.write('fourth',password='my-secret')
        self.assertEqual(set(audit_snapshot(audit.folder)),{'runtime.jsonl','runtime.jsonl.1','runtime.jsonl.2','runtime.jsonl.3'})
        with zipfile.ZipFile(emergency_export(audit.folder)) as z:self.assertIn('runtime.jsonl',z.namelist())
        self.assertFalse((audit.folder/'comparison.sqlite').exists())
        j=Journal(d,{});j.connect().close();archive=j.export('24 hodin')
        with zipfile.ZipFile(archive) as z:self.assertIn('runtime.jsonl.2',z.namelist())
        self.assertEqual(next(x for x in storage_checks(j.folder) if x['name']=='SQLite')['status'],'OK')
        backup=maintenance(j,'backup',DEFAULT,MODE_DEFAULT)['path']
        with zipfile.ZipFile(backup) as z:self.assertIn('audit/runtime.jsonl',z.namelist())
        r=maintenance(j,'restore',DEFAULT,MODE_DEFAULT,Path(backup).name);Path(r['marker']).unlink()
        self.assertIn('fourth',(j.folder/'runtime.jsonl').read_text())
        self.assertNotIn('my-secret',(j.folder/'runtime.jsonl').read_text())
 def test_clear_only_diagnostic_artifacts_and_keep_unique_exports(self):
    with tempfile.TemporaryDirectory() as d:
        audit=RuntimeAudit(d);audit.write('start')
        for i in range(5):
            with patch('energie_ai_sim.runtime_audit.MAX_BYTES',1):append_log(audit.folder,'live_events.jsonl',{'event':str(i),'api_key':'secret-value'})
        a=emergency_export(audit.folder);b=emergency_export(audit.folder);self.assertNotEqual(a,b)
        with zipfile.ZipFile(a) as z:
            logs=[n for n in z.namelist() if n.startswith('live_events.jsonl')]
            self.assertEqual(len(logs),5);self.assertNotIn(b'secret-value',b''.join(z.read(n) for n in logs))
        keep=['comparison.sqlite','live_state.json','learned_model.json','restore_pending.json','archive_legacy.zip','other.zip']
        for name in keep:(audit.folder/name).write_text('keep')
        (audit.folder/'backup').mkdir();(audit.folder/'backup/data_keep.zip').write_text('keep')
        (audit.folder/'runtime.jsonl.999').symlink_to(audit.folder/'live_state.json')
        result=clear_diagnostics(audit.folder);self.assertEqual(result['failures'][0]['name'],'comparison.sqlite');self.assertEqual(result['removed'],8)
        for name in keep:self.assertEqual((audit.folder/name).read_text(),'keep')
        self.assertTrue((audit.folder/'backup/data_keep.zip').exists());self.assertTrue((audit.folder/'runtime.jsonl.999').is_symlink())
        self.assertFalse(Path(a).exists());self.assertFalse(Path(b).exists())
        audit.write('after_clear');self.assertIn('after_clear',(audit.folder/'emergency_runtime.jsonl').read_text());self.assertFalse(audit.public()['log_writable'])
 def test_log_disk_failure_does_not_raise(self):
    with tempfile.TemporaryDirectory() as d:
        a=RuntimeAudit(d);a.folder.write_text('not a folder')
        with self.assertLogs('energie_ai_sim.runtime_audit',level=logging.ERROR):a.write('startup_error','ERROR')
        self.assertFalse(a.public()['log_writable'])
 def test_missing_config_not_transient_unavailability(self):
    now=epoch(2);states,opts=fixtures(now)
    def get(e):
        v=states.get(e)
        return SimpleNamespace(state=v['state'],attributes=v['attributes'],last_reported=datetime.fromtimestamp(now,timezone.utc)) if v else None
    self.assertEqual(missing_settings(opts,get),[])
    soc=opts['entities']['soc'];states.pop(soc);self.assertEqual(missing_settings(opts,get),[])
    self.assertTrue(any(x['status']=='ČEKÁ' for x in source_checks(opts,get,now)))
    opts['entities'].pop('price');self.assertIn('price',missing_settings(opts,get))

 def test_self_check_summary_and_schema(self):
    result=summarize_checks([dict(name='Disk',status='ERROR',detail='full',blocking=True),dict(name='Sensor',status='ČEKÁ',detail='offline'),dict(name='Module',status='NEPOUŽITO',detail='off')])
    self.assertEqual(result['status'],'ERROR');self.assertEqual(result['blockers'],['Disk: full']);self.assertEqual(result['counts']['ČEKÁ'],1)
    with tempfile.TemporaryDirectory() as d:
        j=Journal(d,{});c=j.connect();c.execute('PRAGMA user_version=999');c.commit();c.close()
        db=next(x for x in storage_checks(j.folder) if x['name']=='SQLite')
        self.assertEqual(db['status'],'ERROR');self.assertTrue(db['blocking'])
