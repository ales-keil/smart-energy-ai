"""N14-08 model value, strict constraints, dynamic power and no physical changes."""
import copy,datetime as dt,unittest
from test_live_110 import DEFAULT,fixtures,epoch,own_states,n,EXPORT,valid_plan
from energie_ai_sim.compare import calculate,inputs
from energie_ai_sim.engine import energy_preferences as pref,energy_plan_policy as policy
from energie_ai_sim.engine.economic_projection import evaluate,rank,tariff_value
from energie_ai_sim.engine.sale_duration import projected_power,power_evidence,pair_price

class EconomicProjection140(unittest.TestCase):
 def frame(self,values,**settings):
  t=epoch(8);raw,o=fixtures(t);raw[n.SOC]['state']='95'
  s=own_states(raw,t,o,dict(dict(DEFAULT,kapacita=50,nt_do99=False,rezerva_dum=False),**settings))
  prices={dt.datetime.fromtimestamp(t+i*900,n.TZ).isoformat():v for i,v in enumerate(values)}
  return s,t,inputs(s,t)[1],prices
 def test_model_value_no_double_count(self):
  p=dict(horizon_end=2700,approved_prices={'900':10000},windows=[
   dict(mode='charge',start=0,end=900,power=4),
   dict(mode='sell',start=900,end=1800,power=4),
   dict(mode='charge',start=1800,end=2700,power=4,reserve_charge=True)],
   resource_estimates=dict(complete=True,house_avoided_kc=2,inventory_delta_kc=1,battery_throughput_dc_kwh=3),
   economics=dict(buy_price=3.5,net=6.5,reserve_cost=3.5))
  r=evaluate(p,policy.sale_values)
  self.assertEqual(r['revenue_kc'],10);self.assertEqual(r['all_purchase_cost_kc'],7)
  self.assertEqual(r['cashflow_including_reserve_kc'],3);self.assertEqual(r['total_value_kc'],6)
  self.assertEqual(r['trade_cashflow_kc'],6.5)
  p['windows'][2]['conditional']=True;self.assertIsNone(evaluate(p,policy.sale_values)['total_value_kc'])
 def test_dynamic_projection_and_strict_gate(self):
  s,t,h,prices=self.frame([1000,12000,1000,9000,9000,1000],sale_duration='AI')
  s[n.SOC]['attributes'].update({'BMS Discharging Current':60,'BMS Max Discharging Current':60})
  s[EXPORT]['attributes']['step']=100
  e=power_evidence(s,t);self.assertIsNotNone(e)
  self.assertEqual(projected_power(e,1,4.6),2.1)
  self.assertAlmostEqual(pair_price({'sale_kw':1,'price':5},{'sale_kw':2,'price':11}),9)
  q=calculate(s,t,{},h,prices)
  self.assertTrue(q['economic_projection']['complete'],q['economic_projection'])
  alts=q['sale_duration_comparison']['alternatives'];self.assertEqual(len(alts),3)
  for a in alts:
   self.assertTrue(a['analysis_only']);self.assertFalse(valid_plan(a,t))
   if a.get('power_basis')=='bms_projection':
    self.assertTrue(all(w['power']<=2.4 for w in a.get('windows',[]) if w['mode']=='sell'))
  s[policy.ECON]={'state':policy.MODES[0]};s[policy.MIN]={'state':'10000'}
  q=calculate(s,t,{},h,prices)
  self.assertTrue(q['economics']['ok']);self.assertFalse(any(w['mode']=='sell' for w in q['windows']))
  for a in q['sale_duration_comparison']['alternatives']:
   if a['complete']:self.assertTrue(a['economic_ok'])
 def test_incomplete_tariff_and_stale_bms(self):
  s,t,h,prices=self.frame([9000,9000,9000,9000],sale_duration='AI')
  h['calendar_intervals']=[]
  q=calculate(s,t,{},h,prices)
  self.assertFalse(q['economic_projection']['complete'])
  s[n.SOC]['reported']=t-181
  self.assertIsNone(power_evidence(s,t))
  self.assertIsNone(tariff_value(t,t+900,1,h,3.5,6))
 def test_ai_strategy_preserves_manual_economies_and_common_metric(self):
  s,t,h,prices=self.frame([1000,12000,1000,9000,9000,15000,15000,1000],strategie_prodeje=pref.AI)
  for mode in policy.MODES:
   s[policy.ECON]={'state':mode}
   q=calculate(s,t,{},h,prices)
   self.assertEqual(q['economics']['strategy'],mode)
   self.assertEqual(len(q['sale_comparison']),4)
   chosen=next(x for x in q['sale_comparison'] if x['selected'])
   valid=[x for x in q['sale_comparison'] if rank(x) is not None and (not policy.strict(s) or x['valid'])]
   if valid:self.assertEqual(rank(chosen),max(rank(x) for x in valid))
   if policy.strict(s):self.assertTrue(q['economics']['ok'])
