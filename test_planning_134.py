import unittest
import datetime as dt
from test_live_110 import epoch
from energie_ai_sim.planning_history import calendar_days,own_timeline,TZ
from energie_ai_sim.mode_coordinator import DEFAULT
import copy
class Calendar(unittest.TestCase):
 def test_dst(self):
  for date,count in ((dt.date(2026,3,29),92),(dt.date(2026,10,25),100)):
   t=dt.datetime.combine(date,dt.time(),TZ).timestamp()
   days=calendar_days(t,{})
   self.assertEqual(len(days[0]['slots']),count)
   self.assertFalse(days[0]['complete'])
   self.assertEqual(days[0]['end'],days[1]['start'])
 def test_missing_prices_not_zero(self):
  days=calendar_days(epoch(2),{})
  self.assertIsNone(days[0]['slots'][0]['price'])
 def test_own_modes_without_legacy(self):
  cfg=copy.deepcopy(DEFAULT);cfg['enabled']['auto_grid']=True
  self.assertIn('Auto Grid',[r['owner'] for r in own_timeline(cfg,{}, {},epoch(2))])
