"""Synthetic panel and physical decision regressions, without HA writes."""
import unittest
from types import SimpleNamespace
import test_native_120
from test_tuv_simulation_140 import frame
from energie_ai_sim.connections import guard,proposed,thermal,apply_thermal,module_count
from energie_ai_sim.tuv_control import decide
from energie_ai_sim.tuv_forecast import observe
from energie_ai_sim.tuv_config import validate
from energie_ai_sim.fields import FIELDS,MAPPED
from energie_ai_sim.adapter import mapping
from energie_ai_sim.setup_sources import selectable
from energie_ai_sim.energy_history import chart,evidence
from energie_ai_sim.actual_energy import observation

class Connections(unittest.TestCase):
    def test_limit_and_restore(self):
        old={'modules':True,'entities':{'cell1':'sensor.a','cell15':'sensor.b'}}
        self.assertEqual(len(FIELDS['modules']),15)
        self.assertEqual(module_count(old),15)
        form=dict(revision='a',rows=[],solar='',thermal=thermal(old))
        for count in (0,16,1.5,False):
            with self.assertRaises(ValueError):proposed(old,form,dict(revision='a',count=count))
        with self.assertRaises(ValueError):proposed(old,form,dict(revision='b'))
        o,_=proposed(old,form,dict(revision='a',count=1))
        self.assertEqual(set(mapping(o).values()),{'sensor.a'})
        self.assertEqual(o['entities'],old['entities'])
        self.assertIn('sensor.b',mapping(dict(o,module_count=15)).values())

    def test_local_guard(self):
        live=SimpleNamespace(data=dict(mode='LIVE'),closing=False,corrupt=False,backup_busy=False,maintenance_fault=False,
            restart_pending=False,co=SimpleNamespace(configuration_pending=False),pending=None,
            mode_config=lambda:dict(enabled={'auto_nt':True,'house_nt':True}))
        guard(live,{'carrange','solar'})
        guard(live,{'summer'})
        with self.assertRaisesRegex(ValueError,'Auto NT') as e:guard(live,{'plug'})
        self.assertNotIn('Domácnost',str(e.exception))
        live.data['tuv_owned']={'b1':{}}
        with self.assertRaises(ValueError):guard(live,{'heater_switch'})

    def test_vehicle_info_is_not_physical_power(self):
        self.assertTrue(selectable('caractive','binary_sensor.active',{},'on'))
        self.assertFalse(selectable('carrange','sensor.w',{'unit_of_measurement':'W'}))
        states={MAPPED['carrange']:dict(reported=100,state='238',attributes={'unit_of_measurement':'km'})}
        obs=observation(states,100,dict(vehicle=True,entities={'carrange':'sensor.range'}),{},None,'STOP')
        self.assertEqual(obs['states']['carrange']['value'],238)
        self.assertIsNone(obs['meters']['car']['w'])

    def test_activity_evidence(self):
        rows=[dict(t=t,values={'spot':dict(scope='a',v=-.25,reported=t),'nt':dict(scope='a',v=1,reported=t)}) for t in (0,60)]
        cols=('spot','nt','car')
        self.assertEqual(chart({k:evidence(rows,k) for k in cols},0,180,cols)[0][1:4],[-.25,1,None])
        self.assertEqual(chart({k:evidence(rows,k) for k in cols},0,180,cols)[2][1:4],[None]*3)

    def test_element_sequence(self):
        s,t,o,cfg,_=frame(52,42)
        o.update(tuv_simple=True,tuv_b2_type='element',tuv_pump_w=2200)
        q=validate(o);ob=observe(s,t,o,cfg)
        ctl=dict(b1_enabled=True,b2_mode='Teploty')
        def check(a,b,**changes):
            x=decide(q,dict(ob,**changes),ctl,{},t)
            self.assertEqual((x['b1'],x['pump']),(a,b))
        check(True,False,available_kw=6)
        check(True,False,available_kw=3,heater_on=True)
        check(True,True,available_kw=6,heater_on=True)
        check(False,True,t1=70,available_kw=3)
        check(False,False,t1=70,t2=60)
        check(False,False,available_kw=6,battery_kw=1)
        check(False,False,available=False)
        check(False,False,grid_kw=1)

    def test_short_form_pump(self):
        s,t,old,cfg,_=frame(58,38)
        o=dict(entities=old['entities'],summer=True)
        apply_thermal(o,dict(thermal(o),tuv_enabled=True,tuv_hydraulic_confirmed=True,tuv_house_includes=True))
        q=validate(o);ob=observe(s,t,o,cfg)
        ctl=dict(b1_enabled=True,b2_mode='Teploty')
        def result(**change):return decide(q,dict(ob,**change),ctl,{'stable':{'b1':40,'both':40}},t)
        self.assertTrue(result()['b1'])
        self.assertFalse(result()['pump'])
        self.assertTrue(result(heater_on=True)['pump'])
        self.assertFalse(result(heater_on=True,pump_on=True,t1=50)['pump'])
        self.assertFalse(result(heater_on=True,pump_on=True,t2=55)['pump'])
