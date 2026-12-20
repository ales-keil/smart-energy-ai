import sys,types,pathlib,os,zipfile,json,io,copy,unittest,tempfile,sqlite3,ast
base=pathlib.Path(__file__).resolve().parent/'custom_components'/'energie_ai_sim'
mod=types.ModuleType('energie_ai_sim');mod.__path__=[str(base)];sys.modules[mod.__name__]=mod
from energie_ai_sim.journal import Journal
from energie_ai_sim.adapter import prepare,summer
from tools.historical_profile import mapping,MAPPED
from energie_ai_sim.compare import *
archive=zipfile.ZipFile(os.environ['ENERGIE_HANDOFF']) if os.getenv('ENERGIE_HANDOFF') else None
def sample(i):
    name='04_Diagnostika/energie_ai_export'+(' (1)' if i else '')+'.zip'
    return json.loads(zipfile.ZipFile(io.BytesIO(archive.read(name))).read('aktualni_diagnostika.json'))
class Tests(unittest.TestCase):
 def setUp(self):
    if archive is None:self.skipTest('Requires ENERGIE_HANDOFF diagnostic ZIP')
    self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
    self.d=sample(1);self.t=self.d['created'];self.s=self.d['states']
    self.o=dict(paired=True,minutes=5,modules=True,wallbox=True,vehicle=True,entities={k:e for k,e in MAPPED.items() if e in self.s or e==REF})
    self.j=Journal(self.tmp.name,self.o)
    self.model=pathlib.Path(self.tmp.name)/'energie'/'baterie_ai_model.json'
    self.model.parent.mkdir();self.model.write_bytes(encode(self.d['model']))
 def tick(self,offset=0):
    s={k:copy.deepcopy(self.s[v]) for k,v in mapping(self.o).items() if v in self.s}
    return self.j.tick(s,self.t+offset)['row']
 def test_replay_both(self):
    for i in [0,1]:
        d=sample(i);self.s=d['states'];self.t=d['created'];self.model.write_bytes(encode(d['model']));before=self.model.read_bytes()
        self.j.model_path.unlink(missing_ok=True);self.j.force=True;r=self.tick();self.assertEqual(r['status'],'SIMULACE');self.assertEqual(self.model.read_bytes(),before)
        self.assertEqual(json.loads(encode(self.j.plan)),d['candidate'])
 def test_comparison(self):
    self.assertIsNone(self.tick()['match'])
    self.s[REF]=dict(state='ok',attributes={'ai':copy.deepcopy(self.j.plan)},reported=self.t)
    self.assertTrue(self.tick(30)['match'])
    self.s[REF]['attributes']['ai']['windows'][0]['power']=5
    self.assertFalse(self.tick(60)['match'])
    self.s[REF]['attributes']['nahled']=True
    self.assertIsNone(self.tick(90)['match'])
 def test_stop(self):
    self.tick();self.s[STOP]['state']='on';self.assertIsNotNone(self.tick(30)['sim'])
    del self.s[STOP];self.assertIsNotNone(self.tick(60)['sim'])
    self.j.runtime_mode='STOP';self.assertIsNone(self.tick(90)['sim'])
 def test_pause(self):
    self.o['paused']=True;r=self.tick();self.assertIsNone(r['sim']);self.assertEqual(r['soc'],26)
 def test_stale(self):
    self.assertIsNone(self.tick(360)['sim'])
 def test_bms_missing(self):
    del self.s[n.SOC]['attributes']['BMS Charging Current'];self.assertIsNone(self.tick()['sim'])
 def test_bms_zero(self):
    self.s[n.SOC]['attributes']['BMS Charging Current']=0
    self.assertEqual(self.tick()['bms'],0)
    self.assertFalse(any(w['mode']=='charge' for w in self.j.plan.get('windows',[])))
 def test_missing_price(self):
    del self.s[PRICE];self.assertIsNone(self.tick()['sim'])
 def test_bad_schedule(self):
    self.s[n.NT]['state']='on';self.assertIsNone(self.tick()['sim'])
 def test_standalone(self):
    self.o.update(paired=False,modules=False,wallbox=False,vehicle=False,entities={k:MAPPED[k] for k in ('soc','price','schedule')})
    r=self.tick();self.assertEqual(r['status'],'SIMULACE');self.assertIsNone(r['legacy']);self.assertIsNone(r['car']);self.assertTrue(self.j.plan['windows'])
 def test_separate_bms(self):
    self.s[n.SOC]['attributes']={'unit_of_measurement':'%'}
    for k,v,u in [('amps',51,'A'),('volts',52.1,'V')]:
        self.o['entities'][k]=MAPPED[k];self.s[MAPPED[k]]=dict(state=str(v),attributes={'unit_of_measurement':u},reported=self.t)
    self.assertAlmostEqual(self.tick()['bms'],2.6571)
 def test_units(self):
    self.o['invert_grid']=True
    self.s[POWER['grid']]=dict(state='2',attributes={'unit_of_measurement':'kW'},reported=self.t)
    self.assertEqual(self.tick()['grid'],-2)
 def test_summer(self):
    self.o.update(summer=True,margin_kw=.2,summer_soc=80,heater_kw=2,water_target=55)
    r=dict(status='SIMULACE',grid=-3,battery=-1,pv=5,soc=90,sim='idle',legacy=None)
    self.assertIn('teplota',summer({},self.t,self.o,r)['summer'])
    s={MAPPED['water']:dict(state='40',reported=self.t)}
    self.assertIn('Možný',summer(s,self.t,self.o,r)['summer'])
    for k,v in [('soc',30),('battery',1),('legacy','Prodej'),('grid',2),('pv',None)]:
        self.assertNotIn('Možný',summer(s,self.t,self.o,dict(r,**{k:v}))['summer'])
 def test_restart_export(self):
    self.tick();self.j=Journal(self.tmp.name,self.o);self.assertEqual(self.tick(30)['count'],2)
    with zipfile.ZipFile(self.j.export()) as z:
        self.assertIsNone(z.testzip());self.assertEqual(len(z.read('porovnani.csv').splitlines()),3);self.assertTrue(z.read('plany.jsonl'))
 def test_forecast(self):
    self.tick();end=self.j.plan['windows'][0]['end']
    self.s[n.SOC]['reported']=end+5;self.s[n.SOC]['state']='24'
    r=self.tick(end+10-self.t);self.assertEqual(r['forecast'][4],24)
 def test_no_service_path(self):
    for f in base.rglob('*.py'):
        tree=ast.parse(f.read_text(encoding='utf8'))
        if f.name=='live.py':
            self.assertEqual(sum(isinstance(x,ast.Attribute) and x.attr=='async_call' for x in ast.walk(tree)),1);continue
        self.assertFalse(any(isinstance(x,ast.Attribute) and x.attr in ('services','async_set','async_call','async_fire') for x in ast.walk(tree)),f)
    self.assertNotIn('callService',(base/'frontend/panel.js').read_text(encoding='utf8'))
 def test_missing_optional(self):
    for k in ('car','carsoc','battery','grid','pv','house','water','heater','temp'):
        self.s.pop(MAPPED[k],None)
    r=self.tick();self.assertEqual(r['status'],'SIMULACE');self.assertIsNone(r['grid'])
 def test_price_conversion(self):
    a=self.s[PRICE]['attributes'];a['unit_of_measurement']='Kč/kWh'
    for k in list(a):
        if n.timestamp(k) is not None:a[k]=float(a[k])/1000
    self.assertAlmostEqual(self.tick()['price'],6.334604)
 def test_missing_model(self):
    self.model.unlink();r=self.tick();self.assertIn('nedostupný',r['model']);self.assertFalse(self.model.exists())
 def test_no_fabricated_forecast(self):
    self.tick();end=self.j.plan['windows'][0]['end'];self.s[n.SOC]['reported']=end+150
    self.assertIsNone(self.tick(end+155-self.t)['forecast'])
 def test_invalid_reference(self):
    self.s[REF]=dict(state='ok',attributes={'ai':{'windows':[{}]}},reported=self.t)
    r=self.tick();self.assertIsNone(r['match']);self.assertEqual(r['status'],'SIMULACE')
 def test_descriptions(self):
    from energie_ai_sim.fields import FIELDS,PARAMS
    tr=json.loads((base/'translations/cs.json').read_text(encoding='utf8'))
    for section in ('config','options'):
        steps=tr[section]['step']
        for page,items in FIELDS.items():
            for k,*_ in items:
                self.assertTrue(steps[page]['data_description'][k]);self.assertTrue(steps[page]['data'][k])
        for k in PARAMS:self.assertTrue(steps['limits']['data_description'][k])
if __name__=='__main__':unittest.main()
