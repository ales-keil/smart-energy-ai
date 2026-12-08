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

class Extension(unittest.TestCase):
 def test_midnight_and_dst_prices_and_tariff(self):
  day=dt.date(2026,10,25);t=dt.datetime.combine(day,dt.time(),TZ).timestamp()
  days=calendar_days(t,{dt.datetime.fromtimestamp(t,TZ).isoformat():0},{'calendar_intervals':[dict(start=t,end=t+450,tariff='NT'),dict(start=t+450,end=t+900,tariff='VT')]})
  self.assertEqual(len(days[0]['slots']),100);self.assertEqual(days[0]['slots'][0]['price'],0)
  self.assertEqual(days[0]['slots'][0]['tariff'],'mixed');self.assertEqual(days[0]['slots'][0]['nt_seconds'],450)
  self.assertIsNone(days[0]['slots'][1]['tariff'])
  self.assertEqual(days[0]['end'],days[1]['start'])
 def test_extension_preserves_approved_windows_and_requires_full_prices(self):
  from test_live_110 import fixtures
  from energie_ai_sim.live import own_states,trusted_prices,DEFAULT,n
  from energie_ai_sim.engine import energy_plan_policy as policy
  t=epoch(15);raw,opts=fixtures(t);s=own_states(raw,t,opts,DEFAULT)
  h=n.hdo_info(s,t);prices=trusted_prices(s,t)
  old=policy.commercial_plan(s,h,prices,{},t)
  before=copy.deepcopy(old);end=old['horizon_end']
  self.assertEqual(end,epoch(0)+86400)
  more={dt.datetime.fromtimestamp(x,TZ).isoformat():6000 for x in range(int(end),int(end+86400),900)}
  full={**prices,**more}
  missing=dict(full);missing.pop(next(iter(more)))
  self.assertIsNone(policy.extend_plan(old,s,h,missing,{},t))
  result=policy.extend_plan(old,s,h,full,{},t)
  self.assertIsNotNone(result)
  self.assertEqual(result['horizon_end'],end+86400)
  self.assertEqual(result['windows'][:len(old['windows'])],old['windows'])
  self.assertTrue(all(w.get('conditional') for w in result['windows'][len(old['windows']):]))
  self.assertEqual(old,before)
 def test_schedule_retry_after_midnight(self):
  from energie_ai_sim.engine import energy_plan_policy as p
  s={p.EXTEND:{'state':'on'},p.EXTEND_TIME:{'state':'14:30:00'}}
  self.assertEqual(p.extension_target({},s,epoch(14))[0],None)
  due,target=p.extension_target({},s,epoch(15))
  self.assertEqual(p.extension_target({'extension_pending_day':due},s,epoch(0)+86400+60),(due,target))
