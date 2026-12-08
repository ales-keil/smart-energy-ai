"""Block 07 physical learning and forecast tests; synthetic measured fixtures."""
import unittest,copy
from test_live_110 import fixtures,epoch
from energie_ai_sim.compare import POWER
from energie_ai_sim.live import n,DEFAULT
from energie_ai_sim.engine import ai_engine as ai,energy_charge as ch,energy_accounts as acc,energy_preferences as pref
from energie_ai_sim.engine.learning_quality import efficiency_update

class PhysicalLearning(unittest.TestCase):
 def test_capacity_known_dc_and_soc(self):
  t=epoch(2);m={}
  for cycle in range(3):
   for i in range(11):
    at=t+cycle*3600+i*60;s,_=fixtures(at)
    s[n.SOC]['state']=str(60-i);s[n.BP]['state']='30000'
    ai.capacity_sample(m,s,at)
  self.assertEqual(m['capacity_estimates'],[50,50,50])
  self.assertEqual(ai.usable_capacity(s,m),50)
  self.assertEqual(ai.usable_capacity(s,{'capacity_estimates':[500,500,500],'capacity_kwh':500}),50)
 def test_invalid_units_and_unsynced_soc(self):
  t=epoch(2);s,_=fixtures(t);m={}
  s[n.BP]['state']='-1000';ai.capacity_sample(m,s,t)
  s[n.SOC]['reported']=t-60;s[n.BP]['reported']=t+30
  ai.capacity_sample(m,s,t+30)
  self.assertNotIn('capacity_segment',m)
  s[n.SOC]['attributes']['unit_of_measurement']='V'
  self.assertIsNone(ch.read(s,t)['bms_kw'])
 def test_bms_temperature_and_distinct_reports(self):
  t=epoch(2);s,_=fixtures(t);m={}
  s[pref.POWER]={'state':pref.ADAPT}
  s['sensor.deye_stridac_battery_1_min_cell_temperature']={'state':'-10','reported':t,'attributes':{'unit_of_measurement':'°C'}}
  s['sensor.deye_stridac_battery_2_min_cell_temperature']={'state':'-30','reported':t,'attributes':{'unit_of_measurement':'°F'}}
  self.assertEqual(ch.read(s,t)['temperature_c'],-10)
  ch.observe(m,s,t);ch.observe(m,s,t+60)
  self.assertEqual(m['last_bms_at'],t)
  s[n.SOC]['attributes']['BMS Max Charging Current']=-1
  self.assertIsNone(ch.read(s,t)['bms_kw'])
 def test_efficiency_incremental_no_double_import(self):
  m={};t=epoch(2);a=dict(charge_ac=20,charge_dc=18,discharge_dc=10,discharge_ac=9)
  self.assertTrue(efficiency_update(m,{},a,t));self.assertEqual(m['efficiency_cycle'],81)
  before=copy.deepcopy(m)
  self.assertFalse(efficiency_update(m,a,a,t+30));self.assertEqual(m,before)
  bad=dict(a,charge_ac=21,charge_dc=20)
  self.assertFalse(efficiency_update(m,a,bad,t+60));self.assertEqual(m,before)
  self.assertFalse(efficiency_update({},a,a,t+60))
 def test_efficiency_waits_for_both_directions(self):
  m={};self.assertTrue(efficiency_update(m,{},dict(charge_ac=20,charge_dc=18),epoch(2)))
  self.assertNotIn('efficiency_cycle',m)
  self.assertTrue(efficiency_update(m,{},dict(discharge_dc=5,discharge_ac=4.5),epoch(3)))
  self.assertEqual(m['efficiency_cycle'],81)
 def test_no_idle_efficiency(self):
  t=epoch(2);l={}
  for at in (t,t+60):
   s,_=fixtures(at);s[n.BP]['state']='-900';s[POWER['grid']]['state']='1700'
   acc.update(l,s,at,'idle')
  self.assertNotIn('physical_efficiency',l)


import datetime as dt
from energie_ai_sim.engine import energy_forecast as fc

class ForecastLearning(unittest.TestCase):
 def test_distinct_reports_and_unknown_car(self):
  t=epoch(8);m={};s,_=fixtures(t);s[POWER['pv']]['state']='2000'
  fc.update(m,s,t)
  fc.update(m,s,t+30)
  self.assertFalse(m['forecast_live']['buckets'])
  q,_=fixtures(t+60);q[POWER['pv']]['state']='2000';q.pop(POWER['car'])
  fc.update(m,q,t+60)
  bucket=next(iter(m['forecast_live']['buckets'].values()))
  self.assertEqual(bucket['pv'],[120,60])
  self.assertNotIn('house',bucket)
  self.assertIsNone(m['forecast_live']['sample']['house'])
 def test_dst_folds_and_no_duplicate_recorder(self):
  t=dt.datetime(2026,10,25,2,tzinfo=fc.TZ,fold=0).timestamp();m={}
  fc.record(m,'pv',t,2,1800,'live')
  fc.record(m,'pv',t+3600,4,1800,'live')
  fc.record(m,'pv',t,10,600,'recorder')
  self.assertEqual(m['profiles']['pv']['2026-10-25']['4'],3)
  self.assertEqual(len(m['profile_evidence']['pv']['2026-10-25']['4']),2)
 def test_source_change_archives_house_not_pv(self):
  old=dict(pv='sensor.pv',house='sensor.ups',car='sensor.car',aggregate_house=False)
  m={'mapped_history_sources':old,'profiles':{'pv':{'a':{'0':1}},'house':{'a':{'0':2}}}}
  fc.source_change(m,dict(old,aggregate_house=True,car=None))
  self.assertIn('pv',m['profiles']);self.assertNotIn('house',m['profiles'])
  self.assertEqual(m['profile_source_history'][0]['profiles']['house']['a']['0'],2)
 def test_walk_forward_no_future_data(self):
  t=dt.datetime(2026,12,8,0,tzinfo=fc.TZ).timestamp()
  m={'profiles':{'pv':{},'house':{}}}
  for day in range(1,9):
   d=f'2026-12-{day:02d}'
   m['profiles']['pv'][d]={'0':2 if day<7 else 4 if day==7 else 100}
   m['profiles']['house'][d]={'0':1}
  result=fc.backtest(m,t)
  self.assertEqual(result['errors']['pv']['n'],4)
  self.assertAlmostEqual(result['errors']['pv']['mae'],.5)
  self.assertEqual(result['errors']['house']['mae'],0)
  self.assertEqual(result['through'],'2026-12-07')
 def test_live_forecast_scored_only_after_measured_slot(self):
  t=epoch(8);m={}
  for offset in range(0,3661,60):
   s,_=fixtures(t+offset);s[POWER['pv']]['state']='2000'
   fc.update(m,s,t+offset)
  self.assertEqual(m['forecast_errors']['pv']['n'],1)
  self.assertEqual(m['forecast_errors']['pv']['mae'],2)
  self.assertEqual(m['forecast_errors']['house']['n'],1)
  self.assertEqual(m['profiles']['pv']['2026-12-07']['17'],2)
 def test_trend_expires_and_fixed_fallback(self):
  t=epoch(8);s,_=fixtures(t);s[pref.LOAD]={'state':'Historie + aktuální trend'}
  s[POWER['house']]['state']='4000';s['input_number.nt_baterie_spotreba_kw']={'state':'2'}
  m={'profiles':{'house':{f'2026-12-{d:02d}':{'16':1,'30':1} for d in range(1,7)}}}
  self.assertGreater(fc.predict(m,s,t,t)['house_kw'],1)
  self.assertEqual(fc.predict(m,s,t+7*3600,t)['house_kw'],1)
  s.pop(POWER['car'])
  self.assertEqual(fc.predict({},s,t,t)['house_kw'],2)
 def test_recorder_car_transition_not_extrapolated(self):
  import tempfile,sqlite3
  from contextlib import closing
  from pathlib import Path
  from energie_ai_sim.recorder_learning import update_history
  t=epoch(8);start=t-1800
  with tempfile.TemporaryDirectory() as d:
   root=Path(d)
   with closing(sqlite3.connect(root/'home-assistant_v2.db')) as db,db:
    db.executescript('CREATE TABLE states_meta(metadata_id INTEGER,entity_id TEXT);CREATE TABLE state_attributes(attributes_id INTEGER,shared_attrs TEXT);CREATE TABLE states(metadata_id INTEGER,last_updated_ts REAL,state TEXT,attributes_id INTEGER);')
    db.executemany('INSERT INTO states_meta VALUES(?,?)',[(1,'sensor.ups'),(2,'sensor.car')])
    db.execute('INSERT INTO state_attributes VALUES(1,?)',('{"unit_of_measurement":"W"}',))
    db.executemany('INSERT INTO states VALUES(?,?,?,1)',[(1,x,'2000') for x in range(int(start),int(t)+1,120)])
    db.executemany('INSERT INTO states VALUES(?,?,?,1)',[(2,x,'0' if (x-start)%120==0 else '1000') for x in range(int(start),int(t)+1,60)])
   m={};update_history(root,m,t,{'wallbox':True,'entities':{'house':'sensor.ups','car':'sensor.car'}})
   self.assertAlmostEqual(m['profiles']['house']['2026-12-07']['15'],1.5)


from energie_ai_sim.engine import energy_adaptive as adapt,energy_plan_policy as policy
from energie_ai_sim.live import own_states,trusted_prices,SELECT
from energie_ai_sim.learning_view import summary as learn_summary

class AdaptiveQuality(unittest.TestCase):
 def measured(self,t,ac=1):
  s,_=fixtures(t);s[n.BP]['state']=str(-ac*900);s[POWER['grid']]['state']=str(700+ac*1000)
  return s
 def test_power_deviation_debounce_missing_and_return(self):
  t=epoch(2);db={};plan={'windows':[dict(mode='charge',start=t,end=t+1800,power=3,end_soc=70)]}
  action={'kind':'charge','owners':['battery_ai']}
  for offset in (0,30,60,90):
   self.assertIsNone(adapt.observe_power(db,self.measured(t+offset),plan,t+offset,action,'run'))
  row=adapt.observe_power(db,self.measured(t+120),plan,t+120,action,'run')
  self.assertEqual(row['actual_kw'],1);self.assertEqual(row['planned_kw'],3)
  first=db['power_notice']['last_deviation']
  bad=self.measured(t+150,3);bad[POWER['pv']]['state']='3000'
  self.assertIsNone(adapt.observe_power(db,bad,plan,t+150,action,'run'))
  self.assertNotIn('return_at',db['power_notice'])
  self.assertIsNone(adapt.observe_power(db,self.measured(t+180,3),plan,t+180,action,'run'))
  self.assertEqual(db['power_notice']['return_at'],t+180)
  self.assertEqual(db['power_notice']['last_deviation'],first)
 def test_power_no_fabricated_zero_or_duplicate(self):
  t=epoch(2);db={};plan={'windows':[dict(mode='charge',start=t,end=t+1800,power=3)]}
  action={'kind':'charge','owners':['battery_ai']};s=self.measured(t)
  for offset in (0,30,60,90,120):self.assertIsNone(adapt.observe_power(db,s,plan,t+offset,action,'run'))
  self.assertNotIn('last_deviation',db['power_notice'])
  s=self.measured(t+150);s[POWER['grid']]['attributes']['unit_of_measurement']='kW'
  self.assertIsNone(adapt.observed_power(s,t+150,'charge'))
 def test_soc_boundary_needs_new_report(self):
  t=epoch(2);s=self.measured(t);s[policy.ENABLE]={'state':'on'};s[policy.STOP]={'state':'off'}
  plan={'windows':[dict(mode='charge',start=t-900,end=t+30,end_soc=50)]};m={}
  self.assertIsNone(adapt.soc_observe(m,s,plan,t+30))
  s[n.SOC]['reported']=t+30
  self.assertEqual(adapt.soc_observe(m,s,plan,t+30)['error'],-10)
  self.assertIsNone(adapt.soc_observe(m,s,plan,t+31))
 def test_actual_registers_not_shadow_and_weekly(self):
  t=epoch(2);s=self.measured(t);s['input_number.nt_baterie_nabijeni_kw']={'state':'1'}
  reg='select.deye_stridac_program_1_charging'
  s[reg]['state']='Grid'
  self.assertTrue(ch.physical_grid_charge(s,t))
  s[reg]['hypothetical_register']=True
  self.assertFalse(ch.physical_grid_charge(s,t))
  s[ch.WEEK]={'state':'on'};s[n.SOC]['state']='95';m={}
  self.assertTrue(ch.estimate(s,{'last_soc95':t+100},t,3)['weekly_due'])
  ch.observe(m,s,t);self.assertFalse(ch.estimate(s,m,t,3)['weekly_due'])
  s[n.SOC]['reported']=t+7*86400-1
  self.assertTrue(ch.estimate(s,m,t+7*86400,3)['weekly_due'])
 def test_passive_test_distinct_five_minutes(self):
  t=epoch(2);m={}
  for offset in range(0,301,60):
   s=self.measured(t+offset);s[pref.TEST]={'state':'on'};s[pref.CHARGE]={'state':pref.MAX_SALE};s[policy.STOP]={'state':'off'}
   result=ch.test_observe(m,s,t+offset,True)
   self.assertEqual(result,offset==300)
  self.assertEqual(m['charge_test_last']['samples'],5)
  self.assertAlmostEqual(m['charge_test_last']['kw'],.9)
 def test_model_summary_preserves_unknown(self):
  t=epoch(2);s=self.measured(t);v=learn_summary({},s,t,ch.estimate(s,{},t,3))
  self.assertEqual(v['capacity']['samples'],0)
  self.assertEqual(v['capacity']['source'],'nastavená kapacita')
  self.assertIsNone(v['efficiency']['charge_ac']);self.assertEqual(v['errors'],{})
  self.assertFalse(v['efficiency']['qualified'])

class StrategyMatrix(unittest.TestCase):
 def test_each_existing_strategy_keeps_nonoverlap_and_reserve(self):
  t=epoch(5);raw,opts=fixtures(t)
  opts['paired']=False
  settings=dict(DEFAULT,kapacita=10,nabijeni_kw=3,prodej_kw=2,nt_do99=False,tyden95=False)
  s=own_states(raw,t,opts,settings)
  h=n.hdo_info(s,t);prices={k:v for k,v in trusted_prices(s,t).items() if t<=dt.datetime.fromisoformat(k).timestamp()<t+3*3600}
  mapping={'ekonomika':policy.ECON,'vykon_rezim':pref.POWER,'strategie_nabijeni':pref.CHARGE,'strategie_prodeje':pref.SALE,'rezerva_rezim':pref.RESERVE,'spotreba_rezim':pref.LOAD,'odchylka_rezim':pref.DEVIATION}
  for name,key in mapping.items():
   for value in SELECT[name]:
    with self.subTest(name=name,value=value):
     q=policy.commercial_plan(dict(s,**{key:{'state':value}}),h,prices,{},t)
     windows=q['windows']
     self.assertTrue(windows)
     self.assertTrue(all(a['end']<=b['start'] for a,b in zip(windows,windows[1:])))
     self.assertTrue(all(w['end']>w['start'] and w['end_soc']<=99.1 for w in windows))
     self.assertTrue(all(w['end_soc']>=q['sale_floor']-.051 and w['end']-w['start']>=1800 for w in windows if w['mode']=='sell'))
     if name=='ekonomika' and policy.strict({key:{'state':value}}):self.assertTrue(q['economics']['ok'])
 def test_weekly_goal_and_night_phase_not_actual_confirmation(self):
  t=epoch(2);raw,opts=fixtures(t);raw[n.SOC]['state']='90'
  s=own_states(raw,t,opts,dict(DEFAULT,kapacita=10,nabijeni_kw=3,tyden95=True,nt_do99=False,spotreba_kw=.1,vykon_rezim=pref.FIXED))
  h=n.hdo_info(s,t);prices=trusted_prices(s,t)
  p=ai.optimize(s,h,prices,{},t,allow_sale=False,include_boost=False)
  self.assertTrue(p['weekly95']['due']);self.assertTrue(p['weekly95']['planned'])
  self.assertIsNone(p['weekly95']['last_reached'])
  raw[n.SOC]['state']='40'
  s=own_states(raw,t,opts,dict(DEFAULT,kapacita=10,nabijeni_kw=3,prodej_kw=2,tyden95=False,nt_do99=False,nocni_dve_faze=True,spotreba_kw=.1,vykon_rezim=pref.FIXED))
  p=ai.optimize(s,n.hdo_info(s,t),trusted_prices(s,t),{},t,include_boost=False)
  self.assertTrue(p['night_priority'])
  self.assertTrue(any(w['night_stage']=='první' for w in p['windows']))
  self.assertTrue(all(w['night_stage'] in ('','první','dobití') for w in p['windows']))

class NotificationQuality(unittest.IsolatedAsyncioTestCase):
 async def test_power_notifications_deduplicated_and_opt_in(self):
  from energie_ai_sim.adaptive_runtime import publish_power_notice
  class Fake:
   def __init__(self):self.data={};self.events=[];self.phone=[]
   async def persist(self):pass
   async def event(self,key,**data):self.events.append(key);return True
   async def notify_phone(self,*args):self.phone.append(args)
  a=Fake();ctx={'power_notice':{'last_deviation':dict(at=1,planned_kw=3,actual_kw=1),'return_at':2}}
  for _ in range(2):await publish_power_notice(a,ctx,dict(notify_odchylka=True,notify_navrat=False))
  self.assertEqual(a.events,['power_deviation','power_return']);self.assertEqual(len(a.phone),1)


class FinalLearningChecks(unittest.TestCase):
 def test_deviation_view_expiry_and_unknown(self):
  t=epoch(2);ctx={'power_notice':dict(quality='skutečné AC měření',sample_at=t,actual_kw=1,planned_kw=3,active=True)}
  self.assertEqual(adapt.deviation_view(ctx,t+90)['actual_kw'],1)
  self.assertIsNone(adapt.deviation_view(ctx,t+91)['actual_kw'])
  self.assertIsNone(adapt.deviation_view(ctx,t+91)['active'])
  ctx['power_notice']['quality']='neznámé nebo nepřiřaditelné měření'
  self.assertIsNone(adapt.deviation_view(ctx,t+1)['actual_kw'])
 def test_strict_profitable_stock_sale_and_no_negative_price_sale(self):
  t=epoch(8);raw,opts=fixtures(t);raw[n.SOC]['state']='90'
  s=own_states(raw,t,opts,dict(DEFAULT,kapacita=10,prodej_kw=2,nt_do99=False,tyden95=False,min_cena=7,ekonomika=policy.MODES[0],spotreba_rezim='Pevná spotřeba',spotreba_kw=.1))
  h=n.hdo_info(s,t);prices={dt.datetime.fromtimestamp(x,n.TZ).isoformat():16000 for x in range(int(t),int(t+3600),900)}
  plan=policy.commercial_plan(s,h,prices,{},t)
  self.assertTrue(any(w['mode']=='sell' for w in plan['windows']))
  self.assertTrue(plan['economics']['ok'])
  low=policy.commercial_plan(s,h,dict.fromkeys(prices,-1000),{},t)
  self.assertFalse(any(w['mode']=='sell' for w in low['windows']))
