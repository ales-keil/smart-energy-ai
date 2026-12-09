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
        with self.assertRaises((OSError,__import__('sqlite3').Error)):self.j.connect()
        self.assertTrue(self.j.storage_fault)
        self.assertFalse(self.j.path.exists())
        restarted=Journal(self.temp.name,self.j.options)
        with self.assertRaises(OSError):restarted.connect()
        self.assertFalse(self.j.path.exists())

    def test_replaced_active_database_is_not_initialized(self):
        import sqlite3
        activate(self.j,DEFAULT,MODE_DEFAULT)
        self.j.path.unlink()
        with closing(sqlite3.connect(self.j.path)) as db,db:
            db.execute('CREATE TABLE unrelated(a)')
        before=self.j.path.read_bytes()
        with self.assertRaises((ValueError,sqlite3.Error)):self.j.connect()
        self.assertTrue(self.j.storage_fault)
        self.assertEqual(self.j.path.read_bytes(),before)
        with closing(sqlite3.connect(self.j.path)) as db:
            self.assertEqual(db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(),[('unrelated',)])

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

class OnlineSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.j=Journal(self.temp.name,{'paired':False})
        self.settings,self.modes,self.rev=activate(self.j,DEFAULT,MODE_DEFAULT)

    def test_wal_writer_and_snapshot_revision_consistency(self):
        import zipfile
        from unittest.mock import patch
        from energie_ai_sim import data_backup
        from energie_ai_sim.storage import Storage
        from energie_ai_sim.revisions import Revisions
        from energie_ai_sim.storage_runtime import validate_config
        j=self.j
        first=store_model(j.storage,{'capacity_kwh':48})
        append_log(j.folder,'runtime.jsonl',{'ts':1,'event':'before_snapshot'})
        original=data_backup.check_space
        changed=[]
        def during_copy(folder,required=0):
            if not changed:
                self.assertFalse(j.lock.locked())
                with j.lock:
                    store_model(j.storage,{'capacity_kwh':49})
                    config=j.revisions.current()['config']
                    config['battery']['setting:nabijeni_kw']=5
                    changed.append(j.revisions.save(config,expected=self.rev,source='concurrent_test'))
                    append_log(j.folder,'runtime.jsonl',{'ts':2,'event':'after_snapshot'})
            return original(folder,required)
        with patch.object(data_backup,'check_space',side_effect=during_copy):
            result=data_backup.backup(j,self.settings,self.modes)
        self.assertTrue(changed)
        stage=j.folder/'verified'
        meta=data_backup.extract(pathlib.Path(result['path']),stage)
        self.assertEqual(meta['config_revision'],self.rev)
        self.assertEqual(meta['model_revision'],first)
        snapshot=Storage(stage/'comparison.sqlite')
        self.assertEqual(load_model(snapshot),{'capacity_kwh':48})
        self.assertEqual(Revisions(snapshot,validate_config).current()['id'],self.rev)
        self.assertEqual(json.loads((stage/'learned_model.json').read_text()),{'capacity_kwh':48})
        self.assertEqual(load_model(j.storage),{'capacity_kwh':49})
        with zipfile.ZipFile(result['path']) as z:
            audit=z.read('audit/db_runtime.jsonl')
            self.assertIn(b'before_snapshot',audit)
            self.assertNotIn(b'after_snapshot',audit)
        self.assertTrue(snapshot.check(full=True))

    def test_low_space_and_corrupt_payload_do_not_publish(self):
        import shutil
        from unittest.mock import patch
        from energie_ai_sim import data_backup
        j=self.j
        store_model(j.storage,{'capacity_kwh':48})
        good=data_backup.backup(j,self.settings,self.modes)
        directory=j.folder/'backup'
        latest=(directory/'latest_data.json').read_bytes()
        files=set(directory.iterdir())
        with patch.object(data_backup.shutil,'disk_usage',return_value=shutil._ntuple_diskusage(1024,1024,0)):
            with self.assertRaises(OSError):data_backup.backup(j,self.settings,self.modes)
        self.assertEqual(set(directory.iterdir()),files)
        self.assertEqual((directory/'latest_data.json').read_bytes(),latest)
        with j.storage.transaction(write=True) as db:
            db.execute("UPDATE payloads SET data=zeroblob(packed_size) WHERE digest=(SELECT payload_hash FROM model_revisions ORDER BY id DESC LIMIT 1)")
        with self.assertRaises((ValueError,TypeError,KeyError,__import__('zlib').error)):
            data_backup.backup(j,self.settings,self.modes)
        self.assertEqual(set(directory.iterdir()),files)
        self.assertEqual((directory/'latest_data.json').read_bytes(),latest)
        self.assertTrue(pathlib.Path(good['path']).is_file())

    def test_model_only_backup_uses_export_lock_and_validates_before_publish(self):
        import shutil
        from unittest.mock import patch
        from energie_ai_sim import model_store
        j=self.j
        store_model(j.storage,{'capacity_kwh':48})
        original=model_store.atomic
        changed=[]
        def concurrent_write(path,record):
            self.assertTrue(j.export_lock.locked())
            self.assertFalse(j.lock.locked())
            if not changed:
                with j.lock:changed.append(store_model(j.storage,{'capacity_kwh':49}))
            return original(path,record)
        with patch.object(model_store,'atomic',side_effect=concurrent_write):
            latest=pathlib.Path(model_store.maintenance(j,'backup'))
        self.assertTrue(changed)
        self.assertEqual(model_store.validate(model_store.read_model(latest)),{'capacity_kwh':48})
        self.assertEqual(load_model(j.storage),{'capacity_kwh':49})
        files=set(latest.parent.iterdir());before=latest.read_bytes()
        with patch.object(model_store.shutil,'disk_usage',return_value=shutil._ntuple_diskusage(1024,1024,0)):
            with self.assertRaises(OSError):model_store.maintenance(j,'backup')
        def corrupt_latest(path,record):
            original(path,record)
            if path.name=='ai_model.json':path.write_text('{}')
        with patch.object(model_store,'atomic',side_effect=corrupt_latest):
            with self.assertRaises(ValueError):model_store.maintenance(j,'backup')
        self.assertEqual(set(latest.parent.iterdir()),files)
        self.assertEqual(latest.read_bytes(),before)

    def test_export_serialization_and_snapshot_timeout(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event,Lock
        from unittest.mock import patch
        from energie_ai_sim import data_backup
        j=self.j
        entered=Event();captured=Event()
        class TrackingLock:
            def __init__(self):self.lock=Lock()
            def __enter__(self):
                entered.set();self.lock.acquire()
            def __exit__(self,*args):self.lock.release()
        lock=TrackingLock();j.export_lock=lock
        capture=data_backup.capture
        def probe(*args):
            captured.set()
            return capture(*args)
        with ThreadPoolExecutor(max_workers=1) as pool,patch.object(data_backup,'capture',side_effect=probe):
            lock.lock.acquire()
            try:
                future=pool.submit(data_backup.backup,j,self.settings,self.modes)
                self.assertTrue(entered.wait(5))
                self.assertFalse(captured.is_set())
            finally:lock.lock.release()
            result=future.result(timeout=10)
        self.assertTrue(captured.is_set())
        directory=j.folder/'backup';latest=directory/'latest_data.json';before=latest.read_bytes()
        files=set(directory.iterdir())
        with patch.object(data_backup.time,'monotonic',side_effect=[0,121]):
            with self.assertRaises(TimeoutError):data_backup.backup(j,self.settings,self.modes)
        self.assertEqual(set(directory.iterdir()),files)
        self.assertEqual(latest.read_bytes(),before)
        self.assertTrue(pathlib.Path(result['path']).is_file())

class RestoreSafetyTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.j=Journal(self.temp.name,{'paired':False})
        self.settings,self.modes,self.rev=activate(self.j,DEFAULT,MODE_DEFAULT)

    def test_restore_and_restart_rollback_keep_new_history(self):
        from energie_ai_sim.data_backup import maintenance
        from energie_ai_sim.live import atomic
        j=self.j
        store_model(j.storage,{'capacity_kwh':48,'charge_session':{'old':1}})
        old=maintenance(j,'backup',self.settings,self.modes)
        settings=dict(self.settings,nabijeni_kw=5)
        checkpoint={'mode':'SIM','phase':'idle','snapshot':{},'pending':None,'settings':settings,'mode_config':self.modes}
        save_checkpoint(j,j.folder/'live_state.json',checkpoint,settings,self.modes)
        store_model(j.storage,{'capacity_kwh':49,'test_session':{'old':2}})
        ledger={'days':{'2026-12-08':{'cost':123}},'lots':[{'dc':2,'cost':5}],'sample':{'ts':10}}
        with j.storage.transaction(write=True) as db:
            db.execute("INSERT INTO samples(id,ts,data,matched) VALUES(99,123,?,0)",(b'new',))
            db.execute("INSERT INTO monitor VALUES('live_ledger',?)",(json.dumps(ledger),))
        result=maintenance(j,'restore',settings,self.modes,pathlib.Path(old['path']).name)
        self.assertEqual(load_model(j.storage),{'capacity_kwh':48})
        self.assertEqual(decode_config(j.revisions.current()['config'])[0],self.settings)
        self.assertTrue(pathlib.Path(result['marker']).exists())
        def verify_history(storage):
            with storage.transaction() as db:
                self.assertEqual(db.execute('SELECT data FROM samples WHERE id=99').fetchone(),(b'new',))
                current=json.loads(db.execute("SELECT value FROM monitor WHERE key='live_ledger'").fetchone()[0])
                self.assertEqual(current['days'],ledger['days'])
                self.assertEqual(current['restore_inventory_history'][0]['lots'],ledger['lots'])
                self.assertEqual(current['lots'],[])
                self.assertFalse(current['inventory_initialized'])
                self.assertNotIn('sample',current)
        verify_history(j.storage)
        # Startup rollback while the original recovery journal remains safe.
        restarted=Journal(self.temp.name,j.options)
        self.assertEqual(load_model(restarted.storage),{'capacity_kwh':49})
        self.assertFalse(pathlib.Path(result['marker']).exists())
        saved,_,_=activate(restarted,DEFAULT,MODE_DEFAULT)
        self.assertEqual(saved,settings)
        verify_history(restarted.storage)
        first=restarted.storage.stats()['counts']
        again=Journal(self.temp.name,j.options)
        self.assertEqual(again.storage.stats()['counts'],first)

    def test_physical_recovery_and_bad_model_refuse_without_mutation(self):
        from energie_ai_sim.data_backup import maintenance
        from energie_ai_sim.model_store import maintenance as model_maintenance
        from energie_ai_sim.live import atomic
        j=self.j
        store_model(j.storage,{'capacity_kwh':48})
        old=maintenance(j,'backup',self.settings,self.modes)
        latest=pathlib.Path(model_maintenance(j,'backup'))
        store_model(j.storage,{'capacity_kwh':49})
        latest.write_text('{"schema":1,"model":{"capacity_kwh":999},"sha256":"bad"}')
        counts=j.storage.stats()['counts']
        with self.assertRaises(ValueError):model_maintenance(j,'restore')
        self.assertEqual(j.storage.stats()['counts'],counts)
        self.assertEqual(load_model(j.storage),{'capacity_kwh':49})
        path=j.folder/'live_state.json'
        atomic(path,{'mode':'STOP','phase':'restore','snapshot':{'number.test':25},'pending':None})
        before=path.read_bytes()
        with self.assertRaises(ValueError):maintenance(j,'restore',self.settings,self.modes,pathlib.Path(old['path']).name)
        self.assertEqual(path.read_bytes(),before)
        self.assertFalse((j.folder/'restore_pending.json').exists())
        self.assertEqual(load_model(j.storage),{'capacity_kwh':49})

    def test_model_reset_fault_retains_previous_revision(self):
        from unittest.mock import patch
        from energie_ai_sim.model_store import maintenance
        j=self.j
        store_model(j.storage,{'capacity_kwh':48})
        counts=j.storage.stats()['counts']
        with patch('energie_ai_sim.storage_runtime.store_model',side_effect=OSError('injected')):
            with self.assertRaises(OSError):maintenance(j,'reset')
        self.assertEqual(load_model(j.storage),{'capacity_kwh':48})
        self.assertEqual(j.storage.stats()['counts'],counts)
        maintenance(j,'reset')
        self.assertEqual(load_model(j.storage),{})
        self.assertEqual(j.storage.stats()['counts']['model_revisions'],counts['model_revisions']+1)

    def test_bad_rollback_marker_does_not_hide_physical_recovery(self):
        from energie_ai_sim.live import Live,atomic
        from test_live_110 import FakeCo,epoch
        from unittest.mock import patch
        j=self.j
        path=j.folder/'live_state.json'
        atomic(path,{'mode':'STOP','phase':'restore','snapshot':{'number.test':25},'pending':None})
        marker=j.folder/'restore_pending.json'
        marker.write_text('{"archive":"before_restore_missing.zip"}')
        before=path.read_bytes()
        with patch('energie_ai_sim.journal.LOG.exception'):
            co=FakeCo(self.temp.name,epoch(2))
        live=Live(co,co.journal.folder)
        self.assertTrue(co.journal.restore_fault)
        self.assertTrue(live.maintenance_fault)
        self.assertEqual(live.data['mode'],'STOP')
        self.assertEqual(live.data['phase'],'restore')
        self.assertEqual(live.data['snapshot'],{'number.test':25})
        self.assertEqual(path.read_bytes(),before)
        self.assertTrue(marker.exists())
        with self.assertRaises(ValueError):activate(co.journal,DEFAULT,MODE_DEFAULT)

class RestoreControllerTests(unittest.IsolatedAsyncioTestCase):
    async def test_unconfirmed_audit_rolls_back_without_live_or_device_calls(self):
        from test_live_110 import FakeCo,epoch
        from energie_ai_sim.live import Live
        with tempfile.TemporaryDirectory() as d:
            co=FakeCo(d,epoch(2));j=co.journal;j.options={'paired':False}
            settings,modes,_=activate(j,DEFAULT,MODE_DEFAULT)
            live=Live(co,j.folder)
            live.data.update(settings=settings,mode_config=modes)
            await live.persist()
            store_model(j.storage,{'capacity_kwh':48})
            await live.command({'command':'data_backup','confirm':'data_backup'})
            live.data['settings']=dict(settings,nabijeni_kw=5)
            await live.persist()
            store_model(j.storage,{'capacity_kwh':49})
            original=live.event
            async def fail(kind,**data):
                if kind=='data_restore_committing':return False
                return await original(kind,**data)
            live.event=fail
            with self.assertRaises(OSError):
                await live.command({'command':'data_restore','confirm':'data_restore'})
            self.assertEqual(live.data['mode'],'STOP')
            self.assertTrue(live.maintenance_fault)
            self.assertEqual(live.settings()['nabijeni_kw'],5)
            self.assertEqual(decode_config(j.revisions.current()['config'])[0]['nabijeni_kw'],5)
            self.assertEqual(load_model(j.storage),{'capacity_kwh':49})
            self.assertFalse((j.folder/'restore_pending.json').exists())
            self.assertFalse(co.hass.services.calls)

class ActivationCrashTests(unittest.TestCase):
    def test_crash_after_db_activation_before_guard_is_idempotent(self):
        from unittest.mock import patch
        from energie_ai_sim.storage_runtime import GUARD
        from energie_ai_sim.live import atomic
        from energie_ai_sim.storage_upgrade import completed
        with tempfile.TemporaryDirectory() as d:
            j=Journal(d,{'paired':False})
            j.folder.mkdir()
            with closing(j.connect()) as db,db:
                db.execute("INSERT INTO monitor VALUES('upgrade_marker','preserved')")
            j.model_path.write_text('{"capacity_kwh":48}')
            (j.folder/'runtime.jsonl').write_text('{"ts":1,"event":"legacy_marker"}\n')
            def fail(path,data):
                if path.name==GUARD:raise OSError('injected guard failure')
                return atomic(path,data)
            with patch('energie_ai_sim.live.atomic',side_effect=fail):
                with self.assertRaises(OSError):activate(j,DEFAULT,MODE_DEFAULT)
            self.assertFalse((j.folder/GUARD).exists())
            storage=active_storage(j.folder)
            self.assertIsNotNone(storage)
            manifest=completed(storage)
            archives=list((j.folder/'backup').glob('before_storage_131_*.zip'))
            self.assertEqual(len(archives),1)
            counts=storage.stats()['counts']
            restarted=Journal(d,j.options)
            _,_,revision=activate(restarted,DEFAULT,MODE_DEFAULT)
            self.assertTrue((j.folder/GUARD).exists())
            self.assertEqual(revision,manifest['config_revision'])
            self.assertEqual(completed(restarted.storage),manifest)
            self.assertEqual(restarted.storage.stats()['counts'],counts)
            self.assertEqual(load_model(restarted.storage),{'capacity_kwh':48})
            self.assertEqual(list((j.folder/'backup').glob('before_storage_131_*.zip')),archives)
            with restarted.storage.transaction() as db:
                self.assertEqual(db.execute("SELECT value FROM monitor WHERE key='upgrade_marker'").fetchone(),('preserved',))

class ModelSizeAuditTests(unittest.TestCase):
    def test_active_model_over_old_file_limit_is_backed_up(self):
        from energie_ai_sim.data_backup import maintenance,extract
        from energie_ai_sim.model_store import maintenance as model_maintenance,read_model,validate
        with tempfile.TemporaryDirectory() as d:
            j=Journal(d,{'paired':False})
            settings,modes,_=activate(j,DEFAULT,MODE_DEFAULT)
            model={'history':'x'*(16*1024*1024+1)}
            store_model(j.storage,model)
            latest=pathlib.Path(model_maintenance(j,'backup'))
            self.assertEqual(validate(read_model(latest)),model)
            archive=maintenance(j,'backup',settings,modes)
            stage=j.folder/'checked'
            extract(pathlib.Path(archive['path']),stage)
            self.assertEqual(read_model(stage/'learned_model.json'),model)

class TuvDataRestore140(unittest.TestCase):
    def test_backup_keeps_evidence_and_detaches_thermal_session(self):
        import json
        import sqlite3
        import zipfile
        import tempfile
        from contextlib import closing
        from pathlib import Path
        from energie_ai_sim.journal import Journal
        from energie_ai_sim.storage_runtime import activate,store_model,load_model
        from energie_ai_sim.data_backup import maintenance,physical_idle
        from energie_ai_sim.tuv_learning import KEY,blank
        from energie_ai_sim.preference_runtime import KEY as PREF_KEY,empty
        from energie_ai_sim.monitoring import put,get
        from energie_ai_sim.live import DEFAULT
        from energie_ai_sim.mode_coordinator import DEFAULT as MODES
        from test_tuv_config_140 import options
        with tempfile.TemporaryDirectory() as d:
            j=Journal(d,options())
            settings,modes,_=activate(j,DEFAULT,MODES)
            store_model(j.storage,{'capacity_kwh':48})
            thermal=blank();thermal['history']=[{'at':1}];thermal['previous']={'at':1}
            prefs=empty()
            with j.storage.transaction(write=True) as db:
                put(db,KEY,thermal);put(db,PREF_KEY,prefs)
            backup=maintenance(j,'backup',settings,modes)
            with zipfile.ZipFile(backup['path']) as z:
                self.assertIsNone(z.testzip())
                with tempfile.TemporaryDirectory() as tmp:
                    z.extract('comparison.sqlite',tmp)
                    with closing(sqlite3.connect(Path(tmp)/'comparison.sqlite')) as db:
                        self.assertEqual(get(db,KEY),thermal)
                        self.assertEqual(get(db,PREF_KEY),prefs)
            thermal['history'].append({'at':2});thermal['previous']={'at':2}
            prefs['revision']=1;prefs['enabled']=False
            with j.storage.transaction(write=True) as db:
                put(db,KEY,thermal);put(db,PREF_KEY,prefs)
            store_model(j.storage,{'capacity_kwh':49})
            j.tuv_cache={'stale':True};j.tuv_learning_cache={'stale':True}
            result=maintenance(j,'restore',settings,modes,Path(backup['path']).name)
            self.assertEqual(load_model(j.storage),{'capacity_kwh':48})
            with j.storage.transaction() as db:
                self.assertEqual(get(db,KEY),dict(thermal,previous=None))
                self.assertEqual(get(db,PREF_KEY),prefs)
            self.assertIsNone(j.tuv_cache);self.assertEqual(j.tuv_learning_cache,{})
            Path(result['marker']).unlink()
            (j.folder/'live_state.json').write_text(json.dumps({'mode':'STOP','snapshot':{},'tuv_owned':{'b1':{'entity':'switch.test_b1'}}}))
            with self.assertRaises(ValueError):physical_idle(j.folder)
            with self.assertRaises(ValueError):maintenance(j,'restore',settings,modes,Path(backup['path']).name)
