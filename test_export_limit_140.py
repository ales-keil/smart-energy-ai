"""N14-05: shared command ceiling, physical measurement and restart persistence."""
import copy
import tempfile
import unittest
from test_live_110 import DEFAULT, MODE_DEFAULT, fixtures, epoch, make_plan
from test_shared_controller_132 import setup_frame
from energie_ai_sim.export_guard import cap_w, cap_kw, observe, configuration, GRID_KEY
from energie_ai_sim.live import own_states, action_for, EXPORT, PRICE
from energie_ai_sim.native_runtime import decision_frame
from energie_ai_sim.mode_coordinator import inject, clean
from energie_ai_sim.journal import Journal


class ExportLimit140(unittest.TestCase):
    def test_exact_boundaries_and_original_request(self):
        for watts in (4599,4600,4601,24000):
            self.assertEqual(cap_w(watts),min(watts,4600))
        for kw in (4.599,4.6,4.601,15):
            self.assertEqual(cap_kw(kw),min(kw,4.6))
        self.assertEqual(cap_w(float('nan')),0)
        settings=dict(DEFAULT,prodej_kw=4.601)
        cfg=copy.deepcopy(MODE_DEFAULT);cfg['parameters']['sale_power']=4601
        status=configuration(settings,cfg)
        self.assertTrue(status['above_auto'] and status['above_manual'])
        self.assertEqual(settings['prodej_kw'],4.601)
        self.assertEqual(cfg['parameters']['sale_power'],4601)
        raw,t,opts,_=setup_frame()
        self.assertEqual(float(own_states(raw,t,opts,settings)['input_number.nt_baterie_prodej_kw']['state']),4.6)
        self.assertEqual(float(inject({},t,cfg)['input_number.fve_prodej_vykon']['state']),4600)

    def test_manual_native_shared_decision_and_bms(self):
        for watts in (4599,4600,4601,24000):
            raw,t,opts,cfg=setup_frame('manual_sale',sale_power=watts)
            first=decision_frame(raw,t,opts,cfg,DEFAULT,{}, {})
            self.assertEqual(first,decision_frame(raw,t,opts,cfg,DEFAULT,{}, {}))
            self.assertEqual(first['action']['values'][EXPORT],min(watts,4600))
            self.assertEqual(cfg['parameters']['sale_power'],watts)
        raw['sensor.deye_stridac_battery']['attributes']['BMS Discharging Current']=20
        result=decision_frame(raw,t,opts,cfg,DEFAULT,{}, {})
        self.assertTrue(result['action'] is None or result['action']['values'][EXPORT]<4600)

    def test_ai_action_caps_old_plan(self):
        t=epoch(8);raw,opts=fixtures(t)
        settings=dict(DEFAULT,prodej_kw=15)
        plan=make_plan('sell',t,t+1800)
        plan['windows'][0]['power']=15
        s=own_states(raw,t,opts,settings)
        action,reason=action_for(plan,s,raw,t,settings)
        self.assertIsNotNone(action,reason)
        self.assertEqual(action['values'][EXPORT],4600)

    def test_physical_export_signed_units_and_unknown(self):
        t=1000;opts={'entities':{'grid':'sensor.meter'}}
        raw={GRID_KEY:{'state':'-4601','reported':t,'attributes':{'unit_of_measurement':'W'}}}
        active=observe(raw,t,opts)
        self.assertTrue(active['active'])
        self.assertEqual(active['transition'],'exceeded')
        self.assertIsNone(observe(raw,t+10,opts,active)['transition'])
        stale=observe(raw,t+181,opts,active)
        self.assertEqual(stale['quality'],'unknown');self.assertTrue(stale['active'])
        self.assertIsNone(stale['measured_w'])
        self.assertTrue(observe({},t,opts,active)['active'])
        self.assertEqual(observe(raw,t,{},active)['quality'],'unknown')
        for unit,value,invert,expected in [('W',-4599,False,False),('W',-4600,False,False),
                                          ('kW',4.601,True,True),('kW',4.6,True,False),
                                          ('W',7000,False,False)]:
            row={GRID_KEY:{'state':str(value),'reported':t,'attributes':{'unit_of_measurement':unit}}}
            result=observe(row,t,dict(opts,invert_grid=invert),active)
            self.assertIs(result['active'],expected)
            if not expected:self.assertEqual(result['transition'],'returned')

    def test_persistent_last_alarm_after_restart(self):
        opts={'paired':False,'entities':{'grid':'sensor.meter'}}
        with tempfile.TemporaryDirectory() as folder:
            j=Journal(folder,opts)
            raw={GRID_KEY:{'state':'-4800','reported':1000,'attributes':{'unit_of_measurement':'W'}}}
            self.assertTrue(j.observe_export_limit(raw,1000)['active'])
            restarted=Journal(folder,opts)
            unknown=restarted.observe_export_limit({},1300)
            self.assertTrue(unknown['active']);self.assertEqual(unknown['last_export_w'],4800)
            raw[GRID_KEY].update(state='-4600',reported=1300)
            normal=restarted.observe_export_limit(raw,1300)
            self.assertFalse(normal['active']);self.assertEqual(normal['transition'],'returned')
            self.assertFalse(Journal(folder,opts).observe_export_limit({},1600)['active'])


class ExportTransport140(unittest.IsolatedAsyncioTestCase):
    async def test_unexpected_overlimit_stops_but_allows_restore(self):
        from unittest.mock import patch
        from test_live_110 import FakeCo, native_fixture
        from energie_ai_sim.live import Live
        with tempfile.TemporaryDirectory() as folder:
            co=native_fixture(FakeCo(folder,epoch(2)));live=Live(co,co.journal.folder)
            live.data.update(mode='LIVE',native=True,phase='prepare',snapshot={EXPORT:'20'},action={'mode':'native','kind':'sell','owners':['manual_sale'],'values':{EXPORT:4601}})
            with patch('energie_ai_sim.live.time.time',return_value=co.t):
                with self.assertRaisesRegex(ValueError,'4600'):
                    await live.send(live.raw(),EXPORT,4601)
                self.assertEqual(live.data['mode'],'STOP')
                self.assertEqual(live.data['phase'],'restore')
                self.assertFalse(co.hass.services.calls)
                co.s[EXPORT]['state']='5000'
                await live.send(live.raw(),EXPORT,20,True)
                self.assertEqual(co.hass.services.calls[-1][:2],(EXPORT,20.0))
