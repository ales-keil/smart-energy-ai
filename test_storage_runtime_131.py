"""Runtime-adapter regression with real SQLite and offline configuration."""
import json
import pathlib
import tempfile
import unittest
from contextlib import closing
from test_live_110 import DEFAULT,MODE_DEFAULT
from energie_ai_sim.journal import Journal
from energie_ai_sim.storage_runtime import activate,active_storage,save_checkpoint,store_model,load_model,decode_config
from energie_ai_sim.runtime_audit import append_log

class RuntimeStorageTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.j=Journal(self.temp.name,{'paired':False,'entities':{'soc':'sensor.old'}})

    def test_clean_activation_config_restart_and_mapping(self):
        settings,modes,first=activate(self.j,DEFAULT,MODE_DEFAULT)
        self.assertIsNotNone(active_storage(self.j.folder))
        self.assertFalse((self.j.folder/'backup').exists())
        settings['nabijeni_kw']=5
        checkpoint={'mode':'SIM','snapshot':{},'pending':None,'settings':settings,'mode_config':modes}
        save_checkpoint(self.j,self.j.folder/'live_state.json',checkpoint,settings,modes)
        second=self.j.config_revision
        self.assertNotEqual(first,second)
        save_checkpoint(self.j,self.j.folder/'live_state.json',checkpoint,settings,modes)
        self.assertEqual(second,self.j.config_revision)
        self.j.options['entities']['soc']='sensor.new'
        # Old physical file settings must not override DB authority.
        stale=dict(DEFAULT,nabijeni_kw=7)
        saved,_,third=activate(self.j,stale,MODE_DEFAULT)
        self.assertEqual(saved['nabijeni_kw'],5)
        self.assertNotEqual(third,second)
        old=self.j.revisions.get(first)
        self.assertEqual(decode_config(old['config'])[2]['entities']['soc'],'sensor.old')
        self.assertEqual(decode_config(self.j.revisions.current()['config'])[2]['entities']['soc'],'sensor.new')

    def test_model_roundtrip_versions(self):
        activate(self.j,DEFAULT,MODE_DEFAULT)
        self.assertIsNone(load_model(self.j.storage))
        first=store_model(self.j.storage,{'capacity_kwh':48})
        self.assertEqual(first,store_model(self.j.storage,{'capacity_kwh':48}))
        self.assertNotEqual(first,store_model(self.j.storage,{'capacity_kwh':49}))
        self.assertEqual(load_model(self.j.storage),{'capacity_kwh':49})

    def test_db_log_export_and_clear(self):
        import zipfile
        from energie_ai_sim.runtime_audit import write_log_archive,clear_diagnostics
        activate(self.j,DEFAULT,MODE_DEFAULT)
        append_log(self.j.folder,'runtime.jsonl',{'ts':1,'event':'new','token':'secret'})
        self.assertFalse((self.j.folder/'runtime.jsonl').exists())
        with self.j.storage.transaction() as db:
            digest,=db.execute('SELECT payload_hash FROM runtime_events').fetchone()
            self.assertEqual(self.j.storage.get(db,digest)['token'],'[REDACTED]')
        path=self.j.folder/'test.zip'
        with zipfile.ZipFile(path,'w') as z:write_log_archive(z,self.j.folder)
        with zipfile.ZipFile(path) as z:self.assertIn(b'"new"',z.read('db_runtime.jsonl'))
        clear_diagnostics(self.j.folder)
        self.assertEqual(self.j.storage.stats()['counts']['runtime_events'],0)
        self.assertEqual(self.j.storage.stats()['counts']['config_revisions'],1)

    def test_backup_restore_preserves_new_history(self):
        from energie_ai_sim.data_backup import maintenance
        settings,modes,_=activate(self.j,DEFAULT,MODE_DEFAULT)
        store_model(self.j.storage,{'capacity_kwh':48})
        backup=maintenance(self.j,'backup',settings,modes)
        append_log(self.j.folder,'runtime.jsonl',{'ts':1,'event':'after_backup'})
        store_model(self.j.storage,{'capacity_kwh':49})
        result=maintenance(self.j,'restore',settings,modes,pathlib.Path(backup['path']).name)
        self.assertEqual(load_model(self.j.storage),{'capacity_kwh':48})
        self.assertEqual(self.j.storage.stats()['counts']['runtime_events'],1)
        self.assertEqual(self.j.storage.stats()['counts']['model_revisions'],3)
        pathlib.Path(result['marker']).unlink()

    def test_missing_active_db_fails_closed(self):
        activate(self.j,DEFAULT,MODE_DEFAULT)
        self.j.path.unlink()
        with self.assertRaises(ValueError):active_storage(self.j.folder)
        with self.assertRaises(OSError):
            append_log(self.j.folder,'runtime.jsonl',{'event':'db_missing'})
        self.assertIn('db_missing',(self.j.folder/'emergency_runtime.jsonl').read_text())
        self.assertFalse(self.j.path.exists())

class UnsafeHistoricalRevision(unittest.TestCase):
 def test_legacy_sale_after_sqlite_corrected_as_new_revision(self):
  from energie_ai_sim.revisions import Revisions
  from energie_ai_sim.storage_runtime import activate
  with tempfile.TemporaryDirectory() as d:
   j=Journal(d,{'paired':False})
   _,_,first=activate(j,DEFAULT,MODE_DEFAULT)
   old=j.revisions.get(first)['config']
   old['manual']['parameters:sale_after']=500
   old['manual']['enabled:manual_sale']=True
   # Simulate the former validator, not a bypass in today's production code.
   legacy=Revisions(j.storage,lambda x:x).save(old,expected=first,source='historical_fixture')
   _,modes,new=activate(j,DEFAULT,MODE_DEFAULT)
   self.assertTrue(j.safety_migration);self.assertNotEqual(new,legacy)
   self.assertEqual(modes['parameters']['sale_after'],20)
   self.assertFalse(modes['enabled']['manual_sale'])
   self.assertEqual(j.revisions.get(legacy)['config']['manual']['parameters:sale_after'],500)
   self.assertEqual(j.revisions.get(new)['source'],'safety_sale_after_upgrade')
   with self.assertRaises(ValueError):j.revisions.preview_restore(legacy,['manual'],expected=new)
   _,_,same=activate(j,DEFAULT,MODE_DEFAULT)
   self.assertFalse(j.safety_migration);self.assertEqual(same,new)
