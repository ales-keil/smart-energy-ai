"""N14-09: forecast is not the physical command ceiling."""
import copy, unittest
from test_live_110 import DEFAULT,fixtures,epoch,own_states,n,POWERS,action_for,make_plan,control_ok
from energie_ai_sim.engine import energy_charge as charge,energy_plan_policy as policy,energy_preferences as pref
from energie_ai_sim.live import valid_plan

class MaxCharge140(unittest.TestCase):
 def frame(self):
  t=epoch(2);raw,o=fixtures(t);raw[n.SOC]['attributes'].update({'BMS Charging Current':200,'BMS Max Charging Current':200})
  settings=dict(DEFAULT,nabijeni_kw=12)
  plan=make_plan('charge',t,t+3600);plan['windows'][0]['charge_command_ceiling_kw']=12
  return t,raw,o,settings,plan
 def test_all_power_profiles_use_max_at_new_start(self):
  t,raw,o,settings,p=self.frame()
  for mode in (pref.LEGACY,pref.FIXED,pref.BMS,pref.ADAPT):
   settings['vykon_rezim']=mode;s=own_states(raw,t,o,settings)
   a,_=action_for(p,s,raw,t,settings)
   self.assertIsNotNone(a);self.assertEqual(a['kw'],10.42)
   self.assertTrue(all(control_ok(raw,k,v,t) for k,v in a['values'].items()))
  raw[n.SOC]['attributes']['BMS Charging Current']=50
  a,_=action_for(p,own_states(raw,t,o,settings),raw,t,settings);self.assertEqual(a['kw'],2.605)
  raw[n.SOC]['state']='65'
  self.assertIsNone(action_for(p,own_states(raw,t,o,settings),raw,t,settings)[0])
 def test_register_limits_and_offset(self):
  t,raw,o,settings,p=self.frame()
  for k in POWERS:raw[k]['attributes'].update(min=50,max=12050,step=200);raw[k]['state']='12050'
  raw[POWERS[0]]['attributes']['max']=8050;raw[POWERS[0]]['state']='8050'
  a,_=action_for(p,own_states(raw,t,o,settings),raw,t,settings)
  self.assertEqual(a['kw'],8.05);self.assertTrue(all(a['values'][k]==8050 for k in POWERS))
  raw[POWERS[0]]['reported']=t-301
  self.assertIsNone(action_for(p,own_states(raw,t,o,settings),raw,t,settings)[0])
 def test_old_approved_plan_and_cost_bound(self):
  t,raw,o,settings,p=self.frame()
  self.assertTrue(valid_plan(p,t));self.assertEqual(charge.charge_cost_power(p['windows'][0]),12)
  e=policy.economics(p,own_states(raw,t,o,settings))
  self.assertEqual(e['cycles'][0]['cost'],42)
  p['windows'][0].pop('charge_command_ceiling_kw')
  a,_=action_for(p,own_states(raw,t,o,settings),raw,t,settings);self.assertEqual(a['kw'],2)
  p['windows'][0]['charge_command_ceiling_kw']=16;self.assertFalse(valid_plan(p,t))
