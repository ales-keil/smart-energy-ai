"""Stage 3 regressions: no real HA calls, reference behavior and native recovery."""
import copy, unittest
import test_native_120 as fixture
from test_live_110 import epoch, fixtures, make_plan
from energie_ai_sim.live import Live, DEFAULT, n, LOW, ZAPPI, PLUG, CHARGING, POWERS, EXPORT, state
from energie_ai_sim.mode_coordinator import DEFAULT as MODES
from energie_ai_sim.automation_modes import car, house, sale
from energie_ai_sim.automation_modes.common import CAR
from energie_ai_sim.native_runtime import desired, restrictive_change, stopped, car_flow, car_start_safe
from energie_ai_sim.live import WALL

class Decisions(unittest.TestCase):
 def test_nt_hysteresis_and_reconnect(self):
  t=epoch(2);s,_=fixtures(t);cfg=copy.deepcopy(MODES);cfg['enabled']['auto_nt']=True;mem={}
  def evaluate(soc,plug,ts,remaining=60):
   s[CAR]={'state':str(soc),'reported':ts};s[PLUG]={'state':plug,'reported':ts}
   return car.evaluate('auto_nt',s,ts,dict(valid=True,conflict=False,live_fresh=True,nt=True,remaining=remaining),cfg,mem).requested
  self.assertFalse(evaluate(80,'EV Connected',t));self.assertFalse(evaluate(76,'EV Connected',t+5));self.assertFalse(evaluate(75,'EV Connected',t+10,19));self.assertTrue(evaluate(75,'EV Connected',t+15,20))
  self.assertFalse(evaluate(80,'EV Connected',t+20));self.assertFalse(evaluate(77,'EV Disconnected',t+25));self.assertFalse(evaluate(77,'EV Disconnected',t+85));self.assertTrue(evaluate(77,'EV Connected',t+90))
 def test_fve_hysteresis(self):
  t=epoch(2);s,_=fixtures(t);cfg=copy.deepcopy(MODES);cfg['enabled']['auto_fve']=True;s[CAR]={'state':'30','reported':t};s[PLUG]['state']='EV Connected';s[n.SOC]['state']='55'
  self.assertFalse(car.evaluate('auto_fve',s,t,{},cfg,{}).requested);self.assertTrue(car.evaluate('auto_fve',s,t,{},cfg,{'previous_car':'auto_fve'}).requested)
  s[n.SOC]['state']='50';self.assertFalse(car.evaluate('auto_fve',s,t,{},cfg,{'previous_car':'auto_fve'}).requested)
 def test_house_five_minute_margin(self):
  t=epoch(2);s,_=fixtures(t);cfg=copy.deepcopy(MODES);cfg['enabled']['house_nt']=True;h=dict(valid=True,conflict=False,live_fresh=True,nt=True,remaining=5)
  self.assertFalse(house.evaluate(s,t,h,cfg,{}).requested);h['remaining']=5.01;self.assertEqual(house.evaluate(s,t,h,cfg,{}).commands,{LOW:99})
 def test_restrictive_setpoint_changes(self):
  old={'kind':'charge','values':{POWERS[0]:3000},'target':80};new=copy.deepcopy(old);new['target']=70;self.assertTrue(restrictive_change(old,new));new=copy.deepcopy(old);new['values'][POWERS[0]]=2000;self.assertTrue(restrictive_change(old,new));new=copy.deepcopy(old);new['target']=90;self.assertFalse(restrictive_change(old,new))
  old={'kind':'sell','values':{LOW:20,EXPORT:4000}};new=copy.deepcopy(old);new['values'][LOW]=25;self.assertTrue(restrictive_change(old,new))

class Recovery(unittest.IsolatedAsyncioTestCase):
 asyncSetUp=fixture.Native.asyncSetUp
 setmode=fixture.Native.setmode;arm=fixture.Native.arm;tick=fixture.Native.tick;until=fixture.Native.until;stop=fixture.Native.stop
 async def test_cancel_pending_fast_even_when_readback_stopped(self):
  self.setmode('auto_nt');self.co.s[PLUG]['state']='EV Connected';await self.arm();await self.until('enable');self.co.hass.services.confirm=False;await self.tick();self.assertEqual(self.l.pending['entity'],ZAPPI);self.assertEqual(state(self.co.s,ZAPPI),'Stopped')
  self.co.hass.services.confirm=True;await self.l.command({'command':'stop'});await self.tick();self.assertTrue(any(e==ZAPPI and v=='Stopped' for e,v,t in self.co.hass.services.calls));self.assertIn(ZAPPI,self.l.data['native_cancelled_writes']);self.l=Live(self.co,self.co.journal.folder);await self.until('idle');self.assertFalse(self.l.data['snapshot']);self.assertNotIn('native_cancelled_writes',self.l.data)
 async def test_sale_timer_not_started_when_baseline_invalid(self):
  self.setmode('manual_sale',sale_duration_limit=True,sale_minutes=1);await self.arm();self.co.s[EXPORT]['state']='4601';await self.tick(3);self.assertFalse(self.l.data['snapshot']);self.assertNotIn('sale_started',self.l.data.get('native_memory',{}));self.assertFalse(self.co.hass.services.calls)
 async def test_house_and_car_exclusive_sale_priority(self):
  self.setmode('house_nt','auto_grid','manual_sale');self.co.s[PLUG]['state']='EV Connected';await self.arm();await self.until('run');self.assertEqual(self.l.data['action']['owners'],['manual_sale']);self.assertFalse(any(e==ZAPPI and v=='Fast' for e,v,t in self.co.hass.services.calls));await self.stop()
 async def test_alarm_while_car_running(self):
  from energie_ai_sim.live import ALARMS
  self.setmode('auto_grid');self.co.s[PLUG]['state']='EV Connected';await self.arm();await self.until('run');self.co.s[ALARMS[0]]['state']='on';await self.until('idle');self.assertEqual(self.l.data['mode'],'LIVE');self.assertEqual(state(self.co.s,ZAPPI),'Stopped');self.assertEqual(float(state(self.co.s,LOW)),25)
 async def test_ai_car_overlap(self):
  self.setmode('battery_ai','auto_nt');self.co.s[PLUG]['state']='EV Connected';await self.arm(make_plan('charge',self.co.t-60,self.co.t+3600))
  for _ in range(120):
   await self.tick()
   if any(state(self.co.s,k)=='Grid' for k in CHARGING):self.co.s[n.BP]['state']='-1900'
   if self.l.data['phase']=='run':break
  self.assertEqual(self.l.data['phase'],'run',self.l.status);self.assertEqual(self.l.data['action']['kind'],'charge_car');await self.stop()
 async def test_car_stop_keeps_house_low_soc(self):
  self.setmode('auto_grid','house_nt');self.co.s[PLUG]['state']='EV Connected';await self.arm();await self.until('run');self.assertEqual(float(state(self.co.s,LOW)),99)
  await self.l.command({'command':'stop_car_modes'})
  for _ in range(100):
   await self.tick()
   if self.l.data.get('action',{}).get('kind')=='house':break
  self.assertEqual(self.l.data['action']['kind'],'house');self.assertEqual(self.l.data['snapshot'],{LOW:'25'});self.assertEqual(float(state(self.co.s,LOW)),99);self.assertFalse(any(e==LOW and float(v)==25 for e,v,t in self.co.hass.services.calls));await self.stop()
 async def test_house_off_does_not_stop_grid(self):
  self.setmode('auto_grid','house_nt');self.co.s[PLUG]['state']='EV Connected';await self.arm()
  # First running action is now the independent household reserve, not FAST.
  await self.until('run');self.assertEqual(self.l.data['action']['kind'],'house')
  self.assertEqual(self.l.data['snapshot'],{LOW:'25'})
  for _ in range(120):
   await self.tick()
   if self.l.data['phase']=='run' and self.l.data.get('action',{}).get('kind')=='car':break
  self.assertEqual(self.l.data['action']['kind'],'car');self.assertEqual(self.l.data['phase'],'run')
  self.assertEqual(state(self.co.s,ZAPPI),'Fast');self.assertEqual(self.l.data['snapshot'][LOW],'25')
  self.assertFalse(any(e==LOW and float(v)==25 for e,v,t in self.co.hass.services.calls))
  await self.l.command({'command':'set_mode_enabled','key':'house_nt','value':False});await self.tick(2)
  self.assertEqual(self.l.data['phase'],'run');self.assertEqual(self.l.data['action']['owners'],['auto_grid']);self.assertEqual(state(self.co.s,ZAPPI),'Fast');self.assertEqual(float(state(self.co.s,LOW)),99);await self.stop()


class CarSafety(unittest.TestCase):
 def test_nt_deadline_uses_earliest_confirmed_end(self):
  t=epoch(2);h=dict(valid=True,conflict=False,live_fresh=True,nt=True,remaining=10,current_end=t+600,windows=[{'start':t,'end':t+360}])
  self.assertEqual(car.nt_deadline(h,t,5),t+60)
  h['windows'][0]['end']=t+300;self.assertIsNone(car.nt_deadline(h,t,5))
 def test_unknown_plug_is_not_physical_stop(self):
  t=epoch(2);s,_=fixtures(t);s[PLUG]['state']='unknown';self.assertFalse(stopped(s,t))
  s[PLUG]['state']='EV Disconnected';self.assertTrue(stopped(s,t))
  s[WALL]['state']='1200';s[ZAPPI]['state']='Fast';s[PLUG]['state']='Charging'
  self.assertFalse(car_flow(s,t,t));self.assertTrue(car_flow(s,t,t-1))
 def test_new_fast_requires_fresh_battery_observation_and_same_mode(self):
  t=epoch(2);s,_=fixtures(t);mem={'car_safe_mode':'auto_nt','car_safe_since':t-35,'car_safe_report':t-35,'last_safe_check':t}
  self.assertTrue(car_start_safe(s,t,mem,'auto_nt'));self.assertFalse(car_start_safe(s,t,mem,'auto_grid'))
  s[n.BP]['reported']=t-100;self.assertFalse(car_start_safe(s,t,mem,'auto_nt'))
 def test_new_fast_report_must_be_after_start_of_observation(self):
  t=epoch(2);s,_=fixtures(t)
  mem={'car_safe_mode':'auto_nt','car_safe_since':t-35,'car_safe_report':t-70,'last_safe_check':t}
  s[n.BP]['reported']=t-50
  self.assertFalse(car_start_safe(s,t,mem,'auto_nt'))
  s[n.BP]['reported']=t-1
  self.assertTrue(car_start_safe(s,t,mem,'auto_nt'))

 def test_nt_disconnect_requires_new_observation(self):
  t=epoch(2);s,_=fixtures(t);cfg=copy.deepcopy(MODES);cfg['enabled']['auto_nt']=True;mem={'auto_nt_target_reached':True}
  h=dict(valid=True,conflict=False,live_fresh=True,nt=True,remaining=60)
  s[CAR]={'state':'77','reported':t};s[PLUG]['state']='EV Disconnected'
  car.evaluate('auto_nt',s,t,h,cfg,mem);car.evaluate('auto_nt',s,t+65,h,cfg,mem)
  self.assertTrue(mem['auto_nt_target_reached'])
  s[PLUG]['reported']=t+66;car.evaluate('auto_nt',s,t+66,h,cfg,mem);self.assertNotIn('auto_nt_target_reached',mem)

class CarRuntime(unittest.IsolatedAsyncioTestCase):
 asyncSetUp=fixture.Native.asyncSetUp
 setmode=fixture.Native.setmode;arm=fixture.Native.arm;tick=fixture.Native.tick;until=fixture.Native.until;stop=fixture.Native.stop
 async def test_confirmed_fast_without_flow_waits_like_reference(self):
  self.setmode('auto_grid');self.co.s[PLUG]['state']='EV Connected';await self.arm();await self.until('run')
  self.assertEqual(state(self.co.s,ZAPPI),'Fast');self.assertEqual(float(state(self.co.s,LOW)),99)
  await self.tick(62);self.assertEqual(self.l.data['mode'],'LIVE');self.assertEqual(self.l.data['phase'],'run')
  self.assertEqual(state(self.co.s,ZAPPI),'Fast');await self.stop()
 async def test_target_stop_waits_for_physical_confirmation(self):
  self.setmode('auto_nt');self.co.s[PLUG]['state']='EV Connected';await self.arm();await self.until('run')
  self.co.s[WALL]['state']='3000';self.co.s[PLUG]['state']='Charging';await self.tick(2)
  self.assertTrue(self.l.data.get('car_flow_confirmed'))
  self.co.s[CAR]['state']='80';await self.until('restore')
  await self.tick(5);self.assertEqual(state(self.co.s,ZAPPI),'Stopped');self.assertEqual(float(state(self.co.s,LOW)),99)
  self.assertIsNone(self.l.pending)
  self.assertIn('3000 W',self.l.status)
  self.co.s[WALL]['state']='0';self.co.s[PLUG]['state']='unknown';await self.tick(40)
  self.assertEqual(float(state(self.co.s,LOW)),99);self.assertTrue(self.l.data['snapshot'])
  self.co.s[PLUG]['state']='EV Connected';await self.until('idle')
  self.assertEqual(float(state(self.co.s,LOW)),25);self.assertFalse(self.l.data['snapshot'])

 async def test_stop_gap_needs_fresh_observations_not_another_timer(self):
  self.setmode('auto_grid');self.co.s[PLUG]['state']='EV Connected';await self.arm();await self.until('run')
  await self.l.command({'command':'stop'});await self.tick()
  self.assertEqual(state(self.co.s,ZAPPI),'Stopped')
  first=self.co.t
  self.co.advance(200)
  for key in (WALL,PLUG,ZAPPI):self.co.s[key]['reported']=first
  await self.tick()
  self.assertEqual(float(state(self.co.s,LOW)),99)
  await self.until('idle',limit=4)
  self.assertEqual(float(state(self.co.s,LOW)),25)
  self.assertEqual(len([v for e,v,t in self.co.hass.services.calls if e==ZAPPI and v=='Stopped']),1)

 async def test_restart_with_legacy_stop_wait_resumes_without_another_command(self):
  self.setmode('auto_grid');self.co.s[PLUG]['state']='EV Connected';await self.arm();await self.until('run')
  await self.l.command({'command':'stop'})
  self.co.s[ZAPPI]['state']='Stopped'
  self.l.data.update(native_stop_since=self.co.t-45,native_stop_report=self.co.t)
  await self.l.persist()
  self.l=Live(self.co,self.co.journal.folder)
  await self.until('idle',limit=4)
  self.assertFalse(any(e==ZAPPI and v=='Stopped' for e,v,t in self.co.hass.services.calls))
  self.assertEqual(float(state(self.co.s,LOW)),25)
  self.assertFalse(self.l.data['snapshot'])

 async def test_stopped_with_unknown_plug_does_not_issue_stop(self):
  self.setmode('auto_grid');self.co.s[PLUG]['state']='EV Connected';await self.arm();await self.until('run')
  await self.l.command({'command':'stop'})
  self.co.s[ZAPPI]['state']='Stopped';self.co.s[PLUG]['state']='unknown'
  await self.tick(42)
  self.assertIn('zásuvka',self.l.status)
  self.assertFalse(any(e==ZAPPI and v=='Stopped' for e,v,t in self.co.hass.services.calls))
  self.assertEqual(float(state(self.co.s,LOW)),99)
  self.co.s[PLUG]['state']='EV Disconnected'
  await self.until('idle',limit=4)

 async def test_already_stopped_no_command_or_second_timeout(self):
  self.setmode('auto_nt');self.co.s[PLUG]['state']='EV Connected';await self.arm();await self.until('run')
  self.co.s[ZAPPI]['state']='Stopped';self.co.s[WALL]['state']='0'
  self.co.s[CAR]['state']='80'
  await self.until('restore')
  await self.until('idle',limit=4)
  self.assertFalse(any(e==ZAPPI and v=='Stopped' for e,v,t in self.co.hass.services.calls))
  self.assertEqual(float(state(self.co.s,LOW)),25)

 async def test_stopped_with_uncertain_telemetry_holds_low_without_duplicate_stop(self):
  self.setmode('auto_grid');self.co.s[PLUG]['state']='EV Connected';await self.arm();await self.until('run')
  await self.l.command({'command':'stop'})
  self.co.s[WALL]['state']='3500';self.co.s[PLUG]['state']='Charging'
  await self.tick(42)
  self.assertIsNone(self.l.pending)
  self.assertIn('3500 W',self.l.status)
  self.co.s[WALL]['state']='0';self.co.s[PLUG]['state']='unknown'
  await self.tick(42)
  self.assertEqual(float(state(self.co.s,LOW)),99)
  self.assertEqual(len([v for e,v,t in self.co.hass.services.calls if e==ZAPPI and v=='Stopped']),1)
  self.co.s[PLUG]['state']='EV Connected'
  await self.until('idle',limit=4)
  self.assertEqual(float(state(self.co.s,LOW)),25)

 async def test_other_settings_during_zappi_recovery(self):
  self.setmode('auto_nt');self.co.s[PLUG]['state']='EV Connected';await self.arm();await self.until('run')
  await self.l.command(dict(command='stop_car_modes'))
  await self.until('restore')
  await self.tick()
  pending=dict(self.l.pending)
  await self.l.command(dict(command='mode_settings',parameters={'charge_target':86}))
  await self.l.command(dict(command='set_parameter',key='nabijeni_kw',value=5))
  self.assertEqual(self.l.mode_config()['parameters']['charge_target'],86)
  self.assertEqual(self.l.settings()['nabijeni_kw'],5)
  with self.assertRaisesRegex(ValueError,'Auto NT'):
   await self.l.command(dict(command='mode_settings',parameters={'auto_nt_target':88}))
  self.assertEqual(self.l.pending,pending)
  await self.until('idle',limit=5)
  self.assertEqual(self.l.data['mode'],'LIVE')

 async def test_stopped_ack_at_five_kw_is_not_a_physical_release(self):
  from energie_ai_sim.native_runtime import stop_acknowledged,stopped
  self.co.s[ZAPPI]['state']='Stopped'
  for watts,ack,release in [(0,True,True),(100,True,True),(101,True,False),(5000,True,False),(5001,False,False)]:
   self.co.s[WALL]['state']=str(watts)
   self.assertEqual(stop_acknowledged(self.co.s,self.co.t,self.co.t-1),ack)
   self.assertEqual(stopped(self.co.s,self.co.t),release)

 async def test_stop_requires_new_power_but_not_new_plug_event(self):
  self.setmode('auto_nt');self.co.s[PLUG]['state']='EV Connected';await self.arm();await self.until('run')
  await self.l.command({'command':'stop'})
  at=self.co.t;await self.tick()
  self.co.s[WALL]['reported']=at-1
  await self.tick()
  self.assertEqual(float(state(self.co.s,LOW)),99)
  self.assertTrue(self.l.pending)
  self.co.s[PLUG]['reported']=at-1
  await self.tick()
  self.assertEqual(float(state(self.co.s,LOW)),25)
  await self.until('idle',limit=2)

class Safety09(unittest.IsolatedAsyncioTestCase):
 asyncSetUp=fixture.Native.asyncSetUp
 setmode=fixture.Native.setmode;arm=fixture.Native.arm;tick=fixture.Native.tick;until=fixture.Native.until;stop=fixture.Native.stop
 async def test_clock_rollback_stops_and_recovers(self):
  self.setmode('house_nt');await self.arm();await self.until('run')
  self.co.advance(-30);await self.tick()
  self.assertEqual(self.l.data['mode'],'STOP');self.assertTrue(self.l.data['snapshot'])
  await self.until('idle');self.assertEqual(float(state(self.co.s,LOW)),25)
 async def test_scheduler_gap_stops_and_recovers(self):
  self.setmode('house_nt');await self.arm();await self.until('run')
  self.co.advance(301);await self.tick()
  self.assertEqual(self.l.data['mode'],'STOP');await self.until('idle')
  self.assertEqual(float(state(self.co.s,LOW)),25)
 async def test_legacy_sale_after_preserves_recovery_and_settings(self):
  import json
  self.setmode('manual_sale');await self.arm();await self.until('run')
  saved=json.loads(self.l.path.read_text())
  saved['mode_config']['parameters']['sale_after']=500
  self.l.path.write_text(json.dumps(saved))
  self.l=Live(self.co,self.co.journal.folder)
  self.assertFalse(self.l.corrupt);self.assertEqual(self.l.data['mode'],'STOP')
  self.assertTrue(self.l.data['snapshot'])
  self.assertEqual(self.l.mode_config()['parameters']['sale_after'],500)
  self.assertTrue(self.l.mode_config()['enabled']['manual_sale'])
  await self.until('idle');self.assertEqual(float(state(self.co.s,EXPORT)),20)
  self.assertEqual(float(state(self.co.s,LOW)),25)
 async def test_invalid_sale_after_rejected_before_save(self):
  with self.assertRaises(ValueError):
   await self.l.command({'command':'set_mode_parameter','key':'sale_after','value':24001})
  self.assertEqual(self.l.mode_config()['parameters']['sale_after'],20)
  self.assertFalse(self.co.hass.services.calls)

class FaultRevision09(unittest.IsolatedAsyncioTestCase):
 asyncSetUp=fixture.Native.asyncSetUp
 setmode=fixture.Native.setmode;arm=fixture.Native.arm;tick=fixture.Native.tick;until=fixture.Native.until
 async def test_native_decision_audit_failure_stops_before_snapshot(self):
  from unittest.mock import patch
  self.setmode('house_nt');await self.arm()
  orig=self.l.event
  async def event(kind,**detail):
   return False if kind=='native_decision' else await orig(kind,**detail)
  with patch.object(self.l,'event',side_effect=event):await self.tick()
  self.assertEqual(self.l.data['mode'],'STOP');self.assertFalse(self.l.data['snapshot']);self.assertFalse(self.co.hass.services.calls)
 async def test_native_snapshot_audit_failure_keeps_recovery_without_command(self):
  from unittest.mock import patch
  self.setmode('house_nt');await self.arm()
  orig=self.l.event
  async def event(kind,**detail):
   return False if kind=='native_snapshot' else await orig(kind,**detail)
  with patch.object(self.l,'event',side_effect=event):await self.tick()
  self.assertEqual(self.l.data['mode'],'STOP');self.assertTrue(self.l.data['snapshot']);self.assertFalse(self.co.hass.services.calls)
  await self.until('idle');self.assertEqual(float(state(self.co.s,LOW)),25)
 async def test_confirmation_audit_failure_does_not_prevent_restore(self):
  from unittest.mock import patch
  self.setmode('house_nt');await self.arm();await self.tick(2)
  self.assertIsNotNone(self.l.pending)
  orig=self.l.event
  async def event(kind,**detail):
   return False if kind=='confirmed' else await orig(kind,**detail)
  with patch.object(self.l,'event',side_effect=event):
   with self.assertRaisesRegex(ValueError,'potvrzení povelu'):await self.tick()
   self.assertEqual(self.l.data['mode'],'STOP');self.assertTrue(self.l.data['snapshot'])
   await self.until('idle')
  self.assertEqual(float(state(self.co.s,LOW)),25)
 async def test_adaptive_stop_prevents_new_snapshot(self):
  from unittest.mock import patch
  self.setmode('house_nt');await self.arm()
  async def fail(live,raw,t):
   live.data['mode']='STOP';live.data['phase']='idle'
  with patch('energie_ai_sim.adaptive_runtime.update',side_effect=fail):await self.tick()
  self.assertEqual(self.l.data['mode'],'STOP');self.assertFalse(self.l.data['snapshot']);self.assertFalse(self.co.hass.services.calls)
 async def test_monotonic_scheduler_gap_with_unchanged_wall_clock(self):
  import time
  self.setmode('house_nt');await self.arm();await self.until('run')
  self.l._last_tick_monotonic=time.monotonic()-301
  await self.tick()
  self.assertEqual(self.l.data['mode'],'STOP')
  await self.until('idle');self.assertEqual(float(state(self.co.s,LOW)),25)

 async def test_sale_revalidation_uses_original_intent_timestamp(self):
  from unittest.mock import patch
  self.setmode('manual_sale',sale_duration_limit=True,sale_minutes=60);await self.arm()
  orig=self.l.event
  first=self.co.t
  async def event(kind,**detail):
   result=await orig(kind,**detail)
   if kind=='native_decision':self.co.advance(.5)
   return result
  with patch.object(self.l,'event',side_effect=event):await self.tick()
  self.assertTrue(self.l.data['snapshot'])
  self.assertEqual(self.l.data['action']['key'],'sale:'+str(first))
  self.assertEqual(self.l.data['native_memory']['sale_started'],first)
  await self.until('run');self.assertGreater(float(state(self.co.s,EXPORT)),20)
  await self.l.command({'command':'stop'});await self.until('idle')
