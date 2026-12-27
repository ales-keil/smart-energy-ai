"""NT overlap on the stateful fake HA transport. No physical service calls."""
import unittest
from unittest.mock import AsyncMock, patch
import test_nt_coordination as nt
from energie_ai_sim import native_runtime as rt
from energie_ai_sim.live import GRID_AMPS, CHARGING, POWERS, WALL, PLUG, ZAPPI, Live, n, state
from energie_ai_sim.github_diagnostics import project
from energie_ai_sim.device_profile import aliases


class GridCurrent(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = nt.Coordination.asyncSetUp
    setmode = nt.Coordination.setmode
    plan = nt.Coordination.plan
    arm = nt.Coordination.arm
    wait = nt.Coordination.wait
    tick = nt.Coordination.tick
    physical = nt.Coordination.physical

    async def start(self):
        self.setmode('battery_ai','auto_nt')
        self.co.s[PLUG]['state']='EV Connected'
        self.co.s[n.SOC]['attributes'].update({'BMS Voltage':52,'BMS Charging Current':100,'BMS Max Charging Current':110})
        await self.arm(self.plan(3600))

    def test_round_down_existing_and_bms_caps(self):
        raw=self.co.s
        def amps():return rt.grid_current(raw,self.co.t,3000)
        self.assertEqual(amps(),51)
        b=raw[n.SOC]['attributes']
        b.update({'BMS Voltage':52,'BMS Charging Current':81,'BMS Max Charging Current':101})
        self.assertEqual(amps(),57)
        b['BMS Voltage']=52.7
        self.assertEqual(amps(),56)
        raw[GRID_AMPS]['attributes'].update(min=2,step=5)
        raw[GRID_AMPS]['state']='122'
        self.assertEqual(amps(),52)
        raw[GRID_AMPS]['state']='42'
        self.assertEqual(amps(),42)
        b['BMS Max Charging Current']=40
        self.assertEqual(amps(),37)
        for field,value in [('step',0),('min',-1),('unit_of_measurement','W')]:
            with patch.dict(raw[GRID_AMPS]['attributes'],{field:value}):self.assertIsNone(amps())
        raw[GRID_AMPS]['reported']-=86400
        self.assertIsNone(amps())

    async def test_car_target_restores_then_applies_current_plan_and_proves_flow(self):
        with patch.object(self.l,'event',AsyncMock(return_value=True)) as events:
            await self.start()
            await self.wait('charge_car')
            await self.tick()
            self.assertEqual(float(state(self.co.s,GRID_AMPS)),57)
            self.assertEqual(self.l.data['snapshot'][GRID_AMPS],'120')
            self.assertTrue(all(float(state(self.co.s,k))==3000 for k in POWERS))
            self.co.s[rt.CAR]['state']='80'
            self.l.data['plan']['windows'][0]['power']=4.2
            await self.wait('charge')
            self.assertEqual(float(state(self.co.s,GRID_AMPS)),120)
            self.assertTrue(all(float(state(self.co.s,k))==4200 for k in POWERS))
            self.assertFalse(self.l.data.get('battery_flow_confirmed'))
            calls=[(k,v) for k,v,t in self.co.hass.services.calls]
            self.assertLess(calls.index((GRID_AMPS,57)),next(i for i,(k,v) in enumerate(calls) if v=='Grid'))
            restored=calls.index((GRID_AMPS,120))
            self.assertLess(calls.index((ZAPPI,'Stopped')),restored)
            # The existing Grid program must not be cycled to release an EV.
            self.assertEqual([v for k,v in calls if k in CHARGING],['Grid'])
            self.assertTrue(all((k,4200) in calls[:restored] for k in POWERS))
            self.physical()
            self.co.s[n.BP]['reported']=self.l.data['battery_flow_since']
            await self.l.tick()
            self.assertFalse(self.l.data.get('battery_flow_confirmed'))
            self.co.advance()
            await self.tick()
            self.assertTrue(self.l.data.get('battery_flow_confirmed'))
            rows=[project(c.kwargs) for c in events.await_args_list if c.args[0]=='battery_flow_confirmed']
            self.assertEqual(len(rows),2)
            role='grid_charging_current_a'
            self.assertEqual([rows[0][field][role] for field in ('snapshot','values','register_actual')],[120,57,57])
            self.assertEqual(rows[1]['register_actual']['program_6_power'],4200)
            self.assertEqual(rows[1]['battery_w'],-4200)
            self.assertTrue(any(c.args[0]=='grid_current_restored' and c.kwargs['restore'] for c in events.await_args_list))

    async def test_without_register_only_car_then_standalone(self):
        self.co.s.pop(GRID_AMPS)
        await self.start()
        await self.wait('car')
        self.assertTrue(all(state(self.co.s,k)=='Disabled' for k in CHARGING))
        self.co.s[rt.CAR]['state']='80'
        await self.wait('charge')
        self.assertTrue(all(float(state(self.co.s,k))==4500 for k in POWERS))
        self.assertFalse(any(k==GRID_AMPS for k,v,t in self.co.hass.services.calls))

    async def test_restart_recovers_current_before_rearming(self):
        await self.start()
        await self.wait('charge_car')
        self.l=Live(self.co,self.co.journal.folder)
        self.assertTrue(self.l.restart_pending)
        await self.wait(None,'idle')
        self.assertEqual(float(state(self.co.s,GRID_AMPS)),120)
        self.assertEqual(state(self.co.s,ZAPPI),'Stopped')
        self.assertFalse(self.l.data['snapshot'])

    async def test_old_journal_no_current_ownership(self):
        await self.start()
        await self.wait('charge_car','prepare')
        self.l.data['snapshot'].pop(GRID_AMPS)
        self.l.data['action']['values'].pop(GRID_AMPS)
        self.l.data['device_registers'].pop(GRID_AMPS)
        await self.l.persist()
        self.l=Live(self.co,self.co.journal.folder)
        await self.wait(None,'idle')
        self.assertEqual(self.l.data['device_registers'],aliases(self.co.journal.options))
        self.assertFalse(any(k==GRID_AMPS for k,v,t in self.co.hass.services.calls))

    async def test_cached_amp_feedback_cannot_enable_grid(self):
        await self.start()
        await self.wait('charge_car','enable')
        self.co.s[GRID_AMPS]['reported']=self.l.data['native_memory']['overlap_prepared_at']
        await self.l.tick()
        self.assertFalse(any(v in ('Grid','Fast') for k,v,t in self.co.hass.services.calls))
        self.co.advance()
        await self.wait('charge_car')
        self.co.s[n.NT]['state']='off'
        await self.l.tick()
        self.assertEqual(self.l.data['phase'],'restore')
        await self.wait(None,'idle')
        self.assertEqual(float(state(self.co.s,GRID_AMPS)),120)

    async def test_full_plug_below_requested_soc_does_not_restart_ev(self):
        await self.start()
        await self.wait('charge_car')
        self.co.s[rt.CAR]['state']='74'
        self.co.s[PLUG]['state']='Charge complete'
        self.co.s[WALL]['state']='0'
        await self.l.tick()
        self.co.advance()
        await self.wait('charge')
        self.assertEqual(float(state(self.co.s,GRID_AMPS)),120)
        self.assertEqual(sum(v=='Fast' for k,v,t in self.co.hass.services.calls),1)
        await self.tick()
        self.assertTrue(self.l.data['battery_flow_confirmed'])

    async def test_voltage_rise_then_idle_does_not_cycle_the_same_limit(self):
        await self.start()
        await self.wait('charge_car')
        self.co.s[n.SOC]['attributes']['BMS Voltage']=53
        await self.tick()
        self.assertEqual(self.l.data['phase'],'restore')
        self.co.s[n.SOC]['attributes']['BMS Voltage']=52
        await self.wait('charge_car')
        self.assertEqual(float(state(self.co.s,GRID_AMPS)),56)
        self.co.s[n.SOC]['attributes']['BMS Voltage']=53
        await self.tick()
        self.assertEqual(self.l.data['phase'],'run')

    async def test_no_flow_after_ev_causes_verified_fault(self):
        await self.start()
        await self.wait('charge_car')
        self.co.s[rt.CAR]['state']='80'
        await self.wait('charge')
        self.co.s[n.BP]['state']='0'
        for _ in range(61):
            await self.l.tick()
            if self.l.data['phase']=='restore':break
            self.co.advance()
        self.assertEqual(self.l.data['phase'],'restore')
        self.assertFalse(self.l.data.get('battery_flow_confirmed'))
        self.assertIn('tok baterie nepotvrzen',self.l.data['native_memory']['faulted_modes']['battery_ai'])

    async def test_new_lower_external_limit_is_not_raised(self):
        await self.start()
        await self.wait('charge_car')
        self.co.s[GRID_AMPS]['state']='30'
        self.co.s[rt.CAR]['state']='80'
        await self.tick(35)
        self.assertEqual(self.l.data['phase'],'restore')
        self.assertEqual(float(state(self.co.s,GRID_AMPS)),30)
        self.assertEqual(self.l.data['snapshot'][GRID_AMPS],'120')
