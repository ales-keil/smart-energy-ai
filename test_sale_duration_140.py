"""N14-07: same DP, safe baseline plus non-executable short candidates."""
import copy, datetime as dt, unittest
from unittest.mock import patch
from test_live_110 import DEFAULT, fixtures, epoch, own_states, n, valid_plan, action_for
from energie_ai_sim.compare import calculate,inputs
from energie_ai_sim.engine import energy_preferences as pref, energy_plan_policy as policy
from energie_ai_sim.live import clean_settings

class SaleDuration140(unittest.TestCase):
 def frame(self,values,now=None):
  t=epoch(8) if now is None else now
  raw,o=fixtures(t);raw[n.SOC]['state']='95'
  s=own_states(raw,t,o,dict(DEFAULT,kapacita=50,nt_do99=False,rezerva_dum=False))
  prices={dt.datetime.fromtimestamp(t+i*900,n.TZ).isoformat():v for i,v in enumerate(values)}
  return raw,s,t,inputs(s,t)[1],prices
 def test_isolated_peak_and_unchanged_executable_plan(self):
  raw,s,t,h,prices=self.frame([1000,12000,1000,1000,9000,9000,1000,1000])
  base=calculate(s,t,{},h,prices)
  for requested in ('AI','15 min'):
   q=copy.deepcopy(s);q[pref.SALE_DURATION]={'state':requested};before=copy.deepcopy(q)
   result=calculate(q,t,{},h,prices)
   self.assertEqual(q,before);self.assertEqual(result['windows'],base['windows'])
   info=result['sale_duration_comparison'];self.assertTrue(info['complete'],info)
   self.assertEqual(info['effective'],'30 min')
   alt=info['alternatives'][0]
   self.assertTrue(any(w['mode']=='sell' and w['start']==t+900 and w['end']==t+1800 for w in alt['windows']),alt)
   self.assertTrue(all(w['power']<=4.6 for w in alt['windows'] if w['mode']=='sell'))
   self.assertFalse(valid_plan(alt,t))
   self.assertIsNone(action_for(alt,q,raw,t+900,DEFAULT)[0])
   self.assertGreater(alt['objective_delta'],0)
 def test_contiguous_and_missing_price(self):
  raw,s,t,h,prices=self.frame([15000,15000,15000,15000,15000,15000])
  s[pref.SALE_DURATION]={'state':'15 min'}
  q=calculate(s,t,{},h,prices);alt=q['sale_duration_comparison']['alternatives'][0]
  sales=[w for w in alt['windows'] if w['mode']=='sell']
  self.assertEqual(len(sales),1);self.assertEqual(sales[0]['end']-sales[0]['start'],5400)
  del prices[dt.datetime.fromtimestamp(t+1800,n.TZ).isoformat()]
  q=calculate(s,t,{},h,prices)
  self.assertLessEqual(q['horizon_end'],t+1800)
 def test_timeout_keeps_baseline(self):
  raw,s,t,h,prices=self.frame([1000,12000,1000,9000,9000])
  original=policy._commercial_plan
  def run(snapshot,*a,**kw):
   if snapshot.get('__sale_length_experiment__'):raise TimeoutError('test')
   return original(snapshot,*a,**kw)
  s[pref.SALE_DURATION]={'state':'AI'}
  with patch.object(policy,'_commercial_plan',side_effect=run):q=calculate(s,t,{},h,prices)
  self.assertFalse(q['sale_duration_comparison']['complete']);self.assertTrue(valid_plan(q,t))
 def test_default_and_validation(self):
  self.assertEqual(clean_settings({})['sale_duration'],'30 min')
  with self.assertRaises(ValueError):clean_settings({'sale_duration':'5 min'})
