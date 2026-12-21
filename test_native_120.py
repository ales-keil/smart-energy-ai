from test_live_110 import OWNER, SCRIPT_KEYS, LOCK, MARK
import contextlib,copy,json,tempfile,unittest,sqlite3,pathlib,zipfile,asyncio
from unittest.mock import patch
from test_live_110 import FakeCo, FakeServices, epoch, fixtures, make_plan
from energie_ai_sim.live import Live, DEFAULT, STOP, FLAGS, ZAPPI, PLUG, WALL, CONTROLS, GRID_AMPS, LOW, EXPORT, CHARGING, n, state
from energie_ai_sim.mode_coordinator import DEFAULT as MODES,change,clean
from offline_shadow import Coordinator
from energie_ai_sim.native_runtime import ownership,errors
from energie_ai_sim.journal import Journal
from energie_ai_sim.data_backup import maintenance,recover_interrupted
from energie_ai_sim.compare import POWER
from energie_ai_sim.automation_modes.common import CAR

class Service(FakeServices):
 async def async_call(self,domain,service,data,blocking):
  e=data['entity_id'];v=data.get('value',data.get('option',data.get('time','on' if service=='turn_on' else 'off')))
  assert e in CONTROLS or e in (GRID_AMPS,ZAPPI)
  persisted=json.loads((self.co.journal.folder/'live_state.json').read_text())
  assert e in persisted['snapshot'] and persisted['pending']['entity']==e
  self.calls.append((e,v,self.co.t))
  if self.confirm:
   self.co.s[e]['state']=str(v);self.co.s[e]['reported']=self.co.t

class Native(unittest.IsolatedAsyncioTestCase):
 async def asyncSetUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.co=FakeCo(self.tmp.name,epoch(2));self.co.journal.options.update(paired=False,vehicle=True)
  for k in [STOP,OWNER,LOCK,MARK,'sensor.nt_baterie_plan','input_text.auto_rizeni_zurnal','input_text.fve_prodej_zurnal','input_text.nt_baterie_prodej']+['script.'+k for k in SCRIPT_KEYS]+['input_boolean.'+k for k in FLAGS]:self.co.s.pop(k,None)
  self.co.s[ZAPPI]['attributes']['options']=['Stopped','Fast'];self.co.s[CAR]={'state':'30','reported':self.co.t,'attributes':{'unit_of_measurement':'%'}}
  self.co.journal.options['entities']['carsoc']=CAR;self.co.journal.options['entities']['car']=WALL;self.co.journal.options['entities']['plug']=PLUG
  self.co.hass.services=Service(self.co);self.l=Live(self.co,self.co.journal.folder);self.clock=patch('energie_ai_sim.live.time.time',side_effect=lambda:self.co.t);self.clock.start();self.addCleanup(self.clock.stop)
 def setmode(self,*modes,**params):
  cfg=copy.deepcopy(MODES);cfg['enabled']={k:k in modes for k in cfg['enabled']};cfg['parameters'].update(params);self.l.data['mode_config']=clean(cfg)
 async def arm(self,plan=None):
  if plan is not None:
   self.l.preview={'native':True,'mode_config':self.l.mode_config(),'settings':self.l.settings(),'created':self.co.t,'soc':40,'id':'p','plan':plan}
   with patch.object(self.co.journal,'activation_preview',return_value=self.l.preview):await self.l.command({'command':'start'})
  else:await self.l.command({'command':'start'})
 async def tick(self,n=1):
  for _ in range(n):await self.l.tick();self.co.advance()
 async def until(self,phase,limit=120):
  for _ in range(limit):
   await self.tick()
   if self.l.data['phase']==phase:return
  self.fail(f"phase {phase} not reached: {self.l.data['phase']} {self.l.status}")
 async def stop(self):
  await self.l.command({'command':'stop'});await self.until('idle');self.assertFalse(self.l.data['snapshot'])
 async def test_house_run_restore(self):
  self.setmode('house_nt');await self.arm();await self.until('run');self.assertEqual(float(state(self.co.s,LOW)),99);await self.stop();self.assertEqual(float(state(self.co.s,LOW)),25)
 async def test_car_modes(self):
  for mode in ('auto_nt','auto_grid','auto_fve'):
   self.setmode(mode,auto_fve_min=25,auto_fve_hysteresis=5);self.co.s[PLUG]['state']='EV Connected';await self.arm();await self.until('run');self.assertEqual(state(self.co.s,ZAPPI),'Fast');self.assertEqual(float(state(self.co.s,LOW)),25 if mode=='auto_fve' else 99);await self.stop();self.assertEqual(state(self.co.s,ZAPPI),'Stopped');self.assertEqual(float(state(self.co.s,LOW)),25)
 async def test_manual_charge(self):
  self.setmode('manual_charge',charge_from=self.co.t-60,charge_to=self.co.t+3600,charge_target=80);await self.arm();await self.until('run');self.assertTrue(any(state(self.co.s,k)=='Grid' for k in CHARGING));self.co.s[n.BP]['state']='-2000';await self.stop();self.assertTrue(all(state(self.co.s,k)=='Disabled' for k in CHARGING))
 async def test_manual_sale(self):
  self.setmode('manual_sale',sale_low_soc=20,sale_min_soc=20,sale_power=4600);await self.arm();await self.until('run');self.assertGreater(float(state(self.co.s,EXPORT)),20);await self.stop();self.assertEqual(float(state(self.co.s,EXPORT)),20);self.assertEqual(float(state(self.co.s,LOW)),25)
 async def test_ai_reference_charge(self):
  self.setmode('battery_ai');await self.arm(make_plan('charge',self.co.t-60,self.co.t+3600));await self.until('run');self.assertTrue(any(state(self.co.s,k)=='Grid' for k in CHARGING));await self.stop()
 async def test_ai_mode_off_restores_active_charge_without_disabling_car(self):
  self.setmode('battery_ai','auto_fve')
  await self.arm(make_plan('charge',self.co.t-60,self.co.t+3600))
  await self.until('run')
  self.assertTrue(any(state(self.co.s,k)=='Grid' for k in CHARGING))
  original=copy.deepcopy(self.l.data['snapshot'])
  await self.l.command({'command':'set_battery_mode','value':'off'})
  count=len(self.co.hass.services.calls)
  await self.until('idle')
  self.assertFalse(self.l.data['snapshot'])
  self.assertFalse(self.l.mode_config()['enabled']['battery_ai'])
  self.assertTrue(self.l.mode_config()['enabled']['auto_fve'])
  self.assertEqual(self.l.data['mode'],'LIVE')
  self.assertTrue(all(str(state(self.co.s,k))==str(v) or n.number(state(self.co.s,k)) is not None and n.number(state(self.co.s,k))==n.number(v) for k,v in original.items()))
  self.assertFalse(any(e in CHARGING and v=='Grid' for e,v,t in self.co.hass.services.calls[count:]))
 async def test_ai_reference_sale(self):
  self.co.t=epoch(8);self.co.advance(0);self.co.s[n.HDO_START]['state']='16:55';self.co.s[n.HDO_END]['state']='19:55';self.setmode('battery_ai');await self.arm(make_plan('sell',self.co.t-60,self.co.t+3600));await self.until('run');self.assertGreater(float(state(self.co.s,EXPORT)),20);await self.stop()
 async def test_removed_helpers_do_not_block_arm_or_stop_running(self):
  self.setmode('house_nt')
  self.co.s[STOP]={'state':'on','reported':self.co.t}
  self.co.s['script.energie_zapis']={'state':'off','reported':self.co.t}
  self.assertTrue(ownership(self.co.s,self.co.journal.options))
  await self.arm();await self.until('run')
  self.co.s[STOP]['state']='off';await self.tick(4)
  self.assertEqual(self.l.data['mode'],'LIVE')
  await self.stop()
 async def test_mapping_loss_no_write(self):
  self.setmode('house_nt');await self.arm();await self.until('run');count=len(self.co.hass.services.calls)
  self.co.journal.options['device_registers']={LOW:'number.other_low_soc'}
  await self.tick(4);self.assertEqual(self.l.data['mode'],'STOP');self.assertTrue(self.l.data['snapshot']);self.assertEqual(len(self.co.hass.services.calls),count)
 async def test_stop_with_pending_fast(self):
  self.setmode('auto_nt');self.co.s[PLUG]['state']='EV Connected';await self.arm();await self.until('enable');self.co.hass.services.confirm=False;await self.tick();self.assertEqual(self.l.pending['entity'],ZAPPI);self.co.s[ZAPPI]['state']='Fast';self.co.hass.services.confirm=True;await self.l.command({'command':'stop'});await self.tick(2);self.assertEqual(state(self.co.s,ZAPPI),'Stopped');await self.until('idle');self.assertFalse(self.l.data['snapshot'])
 async def test_restart_restores_then_resumes(self):
  self.setmode('house_nt');await self.arm();await self.until('run');self.l=Live(self.co,self.co.journal.folder);self.assertTrue(self.l.restart_pending);await self.until('idle');self.assertEqual(float(state(self.co.s,LOW)),25);await self.until('run');self.assertEqual(self.l.data['mode'],'LIVE');self.assertEqual(float(state(self.co.s,LOW)),99)
 async def test_explicit_native_confirmation(self):
  self.setmode('house_nt');await self.l.command({'command':'preview'})
  self.assertEqual((await self.l.command({'command':'start'}))['mode'],'LIVE')
  self.assertFalse(self.co.hass.services.calls)
 async def test_central_stop_disables_all_and_restores(self):
  self.setmode('house_nt','auto_nt');self.co.s[PLUG]['state']='EV Connected';await self.arm();await self.until('run');await self.l.command({'command':'stop_all_modes'});await self.until('idle');self.assertEqual(self.l.data['mode'],'STOP');self.assertFalse(any(self.l.mode_config()['enabled'].values()));self.assertEqual(state(self.co.s,ZAPPI),'Stopped');self.assertEqual(float(state(self.co.s,LOW)),25)
 async def test_car_grid_conflict_no_fast(self):
  self.setmode('auto_nt','manual_charge',charge_from=self.co.t-60,charge_to=self.co.t+3600);self.co.s[PLUG]['state']='EV Connected';await self.arm();self.co.s[CHARGING[2]]['state']='Grid';self.co.s[n.BP]['state']='-4000';await self.tick(10);self.assertFalse(any(e==ZAPPI and v=='Fast' for e,v,t in self.co.hass.services.calls))
 async def test_switch_modes_in_live(self):
  self.setmode('house_nt');await self.arm();await self.until('run');
  await self.l.command({'command':'set_mode_enabled','key':'auto_nt','value':True});self.assertTrue(self.l.mode_config()['enabled']['auto_nt'])
  await self.l.command({'command':'set_mode_parameter','key':'auto_nt_target','value':90})
  self.assertEqual(self.l.mode_config()['parameters']['auto_nt_target'],90)
  await self.l.command({'command':'settings','settings':{'nabijeni_kw':4}})
  self.assertEqual(self.l.settings()['nabijeni_kw'],4)
  await self.l.command({'command':'set_mode_enabled','key':'house_nt','value':False});await self.until('idle');self.assertEqual(float(state(self.co.s,LOW)),25)
 async def test_stale_hdo_waits_without_global_stop(self):
  self.setmode('house_nt');self.co.s[n.NT]['reported']=self.co.t-181
  await self.arm();await self.l.tick()
  self.assertEqual(self.l.data['mode'],'LIVE');self.assertFalse(self.co.hass.services.calls)
 async def test_mode_settings_validated_atomically(self):
  old=self.l.mode_config();p=dict(old['parameters'],auto_fve_min=95,auto_fve_hysteresis=10)
  with self.assertRaises(ValueError):await self.l.command({'command':'mode_settings','parameters':p})
  self.assertEqual(self.l.mode_config(),old);await self.l.command({'command':'mode_settings','parameters':dict(old['parameters'],auto_fve_min=70,auto_fve_hysteresis=10)});self.assertEqual(self.l.mode_config()['parameters']['auto_fve_min'],70)
  with self.assertRaises(ValueError):await self.l.command({'command':'mode_settings','parameters':{'battery_ai_policy':'ai'}})
  self.assertEqual(self.l.mode_config()['parameters']['battery_ai_policy'],'manual')
 async def test_sim_no_calls(self):
  self.setmode('house_nt','auto_nt');self.co.s[PLUG]['state']='EV Connected';await self.tick(5);self.assertFalse(self.co.hass.services.calls)

class Accounting(unittest.TestCase):
 def test_manual_charge_vt_not_charged_at_nt_price(self):
  from energie_ai_sim.engine import energy_accounts
  t=epoch(8);s,_=fixtures(t);s[n.BP]['state']='-900';s[POWER['grid']]['state']='1700';s['input_number.energie_bilance_cena_vt']={'state':'6','reported':t};s['input_number.nt_baterie_nakup_cena']['state']='3';l={};energy_accounts.update(l,s,t,'charge')
  for v in s.values():v['reported']=t+30
  energy_accounts.update(l,s,t+30,'charge');day=next(iter(l['days'].values()));self.assertAlmostEqual(day['cost'],.05);self.assertAlmostEqual(day['buy_kwh'],1/120)
  s[n.NT]['state']='on'
  for v in s.values():v['reported']=t+60
  energy_accounts.update(l,s,t+60,'charge');self.assertAlmostEqual(day['cost'],.05);self.assertEqual(day['gap_seconds'],30)

class Backup(unittest.TestCase):
 def test_backup_restore_db_model_settings(self):
  with tempfile.TemporaryDirectory() as d:
   j=Journal(d,{});s,o=fixtures(epoch(2));j.options=o;j.tick(copy.deepcopy(s),epoch(2));j.model_path.write_text('{"test":1}');result=maintenance(j,'backup',DEFAULT,MODES);self.assertTrue(pathlib.Path(result['path']).is_file());j.model_path.write_text('{"test":2}');j.tick(copy.deepcopy(s),epoch(2)+30);r=maintenance(j,'restore',DEFAULT,MODES);self.assertEqual(json.loads(j.model_path.read_text())['test'],1);self.assertEqual(r['settings'],DEFAULT);pathlib.Path(r['marker']).unlink();
   with contextlib.closing(sqlite3.connect(j.path)) as c:self.assertEqual(c.execute('SELECT count(*) FROM samples').fetchone()[0],1)
 def test_rollback_after_interrupted_restore(self):
  with tempfile.TemporaryDirectory() as d:
   j=Journal(d,{});j.folder.mkdir();j.model_path.write_text('{"a":1}');maintenance(j,'backup',DEFAULT,MODES);j.model_path.write_text('{"a":2}');maintenance(j,'restore',DEFAULT,MODES);self.assertEqual(json.loads(j.model_path.read_text())['a'],1);recover_interrupted(j);self.assertEqual(json.loads(j.model_path.read_text())['a'],2)
 def test_corrupt_archive_never_overwrites(self):
  with tempfile.TemporaryDirectory() as d:
   j=Journal(d,{});j.folder.mkdir();j.model_path.write_text('{"a":1}');r=maintenance(j,'backup',DEFAULT,MODES);pathlib.Path(r['path']).write_bytes(b'bad');j.model_path.write_text('{"a":2}');
   with self.assertRaises(zipfile.BadZipFile):maintenance(j,'restore',DEFAULT,MODES)
   self.assertEqual(json.loads(j.model_path.read_text())['a'],2)
class Sim(unittest.TestCase):
 def test_all_modes_and_stop(self):
  s,_=fixtures(epoch(2));s[CAR]={'state':'30','reported':epoch(2),'attributes':{}};s[PLUG]['state']='EV Connected';cfg=copy.deepcopy(MODES);cfg=change(cfg,'enabled','auto_nt',True);cfg=change(cfg,'enabled','house_nt',True);cfg['enabled']['battery_ai']=False;c=Coordinator();r=c.evaluate(s,epoch(2),cfg,{}, {},'SIM');self.assertEqual(len(r['decisions']),7);self.assertIn('auto_nt',r['selected']);self.assertIn('house_nt',r['selected']);self.assertTrue(r['commands']);self.assertFalse(c.evaluate(s,epoch(2),cfg,{}, {},'STOP')['commands'])
 def test_conflict_and_no_fake_confirmation(self):
  t=epoch(2);s,_=fixtures(t);s[CAR]={'state':'30','reported':t,'attributes':{}};s[PLUG]['state']='EV Connected';s[CHARGING[2]]['state']='Grid';s[n.BP]['state']='-4000';cfg=change(MODES,'enabled','auto_nt',True);r=Coordinator().evaluate(s,t,cfg,{}, {},'SIM');self.assertNotIn('auto_nt',r['selected']);self.assertFalse(any(c['entity']==ZAPPI and c['value']=='Fast' for c in r['commands']))


class PartialSettings(unittest.IsolatedAsyncioTestCase):
 async def test_partial_api_preserves_other_parameters(self):
  from test_live_110 import FakeCo,epoch
  from energie_ai_sim.live import Live,DEFAULT
  from energie_ai_sim.mode_coordinator import DEFAULT as MODES
  with tempfile.TemporaryDirectory() as d:
   co=FakeCo(d,epoch(2));co.journal.options['paired']=False
   l=Live(co,co.journal.folder)
   await l.command({'command':'settings','settings':{'kapacita':77,'nabijeni_kw':4}})
   await l.command({'command':'settings','settings':{'min_soc':32}})
   self.assertEqual(l.settings()['kapacita'],77);self.assertEqual(l.settings()['nabijeni_kw'],4)
   self.assertEqual(l.settings()['min_soc'],32)
   await l.command({'command':'mode_settings','parameters':{'auto_nt_target':88,'sale_power':2000}})
   await l.command({'command':'mode_settings','parameters':{'auto_grid_target':91}})
   self.assertEqual(l.mode_config()['parameters']['auto_nt_target'],88)
   self.assertEqual(l.mode_config()['parameters']['sale_power'],2000)
   self.assertEqual(l.mode_config()['parameters']['auto_grid_target'],91)
   loaded=Live(co,co.journal.folder)
   self.assertEqual(loaded.settings(),l.settings());self.assertEqual(loaded.mode_config(),l.mode_config())
   with self.assertRaises(ValueError):await l.command({'command':'settings','settings':{'min_soc':101}})
   self.assertEqual(l.settings()['min_soc'],32)
   co.configuration_pending=True
   with self.assertRaises(ValueError):await l.command({'command':'preview'})
   self.assertFalse(co.hass.services.calls)


 async def test_native_setting_notification_and_config_gate(self):
  with tempfile.TemporaryDirectory() as d:
   co=FakeCo(d,epoch(2));co.journal.options['paired']=False
   l=Live(co,co.journal.folder);notified=[]
   co.async_update_listeners=lambda:notified.append(l.mode_config())
   await l.command({'command':'set_mode_enabled','key':'auto_nt','value':True})
   await l.command({'command':'set_mode_enabled','key':'auto_grid','value':True})
   self.assertTrue(notified[-1]['enabled']['auto_grid']);self.assertFalse(notified[-1]['enabled']['auto_nt'])
   old=copy.deepcopy(l.mode_config())
   co.configuration_pending=True
   with self.assertRaises(ValueError):await l.command({'command':'mode_settings','parameters':{'auto_grid_target':90}})
   with self.assertRaises(ValueError):await l.command({'command':'set_parameter','key':'min_soc','value':30})
   self.assertEqual(l.mode_config(),old);self.assertEqual(len(notified),2)
   await l.command({'command':'set_mode_enabled','key':'auto_grid','value':False})
   self.assertFalse(l.mode_config()['enabled']['auto_grid'])
   self.assertFalse(co.hass.services.calls)


class OnlineBackup(unittest.IsolatedAsyncioTestCase):
 async def test_backup_live_does_not_hold_controller_gate_or_change_state(self):
  with tempfile.TemporaryDirectory() as d:
   co=FakeCo(d,epoch(2));l=Live(co,co.journal.folder)
   l.data.update(mode='LIVE',phase='run',snapshot={LOW:'25'},action={'kind':'car','owners':['auto_grid']})
   before=copy.deepcopy(l.data);await l.persist();before=copy.deepcopy(l.data)
   executor=co.hass.async_add_executor_job
   async def probe(fn,*args):
    if fn.__name__=='maintenance':self.assertFalse(l.gate.locked())
    return await executor(fn,*args)
   co.hass.async_add_executor_job=probe
   for cmd in ('data_backup','model_backup'):
    result=await l.command({'command':cmd,'confirm':cmd});self.assertTrue(pathlib.Path(result['maintenance_result']['path']).is_file())
    self.assertEqual(l.data,before);self.assertFalse(co.hass.services.calls)
   for cmd in ('data_restore','model_restore','model_reset'):
    with self.assertRaises(ValueError):await l.command({'command':cmd,'confirm':cmd})
 async def test_stop_remains_available_during_backup(self):
  with tempfile.TemporaryDirectory() as d:
   co=FakeCo(d,epoch(2));l=Live(co,co.journal.folder)
   l.data.update(mode='LIVE',phase='idle');await l.persist()
   started=asyncio.Event();resume=asyncio.Event()
   executor=co.hass.async_add_executor_job
   async def probe(fn,*args):
    if fn.__name__=='maintenance':
     started.set();await resume.wait()
    return await executor(fn,*args)
   co.hass.async_add_executor_job=probe
   task=asyncio.create_task(l.command({'command':'data_backup','confirm':'data_backup'}))
   try:
    await asyncio.wait_for(started.wait(),1)
    await asyncio.wait_for(l.command({'command':'stop'}),1)
    self.assertEqual(l.data['mode'],'STOP')
   finally:
    resume.set();await task
   self.assertEqual(l.data['mode'],'STOP');self.assertFalse(co.hass.services.calls)
 async def test_sim_restore_and_model_reset_without_stop(self):
  with tempfile.TemporaryDirectory() as d:
   co=FakeCo(d,epoch(2));l=Live(co,co.journal.folder);await l.persist()
   co.journal.model_path.write_text('{"value":1}')
   await l.command({'command':'data_backup','confirm':'data_backup'})
   await l.command({'command':'model_backup','confirm':'model_backup'})
   await l.command({'command':'model_reset','confirm':'model_reset'})
   self.assertEqual(json.loads(co.journal.model_path.read_text()),{})
   await l.command({'command':'model_restore','confirm':'model_restore'})
   self.assertEqual(json.loads(co.journal.model_path.read_text()),{'value':1})
   co.journal.model_path.write_text('{"value":2}')
   log=co.journal.folder/'live_events.jsonl';log.write_text('{"event":"keep"}\n')
   await l.command({'command':'data_restore','confirm':'data_restore'})
   self.assertEqual(l.data['mode'],'STOP');self.assertEqual(json.loads(co.journal.model_path.read_text()),{'value':1})
   self.assertIn('"event":"keep"',log.read_text());self.assertFalse(co.hass.services.calls)
   self.assertFalse((co.journal.folder/'restore_pending.json').exists())

class BackupSnapshot(unittest.TestCase):
 def test_compression_releases_journal_lock(self):
  from unittest.mock import patch
  from energie_ai_sim import data_backup
  with tempfile.TemporaryDirectory() as d:
   j=Journal(d,{});j.folder.mkdir();j.model_path.write_text('{"old":1}')
   pack=data_backup.pack_archive
   def probe(folder,tmp,final,sources,meta,evidence):
    self.assertFalse(j.lock.locked())
    with j.lock:j.model_path.write_text('{"new":2}')
    return pack(folder,tmp,final,sources,meta,evidence)
   with patch.object(data_backup,'pack_archive',side_effect=probe):
    result=maintenance(j,'backup',DEFAULT,MODES)
   with zipfile.ZipFile(result['path']) as z:self.assertEqual(json.loads(z.read('learned_model.json')),{'old':1})
   self.assertEqual(json.loads(j.model_path.read_text()),{'new':2})
