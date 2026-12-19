"""Thermal budget and one shared FVE allocation. All values are synthetic."""
import copy
import datetime as dt
import unittest
from unittest.mock import patch
from energie_ai_sim.tuv_simulation import observe,thermal,joint,HEAT_CAPACITY
from energie_ai_sim.tuv_config import validate
from energie_ai_sim.fields import MAPPED
from energie_ai_sim.compare import POWER,n
from energie_ai_sim.live import valid_plan
from test_tuv_config_140 import options

def frame(t1=45,t2=35,pv=5,house=1,grid=-4,battery=0,car=0):
    t=dt.datetime(2026,6,1,16,tzinfo=n.TZ).timestamp()
    o=options()
    o.update(tuv_priority=True,tuv_priority_order='surplus_first',tuv_power_confirm_s=0,
             tuv_b1_l=100,tuv_b2_l=100,tuv_b1_max=70,tuv_b2_target=60,
             tuv_delta_on=3,tuv_delta_off=1,tuv_transfer_reserve=2,
             tuv_loss_b1_kw=.05,tuv_loss_b2_kw=.05,tuv_draw_kw=.1,
             tuv_b1_pause_s=0,tuv_pump_pause_s=0,tuv_b1_max_run_s=7200,tuv_pump_max_run_s=7200)
    s={}
    def put(k,v,u=None):s[k]=dict(state=str(v),reported=t,attributes={'unit_of_measurement':u} if u else {})
    put(MAPPED['water'],t1,'°C');put(MAPPED['water2'],t2,'°C')
    put(MAPPED['heater_switch'],'off');put(MAPPED['pump_switch'],'off')
    put(MAPPED['heater'],0,'W');put(MAPPED['pump_power'],0,'W')
    for k,v in [('pv',pv),('house',house),('grid',grid),('battery',battery)]:put(POWER[k],v*1000,'W')
    put(n.SOC,70,'%')
    if car:
        o['wallbox']=True;o['entities']['car']='sensor.test_car';put(POWER['car'],car*1000,'W')
    cfg={'enabled':{'battery_ai':True}}
    end=t+3*3600
    p=dict(created=t,horizon_end=end,windows=[dict(start=t,end=end,mode='hold',power=0,end_soc=70)])
    return s,t,o,cfg,p

def predict(model,s,stamp,now):
    return dict(pv_kw=5.,house_kw=1.,house_samples=3)

class TuvSimulation(unittest.TestCase):
    def run_thermal(self,s,t,o,cfg,p,**kwargs):
        ob=observe(s,t,o,cfg)
        self.assertTrue(ob['available'],ob)
        with patch('energie_ai_sim.tuv_simulation.energy_forecast.predict',side_effect=predict):
            return thermal(validate(o),s,t,{},p,ob,**kwargs)
    def test_energy_conservation_and_single_source(self):
        s,t,o,cfg,p=frame()
        old=copy.deepcopy(s)
        r=self.run_thermal(s,t,o,cfg,p)
        self.assertEqual(s,old)
        self.assertGreater(r['heater_kwh'],0)
        self.assertGreater(r['transfer_kwh'],0)
        self.assertGreater(r['pump_kwh'],0)
        self.assertAlmostEqual(r['fve_kwh'],r['heater_kwh']+r['pump_kwh'])
        self.assertAlmostEqual(r['heat_balance_error_kwh'],0,places=7)
        self.assertEqual(r['grid_heat_kwh'],0)
        self.assertEqual(r['battery_heat_kwh'],0)
        for x in r['slots']:
            self.assertLessEqual(x['t1_end'],o['tuv_b1_max']+1e-6)
            self.assertLessEqual(x['t2_end'],o['tuv_b2_max']+1e-6)
            self.assertLessEqual(x['fve_kwh'],x['available_kw']*(x['end']-x['start'])/3600+1e-8)
            self.assertAlmostEqual(x['pv_kw']-x['car_kw']-x['residual_pv_kw'],x['fve_kwh']*3600/(x['end']-x['start']))
    def test_cloud_active_car_and_discharge(self):
        for pv,house,grid,bat,car in ((0,1,1,0,0),(5,4,-1,0,3),(5,1,-4,1,0)):
            s,t,o,cfg,p=frame(pv=pv,house=house,grid=grid,battery=bat,car=car)
            r=self.run_thermal(s,t,o,cfg,p)
            self.assertEqual(r['slots'][0]['heater_kwh'],0)
            if bat or not pv:self.assertEqual(r['slots'][0]['fve_kwh'],0)
    def test_low_b2_does_not_authorize_nt_and_critical_b1(self):
        for t1,t2,need in ((45,10,False),(40,60,True)):
            s,t,o,cfg,p=frame(t1,t2,pv=0,grid=1)
            ob=observe(s,t,o,cfg)
            with patch('energie_ai_sim.tuv_simulation.energy_forecast.predict',return_value=dict(pv_kw=0.,house_kw=1.,house_samples=3)):
                r=thermal(validate(o),s,t,{},p,ob)
            self.assertEqual(r['nt_approval_needed'],need)
            self.assertFalse(r['nt_approved'])
            self.assertEqual(r['fve_kwh'],0)
            self.assertEqual(r['grid_heat_kwh'],0)
    def test_stale_and_wrong_measurement_boundary(self):
        s,t,o,cfg,p=frame()
        s[MAPPED['water2']]['reported']=t-181
        self.assertFalse(observe(s,t,o,cfg)['available'])
        s,t,o,cfg,p=frame()
        s[MAPPED['heater_switch']]['state']='on';s[MAPPED['heater']]['state']='2000'
        self.assertFalse(observe(s,t,o,cfg)['available'])
        s,t,o,cfg,p=frame()
        o['entities'].pop('heater');o['entities'].pop('pump_power')
        self.assertTrue(observe(s,t,o,cfg)['available'])
        s[MAPPED['heater_switch']]['state']='on'
        ob=observe(s,t,o,cfg)
        self.assertTrue(ob['available'])
        self.assertIsNone(ob['heater_kw'])
        self.assertFalse(ob['heater_measured'])
        self.assertEqual(ob['heater_estimated_kw'],2)
        self.assertEqual(ob['base_house_kw'],1)
        self.assertEqual(ob['available_kw'],3.8)
    def test_priority_does_not_change_physical_soc_or_override_manual(self):
        s,t,o,cfg,p=frame()
        p['windows'][0]['mode']='sell'
        p['windows'][0]['power']=4.6
        o['tuv_priority']=False
        self.assertEqual(self.run_thermal(s,t,o,cfg,p)['fve_kwh'],0)
        o['tuv_priority']=True
        self.assertGreater(self.run_thermal(s,t,o,cfg,p)['fve_kwh'],0)
        p['windows'][0]['manual']=True
        self.assertEqual(self.run_thermal(s,t,o,cfg,p)['fve_kwh'],0)
        self.assertEqual(s[n.SOC]['state'],'70')
    def test_joint_overlay_and_non_executable(self):
        s,t,o,cfg,p=frame();ob=observe(s,t,o,cfg);old=copy.deepcopy(s)
        def solver(data,*args,**kwargs):
            self.assertIn('__tuv_forecast__',data)
            self.assertTrue(data['__tuv_blocked_trade__'])
            return copy.deepcopy(p)
        with patch('energie_ai_sim.tuv_simulation.energy_forecast.predict',side_effect=predict),patch('energie_ai_sim.compare.calculate',side_effect=solver):
            r=joint(s,t,o,cfg,{}, {},{},p,ob)
        self.assertTrue(r['joint_complete'],r['reason'])
        self.assertFalse(valid_plan(r['battery_plan'],t))
        self.assertEqual(s,old)

    def test_separate_power_confirmation_and_maxima(self):
        s,t,o,cfg,p=frame()
        o['tuv_power_confirm_s']=120
        r=self.run_thermal(s,t,o,cfg,p,stable_seconds={'b1':0,'pump':120,'both':0})
        self.assertEqual(r['slots'][0]['heater_kwh'],0)
        s[MAPPED['water']]['state']='71'
        self.assertFalse(observe(s,t,o,cfg)['available'])

    def test_real_solver_audit_and_replay(self):
        import tempfile
        from test_shared_controller_132 import setup_frame
        from energie_ai_sim.journal import Journal
        from energie_ai_sim.live import DEFAULT,own_states,trusted_prices
        from energie_ai_sim.mode_coordinator import inject
        from energie_ai_sim.compare import inputs
        from energie_ai_sim.planning_runtime import candidate
        from energie_ai_sim.storage_runtime import activate
        from energie_ai_sim.planning_history import read_runs,replay
        from energie_ai_sim.tuv_simulation import refresh
        raw,t,opts,cfg=setup_frame('battery_ai')
        _,_,extra,_,_=frame(t1=40,t2=35)
        opts.update({k:v for k,v in extra.items() if k!='entities'})
        opts['entities'].update({k:v for k,v in extra['entities'].items() if k not in opts['entities']})
        def put(k,v,u=None):raw[k]=dict(state=str(v),reported=t,attributes={'unit_of_measurement':u} if u else {})
        put(MAPPED['water'],40,'°C');put(MAPPED['water2'],35,'°C')
        put(MAPPED['heater_switch'],'off');put(MAPPED['pump_switch'],'off')
        put(MAPPED['heater'],0,'W');put(MAPPED['pump_power'],0,'W')
        put(POWER['pv'],5000,'W');put(POWER['grid'],-4300,'W')
        before=copy.deepcopy(raw)
        with tempfile.TemporaryDirectory() as d:
            j=Journal(d,opts);j.runtime_mode='LIVE'
            settings,cfg,_=activate(j,DEFAULT,cfg)
            s=inject(own_states(raw,t,opts,settings),t,cfg)
            h=inputs(s,t)[1];prices=trusted_prices(s,t)
            baseline,_=candidate(raw,t,opts,cfg,settings,{})
            with j.storage.transaction(write=True) as db:
                r=refresh(j,db,s,t,opts,cfg,{},h,prices,baseline)
                self.assertTrue(r['joint_complete'],r['reason'])
                self.assertGreater(r['heater_kwh'],0)
                self.assertFalse(valid_plan(r['battery_plan'],t))
                row=next(read_runs(db,r['run_id']))
                self.assertEqual(row['trigger'],'tuv_simulation')
                self.assertEqual(row['stored_result']['fve_kwh'],r['fve_kwh'])
            again=replay(row)
            self.assertTrue(again['joint_complete'],again['reason'])
            self.assertAlmostEqual(again['fve_kwh'],r['fve_kwh'])
            self.assertEqual(again['battery_plan']['windows'],r['battery_plan']['windows'])
            j.runtime_mode='STOP'
            with j.storage.transaction(write=True) as db:
                self.assertFalse(refresh(j,db,s,t,opts,cfg,{},h,prices,baseline)['available'])
            self.assertEqual(raw,before)
            self.assertEqual(j.model()[0],{})

    def test_pump_requires_simultaneous_heater_and_temperature_threshold(self):
        s,t,o,cfg,p=frame(61,35,pv=1.5,house=1,grid=-.5)
        with patch('energie_ai_sim.tuv_simulation.energy_forecast.predict',return_value=dict(pv_kw=1.5,house_kw=1.,house_samples=3)):
            ob=observe(s,t,o,cfg)
            r=thermal(validate(o),s,t,{},p,ob)
        self.assertEqual(r['heater_kwh'],0)
        self.assertEqual(r['pump_kwh'],0)
        s,t,o,cfg,p=frame(45,35)
        r=self.run_thermal(s,t,o,cfg,p)
        self.assertEqual(r['pump_start_c'],60)
        self.assertEqual(r['pump_stop_c'],55)
        self.assertEqual(r['slots'][0]['pump_seconds'],0)
        self.assertGreater(r['pump_kwh'],0)
        for row in r['slots']:
            self.assertLessEqual(row['pump_seconds'],row['b1_seconds'])
        s,t,o,cfg,p=frame(62,35)
        o['entities'].pop('pump_power')
        s[MAPPED['pump_switch']]['state']='on'
        ob=observe(s,t,o,cfg)
        self.assertTrue(ob['available'])
        self.assertFalse(ob['interlock_ok'])
        self.assertEqual(ob['available_kw'],0)
        self.assertIsNone(ob['pump_kw'])
