"""REQ-141-08: explicit time-only draft; real solver, no actuator."""
import copy
import unittest
from test_shared_controller_132 import setup_frame
from energie_ai_sim.live import DEFAULT
from energie_ai_sim.own_plan import blocks_checked
from energie_ai_sim.planning_runtime import candidate
from energie_ai_sim.variant_generation import generate
from test_variants_140 import snapshot
from unittest.mock import patch

class OwnPlan141(unittest.TestCase):
    def test_strict_schema(self):
        raw,t,opts,cfg=setup_frame('battery_ai')
        good=dict(start=int(t),end=int(t+1800),mode='charge')
        self.assertEqual(blocks_checked([good],t,[0]),[good])
        for bad in ([dict(good,power=20)],[good,good],[dict(good,start=int(t-900))],[dict(good,end=int(t+1))],[dict(good,mode='bad')]):
            with self.assertRaises(ValueError):blocks_checked(bad,t,[0])
    def test_real_solver_preserves_requested_time(self):
        raw,t,opts,cfg=setup_frame('battery_ai');before=copy.deepcopy(raw)
        blocks=[dict(start=int(t),end=int(t+1800),mode='charge')]
        p,_=candidate(raw,t,opts,cfg,DEFAULT,{},variant_days=[0],variant_reference={},own_blocks=blocks)
        self.assertEqual(raw,before)
        self.assertEqual(p['own_plan']['blocks'],blocks)
        self.assertTrue(p['own_plan']['can_confirm'])
        self.assertNotIn('approved',p['own_plan'])
        charge=[w for w in p['windows'] if w['mode']=='charge']
        self.assertTrue(charge)
        self.assertTrue(all(t<=w['start']<w['end']<=t+1800 for w in charge))
        self.assertTrue(all(0<w['power']<=51*52.1/1000 for w in charge))
        self.assertFalse(any(w['mode']=='sell' for w in p['windows']))
        self.assertIn('economic_projection',p)
        self.assertIsNotNone(p['economic_projection']['all_purchase_cost_kc'])
        with self.assertRaises(ValueError):
            candidate(raw,t,opts,cfg,DEFAULT,{},variant_days=[0],variant_reference={},own_blocks=[dict(start=int(t+900),end=int(t+1800),mode='sell')])
    def test_empty_is_hold_and_vt_rejected(self):
        raw,t,opts,cfg=setup_frame('battery_ai')
        p,_=candidate(raw,t,opts,cfg,DEFAULT,{},variant_days=[0],variant_reference={},own_blocks=[])
        self.assertTrue(all(w['mode']=='hold' for w in p['windows']))
        with self.assertRaises(ValueError):
            candidate(raw,t,opts,cfg,DEFAULT,{},variant_days=[0],variant_reference={},own_blocks=[dict(start=int(t+6*3600),end=int(t+6*3600+900),mode='charge')])

    def test_full_battery_does_not_invent_charge(self):
        from energie_ai_sim.live import n
        raw,t,opts,cfg=setup_frame('battery_ai')
        raw[n.SOC]['state']='99'
        p,_=candidate(raw,t,opts,cfg,DEFAULT,{},variant_days=[0],variant_reference={},own_blocks=[dict(start=int(t),end=int(t+900),mode='charge')])
        self.assertEqual(p['own_plan']['charge_planned_hours'],0)
        self.assertIn('zkráceno',p['reason'])

    def test_confirmed_own_live_limits_and_lock(self):
        from energie_ai_sim.live import n
        from energie_ai_sim.engine import energy_plan_policy as policy
        from energie_ai_sim.native_runtime import decision_frame
        from energie_ai_sim.adaptive_runtime import propose
        raw,t,opts,cfg=setup_frame('battery_ai')
        settings=dict(DEFAULT,ekonomika=policy.MODES[0])
        p,_=candidate(raw,t,opts,cfg,settings,{},variant_days=[0],variant_reference={},own_blocks=[dict(start=int(t),end=int(t+1800),mode='charge')])
        self.assertFalse(p['economics']['ok'])
        def frame():
            return decision_frame(raw,t,opts,cfg,settings,p,{})
        self.assertIsNone(frame()['action'])
        p['own_plan']['approved']=True
        a=frame()['action']
        self.assertIsNotNone(a,frame())
        self.assertEqual(a['kind'],'charge')
        self.assertLessEqual(a['end'],t+1800)
        self.assertLessEqual(a['kw'],51*52.1/1000)
        raw[n.SOC]['attributes']['BMS Charging Current']=20
        a=frame()['action']
        self.assertIsNotNone(a,frame())
        self.assertLessEqual(a['kw'],20*52.1/1000)
        raw[n.SOC]['attributes']['BMS Charging Current']=0
        self.assertIsNone(frame()['action'])
        raw[n.SOC]['attributes']['BMS Charging Current']=51
        w=p['windows'][0];w['conditional']=True
        self.assertIsNotNone(frame()['action'],frame())
        raw[n.NT]['state']='off'
        self.assertIsNone(frame()['action'])
        raw[n.NT]['state']='on'
        old=copy.deepcopy(p)
        with patch('energie_ai_sim.engine.energy_plan_policy.commercial_plan',side_effect=AssertionError('own times must stay locked')):
            q,reason=propose(raw,t,opts,cfg,settings,p,{}, {},None,'idle')
        self.assertIsNone(q)
        self.assertIn('Vlastní plán',reason)
        self.assertEqual(p,old)
        p['own_plan']['blocks']=[]
        self.assertIsNone(frame()['action'])
        from energie_ai_sim.own_plan import locked
        self.assertFalse(locked(old,old['own_plan']['end']))
