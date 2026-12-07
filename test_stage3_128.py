"""Stage 3 regressions: no real HA calls, reference behavior and native recovery."""
import copy, unittest
import test_native_120 as fixture
from test_live_110 import epoch, fixtures, make_plan
from energie_ai_sim.live import Live, DEFAULT, n, LOW, ZAPPI, PLUG, CHARGING, POWERS, EXPORT, state
from energie_ai_sim.mode_coordinator import DEFAULT as MODES
from energie_ai_sim.automation_modes import car, house, sale
from energie_ai_sim.automation_modes.common import CAR
from energie_ai_sim.native_runtime import desired, restrictive_change
from energie_ai_sim.engine import controller264 as ref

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
  self.setmode('manual_sale',sale_duration_limit=True,sale_minutes=1);await self.arm();self.co.s[EXPORT]['state']='50';await self.tick(3);self.assertFalse(self.l.data['snapshot']);self.assertNotIn('sale_started',self.l.data.get('native_memory',{}));self.assertFalse(self.co.hass.services.calls)
 async def test_house_and_car_exclusive_sale_priority(self):
  self.setmode('house_nt','auto_grid','manual_sale');self.co.s[PLUG]['state']='EV Connected';await self.arm();await self.until('run');self.assertEqual(self.l.data['action']['owners'],['manual_sale']);self.assertFalse(any(e==ZAPPI and v=='Fast' for e,v,t in self.co.hass.services.calls));await self.stop()
 async def test_alarm_while_car_running(self):
  from energie_ai_sim.live import ALARMS
  self.setmode('auto_grid');self.co.s[PLUG]['state']='EV Connected';await self.arm();await self.until('run');self.co.s[ALARMS[0]]['state']='on';await self.until('idle');self.assertEqual(self.l.data['mode'],'STOP');self.assertEqual(state(self.co.s,ZAPPI),'Stopped');self.assertEqual(float(state(self.co.s,LOW)),25)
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
  self.setmode('auto_grid','house_nt');self.co.s[PLUG]['state']='EV Connected';await self.arm();await self.until('run');await self.l.command({'command':'set_mode_enabled','key':'house_nt','value':False});await self.tick(2)
  self.assertEqual(self.l.data['phase'],'run');self.assertEqual(self.l.data['action']['owners'],['auto_grid']);self.assertEqual(state(self.co.s,ZAPPI),'Fast');self.assertEqual(float(state(self.co.s,LOW)),99);await self.stop()
