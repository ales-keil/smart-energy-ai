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
