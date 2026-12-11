"""FIX-141-05: measured household cost evidence, unknowns, persisted order."""
import copy
import tempfile
import unittest
from test_actual_energy_post140 import obs,feed,epoch
from energie_ai_sim.actual_energy import statistics,period
from energie_ai_sim.engine import site_stats as site
from energie_ai_sim.layout import clean_layout,ENERGY_COLUMNS
from energie_ai_sim.journal import Journal
from energie_ai_sim.storage_runtime import activate,save_layout
from energie_ai_sim.live import DEFAULT
from energie_ai_sim.mode_coordinator import DEFAULT as MODES

def evidence(t,soc,**kwargs):
    e=obs(t,**kwargs)
    e['house_capacity_kwh']=50
    e['states']={'soc':dict(value=soc,reported=t)}
    return e

def daily(l,t):
    return l['days'][site.local_day(t).isoformat()].get('household',{})

class Household141(unittest.TestCase):
    def test_nt_vt_round_trip_measured_losses_and_restart(self):
        t=epoch(2);l={}
        # 60s of AC 2kW charging, DC 1.8kW, and direct UPS 1kW.
        for n in (0,60):
            feed(l,t+n,evidence(t+n,n/1000,grid=3000,battery=-1800,house=1000,pv=0))
        first=daily(l,t)
        self.assertAlmostEqual(first['nt_kwh']['value'],1/60)
        self.assertAlmostEqual(first['grid_cost']['value'],3.5/60)
        self.assertAlmostEqual(l['household_fifo']['lots'][0]['cost'],7/60)
        # Restart retains evidence. Change direction through zero, no sign crossing.
        l=copy.deepcopy(l)
        feed(l,t+90,evidence(t+90,.075,grid=1000,battery=0,house=1000,pv=0),tariff='off',changed=t+60)
        # Discharge at DC 1.8kW, AC output 1.7kW, no export.
        feed(l,t+120,evidence(t+120,.06,grid=0,battery=1800,house=1700,pv=0),tariff='off')
        feed(l,t+150,evidence(t+150,.03,grid=0,battery=1800,house=1700,pv=0),tariff='off')
        q=daily(l,t)
        self.assertGreater(q['battery_kwh']['value'],0)
        self.assertGreater(q['battery_cost']['value'],0)
        self.assertGreater(q['saving']['value'],0)
        self.assertAlmostEqual(q['saving']['value'],q['battery_kwh']['value']*6-q['battery_cost']['value'])
        self.assertLess(q['battery_cost']['value'],q['battery_kwh']['value']*6)
    def test_pure_pv_and_unknown_opening(self):
        t=epoch(2);l={}
        for n in (0,60):
            feed(l,t+n,evidence(t+n,n/1000,grid=0,battery=-1800,house=1000,pv=3200))
        self.assertEqual(l['household_fifo']['lots'][0]['cost'],0)
        # Unambiguous zero import; mixed PV + battery discharge not attributed.
        feed(l,t+90,evidence(t+90,.075,grid=0,battery=0,house=1000,pv=1000))
        feed(l,t+120,evidence(t+120,.06,grid=0,battery=1800,house=1700,pv=0),tariff='off',changed=t+90)
        feed(l,t+150,evidence(t+150,.03,grid=0,battery=1800,house=1700,pv=0),tariff='off')
        self.assertEqual(daily(l,t)['battery_cost']['value'],0)
        self.assertGreater(daily(l,t)['saving']['value'],0)
        unknown={}
        for n in (0,60):
            feed(unknown,t+n,evidence(t+n,50,grid=0,battery=1800,house=1700,pv=0),tariff='off')
        q=statistics(unknown,{},t+60)['periods'][0]['household']
        self.assertGreater(q['battery_kwh']['value'],0)
        self.assertIsNone(q['battery_cost']['value'])
        self.assertIsNone(q['saving']['value'])
    def test_mixed_and_gap_and_legacy(self):
        t=epoch(2);l={}
        for n in (0,60):
            feed(l,t+n,evidence(t+n,0,grid=2000,battery=-1800,house=1000,pv=1500))
        self.assertIsNone(l['household_fifo']['lots'][0]['cost'])
        self.assertNotIn('nt_kwh',daily(l,t))
        for n in (300,360):
            feed(l,t+n,evidence(t+n,40,grid=0,battery=1800,house=1700,pv=0),tariff='off')
        self.assertIsNone(statistics(l,{},t+360)['periods'][0]['household']['battery_cost']['value'])
        old=site.blank();old['seconds']=3600
        self.assertIsNone(period([old],3600)['household']['nt_kwh']['value'])
        self.assertNotIn('household',old)
    def test_export_split_and_nt_negative_saving(self):
        t=epoch(2);l={}
        for n in (0,60):
            feed(l,t+n,evidence(t+n,n/1000,grid=3000,battery=-1800,house=1000,pv=0))
        feed(l,t+90,evidence(t+90,.075,grid=1000,battery=0,house=1000,pv=0))
        # One interval changes grid direction. Only positive grid power can
        # supply direct consumption. The subsequent export shares DC FIFO.
        feed(l,t+120,evidence(t+120,.06,grid=-900,battery=1800,house=800,pv=0))
        feed(l,t+150,evidence(t+150,.03,grid=-900,battery=1800,house=800,pv=0))
        q=daily(l,t)
        self.assertGreater(q['battery_kwh']['value'],0)
        self.assertLess(q['saving']['value'],0)
        self.assertAlmostEqual(q['saving']['value'],q['battery_kwh']['value']*3.5-q['battery_cost']['value'])
        self.assertLessEqual(q['nt_kwh']['value'],l['days'][site.local_day(t).isoformat()]['import_nt_kwh']+1e-8)
        self.assertLess(q['battery_cost']['value'],7/60)
    def test_missing_tariff_and_reseed_after_unknown_soc(self):
        t=epoch(2);l={}
        for n in (0,60):
            e=evidence(t+n,0,grid=1000,battery=0,house=1000,pv=0)
            e['states']={}
            feed(l,t+n,e,tariff=None)
        self.assertFalse(l['household_fifo']['initialized'])
        self.assertNotIn('nt_kwh',daily(l,t))
        self.assertTrue(daily(l,t)['grid_cost']['missing'])
        feed(l,t+90,evidence(t+90,0,grid=1000,battery=0,house=1000,pv=0))
        feed(l,t+120,evidence(t+120,0,grid=1000,battery=0,house=1000,pv=0))
        self.assertTrue(l['household_fifo']['initialized'])
        self.assertIsNone(statistics(l,{},t+120)['periods'][0]['household']['grid_cost']['value'])
    def test_persist_order_with_existing_layout(self):
        with tempfile.TemporaryDirectory() as d:
            j=Journal(d,{'paired':False});_,_,rev=activate(j,DEFAULT,MODES)
            original={'version':1,'profiles':{'desktop':{},'mobile':{}}}
            self.assertEqual(clean_layout(original),original)
            v=dict(original,energy_stats_columns=list(reversed(ENERGY_COLUMNS)))
            result=save_layout(j,v,rev)
            activate(j,DEFAULT,MODES)
            self.assertEqual(j.config_cache['layout'],v)
            with self.assertRaises(ValueError):clean_layout(dict(v,energy_stats_columns=['nt']*14))
            self.assertGreater(result['layout_revision'],rev)
