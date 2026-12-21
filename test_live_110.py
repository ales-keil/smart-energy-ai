"""Offline native-controller integration tests. No HA or real device writes."""
import sys,types,pathlib,tempfile,unittest,copy,json,datetime as dt,asyncio
from unittest.mock import patch
base=pathlib.Path(__file__).resolve().parent/'custom_components'/'energie_ai_sim'
if 'energie_ai_sim' not in sys.modules:
 m=types.ModuleType('energie_ai_sim');m.__path__=[str(base)];sys.modules[m.__name__]=m
from energie_ai_sim.live import *
from energie_ai_sim.adapter import MAPPED
from energie_ai_sim.compare import REF
from energie_ai_sim.journal import Journal

LOCK='input_boolean.smart_energy_ai_legacy_lock'
MARK='sensor.smart_energy_ai_legacy_interlock'
OWNER='sensor.energie_vlastnik_deye'
SCRIPT_KEYS=['auto_rizeni_jadro','auto_rizeni_puvodni','auto_zappi_poslat','energie_zapis','auto_rizeni_krok','energie_centralni_stop','energie_centralni_povolit']

def interlock(s):return state(s,LOCK)=='on' and state(s,MARK)=='2.6.3-interlock-1'

def legacy_errors(s,t,arming=False):
 errors=[]
 if not interlock(s):errors.append('Chybí potvrzený zámek pro obnovu')
 if state(s,STOP)!='on':errors.append('CENTRÁLNÍ STOP není aktivní')
 if any(state(s,'input_boolean.'+k)!='off' for k in FLAGS):errors.append('Některý původní režim není vypnutý')
 a=n.journal(state(s,'input_text.auto_rizeni_zurnal'));b=n.journal(state(s,'input_text.fve_prodej_zurnal'))
 if a.get('m')!='none' or a.get('p')!='idle' or a.get('n')!='none' or a.get('h') or b.get('p')!='idle' or state(s,'input_text.nt_baterie_prodej')!='{}':errors.append('Původní žurnály nejsou bezpečně ukončeny')
 r=s.get('sensor.nt_baterie_plan',{}).get('attributes',{})
 if r.get('faze')!='idle' or r.get('vlastni_prodej') or state(s,OWNER)!='Volno':errors.append('Původní řadič nepotvrdil obnovu / Volno')
 if arming:
  if any(state(s,'script.'+k)!='off' or n.number(s.get('script.'+k,{}).get('attributes',{}).get('current'),0)!=0 for k in SCRIPT_KEYS):errors.append('Čekám na dokončení skriptů')
 return errors

def safety(s,t,opts):
 e=legacy_errors(s,t)
 if opts.get('hdo_source')=='manual':e.append('Ruční rozvrh HDO není potvrzený LIVE profil')
 # This release deliberately supports only the existing low-voltage Deye profile.
 sel=opts.get('entities',{})
 if not opts.get('paired',True) or sel.get('soc')!=n.SOC or sel.get('nt')!=n.NT or sel.get('duration')!=n.DUR or sel.get('schedule')!=n.HDO_SCHEDULE or sel.get('expiry')!=n.HDO_VALID or sel.get('battery')!=n.BP or sel.get('grid')!=POWER['grid'] or opts.get('invert_grid') or opts.get('invert_battery'):e.append('LIVE vyžaduje ověřený původní profil Deye a živé HDO/odpočet/platnost, baterii a síť')
 if measured(s,POWER['house'],t) is None or s.get(POWER['house'],{}).get('attributes',{}).get('unit_of_measurement')!='W':e.append('Chybí živá spotřeba domu ve W')
 if not fresh(s,n.NT,t,180) or state(s,n.NT) not in ('on','off') or not fresh(s,n.DUR,t,180):e.append('Neaktuální živé HDO')
 if any(measured(s,k,t) is None for k in (n.SOC,n.BP,POWER['grid'])):e.append('Chybí živé měření SOC / baterie / sítě')
 for k in (n.BP,POWER['grid']):
  if s.get(k,{}).get('attributes',{}).get('unit_of_measurement')!='W':e.append('LIVE vyžaduje W: '+k)
 # Preserve priority of the car; no Zappi writes in this release.
 if not fresh(s,WALL,t) or not fresh(s,ZAPPI,t) or not fresh(s,PLUG,t) or not 0<=n.number(state(s,WALL),-1)<=100 or state(s,ZAPPI)!='Stopped' or state(s,PLUG)!='EV Disconnected':e.append('Auto není prokazatelně odpojeno a zastaveno')
 # LIVE is limited to this verified 10-module profile; disappearing sensors fail closed.
 if any(k not in s for k in ALARMS):e.append('Chybí některý z 22 alarmů/poruch Deye (10 modulů + sestava)')
 if any(state(s,k)!='off' or not fresh(s,k,t,300) for k in ALARMS):e.append('Alarm / porucha / neaktuální stav modulu')
 return e


def epoch(h,m=0,s=0):return dt.datetime(2026,12,7,h,m,s,tzinfo=n.TZ).timestamp()
def fixtures(now):
 s={}
 def put(e,v,attrs=None):s[e]={'state':str(v),'attributes':attrs or {},'reported':now}
 put(n.SOC,40,{'unit_of_measurement':'%','BMS Charging Current':51,'BMS Max Charging Current':71,'BMS Voltage':52.1,'BMS Discharging Current':800,'BMS Max Discharging Current':820})
 for e,v in [(n.BP,0),(POWER['grid'],700),(POWER['house'],700),(POWER['pv'],0),(WALL,0)]:put(e,v,{'unit_of_measurement':'W'})
 put(ZAPPI,'Stopped');put(PLUG,'EV Disconnected');put(LOCK,'on');put(MARK,'2.6.3-interlock-1');put(STOP,'on');put(OWNER,'Volno')
 put('input_text.auto_rizeni_zurnal','v1:{"m":"none","p":"idle","n":"none","h":false}');put('input_text.fve_prodej_zurnal','v1:{"p":"idle"}');put('input_text.nt_baterie_prodej','{}');put('sensor.nt_baterie_plan','STOP',{'faze':'idle','vlastni_prodej':False})
 for k in FLAGS:put('input_boolean.'+k,'off')
 for k in SCRIPT_KEYS:put('script.'+k,'off',{'current':0})
 for k in ALARMS:put(k,'off')
 for e in CHARGING:put(e,'Disabled',{'options':['Disabled','Grid','Generator','Both']})
 for i,e in enumerate(TIMES):put(e,f'{1+i*4:02d}:00:00')
 put(GRID_AMPS,120,{'min':0,'max':280,'step':1,'unit_of_measurement':'A'})
 for e in POWERS:put(e,12000,{'min':0,'max':32000,'step':1})
 for e in SOCS:put(e,20,{'min':0,'max':100,'step':1})
 put(TOU,'Week',{'options':['Week','Disabled']});put(GRID,'on');put(SOLAR,'on');put(LOW,25,{'min':0,'max':100,'step':1});put(EXPORT,20,{'min':0,'max':24000,'step':1})
 nt=epoch(1,30)<=now<epoch(6,30);put(n.NT,'on' if nt else 'off');put(n.DUR,max(0,epoch(6,30)-now) if nt else 0,{'unit_of_measurement':'s'});put(n.HDO_START,'01:30' if now<epoch(6,30) else '16:55');put(n.HDO_END,'06:30' if now<epoch(6,30) else '19:55')
 iso=lambda t:dt.datetime.fromtimestamp(t,n.TZ).isoformat();mid=epoch(0)
 schedule=[dict(start=iso(a),end=iso(b),tariff=tar) for a,b,tar in [(mid,epoch(1,30),'VT'),(epoch(1,30),epoch(6,30),'NT'),(epoch(6,30),epoch(16,55),'VT'),(epoch(16,55),epoch(19,55),'NT'),(epoch(19,55),mid+86400,'VT'),(mid+86400,mid+172800,'VT')]]
 put(n.HDO_VALID,iso(mid+172800));put(n.HDO_SCHEDULE,'ok',{'schedule':schedule});prices={iso(q):16500 if epoch(8)<=q<epoch(9) else 6000 for q in range(int(mid),int(mid+86400),900)};put(PRICE,16500 if epoch(8)<=now<epoch(9) else 6000,dict(prices,unit_of_measurement='Kč/MWh'))
 for k,v in DEFAULT.items():put(('input_number' if k in NUM else 'input_select' if k in SELECT else 'input_boolean')+'.nt_baterie_'+k,('on' if v else 'off') if k in BOOL else v)
 opts={'paired':True,'wallbox':True,'modules':True,'entities':{k:e for k,e in MAPPED.items() if e in s}}
 return s,opts

def make_plan(mode,start,end):
 return dict(windows=[dict(start=start,end=end,mode=mode,power=2 if mode=='charge' else 4.6,end_soc=65 if mode=='charge' else 30,avg=16.5)],sale_floor=30,created=start-300,horizon_end=end,economics={'strategy':policy.OPT},approved_prices={})

class FakeServices:
 def __init__(self,co):self.co=co;self.calls=[];self.confirm=True
 async def async_call(self,domain,service,data,blocking):
  e=data['entity_id'];v=data.get('value',data.get('option',data.get('time','on' if service=='turn_on' else 'off')))
  assert e in CONTROLS
  self.calls.append((e,v,self.co.t))
  if self.confirm:self.co.s[e]['state']=str(v);self.co.s[e]['reported']=self.co.t
class FakeHass:
 def __init__(self,co):self.services=FakeServices(co)
 async def async_add_executor_job(self,f,*args):return f(*args)
 def async_create_task(self,c):return asyncio.create_task(c)
class FakeCo:
 def __init__(self,folder,t):
  self.t=t;self.s,opts=fixtures(t);self.hass=FakeHass(self);self.journal=Journal(folder,opts)
 def collect(self,extra=False):return copy.deepcopy(self.s)
 def advance(self,seconds=5):
  self.t+=seconds
  for r in self.s.values():r['reported']=self.t
  nt=epoch(1,30)<=self.t<epoch(6,30);self.s[n.NT]['state']='on' if nt else 'off';self.s[n.DUR]['state']=str(max(0,epoch(6,30)-self.t) if nt else 0)
def native_fixture(co):
 # Keep real register values, but remove competing controllers and mapped
 # historical virtual state. This is the native production fixture.
 co.journal.options=dict(co.journal.options,paired=False)
 for k in [STOP,OWNER,LOCK,MARK,REF,'input_text.auto_rizeni_zurnal','input_text.fve_prodej_zurnal','input_text.nt_baterie_prodej']+['script.'+name for name in SCRIPT_KEYS]+['input_boolean.'+name for name in FLAGS]:
  co.s.pop(k,None)
 from energie_ai_sim.automation_modes.common import CAR
 co.s[ZAPPI]['attributes']['options']=['Stopped','Fast']
 co.s[CAR]={'state':'30','reported':co.t,'attributes':{'unit_of_measurement':'%'}}
 co.journal.options['entities']['carsoc']=CAR
 co.journal.options['entities']['car']=WALL
 co.journal.options['entities']['plug']=PLUG
 return co

class Pure(unittest.TestCase):
 def test_valid_plan(self):
  t=epoch(2);p=make_plan('charge',t,t+3600);self.assertTrue(valid_plan(p,t));p['windows'].append(copy.deepcopy(p['windows'][0]));self.assertFalse(valid_plan(p,t))
 def test_gate_off(self):
  t=epoch(2);s,o=fixtures(t);s[LOCK]['state']='off';self.assertTrue(safety(s,t,o))
 def test_missing_alarm(self):
  t=epoch(2);s,o=fixtures(t);del s[ALARMS[0]];self.assertTrue(safety(s,t,o))
 def test_alarm_active(self):
  t=epoch(2);s,o=fixtures(t);s[ALARMS[0]]['state']='on';self.assertTrue(safety(s,t,o))
 def test_car_connected(self):
  t=epoch(2);s,o=fixtures(t);s[PLUG]['state']='EV Connected';self.assertTrue(safety(s,t,o))
 def test_legacy_not_idle(self):
  t=epoch(2);s,o=fixtures(t);s['script.energie_zapis']['state']='on';self.assertTrue(legacy_errors(s,t,True))
 def test_missing_live_tariff(self):
  t=epoch(2);s,o=fixtures(t);del o['entities']['nt'];self.assertTrue(safety(s,t,o))
 def test_bms_zero(self):
  t=epoch(2);s,o=fixtures(t);s[n.SOC]['attributes']['BMS Charging Current']=0;p=make_plan('charge',t,t+3600);self.assertIsNone(action_for(p,own_states(s,t,o,DEFAULT),s,t,DEFAULT)[0])
 def test_charge_window_timer(self):
  t=epoch(2);s,o=fixtures(t);p=make_plan('charge',t,t+3600);a,_=action_for(p,own_states(s,t,o,DEFAULT),s,t,DEFAULT);self.assertIsNotNone(a);self.assertEqual(a['kw'],2);self.assertTrue(any(v=='Grid' for v in a['values'].values()));self.assertLessEqual(a['end'],p['windows'][0]['end']);self.assertTrue(all(control_ok(s,k,v,t) for k,v in a['values'].items()))
 def test_baseline_requires_disabled(self):
  t=epoch(2);s,o=fixtures(t);s[CHARGING[0]]['state']='Grid';self.assertTrue(baseline(s,t))
 def test_settings_isolated(self):
  t=epoch(2);s,o=fixtures(t);before=copy.deepcopy(s);out=own_states(s,t,o,dict(DEFAULT,min_soc=35));self.assertEqual(s,before);self.assertEqual(state(out,STOP),'off');self.assertEqual(state(out,'input_number.nt_baterie_min_soc'),'35');self.assertEqual(state(s,STOP),'on')
 def test_legacy_patch(self):
  import yaml
  root=base.parents[1];b=yaml.safe_load((root/'legacy_2_6_3/config/packages/automatizace_fve.yaml').read_text());
  for k in SCRIPT_KEYS:
   if k=='energie_centralni_stop':continue
   self.assertEqual(b['script'][k]['sequence'][0],{'condition':'state','entity_id':LOCK,'state':'off'})
  self.assertIn('smart_energy_ai_legacy_lock',b['input_boolean'])
 def test_stale_control(self):
  t=epoch(2);s,o=fixtures(t);s[EXPORT]['reported']=t-301;self.assertFalse(control_ok(s,EXPORT,20,t))
 def test_sim_own_model(self):
  with tempfile.TemporaryDirectory() as f:
   t=epoch(2);s,o=fixtures(t);j=Journal(f,o);j.runtime_mode='LIVE';j.tick(copy.deepcopy(s),t);self.assertTrue(j.model_path.exists());self.assertFalse((pathlib.Path(f)/'energie').exists());self.assertEqual(j.runtime_mode,'LIVE')

class Controller(unittest.IsolatedAsyncioTestCase):
 async def asyncSetUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.co=native_fixture(FakeCo(self.tmp.name,epoch(1,30,1)));self.l=Live(self.co,pathlib.Path(self.tmp.name)/'energie_ai_sim_data');self.orig=copy.deepcopy(self.co.s)
  self.clock=patch('energie_ai_sim.live.time.time',side_effect=lambda:self.co.t);self.clock.start();self.addCleanup(self.clock.stop)
 async def tick(self,n=1):
  for _ in range(n):await self.l.tick();self.co.advance()
 def arm_direct(self,mode='charge',start=None,end=None):
  # Bypass HTTP arming only to isolate the state machine under test.
  self.l.data.update(mode='LIVE',native=True,settings=dict(DEFAULT),plan=make_plan(mode,start or epoch(1,30),end or epoch(6,28)),phase='idle')
 async def run_until(self,phase,limit=80):
  for _ in range(limit):
   await self.tick()
   if self.l.data['phase']==phase:return
  self.fail(f'Phase {phase} not reached: {self.l.data["phase"]} {self.l.status}')
 async def test_idle_without_start_no_write(self):
  await self.tick(3);self.assertFalse(self.co.hass.services.calls)
 async def test_unarmed_stop_no_write(self):
  await self.l.command({'command':'stop'});await self.tick(3);self.assertFalse(self.co.hass.services.calls)
 async def test_arm_requires_confirmation(self):
  with self.assertRaises(ValueError):await self.l.command({'command':'arm'})
 async def test_arm_rejects_unlocked_legacy(self):
  self.l.preview={'id':'p','created':self.co.t,'soc':40,'settings':dict(DEFAULT),'plan':make_plan('charge',epoch(1,30),epoch(6,28))};self.co.s[STOP]={'state':'off','reported':self.co.t}
  with self.assertRaises(ValueError):await self.l.command({'command':'arm','confirm':'OSTRY PROVOZ','id':'p'})
  self.assertFalse(self.co.hass.services.calls)
 async def test_retired_arm_rejected(self):
  self.l.preview={'id':'p','created':self.co.t,'soc':40,'settings':dict(DEFAULT),'plan':make_plan('charge',epoch(1,30),epoch(6,28))}
  with self.assertRaises(ValueError):await self.l.command({'command':'arm','id':'p'})
 async def test_hdo_lag_preserves_plan(self):
  self.arm_direct();p=copy.deepcopy(self.l.data['plan']);self.co.s[n.NT]['state']='off';self.co.s[n.DUR]['state']='0'
  await self.l.tick();self.assertEqual(self.l.data['plan'],p);self.assertFalse(self.l.data['snapshot']);self.assertFalse(self.co.hass.services.calls)
  self.co.advance(30);await self.run_until('run');self.assertEqual(self.l.data['plan'],p);self.assertTrue(self.co.hass.services.calls)
 async def test_snapshot_before_write_and_stop_restore(self):
  self.arm_direct();await self.tick();self.assertTrue(self.l.path.exists());self.assertTrue(json.loads(self.l.path.read_text())['snapshot']);self.assertFalse(self.co.hass.services.calls)
  await self.run_until('run');self.assertTrue(any(e in CHARGING and v=='Grid' for e,v,_ in self.co.hass.services.calls))
  snap=copy.deepcopy(self.l.data['snapshot']);await self.l.command({'command':'stop'});await self.run_until('idle');self.assertFalse(self.l.data['snapshot']);self.assertEqual(self.l.data['mode'],'STOP');self.assertTrue(all(equal(state(self.co.s,e),v) for e,v in snap.items()))
 async def test_restart_recovery(self):
  self.arm_direct();await self.run_until('run');snap=copy.deepcopy(self.l.data['snapshot']);self.l=Live(self.co,self.l.folder);self.assertEqual(self.l.data['mode'],'STOP');await self.run_until('idle');self.assertTrue(all(equal(state(self.co.s,e),v) for e,v in snap.items()))
 async def test_mapping_loss_no_further_writes(self):
  self.arm_direct();await self.run_until('run');before=len(self.co.hass.services.calls);self.co.journal.options['device_registers']={GRID:'switch.changed_grid'};await self.tick(3);self.assertEqual(len(self.co.hass.services.calls),before);self.assertEqual(self.l.data['mode'],'STOP');self.assertTrue(self.l.data['snapshot'])
 async def test_alarm_triggers_restore(self):
  self.arm_direct();await self.run_until('run');self.co.s[ALARMS[0]]['state']='on';await self.run_until('idle');self.assertEqual(self.l.data['mode'],'LIVE');self.assertFalse(self.l.data['snapshot'])
 async def test_sale_and_restore(self):
  self.co.t=epoch(8,15);self.co.s,self.co.journal.options=fixtures(self.co.t);native_fixture(self.co);self.co.s[n.SOC]['state']='50';self.arm_direct('sell',epoch(8,15),epoch(8,45));await self.run_until('run');self.assertEqual(state(self.co.s,EXPORT),'4600.0');self.co.s[n.SOC]['state']='30';await self.run_until('idle');self.assertEqual(float(state(self.co.s,EXPORT)),20);self.assertEqual(float(state(self.co.s,LOW)),25)
 async def test_no_sale_risk_ack(self):
  self.co.t=epoch(8,15);self.co.s,self.co.journal.options=fixtures(self.co.t);self.l.preview={'id':'p','created':self.co.t,'soc':40,'settings':dict(DEFAULT),'plan':make_plan('sell',self.co.t,self.co.t+1800)}
  with self.assertRaises(ValueError):await self.l.command({'command':'start'})
 async def test_no_unconfirmed_second_command(self):
  self.arm_direct();await self.tick();self.co.hass.services.confirm=False;await self.tick(5);self.assertEqual(len(self.co.hass.services.calls),1);self.assertTrue(self.l.pending)
 async def test_corrupt_state_preserved(self):
  self.l.folder.mkdir(parents=True,exist_ok=True);self.l.path.write_text('{');self.l=Live(self.co,self.l.folder);self.assertTrue(self.l.corrupt);await self.tick(2);self.assertFalse(self.co.hass.services.calls);self.assertEqual(self.l.path.read_text(),'{')

if __name__=='__main__':unittest.main()


class SelfCheckGate(unittest.IsolatedAsyncioTestCase):
 async def test_blocks_activation_and_stops_without_new_device_commands(self):
  with tempfile.TemporaryDirectory() as d:
   co=FakeCo(d,epoch(2));l=Live(co,co.journal.folder)
   co.production_blockers=lambda:['SQLite: test fault']
   with self.assertRaisesRegex(ValueError,'Self-check'):
    await l.command({'command':'preview'})
   l.data.update(mode='LIVE',phase='run',snapshot={LOW:'25'})
   await l.tick()
   self.assertEqual(l.data['mode'],'STOP');self.assertEqual(l.data['phase'],'restore')
   self.assertEqual(l.data['snapshot'],{LOW:'25'});self.assertFalse(co.hass.services.calls)
   called=[]
   async def restore(raw):called.append(True)
   l.restore=restore
   await l.tick()
   self.assertEqual(called,[True]) # recovery remains available while health is blocked


class FinalAudit(unittest.IsolatedAsyncioTestCase):
 async def test_orphan_pending_preserves_original_journal(self):
  with tempfile.TemporaryDirectory() as d:
   co=FakeCo(d,epoch(2));l=Live(co,co.journal.folder);l.folder.mkdir()
   record={'mode':'SIM','phase':'idle','snapshot':{},'pending':{'entity':EXPORT,'value':5000,'at':co.t}}
   l.path.write_text(json.dumps(record));original=l.path.read_bytes()
   l=Live(co,co.journal.folder)
   self.assertTrue(l.corrupt);self.assertEqual(l.data['mode'],'STOP')
   await l.tick();self.assertEqual(l.path.read_bytes(),original);self.assertFalse(co.hass.services.calls)
   with self.assertRaises(ValueError):await l.command({'command':'ack_error'})
 async def test_audit_failure_blocks_new_write_not_restore(self):
  with tempfile.TemporaryDirectory() as d:
   co=native_fixture(FakeCo(d,epoch(2)));l=Live(co,co.journal.folder)
   l.data.update(mode='LIVE',native=True,phase='prepare',snapshot={EXPORT:'20'},action={'mode':'native','kind':'sell','owners':['manual_sale'],'values':{EXPORT:4600}})
   with patch('energie_ai_sim.live.time.time',return_value=co.t),patch('energie_ai_sim.live.append_log',side_effect=OSError('disk error')):
    with self.assertRaises(ValueError):await l.send(l.raw(),EXPORT,4600)
    self.assertFalse(co.hass.services.calls);self.assertEqual(l.data['mode'],'STOP')
    l.pending=None;co.s[EXPORT]['state']='5000';await l.send(l.raw(),EXPORT,20,True)
    self.assertEqual(co.hass.services.calls[-1][:2],(EXPORT,20.0))
