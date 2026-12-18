"""Section 22: diagnostic logs never mutate operational history."""
import json, tempfile, unittest, zipfile, hashlib
from pathlib import Path
from unittest.mock import patch
from energie_ai_sim.diagnostic_logs import search,export_logs
from energie_ai_sim.runtime_audit import clear_diagnostics,append_log,is_diagnostic_export
from energie_ai_sim.storage import Storage

class LogDiagnostics(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.folder=Path(self.tmp.name);self.now=1800000000
 def test_period_search_and_export(self):
  for age,level,event in [(86401,'ERROR','old'),(86400,'ERROR','edge'),(1,'INFO','new'),(-1,'ERROR','future')]:
   append_log(self.folder,'runtime.jsonl',dict(ts=self.now-age,level=level,event=event,token='private'))
  (self.folder/'live_events.jsonl').write_text('broken line\n',encoding='utf-8')
  r=search(self.folder,'24 hodin','ERROR',query='edge',now=self.now)
  self.assertEqual([x['event'] for x in r['rows']],['edge'])
  out=export_logs(self.folder,'24 hodin',self.now)
  self.assertEqual(out['records'],3);self.assertEqual(out['unknown_time'],1)
  with zipfile.ZipFile(out['path']) as z:
   rows=[json.loads(x) for x in z.read('logs.jsonl').splitlines()]
   self.assertEqual({x['event'] for x in rows},{'edge','new'})
   self.assertNotIn(b'private',z.read('logs.jsonl'))
   self.assertEqual(hashlib.sha256(z.read('logs.jsonl')).hexdigest(),out['files']['logs.jsonl']['sha256'])
   self.assertIn(b'broken line',z.read('unknown_time.jsonl'))
  self.assertTrue(is_diagnostic_export(Path(out['path']).name))
  self.assertTrue((self.folder/'runtime.jsonl').exists())
 def test_hourly_log_search_and_export(self):
  for age in (7201,7200,3601,3600,0):
   append_log(self.folder,'runtime.jsonl',dict(ts=self.now-age,level='INFO',event=str(age)))
  for period,expected in [('1 hodina',{'3600','0'}),('2 hodiny',{'7200','3601','3600','0'})]:
   self.assertEqual({x['event'] for x in search(self.folder,period,now=self.now)['rows']},expected)
   out=export_logs(self.folder,period,self.now)
   with zipfile.ZipFile(out['path']) as z:
    self.assertEqual({json.loads(x)['event'] for x in z.read('logs.jsonl').splitlines()},expected)
 def test_database_and_emergency(self):
  s=Storage(self.folder/'comparison.sqlite',min_free=0);s.initialize()
  s.append_event('runtime.jsonl',dict(ts=self.now-1,level='ERROR',event='db'))
  (self.folder/'emergency_runtime.jsonl').write_text(json.dumps(dict(ts=self.now-2,event='fallback'))+'\n')
  with patch('energie_ai_sim.diagnostic_logs.active_storage',return_value=s):
   r=search(self.folder,'Vše',now=self.now)
   self.assertEqual([x['event'] for x in r['rows']],['db','fallback'])
  with patch('energie_ai_sim.diagnostic_logs.active_storage',side_effect=OSError('unavailable')):
   r=export_logs(self.folder,'Vše',self.now)
   self.assertTrue(r['partial']);self.assertEqual(r['records'],1)
 def test_clear_only_diagnostics(self):
  (self.folder/'runtime.jsonl').write_text('{}\n')
  for name in ('live_state.json','learned_model.json','configuration.json'):
   (self.folder/name).write_text('{}')
  out=export_logs(self.folder,'Vše',self.now)
  result=clear_diagnostics(self.folder)
  self.assertFalse(Path(out['path']).exists());self.assertEqual(result['removed'],2)
  self.assertTrue((self.folder/'live_state.json').exists())
  self.assertTrue((self.folder/'learned_model.json').exists())
 def test_invalid_filter(self):
  with self.assertRaises(ValueError):search(self.folder,'invalid',now=self.now)
  with self.assertRaises(ValueError):search(self.folder,'Vše','INVALID',now=self.now)


from energie_ai_sim.storage_report import report,trend,DAY
class StorageDiagnostics(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.folder=Path(self.tmp.name)
  self.s=Storage(self.folder/'comparison.sqlite',min_free=0);self.s.initialize();self.t=1800000000
 def test_actual_size_compression_and_history(self):
  self.s.append_event('runtime.jsonl',dict(ts=self.t,event='test',detail='abc'*2000))
  (self.folder/'backup').mkdir();(self.folder/'backup'/'data_test.zip').write_bytes(b'1234')
  a=report(self.folder,self.t,sample=True,storage=self.s)
  self.assertTrue(a['available']);self.assertGreater(a['raw_bytes'],a['packed_bytes']);self.assertEqual(a['saved_bytes'],a['raw_bytes']-a['packed_bytes'])
  self.assertEqual(a['files']['archives'],4);self.assertEqual(a['counts']['runtime_events'],1)
  self.assertEqual(len(a['history']),1);self.assertIsNone(a['growth']['bytes_per_day'])
  self.assertEqual(len(report(self.folder,self.t+1,sample=True,storage=self.s)['history']),1)
  for day in (1,2):
   self.s.append_event('runtime.jsonl',dict(ts=self.t+day*DAY,event='day',detail=str(day)*6000))
   a=report(self.folder,self.t+day*DAY,sample=True,storage=self.s)
  self.assertEqual(len(a['history']),3);self.assertIsNotNone(a['growth']['bytes_per_day']);self.assertIn('365',a['growth']['projection'])
 def test_missing_database_no_fake_history(self):
  with patch('energie_ai_sim.storage_report.active_storage',side_effect=OSError('bad db')):
   a=report(self.folder,self.t)
  self.assertFalse(a['available']);self.assertEqual(a['history'],[]);self.assertIsNone(a['growth']['bytes_per_day']);self.assertTrue(a['issues'])
 def test_declining_payload_not_projected(self):
  points=[dict(ts=self.t+i*DAY,packed_bytes=300-i*100) for i in range(3)]
  a=trend(points,self.t+2*DAY);self.assertEqual(a['bytes_per_day'],-100);self.assertEqual(a['projection'],{})


from energie_ai_sim.journal import Journal
from energie_ai_sim.storage_runtime import activate,encode_config
from energie_ai_sim.live import DEFAULT
from energie_ai_sim.mode_coordinator import DEFAULT as MODES
from energie_ai_sim import revision_runtime as revisions
from energie_ai_sim.planning_history import write_run

class RevisionDiagnostics(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.j=Journal(self.tmp.name,{'paired':False})
  self.settings,self.modes,self.first=activate(self.j,DEFAULT,MODES)
  config=encode_config(dict(DEFAULT,kapacita=80,nakup_cena=4),MODES,self.j.options)
  self.second=self.j.revisions.save(config,expected=self.first,source='test')
  self.j.config_cache=config;self.j.config_revision=self.second
 def test_selective_restore_and_stale_preview(self):
  j=self.j;p=revisions.preview(j,self.first,['battery'],self.second)
  self.assertTrue(any(x['field']=='setting:kapacita' for x in p['changes']))
  self.assertFalse(any(x['field']=='setting:nakup_cena' for x in p['changes']))
  body=dict(revision=self.first,groups=['battery'],expected=self.second,token=p['token'],confirm='revision_restore')
  state=dict(mode='STOP',phase='idle',snapshot={},pending=None,plan={'windows':[1]},unrelated='preserved')
  result=revisions.restore_local(j,body,state,j.folder/'live_state.json')
  self.assertEqual(result['data']['settings']['kapacita'],DEFAULT['kapacita'])
  self.assertEqual(result['data']['settings']['nakup_cena'],4)
  self.assertEqual(result['data']['mode'],'STOP');self.assertEqual(result['data']['plan'],{});self.assertEqual(result['data']['unrelated'],'preserved')
  self.assertEqual(j.config_revision,result['revision']);self.assertEqual(j.revisions.get(self.second)['config']['battery']['setting:kapacita'],80)
  with self.assertRaises(ValueError):revisions.restore_local(j,body,state,j.folder/'live_state.json')
 def test_no_restore_active_or_tampered(self):
  p=revisions.preview(self.j,self.first,['battery'],self.second)
  body=dict(revision=self.first,groups=['battery'],expected=self.second,token=p['token'],confirm='revision_restore')
  for state in (dict(mode='LIVE'),dict(mode='STOP',snapshot={'x':1}),dict(mode='STOP',pending={'x':1})):
   with self.assertRaises(ValueError):revisions.restore_local(self.j,body,state,self.j.folder/'live_state.json')
  with self.assertRaises(ValueError):revisions.restore_local(self.j,dict(body,token='wrong'),dict(mode='STOP'),self.j.folder/'live_state.json')
  self.assertEqual(self.j.revisions.current()['id'],self.second)
 def test_history_names_diff_and_run_detail(self):
  j=self.j;revisions.label(j,self.second,'Test změny')
  with j.storage.transaction(write=True) as db:
   for i in range(53):
    write_run(db,dict(calculation_id='run-'+str(i),now=100+i,mode='SIM' if i%2 else 'LIVE',trigger='test',config_revision=self.second,inputs={'test':i},status='rejected',reason='test'))
  h=revisions.history(j);self.assertEqual(h['revisions'][0]['label'],'Test změny');self.assertEqual(len(h['runs']),50)
  older=revisions.history(j,run_before=h['run_before']);self.assertEqual(len(older['runs']),3)
  self.assertTrue(all(x['mode']=='SIM' for x in revisions.history(j,mode='SIM')['runs']))
  self.assertIn('"test": 52',revisions.detail(j,'run-52')['detail'])
  self.assertEqual(revisions.revision_detail(j,self.second)['parent_id'],self.first)


class FinalDiagnosticChecks(unittest.TestCase):
 def test_search_budget_counts_nonmatching_file_rows(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);now=1800000000
   (root/'runtime.jsonl').write_text(''.join(json.dumps(dict(ts=now-1,level='INFO',event='ignored'))+'\n' for _ in range(10001)))
   result=search(root,'Vše','ERROR',now=now)
   self.assertTrue(result['scan_incomplete']);self.assertEqual(result['scanned'],10000);self.assertEqual(result['rows'],[])
 def test_authoritative_sqlite_model_not_old_json(self):
  from energie_ai_sim.storage_runtime import store_model
  from energie_ai_sim.runtime_audit import storage_checks
  with tempfile.TemporaryDirectory() as d:
   j=Journal(d,{'paired':False});activate(j,DEFAULT,MODES)
   store_model(j.storage,{'capacity_kwh':49})
   j.model_path.write_text('broken old model')
   row=next(x for x in storage_checks(j.folder) if x['name']=='AI model')
   self.assertEqual(row['status'],'OK');self.assertIn('SQLite',row['detail'])
   with j.storage.transaction(write=True) as db:
    db.execute('UPDATE payloads SET data=zeroblob(packed_size) WHERE digest=(SELECT payload_hash FROM model_revisions ORDER BY id DESC LIMIT 1)')
   row=next(x for x in storage_checks(j.folder) if x['name']=='AI model')
   self.assertEqual(row['status'],'ERROR')

class RestoreController(unittest.IsolatedAsyncioTestCase):
 async def test_restore_stop_and_candidate_no_transport(self):
  from test_live_110 import FakeCo,epoch
  from energie_ai_sim.live import Live
  with tempfile.TemporaryDirectory() as d:
   co=FakeCo(d,epoch(2));j=co.journal;_,_,first=activate(j,DEFAULT,MODES)
   config=encode_config(dict(DEFAULT,kapacita=80),MODES,j.options)
   second=j.revisions.save(config,expected=first,source='test')
   j.config_cache=config;j.config_revision=second
   live=Live(co,j.folder);live.data.update(mode='STOP',settings=dict(DEFAULT,kapacita=80),mode_config=MODES)
   p=revisions.preview(j,first,['battery'],second);body=dict(revision=first,groups=['battery'],expected=second,token=p['token'],confirm='revision_restore',recalculate=True)
   with patch.object(j,'audited_preview_plan',return_value={'plan':{'windows':[]}}) as compute:
    result=await revisions.apply(live,body)
    self.assertTrue(compute.called)
   self.assertEqual(live.data['mode'],'STOP');self.assertEqual(live.settings()['kapacita'],DEFAULT['kapacita'])
   self.assertEqual(result['recalculation']['status'],'candidate');self.assertEqual(co.hass.services.calls,[])
   self.assertEqual(j.revisions.current()['id'],result['revision'])

class CompressedPayloadFault(unittest.TestCase):
 def test_damaged_compressed_log_still_exports_valid_evidence(self):
  with tempfile.TemporaryDirectory() as d:
   folder=Path(d);now=1800000000
   s=Storage(folder/'comparison.sqlite',min_free=0);s.initialize()
   s.append_event('runtime.jsonl',dict(ts=now-2,event='valid_evidence'))
   s.append_event('runtime.jsonl',dict(ts=now-1,event='damaged',detail='x'*4096))
   with s.transaction(write=True) as db:
    digest=db.execute("SELECT payload_hash FROM runtime_events WHERE event='damaged'").fetchone()[0]
    self.assertEqual(db.execute('SELECT codec FROM payloads WHERE digest=?',(digest,)).fetchone()[0],'zlib')
    db.execute('UPDATE payloads SET data=zeroblob(packed_size) WHERE digest=?',(digest,))
   with self.assertRaises(ValueError):s.check(full=True)
   with patch('energie_ai_sim.diagnostic_logs.active_storage',return_value=s):
    result=search(folder,'Vše',now=now)
    self.assertTrue(result['partial'])
    self.assertEqual([x['event'] for x in result['rows']],['valid_evidence'])
    out=export_logs(folder,'Vše',now)
   self.assertTrue(out['partial']);self.assertEqual(out['records'],1)
   with zipfile.ZipFile(out['path']) as z:
    self.assertIn(b'valid_evidence',z.read('logs.jsonl'))
   self.assertEqual(s.stats()['counts']['runtime_events'],2)
