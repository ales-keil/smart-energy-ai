"""Stage 4: actual data only, bounded recorder bootstrap, adaptive and accounting safety."""
import copy,json,sqlite3,tempfile,unittest,zipfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from test_live_110 import fixtures,epoch,make_plan,FakeCo
from energie_ai_sim.live import Live,DEFAULT,n,PRICE,POWER
from energie_ai_sim.journal import Journal
from energie_ai_sim.engine import energy_accounts as acc,site_stats,energy_forecast as forecast
from energie_ai_sim.mode_coordinator import DEFAULT as MODES
from energie_ai_sim.recorder_learning import update_history
from energie_ai_sim.data_backup import maintenance,extract
from energie_ai_sim.adaptive_runtime import update
from energie_ai_sim.history_import import import_history

class Accounting(unittest.TestCase):
 def sample(self,t,bp=-900,grid=1700):
  s,_=fixtures(t);s[n.BP]['state']=str(bp);s[POWER['grid']]['state']=str(grid);s['input_number.energie_bilance_cena_vt']={'state':'6','reported':t};return s
 def test_out_of_order_does_not_duplicate_cost(self):
  t=epoch(8);l={}
  for x in (t,t+30,t+10,t+60):acc.update(l,self.sample(x),x,'charge')
  day=next(iter(l['days'].values()));self.assertAlmostEqual(day['confirmed_seconds'],60);self.assertAlmostEqual(day['buy_kwh'],1/60)
 def test_gap_resets_cost_basis_once(self):
  t=epoch(8);l={};acc.update(l,self.sample(t),t,'charge');acc.update(l,self.sample(t+30),t+30,'charge');self.assertGreater(l['inventory_known_cost'],0)
  acc.update(l,self.sample(t+300),t+300,'charge');self.assertEqual(l['inventory_known_cost'],0);self.assertEqual(l['inventory_dc_kwh'],20)
  acc.update(l,self.sample(t+330),t+330,'charge');self.assertAlmostEqual(l['inventory_dc_kwh'],20+.9/120,places=4)
 def test_sale_previous_quarter_price_rejected(self):
  t=epoch(8);s=self.sample(t,1000,-200);s[PRICE]['reported']=t-1
  self.assertIsNone(acc.sample(s,t,'sell')['price'])
 def test_tariff_conflict_unknown(self):
  t=epoch(8);s=self.sample(t);s[n.NT]['state']='on';self.assertIsNone(acc.sample(s,t,'charge')['buy'])
  raw=dict(time=t,grid_w=1000,grid_unit='W',grid_reported=t,tariff='on',tariff_reported=t,schedule=s[n.HDO_SCHEDULE]['attributes']['schedule'],schedule_expiry=s[n.HDO_VALID]['state'],nt=3.5,vt=6,sell_reported=t-90000,sell_attrs=s[PRICE]['attributes'])
  ledger={};site_stats.update(ledger,raw);raw.update(time=t+30,grid_reported=t+30,tariff_reported=t+30);site_stats.update(ledger,raw);day=next(iter(ledger['days'].values()));self.assertEqual(day['cost'],0);self.assertGreater(day['import_unknown_tariff_kwh'],0);self.assertEqual(ledger['sample']['prices'],{})
 def test_forecast_does_not_regress_endpoint(self):
  t=epoch(8);m={};forecast.update(m,self.sample(t),t);forecast.update(m,self.sample(t+30),t+30);forecast.update(m,self.sample(t+5),t+5);self.assertEqual(m['forecast_live']['sample']['t'],t+30)

class Recorder(unittest.TestCase):
 def test_units_mapping_no_future_and_no_unknown_car(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);t=epoch(8);mid=t-1800
   with closing(sqlite3.connect(root/'home-assistant_v2.db')) as db,db:
    db.executescript('CREATE TABLE states_meta(metadata_id INTEGER,entity_id TEXT);CREATE TABLE state_attributes(attributes_id INTEGER,shared_attrs TEXT);CREATE TABLE states(metadata_id INTEGER,last_updated_ts REAL,state TEXT,attributes_id INTEGER);')
    db.executemany('INSERT INTO states_meta VALUES(?,?)',[(1,'sensor.other_pv'),(2,'sensor.other_load'),(3,'sensor.other_car')]);db.executemany('INSERT INTO state_attributes VALUES(?,?)',[(1,'{"unit_of_measurement":"kW"}'),(2,'{"unit_of_measurement":"W"}')]);db.executemany('INSERT INTO states VALUES(?,?,?,?)',[(k,x,v,a) for x in range(int(mid),int(t)+1,60) for k,v,a in ((1,'2',1),(2,'1500',2),(3,'500',2))]);db.execute('INSERT INTO states VALUES(1,?,?,1)',(t+3600,'99'))
   opts={'wallbox':True,'entities':{'pv':'sensor.other_pv','house':'sensor.other_load','car':'sensor.other_car'}};m={};update_history(root,m,t,opts);day=next(iter(m['profiles']['pv']));self.assertEqual(list(m['profiles']['pv'][day].values()),[2]);self.assertEqual(list(m['profiles']['house'][day].values()),[1]);m2={};opts['wallbox']=False;update_history(root,m2,t,opts);self.assertEqual(list(m2['profiles']['house'][day].values()),[1.5]);opts['wallbox']=True;opts['entities'].pop('car');m3={};update_history(root,m3,t,opts);self.assertNotIn('house',m3['profiles'])
 def test_stale_price_blocks_sim_without_resetting_model(self):
  with tempfile.TemporaryDirectory() as d:
   t=epoch(2);s,o=fixtures(t);o['paired']=False;s[PRICE]['reported']=t-86401;j=Journal(d,o);j.local_settings=DEFAULT;r=j.tick(s,t);self.assertFalse(r['windows']);self.assertIn('cena',r['row']['status']);self.assertTrue(j.model_path.exists())
 def test_stored_invalid_model_not_overwritten(self):
  with tempfile.TemporaryDirectory() as d:
   t=epoch(2);s,o=fixtures(t);j=Journal(d,o);j.folder.mkdir();bad=b'{"foo":NaN}';j.model_path.write_bytes(bad);j.tick(s,t);self.assertEqual(j.model_path.read_bytes(),bad)
 def test_backup_audit_checksum(self):
  with tempfile.TemporaryDirectory() as d:
   j=Journal(d,{});j.folder.mkdir();(j.folder/'runtime.jsonl').write_text('{}\n');path=Path(maintenance(j,'backup',DEFAULT,MODES)['path']);out=j.folder/'tampered.zip'
   with zipfile.ZipFile(path) as a,zipfile.ZipFile(out,'w') as b:
    for name in a.namelist():b.writestr(name,b'x\n' if name=='audit/runtime.jsonl' else a.read(name))
   with self.assertRaises(ValueError):extract(out,j.folder/'scratch')
 def test_history_import_atomic_invalid_second_ledger(self):
  with tempfile.TemporaryDirectory() as d:
   j=Journal(d,{});source=Path(d)/'packages/energie_ai/data';source.mkdir(parents=True);day='2026-12-05';row=site_stats.blank();row.update(seconds=3600,import_kwh=1,import_nt_kwh=1,cost=3.5)
   (source/'energie_bilance_site_data.json').write_text(json.dumps({'schema':2,'days':{day:row}}));(source/'baterie_ai_statistiky.json').write_text(json.dumps({'schema':2,'days':{day:{}}}));
   with self.assertRaises(ValueError):import_history(j,DEFAULT,MODES,epoch(2))
   with closing(j.connect()) as c:self.assertIsNone(c.execute("SELECT value FROM monitor WHERE key='site_ledger'").fetchone())

class Adaptive(unittest.IsolatedAsyncioTestCase):
 async def test_stale_candidate_not_adopted(self):
  with tempfile.TemporaryDirectory() as d:
   t=epoch(2);co=FakeCo(d,t);co.journal.options['paired']=False;l=Live(co,co.journal.folder);old=make_plan('charge',t,t+3600);l.data.update(mode='LIVE',plan=old,plan_id='old',settings=dict(DEFAULT,prepocet_po=True));new=copy.deepcopy(old);new['windows'][0]['power']=1
   def propose(*args):
    co.s[PRICE]['attributes'][next(iter(k for k in co.s[PRICE]['attributes'] if 'T' in k))]=1234
    return new,'test'
   with patch('energie_ai_sim.adaptive_runtime.propose',side_effect=propose),patch('energie_ai_sim.adaptive_runtime.time.time',return_value=t),patch('energie_ai_sim.native_runtime.errors',return_value=[]):await update(l,copy.deepcopy(co.s),t)
   self.assertEqual(l.data['plan_id'],'old');self.assertEqual(l.data['plan'],old);self.assertFalse(co.hass.services.calls)
