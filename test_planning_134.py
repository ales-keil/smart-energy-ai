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

class DayHistory(unittest.TestCase):
 def test_original_and_elapsed_survive_restart_and_stale(self):
  import tempfile,sqlite3
  from contextlib import closing
  from pathlib import Path
  from energie_ai_sim.journal import Journal
  from energie_ai_sim.planning_history import day_history
  t=epoch(2);day=calendar_days(t,{})[0]
  original={'created':t,'windows':[dict(start=t,end=t+1800,mode='charge',power=2,end_soc=70)]}
  updated={'created':t+900,'windows':[dict(start=t+900,end=t+1800,mode='hold',power=0,end_soc=55)]}
  def src(ident,plan,available=True):return {'candidate':dict(id=ident,plan=plan,available=available),'SIM':dict(id=None,plan={},available=False),'LIVE':dict(id=None,plan={},available=False)}
  with tempfile.TemporaryDirectory() as d:
   j=Journal(d,{})
   with closing(j.connect()) as db,db:
    day_history(db,day,t,src('first',original),dict(soc=40,soc_age=0,battery=-2,measured_ages={'battery':0}))
    day_history(db,day,t+900,src('second',updated),dict(soc=50,soc_age=0,battery=0,measured_ages={'battery':0}))
   reopened=Journal(d,{})
   with closing(reopened.connect()) as db,db:
    history=day_history(db,day,t+901,src(None,{},False),dict(soc=99,soc_age=-1,battery=100,measured_ages={'battery':301}))
   candidate=history['sources']['candidate']
   self.assertEqual(candidate['original']['id'],'first');self.assertEqual(candidate['latest']['id'],'second');self.assertTrue(candidate['stale'])
   self.assertEqual([w['mode'] for w in candidate['display_windows']],['charge','hold'])
   self.assertNotIn('end_soc',candidate['display_windows'][0])
   self.assertEqual(history['observations'][0]['soc'],40)
   self.assertIsNone(history['observations'][-1]['soc']);self.assertIsNone(history['observations'][-1]['battery'])
 def test_timeline_uses_controller_owner_and_stop(self):
  cfg=copy.deepcopy(DEFAULT);cfg['enabled']['auto_grid']=True
  t=epoch(2)
  rows=own_timeline(cfg,{}, {},t,dict(mode='LIVE',phase='run',owners=['auto_grid']))
  self.assertEqual(next(r for r in rows if r['mode']=='auto_grid')['status'],'Zapnuto – řadič běží')
  self.assertTrue(all(r['status']=='STOP – bez nového řízení' for r in own_timeline(cfg,{}, {},t,dict(mode='STOP'))))

class AuditLifecycle(unittest.TestCase):
 def test_explicit_preview_and_request_with_active_database(self):
  import tempfile,zipfile,json
  from test_shared_controller_132 import setup_frame
  from energie_ai_sim.journal import Journal
  from energie_ai_sim.storage_runtime import activate
  from energie_ai_sim.live import DEFAULT
  from energie_ai_sim.planning_history import read_runs,replay
  raw,t,opts,cfg=setup_frame('battery_ai')
  with tempfile.TemporaryDirectory() as d:
   j=Journal(d,opts);j.runtime_mode='LIVE';settings,modes,_=activate(j,DEFAULT,cfg);j.local_settings=settings;j.mode_config=modes
   j.preview_plan(raw,t,settings,modes)
   self.assertEqual(j.storage.stats()['counts']['plan_runs'],0)
   expected=j.audited_preview_plan(raw,t,settings,modes)['plan']
   j.request_candidate(raw,t,settings,modes,'request-test')
   j.tick(copy.deepcopy(raw),t)
   with j.storage.transaction() as db:
    runs=list(read_runs(db))
   preview=next(x for x in runs if x['trigger']=='ui_preview')
   self.assertEqual(replay(preview),expected)
   request=next(x for x in runs if x['run_id']=='request-test')
   calc=next(x for x in runs if x['trigger']=='manual_candidate')
   self.assertEqual(request['status'],'completed');self.assertEqual(calc['request_id'],'request-test')
   self.assertEqual(request['stored_result']['calculation_id'],calc['run_id'])
   self.assertIsNotNone(calc['revision_id'])
   with zipfile.ZipFile(j.export()) as z:
    exported=[json.loads(line) for line in z.read('plan_runs.jsonl').splitlines()]
    self.assertTrue(any(x['request_id']=='request-test' for x in exported))
 def test_terminal_status_is_written_once(self):
  import tempfile
  from pathlib import Path
  from energie_ai_sim.storage import Storage
  from energie_ai_sim.planning_history import write_run,finish_run,read_runs
  with tempfile.TemporaryDirectory() as d:
   s=Storage(Path(d)/'db',min_free=0);s.initialize()
   with s.transaction(write=True) as db:
    write_run(db,dict(calculation_id='run',now=1,mode='LIVE',status='proposed'))
    finish_run(db,'run','accepted',2,'persisted',{'plan_id':'p'})
   with s.transaction() as db:
    row=next(read_runs(db));self.assertEqual(row['status'],'accepted');self.assertEqual(row['completed'],2);self.assertEqual(row['stored_result'],{'plan_id':'p'})
   with self.assertRaises(ValueError):
    with s.transaction(write=True) as db:finish_run(db,'run','accepted',3,'duplicate')

class AdaptiveAudit(unittest.IsolatedAsyncioTestCase):
 async def test_real_request_completion_and_stop_cancellation(self):
  import tempfile
  from unittest.mock import patch
  from test_shared_controller_132 import setup_frame
  from test_live_110 import FakeCo,make_plan
  from energie_ai_sim.live import Live,DEFAULT
  from energie_ai_sim.storage_runtime import activate
  from energie_ai_sim.adaptive_runtime import request_manual,update
  from energie_ai_sim.planning_history import read_runs
  raw,t,opts,cfg=setup_frame('battery_ai')
  with tempfile.TemporaryDirectory() as d:
   co=FakeCo(d,t);co.s=raw;co.journal.options=opts
   settings,modes,_=activate(co.journal,DEFAULT,cfg)
   l=Live(co,co.journal.folder);old=make_plan('charge',t,t+3600)
   l.data.update(mode='LIVE',native=True,settings=settings,mode_config=modes,plan=old,plan_id='old')
   def proposal(raw,now,opts,cfg,settings,old,ctx,*args):
    ctx.pop('manual_request');return copy.deepcopy(old),'manual'
   with patch('energie_ai_sim.adaptive_runtime.time.time',return_value=t),patch('energie_ai_sim.adaptive_runtime.propose',side_effect=proposal),patch('energie_ai_sim.native_runtime.errors',return_value=[]):
    await request_manual(l,t,'first')
    await update(l,copy.deepcopy(raw),t)
    await request_manual(l,t+1,'second')
    await l.command({'command':'stop'})
   with co.journal.storage.transaction() as db:runs=list(read_runs(db))
   first=next(x for x in runs if x['trigger']=='manual_request' and x['request_id']=='first')
   second=next(x for x in runs if x['trigger']=='manual_request' and x['request_id']=='second')
   calculation=next(x for x in runs if x['trigger']=='adaptive')
   self.assertEqual(first['status'],'completed');self.assertEqual(second['status'],'cancelled')
   self.assertTrue(calculation['adopted']);self.assertEqual(calculation['request_id'],'first')
   self.assertEqual(first['stored_result']['calculation_id'],calculation['run_id'])
   self.assertFalse(co.hass.services.calls)

class VariantEvidence(unittest.TestCase):
 def test_timeout_variant_has_explicit_status(self):
  from unittest.mock import patch
  from test_live_110 import fixtures
  from energie_ai_sim.live import own_states,trusted_prices,DEFAULT,n
  from energie_ai_sim.compare import calculate
  raw,opts=fixtures(epoch(2));t=epoch(2);s=own_states(raw,t,opts,DEFAULT);trace=[]
  with patch('energie_ai_sim.engine.ai_engine.optimize',side_effect=TimeoutError('test deadline')):
   with self.assertRaises(TimeoutError):calculate(s,t,{},n.hdo_info(s,t),trusted_prices(s,t),trace)
  self.assertTrue(any(v.get('status')=='incomplete' and v.get('variant') for v in trace))
 def test_trace_not_embedded_in_plan(self):
  from test_shared_controller_132 import setup_frame
  from energie_ai_sim.planning_runtime import candidate
  from energie_ai_sim.live import DEFAULT
  raw,t,opts,cfg=setup_frame('battery_ai');trace=[]
  plan,_=candidate(raw,t,opts,cfg,DEFAULT,{},trace)
  self.assertTrue(trace);self.assertNotIn('evaluated_variants',plan)
 def test_dedup_and_restart_cancels_unconfirmed(self):
  import tempfile
  from energie_ai_sim.journal import Journal
  from energie_ai_sim.storage_runtime import activate,store_model
  from energie_ai_sim.live import DEFAULT as SETTINGS
  from energie_ai_sim.planning_history import read_runs
  with tempfile.TemporaryDirectory() as d:
   j=Journal(d,{'paired':False})
   activate(j,SETTINGS,DEFAULT);model={'capacity_kwh':48};store_model(j.storage,model)
   old={'windows':[]};variants=[{'variant':'x','status':'incomplete'}]
   j.record_calculation(dict(calculation_id='pending',now=1,mode='SIM',model=model,previous_plan=old,variants=variants,status='requested'))
   with j.storage.transaction() as db:
    key=db.execute('SELECT inputs_hash FROM plan_runs WHERE id=?',('pending',)).fetchone()[0]
    stored=j.storage.get(db,key)
    self.assertNotIn('model',stored);self.assertNotIn('previous_plan',stored);self.assertNotIn('variants',stored)
    row=next(read_runs(db));self.assertEqual(row['model'],model);self.assertEqual(row['previous_plan'],old);self.assertEqual(row['variants'],variants)
   activate(j,SETTINGS,DEFAULT)
   with j.storage.transaction() as db:
    row=next(read_runs(db));self.assertEqual(row['status'],'cancelled')
   self.assertTrue(j.storage.check(full=True))
