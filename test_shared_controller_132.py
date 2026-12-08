"""Parity foundation: explicit inputs, no I/O, no mutation of measured state."""
import copy
import unittest
from test_live_110 import fixtures,epoch,make_plan
from energie_ai_sim.live import DEFAULT,STOP,OWNER,LOCK,MARK,SCRIPT_KEYS,FLAGS,ALARMS,ZAPPI,PLUG,WALL,n
from energie_ai_sim.automation_modes.common import CAR
from energie_ai_sim.mode_coordinator import DEFAULT as MODES,clean
from energie_ai_sim.native_runtime import decision_frame

def setup_frame(mode='house_nt',**params):
    t=epoch(2)
    raw,opts=fixtures(t)
    for k in [STOP,OWNER,LOCK,MARK,'sensor.nt_baterie_plan','input_text.auto_rizeni_zurnal','input_text.fve_prodej_zurnal','input_text.nt_baterie_prodej']+['script.'+k for k in SCRIPT_KEYS]+['input_boolean.'+k for k in FLAGS]:
        raw.pop(k,None)
    opts.update(paired=False,vehicle=True)
    opts['entities'].update(carsoc=CAR,car=WALL,plug=PLUG)
    raw[ZAPPI]['attributes']['options']=['Stopped','Fast']
    raw[CAR]={'state':'30','reported':t,'attributes':{'unit_of_measurement':'%'}}
    cfg=copy.deepcopy(MODES)
    cfg['enabled']={k:k==mode for k in cfg['enabled']}
    cfg['parameters'].update(params)
    return raw,t,opts,clean(cfg)

class DecisionFrameTests(unittest.TestCase):
    def test_house_deterministic_and_no_mutation(self):
        raw,t,opts,cfg=setup_frame()
        args=(raw,t,opts,cfg,DEFAULT,{}, {})
        original=copy.deepcopy(args)
        sim=decision_frame(*args)
        live=decision_frame(*args)
        self.assertEqual(sim,live)
        self.assertEqual(args,original)
        self.assertEqual(sim['action']['kind'],'house')
        self.assertEqual(sim['action']['owners'],['house_nt'])

    def test_stale_alarm_and_competing_controller_same_block(self):
        raw,t,opts,cfg=setup_frame()
        raw[ALARMS[0]]['state']='on'
        r=decision_frame(raw,t,opts,cfg,DEFAULT,{}, {})
        self.assertIsNone(r['action'])
        self.assertTrue(r['blockers'])
        raw[ALARMS[0]]['state']='off'
        raw[STOP]={'state':'on','reported':t}
        r=decision_frame(raw,t,opts,cfg,DEFAULT,{}, {})
        self.assertIsNone(r['action'])
        self.assertTrue(r['blockers'])

    def test_car_guard_has_explicit_memory(self):
        raw,t,opts,cfg=setup_frame('auto_nt')
        raw[PLUG]['state']='EV Connected'
        mem={}
        first=decision_frame(raw,t,opts,cfg,DEFAULT,{},mem)
        self.assertFalse(mem)
        self.assertIsNone(first['action'])
        later=copy.deepcopy(raw)
        for row in later.values():row['reported']=t+30
        second=decision_frame(later,t+30,opts,cfg,DEFAULT,{},first['memory'])
        self.assertEqual(second['action']['kind'],'car')

    def test_all_modes_are_replayable(self):
        for mode in MODES['enabled']:
            raw,t,opts,cfg=setup_frame(mode,charge_from=epoch(2)-60,charge_to=epoch(2)+3600)
            plan=make_plan('charge',t-60,t+3600) if mode=='battery_ai' else {}
            args=(raw,t,opts,cfg,DEFAULT,plan,{})
            with self.subTest(mode=mode):
                self.assertEqual(decision_frame(*args),decision_frame(*copy.deepcopy(args)))
