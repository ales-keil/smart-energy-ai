"""N14-06 synthetic fixtures; no real user data."""
import copy, datetime as dt, json, unittest
from test_live_110 import fixtures,epoch,DEFAULT,own_states,n,PRICE
from energie_ai_sim.compare import inputs
from energie_ai_sim.engine import energy_plan_policy as policy, energy_preferences as pref
from energie_ai_sim.peak_replay import analyze_snapshot,summarize,observed_sales,analyze_record

class PeakReplay140(unittest.TestCase):
 def test_synthetic_same_snapshot_all_economies_and_strategies(self):
  t=epoch(8);raw,o=fixtures(t);raw[n.SOC]['state']='60'
  settings=dict(DEFAULT,kapacita=12,min_soc=20,nt_do99=False,prodej_kw=4.6)
  s=own_states(raw,t,o,settings);s[pref.SALE]={'state':pref.LEGACY}
  h=inputs(s,t)[1]
  values=[1000,12000,1000,1000,9000,9000,1000,1000,15000,15000,1000,1000]
  prices={dt.datetime.fromtimestamp(t+i*900,n.TZ).isoformat():v for i,v in enumerate(values)}
  before=copy.deepcopy(s)
  r=analyze_snapshot(s,t,{},h,prices)
  self.assertEqual(s,before)
  self.assertEqual({x['economy'] for x in r['variants']},set(policy.MODES))
  self.assertTrue({pref.LEGACY,pref.CONT,pref.PEAK,pref.MIX,pref.AI}<={x['strategy'] for x in r['variants']})
  self.assertTrue(r['baseline']['complete'],r['baseline'])
  self.assertEqual(r['baseline']['planned_export_kwh'],0) # observed low-stock baseline
  low=r
  raw[n.SOC]['state']='95';s=own_states(raw,t,o,dict(settings,kapacita=50,rezerva_dum=False));s[pref.SALE]={'state':pref.LEGACY}
  r=analyze_snapshot(s,t,{},h,prices)
  self.assertTrue(r['baseline']['complete'],r['baseline'])
  self.assertGreater(r['baseline']['planned_export_kwh'],0,r['baseline'])
  print('PEAK_REPLAY_LOW_STOCK '+json.dumps([{k:x.get(k) for k in ('economy','strategy','complete','planned_export_kwh','trade_cashflow_kc','terminal_soc','unselected_high_price_count')} for x in low['variants']],ensure_ascii=False))
  self.assertTrue(any(x['start']==t+900 and x['reason']=='no_eligible_30min_pair' for x in r['baseline']['unselected_high_price_slots']))
  print('PEAK_REPLAY_SYNTHETIC '+json.dumps([{k:x.get(k) for k in ('economy','strategy','complete','planned_export_kwh','trade_cashflow_kc','terminal_soc','unselected_high_price_count')} for x in r['variants']],ensure_ascii=False))
 def test_price_pair_and_missing_prices(self):
  t=epoch(8);prices={dt.datetime.fromtimestamp(t+i*900,n.TZ).isoformat():v for i,v in enumerate([1000,12000,1000,9000,9000])}
  plan=dict(horizon_end=t+4500,windows=[dict(mode='sell',start=t+2700,end=t+4500,power=4.6,end_soc=40)])
  r=summarize(plan,prices,t,7)
  self.assertAlmostEqual(r['planned_export_kwh'],2.3)
  self.assertAlmostEqual(r['projected_revenue_kc'],20.7)
  self.assertEqual(r['unselected_high_price_slots'][0]['best_adjacent_pair'],6.5)
  prices.pop(next(iter(prices)));self.assertFalse(summarize(plan,prices,t,7)['complete'])
 def test_observed_only_live_and_no_gap_invention(self):
  t=epoch(8);p=dict(windows=[dict(start=t,end=t+900,mode='sell')])
  def row(offset,**kw):
   return dict(dict(ts=t+offset,mode='LIVE',live_plan_id='approved',live_owners=['battery_ai'],live_phase='run',live_action='sell',grid=-4,battery=4,measured_ages={'grid':0,'battery':0}),**kw)
  rows=[row(0,grid=0),row(30),row(60),row(90,mode='SIM'),row(120),row(300),row(330,live_plan_id='other'),row(360,measured_ages={'grid':200,'battery':0})]
  r=observed_sales('approved',p,rows)['windows'][0]
  self.assertEqual(r['first_observed_flow_delay_s'],30)
  self.assertEqual(r['covered_flow_s'],30)
  self.assertAlmostEqual(r['site_export_kwh_estimate'],.0333)
  self.assertTrue(r['observed_nonflow_before_start'])
  self.assertFalse(observed_sales('approved',p,[row(30),row(60),row(90,grid=0)])['windows'][0]['observed_nonflow_before_start'])
 def test_unsupported_snapshot(self):
  with self.assertRaises(ValueError):analyze_record({'trigger':'adaptive'})
