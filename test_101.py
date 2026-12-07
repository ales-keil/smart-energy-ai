"""Offline regression tests. Set ENERGIE_HANDOFF and ENERGIE_NIGHT to the two original ZIPs."""
import os,json,zipfile,unittest,sqlite3,copy,csv,io
from contextlib import closing
import test_offline as old
from energie_ai_sim.monitoring import compact,removed,execution
from energie_ai_sim.journal import Journal,pack
from energie_ai_sim.const import VERSION
from energie_ai_sim.compare import REF,n,POWER,STOP
from energie_ai_sim.adapter import mapping,MAPPED

class Update(unittest.TestCase):
 setUp=old.Tests.setUp
 def run_tick(self,offset=0,events=()):
    s={k:copy.deepcopy(self.s[v]) for k,v in mapping(self.o).items() if v in self.s}
    return self.j.tick(s,self.t+offset,events)
 def reference(self,mode='sell'):
    self.s[REF]=dict(state='ok',reported=self.t,attributes=dict(faze='idle',ai=dict(created=self.t-90,windows=[dict(start=self.t-10,end=self.t+600,mode=mode,power=2,end_soc=35)])))
 def test_removed_split_expired(self):
    a={'windows':[dict(start=10,end=60,mode='charge')]}
    b={'windows':[dict(start=10,end=30,mode='charge'),dict(start=30,end=60,mode='charge')]}
    self.assertFalse(removed(a,b,20));self.assertFalse(removed(a,{},60));self.assertTrue(removed(a,{},20))
 def test_short_transition_and_restart(self):
    self.reference();before=compact(self.s[REF]['attributes']['ai'])
    self.reference('hold');after=compact(self.s[REF]['attributes']['ai'])
    event=dict(ts=self.t-.082,key=REF,before=dict(plan=before),after=dict(plan=after))
    x=self.run_tick(events=[event]);self.assertEqual(len(x['pending']),1)
    self.j.delivered([x['pending'][0][0]]);self.j=Journal(self.tmp.name,self.o)
    y=self.run_tick(30,[event]);self.assertFalse(y['pending']);self.assertEqual(len(y['changes']),1)
 def test_stale_nt_and_recovery(self):
    self.s[n.NT]['reported']=self.t-301
    self.assertIsNone(self.run_tick()['row']['sim'])
    self.s[n.NT]['reported']=self.t+1
    self.assertIsNotNone(self.run_tick(1)['row']['sim'])
 def test_stop_no_alert(self):
    self.reference();self.run_tick();self.reference('hold');self.s[STOP]['state']='on'
    x=self.run_tick(1);self.assertFalse(x['pending']);self.assertIsNotNone(x['row']['sim']);self.assertEqual(x['row']['execution_code'],'stop')
 def test_missing_reference(self):
    self.reference();self.run_tick();del self.s[REF]
    for t in [30,90,150]:x=self.run_tick(t)
    self.assertEqual(x['incidents'][0]['kind'],'reference')
 def test_missing_flow_dedup(self):
    self.reference()
    for t in [0,30,60,90]:self.assertFalse(self.run_tick(t)['pending'])
    x=self.run_tick(120);self.assertEqual(len(x['pending']),1)
    self.assertEqual(len(self.run_tick(150)['incidents']),1)
 def test_disabled(self):
    self.reference();self.s[n.ENABLE]['state']='off'
    self.assertEqual(self.run_tick()['row']['execution_code'],'disabled')
 def test_changed_soc(self):
    self.run_tick();self.s[n.SOC]['state']='99'
    r=self.run_tick(1)['row'];self.assertEqual(r['soc_at_plan'],99);self.assertEqual(r['sim_created'],self.t+1)
 def test_energy_excludes_gap(self):
    self.reference()
    for k,v in [('battery','2000'),('grid','-1400')]:
        self.s[POWER[k]].update(state=v,reported=self.t)
    self.run_tick();r=self.run_tick(90)['row']
    self.assertEqual(r['execution_code'],'flow');self.assertAlmostEqual(r['direction_kwh'],.05)
    self.assertEqual(self.run_tick(220)['row']['covered_seconds'],90)
 def test_mixed_export(self):
    with closing(self.j.connect()) as c,c:c.execute('INSERT INTO samples(ts,data,matched) VALUES(?,?,?)',(self.t-5,pack(dict(ts=self.t-5,version='1.0.0',old_field=7)),None))
    self.run_tick()
    with zipfile.ZipFile(self.j.export()) as z:
        rows=list(csv.DictReader(io.StringIO(z.read('porovnani.csv').decode('utf-8-sig')),delimiter=';'))
        self.assertEqual(rows[0]['old_field'],'7');self.assertEqual(rows[1]['version'],VERSION)
        self.assertIn('udalosti.jsonl',z.namelist())
 def test_wal_reader_does_not_stop_updates(self):
    self.run_tick()
    with closing(sqlite3.connect(self.j.path)) as reader:
        reader.execute('BEGIN')
        self.assertEqual(reader.execute('select count(*) from samples').fetchone()[0],1)
        self.assertEqual(self.run_tick(30)['row']['count'],2)
        self.assertEqual(reader.execute('select count(*) from samples').fetchone()[0],1)
 def test_reference_forecast_preserved(self):
    self.reference();self.run_tick()
    self.s[REF]['attributes']['ai']['windows'][0]['end_soc']=40
    self.run_tick(30);self.s[n.SOC].update(state='32',reported=self.t+605)
    self.assertEqual(self.run_tick(608)['row']['original_error'],-3)
 def test_summer_wait(self):
    self.o.update(summer=True,margin_kw=.2,summer_soc=20,heater_kw=2,water_target=55)
    self.o['entities']['water']=MAPPED['water']
    for k,v,u in [('water',40,'°C'),('battery',0,'W'),('grid',-3200,'W'),('pv',4000,'W')]:
        self.s[MAPPED[k]]=dict(state=str(v),reported=self.t,attributes={'unit_of_measurement':u})
    for t in (0,60,120):self.assertIn('Čekám',self.run_tick(t)['row']['summer'])
    self.assertIn('Možný',self.run_tick(180)['row']['summer'])
 @unittest.skipUnless(os.getenv('ENERGIE_NIGHT'),'Requires actual incident export')
 def test_night(self):
    with zipfile.ZipFile(os.environ['ENERGIE_NIGHT']) as z:
        ds=sorted([x for x in map(json.loads,z.open('historie.jsonl')) if x['kind']=='decision' and 1796603400<=x['ts']<1796603410],key=lambda x:x['ts'])
        nxt=next(x for x in map(json.loads,z.open('historie_rozsirena.jsonl')) if x['kind']=='sample' and 1796603429<x['ts']<1796603432)
    self.t=ds[1]['ts'];self.s=ds[1]['data']['inputs'];self.model.write_text(json.dumps(ds[1]['data']['model']),encoding='utf8')
    self.s[REF]=dict(state='ok',reported=self.t,attributes=dict(ai=ds[0]['data']['plan'],faze='idle'))
    self.assertIsNone(self.run_tick()['row']['sim'])
    for k,v in nxt['data']['states'].items():
        if k in self.s:self.s[k].update({a:v[a] for a in ('state','reported') if a in v})
    self.s[REF]['attributes']['ai']=ds[1]['data']['plan']
    x=self.run_tick(nxt['ts']-self.t)
    self.assertEqual(x['row']['sim'],'Nabíjení');self.assertAlmostEqual(x['row']['sim_kw'],2.096)
    self.assertFalse(x['row']['match']);self.assertEqual(x['incidents'][0]['kind'],'plan')
if __name__=='__main__':unittest.main()
