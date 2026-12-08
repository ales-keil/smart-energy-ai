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


from energie_ai_sim.engine import energy_accounts as acc,site_stats
from energie_ai_sim.compare import POWER,PRICE

class ActualAccounting(unittest.TestCase):
 def raw(self,t,w=3600,tariff='on',**extra):
  return dict(time=t,grid_w=w,grid_unit='W',grid_reported=t,tariff=tariff,tariff_reported=t,nt=3.5,vt=6,sell=10000,sell_unit='Kč/MWh',sell_reported=t,**extra)
 def trade(self,t,bp,grid,soc=40,price=10000):
  s,_=fixtures(t);s[n.BP]['state']=str(bp);s[POWER['grid']]['state']=str(grid);s[n.SOC]['state']=str(soc)
  s[PRICE]['state']=str(price);s['input_number.energie_bilance_cena_vt']={'state':'6','reported':t}
  return s
 def test_site_duplicates_gaps_retention_and_signed_flow(self):
  t=epoch(8);l={'days':{'2025-01-01':dict(site_stats.blank(),seconds=10)}}
  first=self.raw(t,3600,'off');site_stats.update(l,first)
  duplicate=dict(first,time=t+30,tariff_reported=t+30)
  site_stats.update(l,duplicate)
  site_stats.update(l,self.raw(t+60,-3600,'off'))
  row=l['days'][site_stats.local_day(t).isoformat()]
  self.assertAlmostEqual(row['import_kwh'],.015);self.assertAlmostEqual(row['export_kwh'],.015)
  self.assertAlmostEqual(row['cost'],.09);self.assertAlmostEqual(row['revenue'],.15)
  self.assertEqual(row['seconds'],60);self.assertIn('2025-01-01',l['days'])
  site_stats.update(l,self.raw(t+300));self.assertEqual(row['gap_seconds'],240)
  self.assertEqual(row['seconds'],60)
 def test_site_tariff_transition_price_and_dst_coverage(self):
  t=epoch(8);l={}
  site_stats.update(l,self.raw(t,3600,'on'))
  site_stats.update(l,self.raw(t+60,3600,'off',tariff_changed=t+30))
  row=next(iter(l['days'].values()))
  self.assertAlmostEqual(row['import_nt_kwh'],.03);self.assertAlmostEqual(row['import_vt_kwh'],.03)
  self.assertAlmostEqual(row['cost'],.285)
  for day,hours in ((dt.date(2026,3,29),23),(dt.date(2026,10,25),25)):
   start=site_stats.midnight(day);end=site_stats.midnight(day+dt.timedelta(days=1))
   self.assertEqual(list(site_stats.day_parts(start,end)),[(day.isoformat(),hours*3600)])
   rows={day.isoformat():dict(site_stats.blank(),seconds=hours*3600)}
   out=site_stats.summary({'days':rows},end)['periods']['7']
   self.assertEqual(out['hours'],hours)
   span=site_stats.midnight(day+dt.timedelta(days=1))-site_stats.midnight(day-dt.timedelta(days=6))
   self.assertAlmostEqual(out['coverage'],round(100*hours*3600/span,2))
 def test_fifo_unknown_and_distinct_lots(self):
  l={}
  acc.add(l,2,None);acc.add(l,3,9);acc.add(l,1,6)
  x=acc.take(l,4);self.assertEqual(x,dict(dc=4,known=2,cost=6))
  self.assertEqual(acc.take(l,2),dict(dc=2,known=2,cost=9))
  l={}
  for i in range(600):acc.add(l,1,float(i+1))
  self.assertEqual(len(l['lots']),600);self.assertEqual(acc.take(l,1)['cost'],1)
 def test_trade_ac_dc_fifo_no_duplicate_and_no_double_wallbox(self):
  t=epoch(2);l={'schema':2,'inventory_initialized':True,'lots':[]}
  a=self.trade(t,-900,1700);acc.update(l,a,t,'charge')
  acc.update(l,a,t+30,'charge')
  acc.update(l,self.trade(t+60,-900,1700),t+60,'charge')
  row=next(iter(l['days'].values()))
  self.assertAlmostEqual(row['buy_kwh'],1/60);self.assertAlmostEqual(l['lots'][0]['dc'],.9/60)
  self.assertAlmostEqual(row['cost'],3.5/60)
  self.assertEqual(row['observed_seconds'],60)
  acc.update(l,self.trade(t+60,-900,1700),t+65,'idle')
  acc.update(l,self.trade(t+90,-900,1700),t+90,'charge')
  self.assertAlmostEqual(row['buy_kwh'],1/60)
  self.assertGreater(l['inventory_unknown_dc_kwh'],0)
 def test_export_without_price_is_not_house_cost(self):
  t=epoch(8);l={'schema':2,'inventory_initialized':True,'lots':[dict(dc=1,cost=4)]}
  for at in (t,t+60):
   s=self.trade(at,2000,-1000);s[PRICE]['reported']=t-900
   acc.update(l,s,at,'sell')
  row=next(iter(l['days'].values()))
  self.assertAlmostEqual(row['unvalued_export_kwh'],1/60)
  self.assertEqual(row['house_cost'],0);self.assertGreater(row['unallocated_cost'],0)
  self.assertIsNone(acc.summary(l,t+60)['dnes_profit'])
 def test_fifo_export_negative_price_and_partial_cost(self):
  t=epoch(8);l={'schema':2,'inventory_initialized':True,'lots':[dict(dc=0.01,cost=None),dict(dc=1,cost=4)]}
  for at in (t,t+60):acc.update(l,self.trade(at,2000,-1000,price=-1000),at,'sell')
  row=next(iter(l['days'].values()))
  self.assertAlmostEqual(row['sell_kwh'],1/60)
  self.assertAlmostEqual(row['revenue'],-1/60)
  self.assertGreater(row['unpriced_sell_kwh'],0);self.assertGreater(row['cogs'],0)
  self.assertLess(acc.summary(l,t+60)['dnes_profit'],0)
 def test_gap_across_midnight_no_fabricated_cash(self):
  midnight=epoch(0)+86400;l={}
  acc.update(l,self.trade(midnight-30,0,700),midnight-30,'idle')
  acc.update(l,self.trade(midnight+120,0,700),midnight+120,'idle')
  self.assertEqual(l['days']['2026-12-07']['gap_seconds'],30)
  self.assertEqual(l['days']['2026-12-08']['gap_seconds'],120)
  self.assertIsNone(acc.summary(l,midnight+120)['dnes_cashflow'])


class FinancialPresentation(unittest.TestCase):
 def test_calendar_cash_not_gate_and_dc_unknown_boundary(self):
  from energie_ai_sim.financial_view import plan_day
  midnight=epoch(0)+86400;start=midnight-86400
  plan=dict(capacity_kwh=50,economics=dict(buy_price=3.5),approved_prices={str(int(midnight-900)):0,str(int(midnight)):20000},windows=[
   window('charge',midnight-1800,midnight-900,4,end_soc=60),
   window('sell',midnight-900,midnight+900,4,10,end_soc=56),
   window('hold',midnight+900,midnight+1800,0,end_soc=55),
   window('charge',midnight+1800,midnight+2700,4,end_soc=56,reserve_charge=True)])
  d1=plan_day(plan,dict(date='2026-12-07',start=start,end=midnight))
  d2=plan_day(plan,dict(date='2026-12-08',start=midnight,end=midnight+86400))
  self.assertEqual(d1['buy_kwh'],1);self.assertEqual(d1['sell_kwh'],1);self.assertEqual(d1['net'],-3.5)
  self.assertEqual(d2['net'],16.5);self.assertEqual(d2['reserve_cost'],3.5)
  self.assertIsNone(d1['windows'][0]['delta_dc_kwh']);self.assertIsNone(d1['windows'][1]['end_soc'])
  self.assertIsNone(d2['windows'][0]['delta_dc_kwh']);self.assertEqual(d2['windows'][1]['delta_dc_kwh'],-.5)
  del plan['approved_prices'][str(int(midnight))]
  self.assertIsNone(plan_day(plan,dict(date='2026-12-08',start=midnight,end=midnight+86400))['net'])
 def test_site_known_subtotal_not_unknown_total(self):
  from energie_ai_sim.financial_view import actual_site
  row=dict(site_stats.blank(),seconds=3600,import_kwh=2,export_kwh=1,cost=3.5,revenue=10,unpriced_import_kwh=1)
  a=actual_site([row],7200)
  self.assertEqual(a['coverage'],50);self.assertIsNone(a['cost']);self.assertIsNone(a['net']);self.assertEqual(a['known_net'],6.5)
  self.assertIsNone(actual_site([],7200)['import_kwh'])
 def test_original_finance_persisted_and_future_actual_empty(self):
  import tempfile
  from contextlib import closing
  from energie_ai_sim.journal import Journal
  from energie_ai_sim.planning_history import calendar_days,day_history
  from energie_ai_sim.financial_view import view
  t=epoch(2);days=calendar_days(t,{})
  def source(ident,price):
   plan=dict(windows=[window('charge',t,t+900,4)],economics=dict(buy_price=price))
   return {'candidate':dict(id=ident,plan=plan,available=True)}
  with tempfile.TemporaryDirectory() as d:
   j=Journal(d,{})
   with closing(j.connect()) as db,db:
    day_history(db,days[0],t,source('first',3.5),{})
    h=day_history(db,days[0],t+60,source('second',6),{})
   self.assertEqual(h['sources']['candidate']['original']['financial']['cost'],3.5)
   self.assertEqual(h['sources']['candidate']['latest']['financial']['cost'],6)
   report=view(days,[h],source('second',6),{'days':{'2026-12-08':dict(site_stats.blank(),seconds=60,import_kwh=1)}},{},t+60)
   self.assertIsNone(report['actual_days'][1]['import_kwh'])
   self.assertTrue(report['actual_days'][1]['future'])
   self.assertEqual(len(report['estimates']),2)
