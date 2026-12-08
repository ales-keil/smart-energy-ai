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

class PlanStorage(unittest.TestCase):
 def test_deduplicated_audit_and_variants(self):
  import tempfile
  from pathlib import Path
  from energie_ai_sim.storage import Storage
  from energie_ai_sim.planning_history import write_run,read_runs
  with tempfile.TemporaryDirectory() as d:
   storage=Storage(Path(d)/'db',min_free=0);storage.initialize()
   record=dict(calculation_id='a',now=epoch(2),mode='SIM',trigger='manual',model={},previous_plan={},result={'windows':[]},variants=[{'variant':'x','accepted':False}],accepted=False)
   with storage.transaction(write=True) as db:write_run(db,record)
   with storage.transaction() as db:
    result=list(read_runs(db))
    self.assertEqual(result[0]['status'],'rejected')
    self.assertEqual(result[0]['stored_variants'],record['variants'])
   self.assertTrue(storage.check(full=True))
 def test_audit_failure_rolls_back(self):
  import tempfile,sqlite3
  from pathlib import Path
  from energie_ai_sim.storage import Storage
  from energie_ai_sim.planning_history import write_run
  with tempfile.TemporaryDirectory() as d:
   storage=Storage(Path(d)/'db',min_free=0);storage.initialize()
   record=dict(calculation_id='a',now=epoch(2),mode='SIM',trigger='manual',accepted=False,variants=[None])
   with self.assertRaises(AttributeError):
    with storage.transaction(write=True) as db:write_run(db,record)
   with storage.transaction() as db:
    self.assertEqual(db.execute('SELECT count(*) FROM plan_runs').fetchone()[0],0)

class Replay(unittest.TestCase):
 def test_candidate_replay(self):
  from test_shared_controller_132 import setup_frame
  from energie_ai_sim.planning_runtime import candidate
  from energie_ai_sim.planning_history import replay
  from energie_ai_sim.live import DEFAULT
  raw,t,opts,cfg=setup_frame('battery_ai')
  record=dict(trigger='ui_preview',inputs=raw,now=t,options=opts,mode_config=cfg,settings=DEFAULT,model={})
  expected=candidate(raw,t,opts,cfg,DEFAULT,{})[0]
  self.assertEqual(expected,replay(record))
