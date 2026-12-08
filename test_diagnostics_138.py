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
