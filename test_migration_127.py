"""Cumulative migration and setup tests; synthetic fixtures, no physical writes."""
import copy, json, sqlite3, tempfile, unittest, zipfile
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import test_offline
from energie_ai_sim.migration import standalone_options, migrate_options, migrate_database, DDL, config_backup
from energie_ai_sim.journal import Journal,pack,unpack
from energie_ai_sim.const import DB_SCHEMA, CONFIG_SCHEMA_VERSION
from energie_ai_sim.setup_sources import hdo_form_values,hdo_from_form,register_candidates
from energie_ai_sim.live import POWERS,LOW,ZAPPI
from energie_ai_sim.adapter import mapping,MAPPED

class Migration(unittest.TestCase):
 def test_clean_and_legacy_options(self):
    for tag in ('1.1.0','1.1.1','1.1.2','1.2.0-dev.6'):
        with self.subTest(tag=tag):
            old={'paired':False,'entities':{'soc':'sensor.renamed_soc','price':'sensor.price'},'minutes':9,'min_soc':33,'invert_battery':True,'wallbox':False,'unrecognized_setting':{'a':1}}
            if tag.startswith('1.2'):old.update(hdo_source='manual',hdo_workdays='12:00-14:00',hdo_weekend='')
            before=copy.deepcopy(old);new=migrate_options({},old)
            self.assertEqual(old,before);self.assertEqual({k:new[k] for k in old},old)
            self.assertEqual(new,migrate_options({},new));self.assertEqual(new['notify_service'],'')
    self.assertFalse(migrate_options({}, {'paired':False})['paired'])
    self.assertEqual(migrate_options({'minutes':9},{'minutes':4})['minutes'],4)
 def test_standalone_options_do_not_require_old_helpers(self):
    old={'paired':True,'read_model':True,'entities':{'soc':'sensor.battery','price':'sensor.price','stop':'input_boolean.energie_centralni_stop','ref':'sensor.nt_baterie_plan','cartarget':'input_number.auto_cilove_soc'},'minutes':9,'device_registers':{LOW:'number.low'},'min_soc':33}
    before=copy.deepcopy(old);new=standalone_options({},old)
    self.assertEqual(old,before);self.assertFalse(new['paired']);self.assertFalse(new['read_model'])
    self.assertEqual(new['entities'],{'soc':'sensor.battery','price':'sensor.price'})
    self.assertEqual(new['device_registers'],old['device_registers']);self.assertEqual(new['min_soc'],33)
    self.assertEqual(new,standalone_options({},new))
    self.assertNotIn('input_boolean.energie_centralni_stop',mapping(new))
 def test_configuration_rejects_malformed(self):
    for raw in ({'entities':[]},{'hdo_source':'unknown'},{'device_registers':[]}):
        with self.assertRaises(ValueError):migrate_options({},raw)
 def test_private_configuration_backup_idempotent(self):
    with tempfile.TemporaryDirectory() as d:
        opts={'entities':{'soc':'sensor.original'}}
        name=config_backup(d,{},opts,1,1)
        self.assertEqual(name,config_backup(d,{},opts,1,1))
        self.assertEqual(json.loads((Path(d)/'backup'/name).read_text())['options'],opts)
 def test_fresh_database(self):
    with tempfile.TemporaryDirectory() as d:
        j=Journal(d,{'paired':False});self.assertFalse(j.path.exists())
        with closing(j.connect()) as c:self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0],DB_SCHEMA)
        self.assertFalse(list((j.folder/'backup').glob('migration*')))
 def test_legacy_db_preserves_rows_and_physical_journal(self):
    with tempfile.TemporaryDirectory() as d:
        j=Journal(d,{});j.folder.mkdir();data=pack({'version':'1.1.1','soc':21,'legacy':True})
        with closing(sqlite3.connect(j.path)) as c,c:
            for stmt in DDL:c.execute(stmt)
            c.execute('INSERT INTO samples(ts,data,matched) VALUES(?,?,?)',(10,data,1))
            c.execute('INSERT INTO monitor VALUES(?,?)',('test','{"value":2}'))
        state=b'{"mode":"STOP","snapshot":{"number.example":"25"}}';(j.folder/'live_state.json').write_bytes(state)
        j.model_path.write_bytes(b'{"load":{"keep":true}}')
        with closing(j.connect()) as c:
            self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0],DB_SCHEMA)
            self.assertEqual(c.execute('SELECT ts,data,matched FROM samples').fetchone(),(10,data,1))
            self.assertEqual(c.execute('SELECT value FROM monitor').fetchone()[0],'{"value":2}')
        with closing(j.connect()):pass
        backups=list((j.folder/'backup').glob('migration_before_db_*'));self.assertEqual(len(backups),1)
        with zipfile.ZipFile(backups[0]) as z:
            self.assertIsNone(z.testzip());self.assertEqual(z.read('live_state.json'),state)
            self.assertEqual(z.read('learned_model.json'),j.model_path.read_bytes())
        self.assertEqual((j.folder/'live_state.json').read_bytes(),state)
 def test_failure_does_not_stamp_database(self):
    with tempfile.TemporaryDirectory() as d:
        folder=Path(d);db=folder/'comparison.sqlite'
        with closing(sqlite3.connect(db)) as c,c:
            for stmt in DDL:c.execute(stmt)
            c.execute('INSERT INTO monitor VALUES(?,?)',('test','unchanged'))
        with closing(sqlite3.connect(db)) as c:
            with patch('energie_ai_sim.migration.database_backup',side_effect=OSError('disk full')):
                with self.assertRaises(OSError):migrate_database(c,folder)
            self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0],0)
            self.assertEqual(c.execute('SELECT value FROM monitor').fetchone()[0],'unchanged')
            # Inject failure within DDL; entire schema transaction rolls back.
            with patch('energie_ai_sim.migration.DDL',('CREATE TABLE test_failure(x TEXT)','INVALID SQL')):
                with self.assertRaises(sqlite3.Error):migrate_database(c,folder)
            self.assertIsNone(c.execute("SELECT name FROM sqlite_master WHERE name='test_failure'").fetchone())
            self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0],0)
 def test_unknown_database_schema_is_rejected(self):
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)
        with closing(sqlite3.connect(p/'comparison.sqlite')) as c,c:
            c.execute('CREATE TABLE foreign_data(x TEXT)')
            with self.assertRaises(ValueError):migrate_database(c,p)
            c.execute('PRAGMA user_version=999')
            with self.assertRaises(ValueError):migrate_database(c,p)
            self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0],999)
 def test_hdo_form_roundtrip(self):
    original={'hdo_workdays':'00:00-06:00,13:00-15:00,20:00-21:00','hdo_weekend':'09:00-10:00,23:00-24:00'}
    self.assertEqual(hdo_from_form(hdo_form_values(original)),original)
    form=hdo_form_values({});form['workdays_1_from']='12:00'
    with self.assertRaises(ValueError):hdo_from_form(form)
 def test_register_units_and_modes(self):
    states=[SimpleNamespace(entity_id='number.watts',attributes={'unit_of_measurement':'W'}),SimpleNamespace(entity_id='number.percent',attributes={'unit_of_measurement':'%'}),SimpleNamespace(entity_id='select.zappi',attributes={'options':['Stopped','Fast']}),SimpleNamespace(entity_id='select.other',attributes={'options':['on','off']})]
    self.assertEqual(register_candidates(POWERS[0],states),['number.watts'])
    self.assertEqual(register_candidates(LOW,states),['number.percent'])
    self.assertEqual(register_candidates(ZAPPI,states),['select.zappi'])
 def test_disabled_feature_keeps_mapping_but_does_not_collect(self):
    opts={'paired':False,'wallbox':False,'entities':{'car':'sensor.car','soc':'sensor.soc'}}
    self.assertNotIn(MAPPED['car'],mapping(opts));self.assertEqual(opts['entities']['car'],'sensor.car')
    self.assertEqual(mapping(opts)[MAPPED['soc']],'sensor.soc')
