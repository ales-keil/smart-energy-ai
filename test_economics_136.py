"""Numerical golden contracts for block 06; no real devices."""
import datetime as dt
import unittest
from energie_ai_sim.engine import energy_plan_policy as p,ai_engine as ai
from energie_ai_sim.engine import energy_preferences as pref
from test_live_110 import fixtures,epoch
from energie_ai_sim.live import own_states,trusted_prices,DEFAULT,n

def window(mode,a,b,power,avg=0,**extra):
 return dict(mode=mode,start=a,end=b,power=power,avg=avg,**extra)

class PlannedEconomics(unittest.TestCase):
 def test_ac_cash_and_reserve(self):
  t=epoch(0)
  s={'input_number.nt_baterie_nakup_cena':{'state':'3.5'},p.ECON:{'state':p.MODES[0]},p.MIN:{'state':'10'}}
  plan=dict(windows=[window('charge',t,t+7200,10),window('sell',t+7200,t+10800,17,6),window('charge',t+10800,t+14400,2,reserve_charge=True)])
  e=p.economics(plan,s);c=e['cycles'][0]
  self.assertEqual(c['buy_kwh'],20);self.assertEqual(c['sell_kwh'],17)
  self.assertEqual(c['cost'],70);self.assertEqual(c['revenue'],102)
  self.assertEqual(e['net'],32);self.assertEqual(e['reserve_cost'],7)
  self.assertTrue(e['ok']);self.assertEqual(e['price_basis'],'window_average_estimate')
 def test_midnight_actual_prices_not_average(self):
  t=dt.datetime(2026,12,9,0,tzinfo=p.TZ).timestamp()
  s={p.ECON:{'state':p.MODES[0]},p.MIN:{'state':'1'}}
  plan={'windows':[window('charge',t-1800,t-900,4),window('sell',t-900,t+900,4,10)],'approved_prices':{str(int(t-900)):0,str(int(t)):20000}}
  e=p.economics(plan,s)
  self.assertEqual([x['revenue'] for x in e['groups']],[0,20])
  self.assertEqual(e['net'],16.5);self.assertFalse(e['ok'])
  s[p.ECON]['state']=p.MODES[1]
  self.assertTrue(p.economics(plan,s)['ok'])
  del plan['approved_prices'][str(int(t))]
  with self.assertRaises(ValueError):p.economics(plan,s)
 def test_negative_price_and_threshold_precision(self):
  t=epoch(0)
  plan={'windows':[window('sell',t,t+900,4)],'approved_prices':{str(int(t)):-1000}}
  e=p.economics(plan,{p.ECON:{'state':p.MODES[0]}})
  self.assertEqual(e['net'],-1);self.assertFalse(e['ok'])
  c=dict(start=t,cost=0,revenue=.99996,buy_kwh=0,sell_kwh=1)
  self.assertFalse(p.aggregate([c],1,'day')[1])
 def test_unsold_purchase_and_existing_stock(self):
  t=epoch(0);s={p.ECON:{'state':p.MODES[0]}}
  self.assertFalse(p.economics({'windows':[window('charge',t,t+900,4)]},s)['ok'])
  e=p.economics({'windows':[window('sell',t,t+900,4,6)]},s)
  self.assertTrue(e['cycles'][0]['existing_stock'])
  self.assertEqual(e['net'],6) # prospective cash, not FIFO profit
 def test_solver_efficiency_and_reserve_golden(self):
  t=epoch(2);raw,opts=fixtures(t);s=own_states(raw,t,opts,DEFAULT)
  s[pref.POWER]={'state':pref.FIXED};s['input_boolean.nt_baterie_nt_do99']={'state':'off'}
  h=n.hdo_info(s,t);prices=trusted_prices(s,t)
  q=ai.optimize(s,h,prices,{'efficiency_cycle':85},t,include_boost=False)
  self.assertEqual(q['efficiency_cycle'],85);self.assertEqual(q['sale_floor'],ai.sale_floor(s))
  self.assertGreaterEqual(q['sale_floor'],20)
  for w in q['windows']:
   if w['mode']=='sell':self.assertGreaterEqual(w['end_soc'],q['sale_floor']-.051)
  for invalid in (-1,0,101,float('nan')):
   self.assertFalse(ai.optimize(s,h,prices,{'efficiency_cycle':invalid},t)['windows'])
 def test_dst_sales_use_epoch_quarters(self):
  t=dt.datetime(2026,10,25,2,tzinfo=p.TZ,fold=0).timestamp()
  values={str(int(t+i*900)):1000*(i+1) for i in range(8)}
  revenue,days=p.sale_values(window('sell',t,t+7200,4),values)
  self.assertEqual(revenue,36);self.assertEqual(sum(v['kwh'] for v in days.values()),8)
