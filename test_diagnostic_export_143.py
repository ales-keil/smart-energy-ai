"""Block 07: preserve diagnostic compatibility and measure, not guess, redundancy."""
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from energie_ai_sim.journal import Journal
from energie_ai_sim.live import DEFAULT
from energie_ai_sim.mode_coordinator import DEFAULT as MODES
from energie_ai_sim.storage_runtime import activate
from energie_ai_sim.storage_report import export_breakdown
from energie_ai_sim.storage import Storage
from energie_ai_sim.runtime_audit import append_log,write_log_archive

class DiagnosticExport143(unittest.TestCase):
    def test_pinned_database_logs_and_exact_zip_member_sizes(self):
        with tempfile.TemporaryDirectory() as tmp:
            j=Journal(tmp,{'paired':False})
            activate(j,DEFAULT,MODES)
            append_log(j.folder,'runtime.jsonl',dict(ts=1800000000,event='before_snapshot',level='INFO'))
            # A WAL writer appends a genuine event while the export read
            # transaction is pinned. It must remain on disk but not leak into
            # the SQLite portion of this older export.
            def during(z,folder,**kw):
                append_log(folder,'runtime.jsonl',dict(ts=1800000001,event='after_snapshot',level='INFO'))
                return write_log_archive(z,folder,**kw)
            with patch('energie_ai_sim.journal.write_log_archive',side_effect=during):
                path=j.export('Vše')
            with zipfile.ZipFile(path) as z:
                self.assertIsNone(z.testzip())
                names=set(z.namelist())
                self.assertTrue({'porovnani.csv','plany.jsonl','predpoved_soc.csv','udalosti.jsonl','upozorneni.jsonl','puvodni_plan_soc.csv','site_ledger.json','live_ledger.json','plan_runs.jsonl','config_revisions.jsonl','db_runtime.jsonl','db_live_events.jsonl','diagnostic_manifest.json','info.txt'}<=names)
                logs=[json.loads(line) for line in z.read('db_runtime.jsonl').splitlines()]
                self.assertIn('before_snapshot',[r['event'] for r in logs])
                self.assertNotIn('after_snapshot',[r['event'] for r in logs])
                m=json.loads(z.read('diagnostic_manifest.json'))
                b=m['size_breakdown']
                self.assertEqual(set(b['archive_members']),names-{'diagnostic_manifest.json','info.txt'})
                for name,info in b['archive_members'].items():
                    self.assertEqual(info,dict(raw_bytes=z.getinfo(name).file_size,compressed_bytes=z.getinfo(name).compress_size))
                self.assertGreater(b['sqlite_logical_bytes'],0)
                self.assertGreater(b['payloads']['packed_bytes'],0)
                self.assertEqual(m['retention'],'manual only')
            with j.storage.transaction() as db:
                self.assertEqual(db.execute("SELECT count(*) FROM runtime_events WHERE event='after_snapshot'").fetchone()[0],1)
            self.assertTrue(Path(path).exists())

    def test_reference_accounting_distinguishes_unique_storage_and_expansion(self):
        with tempfile.TemporaryDirectory() as tmp:
            j=Journal(tmp,{'paired':False});activate(j,DEFAULT,MODES)
            with j.storage.transaction(write=True) as db:
                digest=Storage.put(db,{'model':'repeated block '*1000})
                model=db.execute('INSERT INTO model_revisions(created,source,payload_hash) VALUES(?,?,?)',(1,'test',digest)).lastrowid
                for i in range(3):
                    db.execute('INSERT INTO plan_runs(id,request_id,created,mode,trigger,model_id,inputs_hash,status) VALUES(?,?,?,?,?,?,?,?)',(str(i),str(i),i,'SIM','test',model,digest,'completed'))
                raw,packed=db.execute('SELECT raw_size,packed_size FROM payloads WHERE digest=?',(digest,)).fetchone()
                b=export_breakdown(db,True)
                for key in ('plan_inputs','plan_model_links'):
                    self.assertEqual(b['references'][key],dict(references=3,unique_objects=1,expanded_raw_bytes=3*raw,unique_raw_bytes=raw,unique_packed_bytes=packed,repeated_raw_bytes=2*raw))
                self.assertGreater(raw,packed)
                print('FIX143_REFERENCE_BYTES',dict(raw=raw,packed=packed,expanded=3*raw))
            with j.storage.transaction() as db:
                self.assertEqual(db.execute('PRAGMA integrity_check').fetchall(),[('ok',)])
                self.assertIsNone(db.execute('PRAGMA foreign_key_check').fetchone())

    def test_legacy_export_keeps_original_members_without_active_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            j=Journal(tmp,{'paired':False})
            j.connect().close()  # Initialize the actual legacy schema first.
            append_log(j.folder,'runtime.jsonl',dict(ts=1800000000,event='legacy',level='INFO'))
            with zipfile.ZipFile(j.export('Vše')) as z:
                m=json.loads(z.read('diagnostic_manifest.json'))
                self.assertIsNone(m['size_breakdown']['payloads'])
                self.assertEqual(m['size_breakdown']['references'],{})
                self.assertIn(b'legacy',z.read('runtime.jsonl'))
                self.assertIsNone(z.testzip())

    def test_hourly_export_samples_and_existing_periods(self):
        import csv
        from energie_ai_sim.journal import pack
        from energie_ai_sim.live import SELECT
        from energie_ai_sim.diagnostic_logs import PERIODS
        self.assertEqual(SELECT['export_obdobi'],list(PERIODS))
        self.assertEqual(list(PERIODS),['1 hodina','2 hodiny','24 hodin','7 dní','30 dní','Vše'])
        with tempfile.TemporaryDirectory() as tmp:
            j=Journal(tmp,{'paired':False});activate(j,DEFAULT,MODES)
            now=1800000000
            with j.storage.transaction(write=True) as db:
                for age in (7201,7200,3601,3600,0):
                    db.execute('INSERT INTO samples(ts,data,matched) VALUES(?,?,?)',(now-age,pack(dict(age=age)),0))
            for period,ages in [('1 hodina',[3600,0]),('2 hodiny',[7200,3601,3600,0]),('24 hodin',[7201,7200,3601,3600,0]),('Vše',[7201,7200,3601,3600,0])]:
                with zipfile.ZipFile(j.export(period)) as z:
                    m=json.loads(z.read('diagnostic_manifest.json'))
                    self.assertEqual(m['period'],period)
                    self.assertEqual(m['since'],0 if PERIODS[period] is None else now-PERIODS[period])
                    rows=csv.DictReader(z.read('porovnani.csv').decode('utf-8-sig').splitlines(),delimiter=';')
                    self.assertEqual([int(row['age']) for row in rows],ages)
                    self.assertEqual(m['logs'],'all')
            with j.storage.transaction() as db:
                self.assertEqual(db.execute('SELECT count(*) FROM samples').fetchone()[0],5)
            with self.assertRaises(ValueError):j.export('invalid')
