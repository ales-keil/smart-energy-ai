"""N14-11: opt-in profiles, constrained comparison and unchanged actuator."""
import copy,unittest,datetime as dt
from test_live_110 import DEFAULT,fixtures,epoch,own_states,n,action_for,make_plan,trusted_prices
from energie_ai_sim.engine import battery_saving as bs,energy_plan_policy as policy
from energie_ai_sim.compare import calculate
from energie_ai_sim.live import clean_settings

def candidate(value,flow,blocks=1,soc=60,net=12):
 return dict(horizon_end=3600,capacity_kwh=50,economics=dict(ok=True,net=net),
  economic_projection=dict(complete=True,total_value_kc=value,battery_throughput_dc_kwh=flow,
   sale_blocks=blocks,sale_setpoints=blocks,sale_kwh=flow/2,house_avoided_kc=2,closing_usable_dc_kwh=10),
  windows=[dict(mode='sell',end_soc=soc)] if blocks else [],
  night_readiness=dict(checkpoints=[dict(end=1800,soc=90)]),weekly95=dict(planned=True))

class BatterySaving140(unittest.TestCase):
 def test_budget_and_gates(self):
  base=candidate(20,10);q=candidate(18.5,2,0,net=10.5)
  for profile in bs.PROFILES:
   s={bs.PROFILE:{'state':profile},bs.BUDGET:{'state':2}}
   name,budget=bs.settings(s)
   best,info=bs.choose(base,[('menší',q)],name,budget,True)
   self.assertIs(best,q if profile=='EXTRA HIGH' else base)
  self.assertIs(bs.choose(base,[('menší',q)],'EXTRA HIGH',0,False)[0],base)
  q['economics']['ok']=False
  self.assertIs(bs.choose(base,[('menší',q)],'EXTRA HIGH',10,True)[0],base)
  q['economics']['ok']=True;q['night_readiness']['checkpoints'][0]['soc']=89
  self.assertIs(bs.choose(base,[('menší',q)],'EXTRA HIGH',10,False)[0],base)
  self.assertAlmostEqual(bs.metrics(base)['efc'],.1)
 def test_profile_does_not_derate_or_reduce_target(self):
  t=epoch(2);raw,o=fixtures(t);raw[n.SOC]['attributes'].update({'BMS Charging Current':200,'BMS Max Charging Current':200})
  p=make_plan('charge',t,t+3600);p['windows'][0].update(charge_command_ceiling_kw=12,end_soc=99)
  for profile in bs.PROFILES:
   settings=dict(DEFAULT,battery_saving=profile)
   a,_=action_for(p,own_states(raw,t,o,settings),raw,t,settings)
   self.assertEqual(a['kw'],10.42);self.assertEqual(a['target'],99)
  with self.assertRaises(ValueError):clean_settings({'battery_saving':'MAX'})
  with self.assertRaises(ValueError):clean_settings({'battery_saving_budget':-1})
 def test_real_solver_preserves_explicit_constraints(self):
  t=epoch(8);raw,o=fixtures(t);raw[n.SOC]['state']='95'
  prices={dt.datetime.fromtimestamp(t+i*900,n.TZ).isoformat():v for i,v in enumerate([8000,8000,1000,1000,13000,13000,1000,1000])}
  base=None
  for profile in bs.PROFILES:
   s=own_states(raw,t,o,dict(DEFAULT,battery_saving=profile,battery_saving_budget=0,nt_do99=False))
   q=calculate(s,t,{},n.hdo_info(s,t),prices)
   self.assertTrue(q['windows']);self.assertEqual(q['battery_saving']['profile'],profile)
   self.assertTrue(all(w['power']<=4.6 for w in q['windows'] if w['mode']=='sell'))
   if base is None:base=q
   self.assertEqual(q['sale_floor'],base['sale_floor'])
   self.assertGreaterEqual(q['economic_projection']['total_value_kc']+1e-6,base['economic_projection']['total_value_kc'])
