"""FIX-141-07: DP energy, chronological cash, protective ceilings unchanged."""
import copy
import datetime as dt
import math
import unittest
from test_live_110 import DEFAULT,fixtures,epoch,own_states,n
from energie_ai_sim.compare import inputs
from energie_ai_sim.engine import ai_engine as ai,energy_plan_policy as policy,energy_preferences as pref
from energie_ai_sim.engine.economic_projection import evaluate,expected_cash,expected_charge,rank

class ExpectedEconomics141(unittest.TestCase):
 def test_420_vs_70_and_guard_unchanged(self):
  t=epoch(0)
  w=dict(start=t,end=t+8*3600,mode='charge',power=5,charge_command_ceiling_kw=15,end_soc=90,charge_forecast=[dict(start=t+i*900,end=t+(i+1)*900,ac_kwh=.625) for i in range(32)])
  p=dict(windows=[w],horizon_end=w['end'],economics=dict(buy_price=3.5),resource_estimates=dict(complete=True,house_avoided_kc=0,inventory_delta_kc=0,battery_throughput_dc_kwh=20))
  before=copy.deepcopy(p);q=evaluate(p,policy.sale_values)
  self.assertEqual(p,before)
  self.assertEqual(q['all_purchase_cost_kc'],420)
  self.assertEqual(q['expected_cash']['purchase_ac_kwh'],20)
  self.assertEqual(q['expected_cash']['purchase_cost_kc'],70)
  self.assertEqual(q['expected_cash']['net_kc'],-70)
  self.assertEqual(q['cashflow_including_reserve_kc'],-420)
  self.assertEqual(rank(q)[0],-420)
  guard=policy.economics(p,{policy.ECON:{'state':policy.MODES[0]}})
  self.assertEqual(guard['cycles'][0]['cost'],420)
  self.assertFalse(guard['ok'])
 def test_civil_day_and_dst_prices_and_energy(self):
  for date in (dt.date(2026,3,29),dt.date(2026,10,25)):
   mid=dt.datetime.combine(date,dt.time(),policy.TZ).timestamp()
   end=dt.datetime.combine(date+dt.timedelta(days=1),dt.time(),policy.TZ).timestamp()
   w=dict(start=mid-900,end=mid+900,mode='charge',power=8,charge_command_ceiling_kw=15,charge_forecast=[dict(start=mid-900,end=mid,ac_kwh=2),dict(start=mid,end=mid+900,ac_kwh=.5)])
   hold=dict(start=mid+900,end=end-900,mode='hold',power=0)
   sale=dict(start=end-900,end=end,mode='sell',power=4,avg=10)
   p=dict(windows=[w,hold,sale],horizon_end=end,economics=dict(buy_price=3.5),approved_prices={str(int(end-900)):10000})
   q=expected_cash(p,policy.sale_values);a,b=q['days']
   self.assertTrue(q['complete'])
   self.assertEqual([a['purchase_ac_kwh'],b['purchase_ac_kwh']],[2,.5])
   self.assertEqual(q['purchase_cost_kc'],8.75)
   self.assertEqual(q['revenue_kc'],10)
   self.assertEqual(q['net_kc'],1.25)
   self.assertEqual(sum(v['net_kc'] for v in q['days']),q['net_kc'])
   self.assertEqual(expected_charge(w,mid+450,mid+900),.25)
   self.assertEqual(b['end']-b['start'],end-mid)
 def test_legacy_invalid_conditional_and_gap(self):
  w=dict(start=0,end=900,mode='charge',power=4,charge_command_ceiling_kw=15)
  p=dict(windows=[w],horizon_end=900,economics=dict(buy_price=3.5))
  q=expected_cash(p,policy.sale_values)
  self.assertTrue(q['legacy_nominal_estimate'])
  self.assertEqual(q['purchase_ac_kwh'],1)
  w['conditional']=True
  self.assertTrue(expected_cash(p,policy.sale_values)['conditional'])
  self.assertIsNone(evaluate(p,policy.sale_values)['all_purchase_cost_kc'])
  w['charge_forecast']=[dict(start=0,end=450,ac_kwh=.5)]
  self.assertIsNone(expected_charge(w,0,900))
  self.assertIsNone(expected_cash(p,policy.sale_values)['purchase_cost_kc'])
  w['charge_forecast'].append(dict(start=400,end=900,ac_kwh=.5))
  self.assertIsNone(expected_charge(w,0,900))
  w.pop('charge_forecast');w.pop('conditional')
  p['windows'].append(dict(start=1000,end=1800,mode='hold',power=0));p['horizon_end']=1800
  self.assertFalse(expected_cash(p,policy.sale_values)['complete'])
 def test_real_dp_near_full_soc(self):
  t=epoch(2);raw,opts=fixtures(t);raw[n.SOC]['state']='98.5'
  s=own_states(raw,t,opts,dict(DEFAULT,kapacita=50,nt_do99=False,rezerva_dum=False,strategie_nabijeni=pref.MAX_NT,nabijeni_kw=15))
  s[pref.POWER]={'state':pref.ADAPT}
  s['input_number.energie_bilance_cena_vt']={'state':'6'}
  h=inputs(s,t)[1]
  prices={dt.datetime.fromtimestamp(t,n.TZ).isoformat():1000}
  q=ai.optimize(s,h,prices,{'efficiency_cycle':81},t,allow_sale=False,include_boost=False,max_nt=True)
  charges=[w for w in q['windows'] if w['mode']=='charge']
  self.assertTrue(charges,q)
  expected=nominal=0
  for w in charges:
   self.assertEqual(w['charge_command_ceiling_kw'],15)
   for x in w['charge_forecast']:
    self.assertAlmostEqual(x['ac_kwh']*.9,x['dc_gain_kwh'],places=6)
    expected+=x['ac_kwh'];nominal+=(x['end']-x['start'])/3600*x['nominal_kw']
  self.assertLess(expected,nominal)
  self.assertLessEqual(expected*.9,.3+1e-6)
  self.assertLessEqual(charges[-1]['end_soc'],99)
