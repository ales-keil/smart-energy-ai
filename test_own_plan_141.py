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
