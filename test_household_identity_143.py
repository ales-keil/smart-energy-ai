"""Regression: identity/size changes, stale grid, physical AC/DC cost basis."""
import copy
import unittest
from test_actual_energy_post140 import obs,feed,raw,epoch
from test_household_stats_141 import evidence,daily
from test_live_110 import fixtures
from energie_ai_sim.actual_energy import meter_scope,statistics
from energie_ai_sim.engine import site_stats as site,energy_accounts as fifo

class Identity143(unittest.TestCase):
    def test_household_soc_mapping_and_capacity_break_cost_continuity(self):
        t=epoch(2);l={}
        def sample(n,soc,cap=50,ident='soc-a',**kw):
            e=evidence(t+n,soc,**kw);e['house_capacity_kwh']=cap
            e['states']['soc']['identity']=ident
            return e
        for n in (0,60):
            feed(l,t+n,sample(n,n/1000,grid=3000,battery=-1800,house=1000,pv=0))
        self.assertAlmostEqual(l['household_fifo']['lots'][0]['cost'],7/60)
        past=copy.deepcopy(daily(l,t))
        feed(l,t+90,sample(90,40,ident='soc-b',grid=1000,battery=0,house=1000,pv=0))
        self.assertFalse(l.get('household_fifo',{}).get('initialized'))
        self.assertEqual(daily(l,t),past)
        feed(l,t+120,sample(120,40,ident='soc-b',grid=0,battery=1800,house=1700,pv=0),tariff='off')
        self.assertTrue(l['household_fifo']['initialized'])
        self.assertIsNone(statistics(l,{},t+120)['periods'][0]['household']['battery_cost']['value'])
        feed(l,t+150,sample(150,40,cap=60,ident='soc-b',grid=0,battery=1800,house=1700,pv=0),tariff='off')
        self.assertFalse(l['household_fifo']['initialized'])
        self.assertIsNone(statistics(l,{},t+150)['periods'][0]['household']['saving']['value'])

    def test_duplicate_physical_meter_even_with_different_sign_scopes(self):
        t=epoch(2);l={}
        for n in (0,60):
            e=evidence(t+n,30,grid=3000,battery=-1800,house=1000,pv=0)
            for k in ('grid','house','battery','pv'):e['meters'][k]['identity']=k
            e['meters']['battery']['identity']='grid'
            self.assertIsNone(meter_scope(e))
            feed(l,t+n,e)
        self.assertNotIn('battery_cost',daily(l,t))
        self.assertAlmostEqual(l['days'][site.local_day(t).isoformat()]['import_kwh'],.05)

    def test_repeated_grid_report_eventually_records_gap_and_resets_fifo(self):
        t=epoch(2);l={}
        for n in (0,60):
            feed(l,t+n,evidence(t+n,n/1000,grid=3000,battery=-1800,house=1000,pv=0))
        self.assertTrue(l['household_fifo']['initialized'])
        for n in (90,120,150,180):
            e=evidence(t+n,.06,grid=3000,battery=-1800,house=1000,pv=0)
            e['meters']['grid']['reported']=t+60
            r=raw(t+n,e);r['grid_reported']=t+60
            site.update(l,r)
        row=l['days'][site.local_day(t).isoformat()]
        self.assertAlmostEqual(row['import_kwh'],.05)
        self.assertAlmostEqual(row['gap_seconds'],120)
        self.assertNotIn('household_fifo',l)

    def test_trade_fifo_mapping_and_capacity_reset_keep_history(self):
        t=epoch(2);l={}
        def states(at,soc=0):
            s,_=fixtures(at)
            for k,v in {'battery_power':-1800,'external_power':3000,'load_ups_power':1000,'pv_power':0,'battery':soc}.items():
                s[fifo.P+k]['state']=str(v)
                s[fifo.P+k]['reported']=at
                s[fifo.P+k]['attributes']['unit_of_measurement']='%' if k=='battery' else 'W'
            return s
        scope=['grid','house','battery','pv','soc']
        fifo.update(l,states(t),t,'charge',50,scope)
        fifo.update(l,states(t+60,.06),t+60,'charge',50,scope)
        self.assertGreater(l['inventory_known_cost'],0)
        before=copy.deepcopy(l['days'])
        fifo.update(l,states(t+90,40),t+90,'charge',50,[*scope[:-1],'new-soc'])
        self.assertEqual(l['inventory_known_cost'],0)
        self.assertEqual(l['inventory_unknown_dc_kwh'],20)
        for day,row in before.items():
            for k,v in row.items():
                if k!='gap_seconds':self.assertEqual(l['days'][day][k],v)
        fifo.update(l,states(t+120,40),t+120,'charge',60,[*scope[:-1],'new-soc'])
        self.assertEqual(l['inventory_known_cost'],0)
        self.assertEqual(l['inventory_unknown_dc_kwh'],24)
        fifo.update(l,states(t+150,40),t+150,'charge',60,None,mapping_valid=False)
        self.assertFalse(l['inventory_initialized'])
        self.assertEqual(l['inventory_dc_kwh'],0)
