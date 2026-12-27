"""Measured import limits on an isolated HA gateway."""
import copy
import unittest
from unittest.mock import AsyncMock
import test_nt_coordination as nt
from energie_ai_sim import grid_control as gc
from energie_ai_sim.fields import MAPPED
from energie_ai_sim.compare import POWER
from energie_ai_sim.live import (DEFAULT, GRID_AMPS, MAX_AMPS, CHARGING, POWERS, ZAPPI,
                                  PLUG, WALL, Live, n, state, clean_settings)
from energie_ai_sim.automation_modes.common import CAR


class ImportControl(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=nt.Coordination.asyncSetUp
    setmode=nt.Coordination.setmode
    plan=nt.Coordination.plan
    arm=nt.Coordination.arm
    wait=nt.Coordination.wait
    tick=nt.Coordination.tick

    def physical(self):
        raw=self.co.s
        charging=any(state(raw,k)=='Grid' for k in CHARGING)
        fast=state(raw,ZAPPI)=='Fast'
        dc=min(float(state(raw,k)) for k in POWERS) if charging else 0
        wall=self.ev if fast else 0
        ups=self.other+wall
        for key,w in ((WALL,wall),(n.BP,-dc),(POWER['house'],ups),
                      (POWER['grid'],ups+dc-self.pv),(POWER['pv'],self.pv)):
            raw[key]['state']=str(w)
        if state(raw,PLUG)!='EV Disconnected':
            raw[PLUG]['state']='Charging' if fast else 'EV Connected'

    async def start(self, car=True, maximum=True):
        self.ev=1100
        self.other=1000
        self.pv=0
        self.setmode('battery_ai',*(['auto_nt'] if car else []))
        raw=self.co.s
        raw[n.SOC]['attributes'].update({'BMS Voltage':52,'BMS Charging Current':100,
                                         'BMS Max Charging Current':110})
        if maximum:
            raw[MAX_AMPS]=copy.deepcopy(raw[GRID_AMPS])
            raw[MAX_AMPS]['state']='140'
        if car:
            raw[PLUG]['state']='EV Connected'
        self.l.data['settings']=dict(DEFAULT,grid_limit_w=9000,grid_overlap_w=2400)
        self.l.notify_phone=AsyncMock(return_value=True)
        await self.arm(self.plan(3600))
        await self.wait('charge_car' if car else 'charge')
        self.at=len(self.co.hass.services.calls)
        await self.tick()

    def calls(self):
        return [(k,v) for k,v,_ in self.co.hass.services.calls[self.at:]]

    def verify(self, watts, amps, maximum):
        for k in POWERS:
            self.assertEqual(float(state(self.co.s,k)),watts,(self.l.status,self.calls()))
        self.assertEqual(float(state(self.co.s,GRID_AMPS)),amps)
        if maximum:
            self.assertEqual(float(state(self.co.s,MAX_AMPS)),maximum)

    async def test_exact_limit_no_preemptive_current_or_power(self):
        await self.start()
        self.other=3400
        await self.tick(10)
        self.assertEqual(float(state(self.co.s,POWER['grid'])),9000)
        self.verify(4500,120,140)
        self.assertFalse(any(k in (GRID_AMPS,MAX_AMPS) for k,v,t in self.co.hass.services.calls))
        self.assertFalse(self.calls())

    async def test_excess_and_gradual_return_to_new_plan(self):
        await self.start()
        self.other=3900
        await self.tick(11)
        self.verify(2400,46,46)
        self.assertEqual(self.l.data['snapshot'][GRID_AMPS],'120')
        self.assertEqual(self.l.data['snapshot'][MAX_AMPS],'140')
        self.assertTrue(self.l.data['action']['grid_limited'])
        self.other=800
        self.l.data['plan']['windows'][0]['power']=4.2
        await self.tick(78)
        self.verify(4200,120,140)
        self.assertFalse(self.l.data['action']['grid_limited'])
        self.assertEqual(state(self.co.s,ZAPPI),'Fast')
        self.assertFalse(any(k in [ZAPPI,*CHARGING] for k,v in self.calls()))
        self.assertTrue(any(k in POWERS and 2400<v<4200 for k,v in self.calls()))

    async def test_battery_only_uses_headroom_not_ev_limit(self):
        await self.start(False,False)
        self.other=5000
        await self.tick(10)
        self.verify(3330,64,None)
        self.assertFalse(any(k==ZAPPI for k,v in self.calls()))
        self.other=500
        await self.tick(58)
        self.verify(4500,120,None)

    async def test_residual_excess_disables_only_grid_and_warns_once(self):
        await self.start()
        self.other=9200
        await self.wait('car')
        await self.tick(6)
        self.assertTrue(all(state(self.co.s,k)=='Disabled' for k in CHARGING))
        self.assertEqual(state(self.co.s,ZAPPI),'Fast')
        self.assertFalse(any(k==ZAPPI for k,v in self.calls()))
        self.l.notify_phone.assert_awaited_once()
        self.assertIn('Grid',self.l.notify_phone.await_args.args[1])
        self.other=800
        await self.wait('charge_car')
        self.assertFalse(any(k==ZAPPI for k,v in self.calls()))

    async def test_ev_target_during_grid_limit_does_not_restore_full_power(self):
        await self.start()
        self.other=3900
        await self.tick(11)
        self.co.s[CAR]['state']='80'
        await self.wait('charge')
        self.verify(2400,46,46)
        self.assertEqual([(k,v) for k,v in self.calls() if k==ZAPPI],[(ZAPPI,'Stopped')])
        self.other=800
        await self.tick(87)
        self.verify(4500,120,140)

    async def test_restart_after_first_limit_write_restores_both_currents(self):
        await self.start()
        self.other=3900
        await self.tick(2)
        self.assertTrue(self.l.data['action'].get('grid_change'))
        self.l=Live(self.co,self.co.journal.folder)
        await self.wait(None,'idle')
        self.verify(12000,120,140)
        self.assertFalse(self.l.data['snapshot'])

    async def test_stale_grid_retains_fast(self):
        await self.start()
        for _ in range(32):
            self.co.s[POWER['grid']]['reported']=self.co.t-120
            await self.tick()
        self.assertEqual(state(self.co.s,ZAPPI),'Fast')
        self.assertTrue(all(state(self.co.s,k)=='Disabled' for k in CHARGING))
        self.assertFalse(any(k==ZAPPI for k,v in self.calls()))

    async def test_pv_and_low_wallbox_do_not_trigger(self):
        await self.start()
        self.other=5800
        self.ev=400
        self.pv=3500
        await self.tick(12)
        self.verify(4500,120,140)
        self.assertFalse(self.calls())

    def test_headroom_counts_wallbox_once_and_includes_phase_imbalance(self):
        t=self.co.t
        raw=self.co.s
        for key,w in [(WALL,4000),(POWER['grid'],9500),(n.BP,-4500),(POWER['house'],5000)]:
            raw[key]['state']=str(w)
        cfg=dict(DEFAULT,grid_limit_w=9000)
        m=gc.sample(raw,t,cfg,{})
        self.assertEqual(m['available_w'],3330)
        for i,v in enumerate([3.8,3.2,2.5],1):
            raw[MAPPED[f'grid_l{i}']]=dict(state=str(v),reported=t,attributes={'unit_of_measurement':'kW'})
        self.assertEqual(gc.sample(raw,t,cfg,{})['available_w'],1800)
        raw[MAPPED['grid_l1']]['reported']-=120
        self.assertFalse(gc.sample(raw,t,cfg,{})['valid'])

    def test_stale_or_repeated_sample_cannot_raise_cap(self):
        mem={}
        raw=self.co.s
        t=self.co.t
        cfg=dict(DEFAULT,grid_limit_w=9000,grid_overlap_w=2400)
        raw[POWER['grid']]['state']='9600'
        raw[n.BP]['state']='-4500'
        self.assertEqual(gc.observe(raw,t,cfg,{},mem,True,4500)['cap_w'],2400)
        self.co.advance()
        raw[POWER['grid']]['state']='5000'
        gc.observe(raw,t+5,cfg,{},mem,True,4500)
        self.assertEqual(gc.observe(raw,t+50,cfg,{},mem,True,4500)['cap_w'],2400)

    def test_forecast_does_not_reserve_power_for_plugged_car(self):
        raw=self.co.s
        raw[PLUG]['state']='EV Connected'
        raw[WALL]['state']='1100'
        raw[POWER['grid']]['state']='8900'
        raw[n.BP]['state']='-4500'
        raw['input_number.nt_baterie_grid_overlap_w']={'state':'3000'}
        raw['input_number.nt_baterie_grid_limit_w']={'state':'9000'}
        self.assertEqual(gc.forecast(raw,self.co.t,4.5),4.5)
        raw[POWER['grid']]['state']='9600'
        self.assertEqual(gc.forecast(raw,self.co.t,4.5),3)

    def test_default_threshold_and_overlap(self):
        raw=self.co.s
        raw[n.BP]['state']='-9000'
        raw[POWER['house']]['state']='9001'
        mem={}
        for value,expected in [(18000,None),(18001,5000)]:
            raw[POWER['grid']]['state']=str(value)
            m=gc.observe(raw,self.co.t,DEFAULT,{},mem,True,9000)
            self.assertEqual(m['cap_w'],expected)
            self.assertEqual(m['active'],expected is not None)

    def test_upgrade_preserves_settings_and_rejects_bad_watts(self):
        old={k:v for k,v in DEFAULT.items() if k not in ('grid_limit_w','grid_overlap_w')}
        old['nabijeni_kw']=8.4
        self.assertEqual(clean_settings(old)['nabijeni_kw'],8.4)
        for k,v in [('grid_limit_w',0),('grid_limit_w',30001),('grid_overlap_w',-1),('grid_overlap_w',True)]:
            with self.assertRaises(ValueError):
                clean_settings({k:v})

    async def test_unavailable_grid_never_issues_ev_stop(self):
        await self.start()
        for _ in range(32):
            self.physical()
            self.co.s[POWER['grid']]['state']='unavailable'
            await self.l.tick()
            self.co.advance()
        self.assertEqual(state(self.co.s,ZAPPI),'Fast')
        self.assertTrue(all(state(self.co.s,k)=='Disabled' for k in CHARGING))
        self.assertFalse(any(k==ZAPPI for k,v in self.calls()))

    async def test_measured_excess_never_ramps_on_self_created_headroom(self):
        await self.start()
        self.other=3900
        await self.tick(35)
        self.verify(2400,46,46)
        self.assertFalse(any(k==ZAPPI for k,v in self.calls()))

    async def test_zero_overlap_disables_program_but_keeps_ev(self):
        await self.start()
        self.l.data['settings']['grid_overlap_w']=0
        self.other=3900
        await self.wait('car')
        self.assertTrue(all(state(self.co.s,k)=='Disabled' for k in CHARGING))
        self.assertEqual(state(self.co.s,ZAPPI),'Fast')
        self.assertFalse(any(k==ZAPPI for k,v in self.calls()))

    async def test_bms_drop_below_grid_limit_does_not_change_amps(self):
        await self.start()
        self.co.s[n.SOC]['attributes']['BMS Charging Current']=49
        await self.tick(50)
        self.assertEqual(state(self.co.s,ZAPPI),'Fast')
        self.assertFalse(any(k in (GRID_AMPS,MAX_AMPS,ZAPPI) for k,v in self.calls()))
        self.assertLessEqual(max(float(state(self.co.s,k)) for k in POWERS),2548)

    async def test_settings_survive_restart(self):
        await self.l.command(dict(command='settings',settings=dict(grid_limit_w=12300,grid_overlap_w=1200)))
        self.l=Live(self.co,self.co.journal.folder)
        self.assertEqual(self.l.settings()['grid_limit_w'],12300)
        self.assertEqual(self.l.settings()['grid_overlap_w'],1200)
