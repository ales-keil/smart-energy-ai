"""Six Deye programs on the stateful HA adapter. No physical service calls."""
import unittest
from unittest.mock import AsyncMock, patch

import test_nt_coordination as nt
from test_live_110 import epoch, make_plan
from energie_ai_sim import deye_program as program, native_runtime as rt
from energie_ai_sim.device_profile import aliases
from energie_ai_sim.github_diagnostics import project
from energie_ai_sim.live import (CHARGING, TIMES, SOCS, POWERS, GRID, GRID_AMPS, LOW,
                                 MAX_AMPS, PLUG, TOU, Live, n, state, equal, control_ok)


class DeyeProgram(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = nt.Coordination.asyncSetUp
    setmode = nt.Coordination.setmode
    plan = nt.Coordination.plan
    arm = nt.Coordination.arm
    wait = nt.Coordination.wait
    tick = nt.Coordination.tick
    physical = nt.Coordination.physical
    snapshot = nt.Coordination.snapshot
    stopped = nt.Coordination.stopped

    def clocks(self, *clocks):
        for i, (k, clock) in enumerate(zip(TIMES, clocks, strict=True)):
            self.co.s[k]['state'] = clock + ':00'
            self.co.s[SOCS[i]]['state'] = str(24+i)

    def changes(self, keys):
        return [(k,v) for k,v,_ in self.co.hass.services.calls if k in keys]

    def maximum(self, amps):
        self.co.s[MAX_AMPS] = dict(state=str(amps), reported=self.co.t,
                                    attributes=dict(unit_of_measurement='A', min=0, step=1, max=200))

    async def test_exact_program_preserves_all_other_soc_and_clocks(self):
        self.setmode('battery_ai')
        self.clocks('00:00','01:00','01:59','02:30','09:00','17:00')
        original = self.snapshot()
        await self.arm(self.plan())
        await self.wait('charge')
        self.assertEqual(self.changes(TIMES), [])
        self.assertEqual(self.changes(SOCS), [(SOCS[2],80)])
        self.assertEqual(self.changes(CHARGING), [(CHARGING[2],'Grid')])
        self.assertTrue(equal(state(self.co.s,LOW),99))
        await self.tick(6)
        self.assertEqual(self.l.data['phase'],'run')
        self.assertEqual(self.l.data['snapshot'][SOCS[2]],'26')
        self.co.s[n.SOC]['state']='80'
        await self.wait(None,'idle')
        for k,v in original.items():
            self.assertTrue(equal(state(self.co.s,k),v),k)

    async def test_only_end_needs_change(self):
        self.setmode('battery_ai')
        self.clocks('00:00','01:59','04:00','09:00','12:00','19:00')
        await self.arm(self.plan())
        await self.wait('charge')
        self.assertEqual(self.changes(TIMES), [(TIMES[2],'02:30:00')])
        self.assertEqual(self.changes(SOCS), [(SOCS[1],80)])

    async def test_duplicate_clocks_repaired_temporarily_survive_restart(self):
        self.setmode('battery_ai')
        self.clocks('00:00','04:00','04:00','08:00','17:00','20:00')
        original=self.snapshot()
        await self.arm(self.plan())
        await self.wait('charge')
        self.assertTrue(program.ordered([state(self.co.s,k) for k in TIMES]))
        self.assertTrue(program.valid_window(self.l.data['action'],self.co.t))
        self.l=Live(self.co,self.co.journal.folder)
        await self.wait(None,'idle')
        for k in TIMES+SOCS+CHARGING:
            self.assertTrue(equal(state(self.co.s,k),original[k]),k)

    async def test_reversed_order_cannot_enable_wrong_slot(self):
        self.setmode('battery_ai')
        self.clocks('15:00','01:00','18:00','04:00','10:00','21:00')
        original=self.snapshot()
        await self.arm(self.plan())
        await self.wait('charge')
        clocks=[state(self.co.s,k) for k in TIMES]
        self.assertTrue(program.ordered(clocks))
        i=next(i for i,k in enumerate(CHARGING) if state(self.co.s,k)=='Grid')
        self.assertEqual((clocks[i],clocks[i+1]),('01:59:00','02:30:00'))
        await self.stopped(original)

    async def test_hdo_bounds_ai_at_both_ends(self):
        self.setmode('battery_ai')
        await self.arm(make_plan('charge',epoch(0),epoch(8)))
        await self.wait('charge')
        self.assertEqual(self.l.data['action']['end'],epoch(6,25))
        slots=[(state(self.co.s,k),state(self.co.s,m)) for k,m in zip(TIMES,CHARGING)]
        self.assertIn(('01:30:00','Grid'),slots)
        self.assertIn(('06:25:00','Disabled'),slots)
        self.assertFalse(any(c<'01:30:00' and m=='Grid' for c,m in slots))

    async def test_manual_vt_uses_own_target_and_deadline(self):
        self.co.advance(epoch(9)-self.co.t)
        self.setmode('manual_charge',charge_from=epoch(8,50),charge_to=epoch(9,45,59),
                     charge_kw=3,charge_target=73)
        await self.arm()
        await self.wait('charge')
        self.assertEqual(self.l.data['action']['end'],epoch(9,45))
        self.assertIn(('08:50:00','Grid'),[(state(self.co.s,k),state(self.co.s,m))
                                         for k,m in zip(TIMES,CHARGING)])
        self.assertTrue(all(v==73 for k,v in self.changes(SOCS)))
        self.assertTrue(self.changes(SOCS))

    async def test_manual_does_not_enable_on_old_confirmation(self):
        self.setmode('manual_charge',charge_from=epoch(1,59),charge_to=epoch(3),
                     charge_kw=3,charge_target=73)
        await self.arm()
        await self.wait('charge','enable')
        self.co.s[SOCS[-1]]['reported']=self.l.data['action']['timer_prepared_at']
        await self.tick()
        self.assertFalse(self.changes(CHARGING))
        await self.wait('charge')

    async def test_reverted_target_before_grid_reprepared_once(self):
        self.setmode('battery_ai')
        await self.arm(self.plan())
        await self.wait('charge','enable')
        snap=self.l.data['snapshot'].copy()
        target=self.changes(SOCS)[0][0]
        self.co.s[target]['state']=snap[target]
        await self.tick()
        self.assertEqual(self.l.data['phase'],'prepare')
        self.assertFalse(self.changes(CHARGING))
        await self.wait('charge','enable')
        self.assertEqual(self.l.data['snapshot'],snap)
        self.assertEqual(self.changes(SOCS),[(target,80),(target,80)])
        self.co.s[target]['state']=snap[target]
        await self.tick()
        self.assertEqual(self.l.data['phase'],'restore')
        self.assertFalse(self.changes(CHARGING))

    async def test_disabled_program_can_recover_without_restoring_other_values(self):
        self.setmode('battery_ai')
        await self.arm(self.plan())
        await self.wait('charge')
        snap=self.l.data['snapshot'].copy()
        key=self.changes(CHARGING)[0][0]
        self.co.s[key]['state']='Disabled'
        await self.tick()
        self.assertEqual(self.l.data['phase'],'prepare')
        await self.wait('charge')
        self.assertEqual(self.l.data['snapshot'],snap)
        self.assertEqual(self.changes(CHARGING),[(key,'Grid'),(key,'Grid')])
        self.assertEqual(len(self.changes(SOCS)),1)

    async def test_transient_mismatch_rechecked_without_write(self):
        self.setmode('battery_ai')
        await self.arm(self.plan())
        await self.wait('charge')
        count=len(self.co.hass.services.calls)
        values=self.l.data['action']['values']
        stale={**self.co.s,POWERS[0]:dict(self.co.s[POWERS[0]],state='100')}
        await rt.mismatch(self.l,stale,values,self.co.t,'Nesoulad')
        self.assertEqual(self.l.data['phase'],'run')
        self.assertEqual(len(self.co.hass.services.calls),count)

    async def test_optional_maximum_caps_power_and_current_with_no_max_write(self):
        self.maximum(35)
        self.co.s[n.SOC]['attributes']['BMS Voltage']=52
        self.co.s[PLUG]['state']='EV Connected'
        self.setmode('battery_ai','auto_nt')
        with patch.object(self.l,'event',AsyncMock(return_value=True)) as events:
            await self.arm(self.plan())
            await self.wait('charge_car')
            self.assertTrue(equal(state(self.co.s,GRID_AMPS),120))
            self.assertFalse(self.changes([GRID_AMPS]))
            self.assertTrue(all(equal(state(self.co.s,k),1820) for k in POWERS))
            self.assertEqual(self.changes([MAX_AMPS]),[])
            row=next(project(c.kwargs) for c in events.await_args_list if c.args[0]=='charge_registers')
            self.assertEqual(row['register_actual']['max_charging_current_a'],35)
            self.assertIn('battery_ai',row['owners'])

    async def test_missing_explicit_maximum_is_not_assumed(self):
        self.co.journal.options['device_registers']={MAX_AMPS:'number.optional_charging_limit'}
        self.setmode('battery_ai')
        await self.arm(self.plan())
        await self.tick(3)
        self.assertFalse(self.co.hass.services.calls)
        self.assertIn('proud',self.l.status)

    def test_invalid_units_and_duplicate_mapping(self):
        self.maximum(55)
        for key,unit in [(POWERS[0],'kW'),(SOCS[3],'V'),(LOW,'W'),(MAX_AMPS,'mA'),(GRID_AMPS,'W')]:
            self.co.s[key]['attributes']['unit_of_measurement']=unit
            self.assertFalse(control_ok(self.co.s,key,state(self.co.s,key),self.co.t),key)
        with self.assertRaises(ValueError):
            aliases({'device_registers':{MAX_AMPS:GRID_AMPS}})

    async def test_restart_during_restore_waits_for_last_report(self):
        self.setmode('battery_ai')
        await self.arm(self.plan())
        await self.wait('charge')
        await self.l.command({'command':'stop'})
        await self.tick(3)
        self.l=Live(self.co,self.co.journal.folder)
        for _ in range(40):
            self.co.s[SOCS[-1]]['reported']=self.co.t-220
            await self.tick()
        self.assertEqual(self.l.data['phase'],'restore')
        self.assertTrue(self.l.data['snapshot'])
        await self.wait(None,'idle')
        self.assertFalse(self.l.data['snapshot'])

    async def test_lost_hardware_maximum_stays_required_after_recovery(self):
        self.maximum(35)
        self.setmode('battery_ai')
        await self.arm(self.plan())
        await self.wait('charge')
        saved=self.co.s.pop(MAX_AMPS)
        await self.wait(None,'idle')
        await self.tick(3)
        self.assertEqual(self.l.data['phase'],'idle')
        self.assertIn('proud',self.l.status)
        self.co.s[MAX_AMPS]=dict(saved,reported=self.co.t)
        await self.wait('charge')
        self.assertFalse(self.changes([MAX_AMPS]))

    async def test_legacy_mapping_can_restore_without_maximum(self):
        self.setmode('battery_ai')
        await self.arm(self.plan())
        await self.wait('charge')
        self.l.data['device_registers'].pop(MAX_AMPS)
        await self.l.persist()
        self.l=Live(self.co,self.co.journal.folder)
        await self.wait(None,'idle')
        self.assertEqual(self.l.data['device_registers'],aliases(self.co.journal.options))
        self.assertFalse(self.changes([MAX_AMPS]))
