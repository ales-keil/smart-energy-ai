"""N14-12: actual SOC evidence, explicit night/legacy mode and shared gate."""
import unittest,copy,datetime as dt
from test_live_110 import DEFAULT,fixtures,epoch,own_states,n,action_for,make_plan,trusted_prices
from energie_ai_sim.engine import weekly_charge as w,energy_charge as charge,ai_engine as ai
from energie_ai_sim.compare import calculate
from energie_ai_sim.live import clean_settings

class Weekly140(unittest.TestCase):
 def frame(self,t,mode=w.ANY,**kw):
  raw,o=fixtures(t);settings=dict(DEFAULT,tyden95=True,weekly_policy=mode,nt_do99=False)
  settings.update(kw);return raw,o,settings,own_states(raw,t,o,settings)
 def test_legacy_and_source_choice(self):
  t=epoch(12);raw,o,c,s=self.frame(t);s[n.SOC]['state']='99';m={}
  charge.observe(m,s,t,hdo=n.hdo_info(s,t))
  self.assertFalse(w.status(s,m,t)['due'])
  s[w.MODE]['state']=w.NIGHT
  self.assertTrue(w.status(s,m,t,n.hdo_info(s,t))['due'])
  s[w.MODE]['state']=w.LEGACY
  self.assertEqual(w.config(s)['target'],95);self.assertEqual(w.config(s)['days'],7)
  self.assertFalse(w.status(s,m,t)['due'])
 def test_report_and_restart(self):
  t=epoch(2);raw,o,c,s=self.frame(t,w.NIGHT);s[n.SOC]['state']='99'
  m={};h=n.hdo_info(s,t);charge.observe(m,s,t,hdo=h)
  self.assertFalse(w.status(s,copy.deepcopy(m),t+1,h)['due'])
  self.assertEqual(w.status(s,m,t,h)['last_reached'],t)
  self.assertTrue(w.status(s,m,t+7*86400,h)['due'])
  s[n.SOC]['hypothetical_register']=True;m={}
  charge.observe(m,s,t,hdo=h);self.assertTrue(w.status(s,m,t,h)['due'])
  s[n.SOC].pop('hypothetical_register');s[n.SOC]['reported']=t-181
  charge.observe(m,s,t,hdo=h);self.assertTrue(w.status(s,m,t,h)['due'])
 def test_night_planning_and_guard(self):
  t=epoch(2);raw,o,c,s=self.frame(t,w.NIGHT,kapacita=10,nabijeni_kw=3,nocni_dve_faze=False,weekly_target_soc=97)
  h=n.hdo_info(s,t);p=calculate(s,t,{},h,trusted_prices(s,t))
  self.assertEqual(p['weekly95']['target'],97);self.assertTrue(p['weekly95']['due'])
  ws=[x for x in p['windows'] if x.get('weekly_charge')]
  self.assertTrue(ws,p['windows'])
  self.assertTrue(all(x['start']>=t and x['end']<=epoch(6) for x in ws))
  sample=dict(mode='charge',weekly_charge=True,reserve_charge=True,weekly_policy=w.NIGHT,weekly_target=97,weekly_window='1320:360',start=t,end=t+1800)
  self.assertEqual(w.guard(sample,s,{},t,h),'')
  s[n.SOC]['state']='97';m={};charge.observe(m,s,t,hdo=h);s[n.SOC]['state']='90'
  self.assertIn('dosažen',w.guard(sample,s,m,t,h))
  sample['weekly_target']=99;self.assertIn('nastavení',w.guard(sample,s,m,t,h))
 def test_no_nt_no_weekly_and_validation(self):
  t=epoch(12);raw,o,c,s=self.frame(t,w.NIGHT)
  p=calculate(s,t,{},n.hdo_info(s,t),trusted_prices(s,t))
  self.assertFalse(any(x.get('weekly_charge') for x in p['windows']))
  with self.assertRaises(ValueError):clean_settings(dict(DEFAULT,weekly_policy=w.NIGHT,weekly_start_minute=360,weekly_end_minute=360))
  self.assertFalse(w.eligible(epoch(5,55),epoch(6,10),w.config(s)))

 def test_inferred_hdo_and_changed_mode(self):
  t=epoch(2);raw,o,c,s=self.frame(t,w.NIGHT);s[n.SOC]['state']='99'
  h=n.hdo_info(s,t);s['__hdo_inferred__']={'state':'on'};m={}
  charge.observe(m,s,t,hdo=h);self.assertTrue(w.status(s,m,t,h)['due'])
  s.pop('__hdo_inferred__');self.assertFalse(w.status(s,m,t,h)['due'])
  sample=dict(mode='charge',weekly_charge=True,reserve_charge=True,weekly_policy=w.NIGHT,weekly_target=99,weekly_window='1320:360',start=t,end=t+1800)
  s[w.MODE]['state']=w.LEGACY
  self.assertIn('nastavení',w.guard(sample,s,m,t,h))

class WeeklySharedGate(unittest.IsolatedAsyncioTestCase):
 async def test_persisted_evidence_blocks_only_weekly_reserve(self):
  import tempfile,pathlib
  from test_live_110 import FakeCo,Live
  from energie_ai_sim.simulation_runtime import SimulatedLive
  t=epoch(2)
  with tempfile.TemporaryDirectory() as folder:
   co=FakeCo(folder,t);live=Live(co,pathlib.Path(folder)/'energie_ai_sim_data')
   settings=dict(DEFAULT,tyden95=True,weekly_policy=w.NIGHT,weekly_target_soc=97,nt_do99=False)
   plan=make_plan('charge',t,t+1800);plan['windows'][0].update(weekly_charge=True,reserve_charge=True,weekly_policy=w.NIGHT,weekly_target=97,weekly_window='1320:360',end_soc=97)
   live.data.update(settings=settings,plan=copy.deepcopy(plan))
   before=copy.deepcopy(live.data['plan'])
   model={w.KEY:dict(any={},night={'97':t-3600},night_window='1320:360')}
   co.journal.model=lambda:(model,'Vlastní naučený model SQLite')
   gated=await live.weekly_plan(co.s,t)
   self.assertIn('dosažen',gated['__weekly_block__'])
   shadow=SimulatedLive(live,plan,t)
   self.assertEqual((await shadow.weekly_plan(shadow.raw(),t))['__weekly_block__'],gated['__weekly_block__'])
   self.assertEqual(live.data['plan'],before)
   self.assertFalse(co.hass.services.calls)
   live.data['settings']['nt_do99']=True
   self.assertNotIn('__weekly_block__',await live.weekly_plan(co.s,t))
   live.data['settings']['nt_do99']=False
   co.journal.model=lambda:({},'Vlastní model nedostupný – bez přepsání')
   self.assertIn('nedostupný',(await live.weekly_plan(co.s,t))['__weekly_block__'])
