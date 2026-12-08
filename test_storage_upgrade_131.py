"""Synthetic own-version migration fixtures; no actuator I/O."""
import json
import pathlib
import sqlite3
import tempfile
import unittest
import zipfile
from unittest.mock import patch
from contextlib import closing
from test_revisions_131 import config,validate
from energie_ai_sim.storage import Storage
from energie_ai_sim.storage_upgrade import prepare,completed

class UpgradeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder=pathlib.Path(self.tmp.name)
        self.s=Storage(self.folder/'comparison.sqlite',min_free=0)

    def fixture(self):
        with closing(sqlite3.connect(self.s.path)) as db,db:
            db.execute('PRAGMA user_version=1')
            from energie_ai_sim.migration import DDL
            for sql in DDL: db.execute(sql)
            db.execute("INSERT INTO monitor VALUES('marker','monitor')")
            db.execute("INSERT INTO samples(ts,data,matched) VALUES(1,?,NULL)",(b'samples',))
        (self.folder/'live_state.json').write_text(json.dumps({'mode':'SIM','snapshot':{},'pending':None,'plan':{'old':1}}))
        (self.folder/'learned_model.json').write_text('{"capacity_kwh":48}')
        (self.folder/'runtime.jsonl.2').write_text('{"ts":1,"event":"start"}\n')
        (self.folder/'runtime.jsonl').write_bytes(b'{"ts":2,"event":"tick"}\ncorrupt\n')
        (self.folder/'live_events.jsonl').write_text('{"ts":3,"event":"command"}\n')

    def test_import_backup_and_idempotence(self):
        self.fixture()
        live=(self.folder/'live_state.json').read_bytes()
        result=prepare(self.s,config(),validate)
        self.assertEqual(result['events'],4)
        self.assertEqual(result['unparsed_events'],1)
        self.assertEqual(result['activation'],'staged')
        self.assertEqual((self.folder/'live_state.json').read_bytes(),live)
        with zipfile.ZipFile(self.folder/'backup'/result['backup']) as z:
            self.assertEqual(z.testzip(),None)
            self.assertEqual(z.read('live_state.json'),live)
            self.assertEqual(z.read('runtime.jsonl'),(self.folder/'runtime.jsonl').read_bytes())
        with self.s.transaction() as db:
            self.assertEqual(db.execute('SELECT data FROM samples').fetchone(),(b'samples',))
            self.assertEqual(db.execute('PRAGMA user_version').fetchone(),(1,))
            self.assertEqual(db.execute('SELECT count(*) FROM model_revisions').fetchone(),(1,))
            self.assertEqual(db.execute('SELECT count(*) FROM runtime_events').fetchone(),(4,))
        (self.folder/'runtime.jsonl').write_text('do not reread')
        self.assertEqual(prepare(self.s,config(4),validate),result)
        self.assertTrue(self.s.check(full=True))
        self.assertEqual(len(list((self.folder/'backup').glob('*.zip'))),1)

    def test_rollback_and_retry(self):
        self.fixture()
        with patch('energie_ai_sim.storage_upgrade.import_events',side_effect=RuntimeError('fault')):
            with self.assertRaises(RuntimeError):
                prepare(self.s,config(),validate)
        self.assertIsNone(completed(self.s))
        with self.s.transaction() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM config_revisions').fetchone(),(0,))
            self.assertEqual(db.execute('SELECT count(*) FROM model_revisions').fetchone(),(0,))
            self.assertEqual(db.execute('SELECT value FROM monitor').fetchone(),('monitor',))
        self.assertEqual(prepare(self.s,config(),validate)['events'],4)

    def test_recovery_and_invalid_model_refused(self):
        self.fixture()
        (self.folder/'live_state.json').write_text('{"mode":"STOP","snapshot":{"number.x":1}}')
        with self.assertRaises(ValueError):
            prepare(self.s,config(),validate)
        self.assertFalse((self.folder/'backup').exists())
        (self.folder/'live_state.json').write_text('{"mode":"SIM","snapshot":{}}')
        (self.folder/'learned_model.json').write_text('{"bad":NaN}')
        with self.assertRaises(ValueError):
            prepare(self.s,config(),validate)
        self.assertIsNone(completed(self.s))

    def test_fresh_no_legacy_archive(self):
        result=prepare(self.s,config(),validate,fresh=True)
        self.assertIsNone(result['backup'])
        self.assertEqual(result['events'],0)
        self.assertFalse((self.folder/'backup').exists())
        self.assertEqual(prepare(self.s,config(),validate,fresh=True),result)

    def test_symlink_and_unknown_db(self):
        (self.folder/'runtime.jsonl').symlink_to('/dev/null')
        with self.assertRaises(ValueError):
            prepare(self.s,config(),validate)
        (self.folder/'runtime.jsonl').unlink()
        with closing(sqlite3.connect(self.s.path)) as db,db:
            db.execute('CREATE TABLE unrelated(a)')
        with self.assertRaises(ValueError):
            prepare(self.s,config(),validate)

    def test_incomplete_compensating_write_refuses_conversion(self):
        self.fixture()
        journal=self.folder/'live_state.json'
        journal.write_text('{"mode":"STOP","snapshot":{},"native_cancelled_writes":{"number.x":25}}')
        before=journal.read_bytes()
        with self.assertRaises(ValueError):prepare(self.s,config(),validate,activate=True)
        self.assertEqual(journal.read_bytes(),before)
        self.assertIsNone(completed(self.s))
        self.assertFalse((self.folder/'backup').exists())
