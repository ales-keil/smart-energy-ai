"""N14-10: local published price statistics and early safe night readiness."""
import datetime as dt,unittest,copy
from test_live_110 import DEFAULT,fixtures,epoch,own_states,n,trusted_prices
from energie_ai_sim.engine import price_statistics as stats,ai_engine as ai,energy_preferences as pref,energy_plan_policy as policy
from energie_ai_sim.compare import calculate
from energie_ai_sim.financial_view import plan_day

class NightPrices140(unittest.TestCase):
 def test_complete_days_dst_partial_and_dedup(self):
  today=dt.date(2026,10,26);now=stats.day_bounds(today)[0]
  autumn=today-dt.timedelta(days=1);a,b=stats.day_bounds(autumn)
  prices={dt.datetime.fromtimestamp(t,stats.TZ).isoformat():9000 if stats.band(t) in ('morning','evening') else 1000 for t in range(a,b,900)}
  self.assertEqual(len(prices),100)
  m={};stats.observe(m,prices,now);before=copy.deepcopy(m);stats.observe(m,prices,now)
  self.assertEqual(m,before)
  one=dt.datetime.fromtimestamp(a,stats.TZ).isoformat();stats.observe(m,{one:99000},now)
  self.assertEqual(m,before)
  prev=autumn-dt.timedelta(days=1);t=stats.day_bounds(prev)[0]
  stats.observe(m,{dt.datetime.fromtimestamp(t,stats.TZ).isoformat():9000},now)
  s=stats.summary(m,now,7);self.assertEqual(s['days'],1);self.assertEqual(s['partial_days'],1)
  self.assertEqual(sum(r['quarters'] for r in s['bands'].values()),100)
  self.assertEqual(sum(r['pairs'] for r in s['bands'].values()),99)
  self.assertEqual(s['bands']['morning']['pct_15'],100)
  self.assertEqual(s['bands']['midday']['pct_15'],0)
  self.assertIsNone(stats.summary({},now,7)['bands']['morning']['pct_15'])
 def frame(self,**kw):
  t=epoch(2);raw,o=fixtures(t);raw[n.SOC]['state']='60'
  settings=dict(DEFAULT,kapacita=10,nabijeni_kw=3,prodej_kw=2,nt_do99=False,nocni_dve_faze=True,nocni_cil_soc=80,rezerva_dum=False,vykon_rezim=pref.FIXED,spotreba_kw=.1,spotreba_rezim='Pevná spotřeba')
  settings.update(kw);s=own_states(raw,t,o,settings)
  return s,t,n.hdo_info(s,t),trusted_prices(s,t)
 def test_early_high_soc_and_midday_price(self):
  s,t,h,prices=self.frame()
  prices={k:(18000 if dt.datetime.fromisoformat(k).hour==12 else 1000) for k in prices}
  p=ai.optimize(s,h,prices,{},t,include_boost=False)
  self.assertTrue(p['night_priority']);self.assertEqual(p['night_readiness']['target_soc'],99)
  self.assertTrue(any(w['mode']=='charge' and w['night_stage']=='první' and w['end_soc']>80 for w in p['windows']),p['windows'])
  self.assertTrue(any(w['mode']=='sell' and epoch(12)<=w['start']<epoch(13) for w in p['windows']))
  self.assertTrue(all(w['end']<=epoch(6,25) or w['start']>=epoch(16,55) for w in p['windows'] if w['mode']=='charge'))
 def test_unknown_prices_no_fake_sale_and_strict_gate(self):
  s,t,h,prices=self.frame(nt_do99=True)
  prices={k:1000 for k in prices if t<=dt.datetime.fromisoformat(k).timestamp()<epoch(6)}
  p=calculate(s,t,{},h,prices)
  self.assertEqual(p['horizon_end'],epoch(6));self.assertFalse(any(w['mode']=='sell' for w in p['windows']))
  self.assertTrue(any(x['reason']=='incomplete_prices_reserve' for x in p['night_readiness']['price_coverage']))
  s[policy.ECON]={'state':policy.MODES[0]};s[policy.MIN]={'state':'10000'}
  q=calculate(s,t,{},h,prices)
  self.assertTrue(q['economics']['ok']);self.assertFalse(any(w['mode']=='sell' for w in q['windows']))
  self.assertTrue(all(w.get('reserve_charge') for w in q['windows'] if w['mode']=='charge'))
 def test_financial_upper_bound_not_forecast(self):
  p=dict(horizon_end=3600,windows=[dict(mode='charge',start=0,end=3600,power=2,charge_command_ceiling_kw=12,end_soc=70)],economics=dict(buy_price=3.5))
  r=plan_day(p,dict(start=0,end=3600,date='x'))
  self.assertEqual(r['buy_kwh'],12);self.assertEqual(r['cost'],42)
 def test_checkpoint_exact_and_bounded_history(self):
  s,t,h,prices=self.frame()
  prices={k:(18000 if dt.datetime.fromisoformat(k).hour==12 else 1000) for k in prices}
  p=ai.optimize(s,h,prices,{},t,include_boost=False)
  q=p['night_readiness']
  self.assertTrue(q['checkpoints']);self.assertTrue(all(x['soc'] is not None and 0<=x['soc']<=99.1 for x in q['checkpoints']))
  self.assertLessEqual(q['planned_charge_kwh'],sum((w['end']-w['start'])*w['power']/3600 for w in p['windows'] if w['mode']=='charge')+1e-4)
  m={};today=dt.datetime.fromtimestamp(t,stats.TZ).date()
  for i in range(100):
   day=today-dt.timedelta(days=i);a,b=stats.day_bounds(day)
   m.setdefault(stats.KEY,{})[day.isoformat()]={str(v):1000 for v in range(a,b,900)}
  stats.observe(m,{},t)
  self.assertEqual(len(m[stats.KEY]),91)
  self.assertEqual(stats.summary(m,t,7)['days'],90)
