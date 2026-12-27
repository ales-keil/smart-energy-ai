"""Own plan runtime intent, current limits, economics and two-day replay.
All hardware and observations are fixture data; never transport to HA."""
import copy
import datetime as dt
import tempfile
import unittest
from unittest.mock import patch
from test_live_110 import FakeCo,epoch
from test_shared_controller_132 import setup_frame
from test_native_120 import Service
from energie_ai_sim.live import DEFAULT,Live,LOW,EXPORT,PRICE,PLUG,ZAPPI,CHARGING,POWERS,n,state
from energie_ai_sim.compare import POWER
from energie_ai_sim.planning_runtime import candidate
from energie_ai_sim.native_runtime import decision_frame,own_power_increase
from energie_ai_sim.own_plan import runtime_view
from energie_ai_sim.adaptive_runtime import propose
from energie_ai_sim.engine import energy_plan_policy as policy

def fresh_at(raw,t,soc,nt,start,end,remaining):
    for row in raw.values():row['reported']=t
    raw[n.SOC]['state']=str(soc)
    raw[n.NT]['state']='on' if nt else 'off'
    raw[n.DUR]['state']=str(remaining)
    raw[n.HDO_START]['state']=start
    raw[n.HDO_END]['state']=end

def approved(raw,t,opts,cfg,blocks,days=[0],settings=DEFAULT,reference=None):
    p,_=candidate(raw,t,opts,cfg,settings,{},variant_days=days,variant_reference=reference or {},own_blocks=blocks)
    p['own_plan']['approved']=True
    return p

def block(a,b,mode='charge'):
    return dict(start=int(a),end=int(b),mode=mode)

class OwnRuntime143(unittest.TestCase):
    def test_forecast_full_battery_can_charge_if_real_soc_lower(self):
        raw,t,opts,cfg=setup_frame('battery_ai')
        raw[n.SOC]['state']='99'
        p=approved(raw,t,opts,cfg,[block(t,t+900)])
        frozen=copy.deepcopy(p)
        cash=p['economic_projection']['expected_cash']
        self.assertEqual(p['own_plan']['charge_planned_hours'],0)
        self.assertAlmostEqual(cash['purchase_ac_kwh'],0)
        self.assertAlmostEqual(cash['upper_purchase_ac_kwh'],3)
        self.assertAlmostEqual(cash['upper_purchase_cost_kc'],10.5)
        self.assertIsNone(decision_frame(raw,t,opts,cfg,DEFAULT,p,{})['action'])
        raw[n.SOC]['state']='60'
        raw[n.SOC]['attributes']['BMS Charging Current']=70
        a=decision_frame(raw,t,opts,cfg,DEFAULT,p,{})['action']
        self.assertIsNotNone(a)
        self.assertEqual(a['target'],99)
        self.assertAlmostEqual(a['kw'],3.647,places=3)
        self.assertEqual(p,frozen)
        self.assertLessEqual(a['end'],t+900)
        raw[n.SOC]['attributes']['BMS Charging Current']=10
        b=decision_frame(raw,t,opts,cfg,DEFAULT,p,{})['action']
        self.assertAlmostEqual(b['kw'],.521,places=3)
        self.assertTrue(own_power_increase(p,t,b,a,'run'))
        self.assertFalse(own_power_increase(p,t,b,a,'prepare'))
        raw[n.SOC]['attributes']['BMS Charging Current']=0
        self.assertIsNone(decision_frame(raw,t,opts,cfg,DEFAULT,p,{})['action'])
        fresh_at(raw,t+900,60,True,'01:30','06:30',4.25*3600)
        self.assertIsNone(decision_frame(raw,t+900,opts,cfg,DEFAULT,p,{})['action'])

    def test_sale_forecast_not_ceiling_and_live_limits(self):
        raw,t,opts,cfg=setup_frame('battery_ai')
        raw[n.SOC]['state']='80'
        raw[n.SOC]['attributes'].update({'BMS Discharging Current':50,'BMS Max Discharging Current':50})
        start=epoch(8);p=approved(raw,t,opts,cfg,[block(start,start+1800,'sell')])
        w=next(w for w in p['windows'] if w['mode']=='sell')
        self.assertLess(w['power'],4.6)
        frozen=copy.deepcopy(p)
        fresh_at(raw,start,70,False,'16:55','19:55',0)
        raw[n.SOC]['attributes'].update({'BMS Discharging Current':150,'BMS Max Discharging Current':150})
        a=decision_frame(raw,start,opts,cfg,DEFAULT,p,{})['action']
        self.assertIsNotNone(a)
        self.assertEqual(a['kw'],4.6)
        raw[n.SOC]['attributes']['BMS Discharging Current']=40
        b=decision_frame(raw,start,opts,cfg,DEFAULT,p,{})['action']
        self.assertIsNotNone(b)
        self.assertLessEqual(b['kw'],40*52.1/1000-.7)
        raw[n.SOC]['attributes']['BMS Discharging Current']=150
        raw[EXPORT]['attributes']['max']=3000
        self.assertEqual(decision_frame(raw,start,opts,cfg,DEFAULT,p,{})['action']['kw'],3)
        raw[n.SOC]['state']='20'
        self.assertIsNone(decision_frame(raw,start,opts,cfg,DEFAULT,p,{})['action'])
        raw[n.SOC]['state']='70'
        price_key=dt.datetime.fromtimestamp(start,n.TZ).isoformat()
        raw[PRICE]['attributes'][price_key]=1000
        self.assertIsNone(decision_frame(raw,start,opts,cfg,DEFAULT,p,{})['action'])
        self.assertEqual(p,frozen)

    def test_two_day_selected_tomorrow_uses_live_soc_hdo_and_price(self):
        raw,t,opts,cfg=setup_frame('battery_ai')
        mid=epoch(0)+86400;nextmid=mid+86400
        iso=lambda q:dt.datetime.fromtimestamp(q,n.TZ).isoformat()
        raw[n.HDO_SCHEDULE]['attributes']['schedule'][-1:]=[
            dict(start=iso(a),end=iso(b),tariff=tar)
            for a,b,tar in ((mid,mid+3600,'VT'),(mid+3600,mid+5*3600,'NT'),(mid+5*3600,nextmid,'VT'))]
        raw[PRICE]['attributes'].update({iso(q):6000 for q in range(int(mid),int(nextmid),900)})
        raw[n.SOC]['state']='90'
        today,_=candidate(raw,t,opts,cfg,DEFAULT,{},variant_days=[0],variant_reference={},own_blocks=[])
        # Use a normal retained day, not an already approved own plan.
        today.pop('own_plan',None)
        start=mid+2*3600
        p=approved(raw,t,opts,cfg,[block(start,start+3600)],days=[1],reference=today)
        self.assertEqual(p['windows'][:len(today['windows'])],today['windows'])
        self.assertTrue(any(w.get('conditional') for w in p['windows'] if w['start']>=mid))
        frozen=copy.deepcopy(p)
        fresh_at(raw,start,30,True,'01:00','05:00',3*3600)
        a=decision_frame(raw,start,opts,cfg,DEFAULT,p,{})['action']
        self.assertIsNotNone(a)
        self.assertEqual(a['target'],99)
        self.assertLessEqual(a['end'],start+3600)
        raw[n.SOC]['attributes']['BMS Charging Current']=20
        self.assertLessEqual(decision_frame(raw,start,opts,cfg,DEFAULT,p,{})['action']['kw'],1.042)
        raw[n.NT]['state']='off'
        self.assertIsNone(decision_frame(raw,start,opts,cfg,DEFAULT,p,{})['action'])
        raw[n.NT]['state']='on'
        del raw[PRICE]['attributes'][iso(start)]
        self.assertIsNone(decision_frame(raw,start,opts,cfg,DEFAULT,p,{})['action'])
        raw[PRICE]['attributes'][iso(start)]=6000
        with patch('energie_ai_sim.engine.energy_plan_policy.commercial_plan',side_effect=AssertionError('own plan locked')):
            q,reason=propose(raw,start,opts,cfg,DEFAULT,p,{}, {},None,'idle')
        self.assertIsNone(q)
        self.assertIn('Vlastní plán',reason)
        self.assertEqual(p,frozen)

    def test_car_combined_limit_and_unselected_day(self):
        raw,t,opts,cfg=setup_frame('battery_ai')
        cfg['enabled']['auto_nt']=True
        raw[PLUG]['state']='EV Connected'
        raw[n.SOC]['attributes'].update({'BMS Charging Current':200,'BMS Max Charging Current':200})
        p=approved(raw,t,opts,cfg,[block(t,t+3600)])
        a=decision_frame(raw,t,opts,cfg,DEFAULT,p,{})['action']
        self.assertIsNotNone(a)
        self.assertEqual(a['kind'],'charge_car')
        self.assertAlmostEqual(a['kw'],10.42)
        self.assertTrue(all(float(a['values'][k])==10420 for k in POWERS))

class OwnEffect143(unittest.IsolatedAsyncioTestCase):
    async def test_native_reference_restore_rearm_and_restart(self):
        raw,t,opts,cfg=setup_frame('battery_ai')
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        co=FakeCo(self.tmp.name,t);co.s=raw;co.journal.options=opts;co.hass.services=Service(co)
        live=Live(co,co.journal.folder)
        live.data['mode_config']=cfg
        clock=patch('energie_ai_sim.live.time.time',side_effect=lambda:co.t)
        clock.start();self.addCleanup(clock.stop)
        # Forecast at 99% can initially hold, but approved time still
        # permits charging at a lower measured SOC after evaluation.
        raw[n.SOC]['state']='99'
        p=approved(raw,t,opts,cfg,[block(t,t+3600)])
        raw[n.SOC]['state']='60'
        live.data.update(native=True,plan=p,plan_id='own')
        await live.command({'command':'start'})
        self.assertEqual(live.data['plan']['own_plan'],p['own_plan'])
        async def until(phase):
            for _ in range(120):
                await live.tick();co.advance()
                if live.data['phase']==phase:return
            self.fail(f"{phase}: {live.data['phase']} {live.status}")
        await until('run')
        self.assertEqual(live.data['action']['target'],99)
        old=live.data['action']['kw']
        raw[n.SOC]['attributes']['BMS Charging Current']=70
        await live.tick();co.advance()
        self.assertEqual(live.data['phase'],'restore')
        await until('idle')
        await until('run')
        self.assertGreater(live.data['action']['kw'],old)
        self.assertEqual(live.data['plan'],p)
        live=Live(co,co.journal.folder)
        self.assertEqual(live.data['mode'],'STOP')
        await until('idle')
        self.assertFalse(live.data['snapshot'])
        self.assertTrue(all(state(raw,k)=='Disabled' for k in CHARGING))
        self.assertEqual(live.data['plan'],p)
        self.assertTrue(live.restart_pending)
        await until('run')
        self.assertEqual(live.data['mode'],'LIVE')
        self.assertEqual(live.data['plan'],p)
