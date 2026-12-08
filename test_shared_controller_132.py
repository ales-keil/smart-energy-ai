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


from energie_ai_sim.live import Live,LOW,state
from energie_ai_sim.simulation_runtime import SimulatedLive

class SharedEffectTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import tempfile
        from unittest.mock import patch
        from test_live_110 import FakeCo
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        raw,t,opts,cfg=setup_frame()
        self.co=FakeCo(self.tmp.name,t)
        self.co.s=raw;self.co.journal.options=opts
        self.parent=Live(self.co,self.co.journal.folder)
        self.parent.data['mode_config']=cfg
        clock=patch('energie_ai_sim.live.time.time',side_effect=lambda:self.co.t)
        clock.start();self.addCleanup(clock.stop)

    async def test_real_and_shadow_house_same_command_and_phase(self):
        from test_native_120 import Service
        self.co.hass.services=Service(self.co)
        physical=Live(self.co,self.co.journal.folder)
        cfg=self.parent.mode_config()
        physical.data['mode_config']=copy.deepcopy(cfg)
        plan={'windows':[],'created':self.co.t,'reason':'house'}
        await physical.command({'command':'preview'})
        await physical.command({'command':'arm','id':physical.preview['id'],'confirm':'OSTRY PROVOZ','ack_exclusive':True,'ack_sale_risk':True})
        shadow=SimulatedLive(self.parent,plan,self.co.t)
        await physical.tick();await shadow.tick()
        self.assertEqual(physical.data['action'],shadow.data['action'])
        self.assertEqual(physical.data['phase'],shadow.data['phase'])
        await shadow.tick()
        self.assertEqual(self.co.hass.services.calls,[])
        self.assertEqual(shadow.cycle_commands[0]['entity'],LOW)
        self.assertEqual(float(state(self.co.s,LOW)),25)
        await physical.tick()
        self.assertEqual(self.co.hass.services.calls[0][0],LOW)
        self.assertEqual(float(self.co.hass.services.calls[0][1]),float(shadow.cycle_commands[0]['value']))

    async def test_sim_never_changes_real_state_or_checkpoint(self):
        await self.parent.persist()
        saved=self.parent.path.read_bytes()
        for i in range(6):
            before=copy.deepcopy(self.co.s)
            await self.parent.tick()
            self.assertEqual(self.co.s,before)
            self.co.advance()
        self.assertEqual(self.parent.path.read_bytes(),saved)
        self.assertFalse(self.co.hass.services.calls)
        shadow=self.parent.simulator
        self.assertIsNotNone(shadow)
        self.assertEqual(shadow.data['phase'],'run')
        self.assertEqual(shadow.raw()[n.SOC],self.co.s[n.SOC])
        self.assertEqual(shadow.raw()[n.BP],self.co.s[n.BP])
        self.assertEqual(float(state(shadow.raw(),LOW)),99)
        self.assertEqual(float(state(self.co.s,LOW)),25)
        self.assertFalse(self.co.journal.simulation_context['physical_confirmed'])
        with self.assertRaises(RuntimeError):
            await Live.deliver(shadow,LOW,99)

    async def test_stop_does_not_restore_hypothetical_registers_physically(self):
        for i in range(6):
            await self.parent.tick();self.co.advance()
        await self.parent.command({'command':'stop'})
        await self.parent.tick()
        self.assertIsNone(self.parent.simulator)
        self.assertFalse(self.parent.data['snapshot'])
        self.assertFalse(self.co.hass.services.calls)

    async def test_sim_blocks_competing_controller_and_alarm(self):
        self.co.s[STOP]={'state':'on','reported':self.co.t}
        await self.parent.tick()
        self.assertIsNone(self.parent.simulator)
        self.assertTrue(self.co.journal.simulation_context['blocked'])
        self.assertFalse(self.co.hass.services.calls)
