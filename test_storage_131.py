"""Isolated stdlib storage regression; no HA runtime or actuator calls."""
import concurrent.futures
from contextlib import closing
import importlib.util
import pathlib
import sqlite3
import tempfile
import unittest

path = pathlib.Path(__file__).parent/'custom_components'/'energie_ai_sim'/'storage.py'
spec = importlib.util.spec_from_file_location('storage_131',path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
Storage = module.Storage

class StorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = pathlib.Path(self.tmp.name)/'comparison.sqlite'
        self.s = Storage(self.path,min_free=0)
        self.s.initialize()

    def test_roundtrip_dedup_restart(self):
        value = {'data':'abcd'*10000,'soc':42}
        with self.s.transaction(write=True) as db:
            a = self.s.put(db,value)
            b = self.s.put(db,dict(reversed(list(value.items()))))
            self.assertEqual(a,b)
        other = Storage(self.path,min_free=0)
        other.initialize()
        with other.transaction() as db:
            self.assertEqual(other.get(db,a),value)
        stats = other.stats()
        self.assertEqual(stats['payload_count'],1)
        self.assertLess(stats['packed_bytes'],stats['raw_bytes'])
        self.assertTrue(other.check(full=True))

    def test_transaction_rollback_and_foreign_key(self):
        with self.assertRaises(RuntimeError):
            with self.s.transaction(write=True) as db:
                self.s.put(db,{'temporary':1})
                raise RuntimeError('fault')
        self.assertEqual(self.s.stats()['payload_count'],0)
        with self.assertRaises(sqlite3.IntegrityError):
            with self.s.transaction(write=True) as db:
                db.execute("INSERT INTO config_current VALUES(1,999)")
        self.assertTrue(self.s.check())

    def test_concurrent_events(self):
        def add(i):
            return self.s.append_event('runtime',{'ts':1,'event':'tick','i':i})
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            ids = list(pool.map(add,range(40)))
        self.assertEqual(len(set(ids)),40)
        self.assertEqual(self.s.stats()['counts']['runtime_events'],40)

    def test_import_key_is_idempotent_not_overwriting(self):
        record = {'ts':3,'event':'old'}
        a = self.s.append_event('runtime',record,import_key='file:0')
        b = self.s.append_event('runtime',record,import_key='file:0')
        self.assertEqual(a,b)
        with self.assertRaises(ValueError):
            self.s.append_event('runtime',{'ts':4},import_key='file:0')
        self.assertEqual(self.s.stats()['counts']['runtime_events'],1)

    def test_payload_corruption_detected(self):
        with self.s.transaction(write=True) as db:
            digest=self.s.put(db,{'text':'example'})
            db.execute('UPDATE payloads SET data=? WHERE digest=?',(b'x'*len(module.canonical({'text':'example'})),digest))
        with self.assertRaises(ValueError):
            self.s.check(full=True)

    def test_invalid_values_and_no_disk(self):
        with self.assertRaises(ValueError):
            self.s.append_event('runtime',{'ts':float('nan')})
        with self.assertRaises(ValueError):
            self.s.append_event('runtime',{'ts':1,'data':float('nan')})
        with self.assertRaises(OSError):
            Storage(self.path,min_free=10**30).append_event('runtime',{'ts':1})
        self.assertEqual(self.s.stats()['counts']['runtime_events'],0)

    def test_legacy_tables_and_version_preserved(self):
        p = self.path.with_name('legacy.sqlite')
        with closing(sqlite3.connect(p)) as db,db:
            db.execute('CREATE TABLE monitor(key TEXT PRIMARY KEY,value TEXT)')
            db.execute("INSERT INTO monitor VALUES('old','preserve')")
            db.execute('PRAGMA user_version=1')
        s=Storage(p,min_free=0)
        s.initialize()
        with s.transaction() as db:
            self.assertEqual(db.execute('PRAGMA user_version').fetchone(),(1,))
            self.assertEqual(db.execute('SELECT value FROM monitor').fetchone(),('preserve',))

    def test_unknown_schema_rejected(self):
        with self.s.transaction(write=True) as db:
            db.execute('UPDATE storage_schema SET version=999')
        with self.assertRaises(ValueError):
            self.s.initialize()
        with self.assertRaises(ValueError):
            self.s.stats()

    def test_busy_writer_rollback(self):
        blocked=Storage(self.path,min_free=0,timeout=.05)
        with self.s.transaction(write=True):
            with self.assertRaises(sqlite3.OperationalError):
                blocked.append_event('runtime',{'ts':1})
        self.assertEqual(self.s.stats()['counts']['runtime_events'],0)

if __name__ == '__main__':
    unittest.main()
