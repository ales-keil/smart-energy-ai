"""Independent completion, fault isolation and crash recovery on the fake HA bus."""
import copy
import unittest
from unittest.mock import patch

import test_nt_coordination as nt
from test_own_runtime_143 import approved, block
from energie_ai_sim.automation_modes.common import CAR
from energie_ai_sim.compare import POWER
from energie_ai_sim.live import (ALARMS, CHARGING, GRID_AMPS, LOW, PLUG, POWERS,
                                 TIMES, WALL, ZAPPI, Live, n, state)


class Coexistence(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = nt.Coordination.asyncSetUp
    setmode = nt.Coordination.setmode
    plan = nt.Coordination.plan
    arm = nt.Coordination.arm
    wait = nt.Coordination.wait
    tick = nt.Coordination.tick
    physical = nt.Coordination.physical
    snapshot = nt.Coordination.snapshot
    stopped = nt.Coordination.stopped

    async def start(self, manual=False, own=False, wait=True):
        self.co.s[PLUG]['state'] = 'EV Connected'
        self.co.s[n.SOC]['attributes'].update({'BMS Voltage': 52, 'BMS Charging Current': 100,
                                              'BMS Max Charging Current': 110})
        t = self.co.t
        self.original = self.snapshot()
        self.original[GRID_AMPS] = state(self.co.s, GRID_AMPS)
        self.setmode('auto_nt', 'manual_charge' if manual else 'battery_ai',
                     charge_from=t-60, charge_to=t+3600, charge_target=75, charge_kw=5)
        p = None if manual else self.plan(3600)
        if own:
            p = approved(self.co.s, t, self.co.journal.options, self.l.mode_config(),
                         [block(t, t+3600)])
        await self.arm(p)
        if wait:
            await self.wait('charge_car')
            await self.tick()
        self.at = len(self.co.hass.services.calls)

    def changes(self, keys):
        return [(k, v) for k, v, _ in self.co.hass.services.calls[self.at:] if k in keys]

    def continued_ev(self):
        self.assertEqual(self.changes([ZAPPI, LOW]), [])
        self.assertEqual(state(self.co.s, ZAPPI), 'Fast')
        self.assertEqual(float(state(self.co.s, LOW)), 99)
        self.assertEqual(set(self.l.data['snapshot']), {LOW, ZAPPI})
        self.assertEqual(self.l.data['snapshot'][LOW], self.original[LOW])
        self.assertEqual(float(state(self.co.s, GRID_AMPS)), float(self.original[GRID_AMPS]))
        self.assertTrue(all(state(self.co.s, k) == 'Disabled' for k in CHARGING))

    def continued_battery(self):
        self.assertEqual(self.changes(CHARGING + TIMES + [LOW]), [])
        self.assertEqual(state(self.co.s, ZAPPI), 'Stopped')
        self.assertTrue(any(state(self.co.s, k) == 'Grid' for k in CHARGING))
        self.assertNotIn(ZAPPI, self.l.data['snapshot'])
        self.assertEqual(float(state(self.co.s, GRID_AMPS)), float(self.original[GRID_AMPS]))

    async def test_battery_target_keeps_fast_and_original_low(self):
        await self.start()
        self.co.s[n.SOC]['state'] = '80'
        await self.wait('car')
        self.continued_ev()
        await self.stopped(self.original)

    async def test_manual_battery_off_retains_fast(self):
        await self.start(manual=True)
        await self.l.command({'command': 'stop_battery_modes'})
        await self.wait('car')
        self.continued_ev()
        await self.stopped(self.original)

    async def test_battery_program_drift_only_latches_battery(self):
        await self.start()
        self.co.s[TIMES[0]]['state'] = '00:03:00'
        await self.wait('car')
        self.continued_ev()
        self.assertEqual(set(self.l.data['native_memory']['faulted_modes']), {'battery_ai'})

    async def test_ai_model_failure_keeps_car(self):
        await self.start()
        with patch.object(self.l, 'ai_health_errors', return_value=['AI model: chyba']):
            await self.wait('car')
            self.continued_ev()

    async def test_manual_plan_survives_ev_disconnect(self):
        await self.start(manual=True)
        self.co.s[PLUG]['state'] = 'EV Disconnected'
        await self.wait('charge')
        self.continued_battery()
        self.assertEqual(self.l.data['action']['owners'], ['manual_charge'])
        self.assertEqual(self.l.data['action']['target'], 75)
        self.assertTrue(all(float(state(self.co.s, k)) == 5000 for k in POWERS))
        await self.stopped(self.original)

    async def test_own_plan_preserved_at_ev_target(self):
        await self.start(own=True)
        original = copy.deepcopy(self.l.data['plan'])
        self.co.s[CAR]['state'] = '85'
        await self.wait('charge')
        self.continued_battery()
        self.assertTrue(original['own_plan']['approved'])
        self.assertEqual(original, self.l.data['plan'])

    async def test_lost_fast_only_latches_car(self):
        await self.start()
        self.co.s[ZAPPI]['state'] = 'Stopped'
        await self.wait('charge')
        self.continued_battery()
        self.assertEqual(set(self.l.data['native_memory']['faulted_modes']), {'auto_nt'})
        self.assertFalse(self.changes([ZAPPI]))

    async def test_fast_never_confirmed_keeps_program(self):
        await self.start(wait=False)
        service = self.co.hass.services
        actual = service.async_call
        async def hold(domain, name, data, blocking):
            if data.get('entity_id') == ZAPPI and data.get('option') == 'Fast':
                service.calls.append((ZAPPI, 'Fast', self.co.t))
                return
            await actual(domain, name, data, blocking)
        with patch.object(service, 'async_call', hold):
            await self.wait('charge')
        self.assertEqual(self.changes([ZAPPI]).count((ZAPPI, 'Fast')), 3)
        self.assertEqual([v for k, v in self.changes(CHARGING)], ['Grid'])
        self.assertEqual(set(self.l.data['native_memory']['faulted_modes']), {'auto_nt'})

    async def test_late_stop_keeps_capped_grid_until_physical_ack(self):
        await self.start()
        self.co.s[CAR]['state'] = '80'
        self.co.hass.services.confirm = False
        await self.tick(45)
        self.assertEqual(self.changes(CHARGING + POWERS + [GRID_AMPS, LOW]), [])
        self.assertEqual(self.changes([ZAPPI]), [(ZAPPI, 'Stopped')] * 2)
        self.assertEqual(self.l.data['snapshot'][GRID_AMPS], self.original[GRID_AMPS])
        self.co.hass.services.confirm = True
        self.co.s[ZAPPI]['state'] = 'Stopped'
        await self.wait('charge')
        self.continued_battery()

    async def test_central_stop_interrupts_pending_ev_only_stop(self):
        await self.start()
        self.co.s[CAR]['state'] = '80'
        self.co.hass.services.confirm = False
        await self.tick(2)
        self.assertEqual(self.l.pending['entity'], ZAPPI)
        self.co.hass.services.confirm = True
        await self.l.command({'command': 'stop'})
        await self.tick(3)
        self.assertTrue(all(state(self.co.s, k) == 'Disabled' for k in CHARGING))
        self.assertEqual(float(state(self.co.s, LOW)), 99)
        self.co.s[ZAPPI]['state'] = 'Stopped'
        await self.wait(None, 'idle')
        self.assertEqual(self.changes([ZAPPI]), [(ZAPPI, 'Stopped')])
        self.assertEqual(float(state(self.co.s, LOW)), 25)

    async def test_restart_during_power_restore(self):
        await self.start()
        self.l.data['plan']['windows'][0]['power']=4.8
        self.co.s[CAR]['state'] = '80'
        await self.wait('charge', 'enable')
        await self.tick(2)
        self.assertIn(GRID_AMPS, self.l.data['snapshot'])
        self.l = Live(self.co, self.co.journal.folder)
        await self.wait(None, 'idle')
        self.assertEqual(float(state(self.co.s, GRID_AMPS)), float(self.original[GRID_AMPS]))
        self.assertEqual(float(state(self.co.s, LOW)), 25)
        self.assertTrue(all(state(self.co.s, k) == 'Disabled' for k in CHARGING))

    async def test_alarm_overrides_car_handoff(self):
        await self.start()
        self.co.s[n.SOC]['state'] = '80'
        await self.tick(4)
        self.assertTrue(self.l.data['action']['keep_ev'])
        self.co.s[ALARMS[0]]['state'] = 'on'
        await self.wait(None, 'idle')
        self.assertEqual(state(self.co.s, ZAPPI), 'Stopped')
        self.assertTrue(all(state(self.co.s, k) == 'Disabled' for k in CHARGING))

    async def test_unavailable_program_holds_backup_without_stopping_ev(self):
        await self.start()
        self.co.s[TIMES[2]]['state'] = 'unavailable'
        await self.tick(30)
        self.assertEqual(self.changes([ZAPPI, LOW]), [])
        self.assertTrue(all(state(self.co.s, k) == 'Disabled' for k in CHARGING))
        self.assertIn(TIMES[2], self.l.data['snapshot'])
        self.co.s[TIMES[2]]['state'] = self.original[TIMES[2]]
        await self.wait('car')
        self.continued_ev()

    async def test_nt_discharge_releases_ev_only(self):
        await self.start()
        self.physical()
        self.co.s[n.BP]['state'] = '2400'
        self.co.s[POWER['grid']]['state'] = '2000'
        await self.l.tick()
        self.co.advance()
        await self.wait('charge')
        self.continued_battery()
        self.assertIn('vybíjení', self.l.data['native_memory']['faulted_modes']['auto_nt'])

    async def test_stopped_battery_while_waiting_for_fast(self):
        await self.start(wait=False)
        for _ in range(100):
            await self.tick()
            if self.l.pending and self.l.pending['entity'] == ZAPPI:
                break
        self.assertEqual(self.l.pending['value'], 'Fast')
        self.at = len(self.co.hass.services.calls)
        self.co.s[n.SOC]['state'] = '80'
        await self.wait('car')
        self.continued_ev()

    async def test_unplug_while_joining_does_not_cycle_grid(self):
        self.setmode('battery_ai', 'auto_nt')
        self.co.s[n.SOC]['attributes'].update({'BMS Voltage': 52, 'BMS Charging Current': 100,
                                              'BMS Max Charging Current': 110})
        self.original = self.snapshot()
        self.original[GRID_AMPS] = state(self.co.s, GRID_AMPS)
        await self.arm(self.plan(3600))
        await self.wait('charge')
        self.at = len(self.co.hass.services.calls)
        self.co.s[PLUG]['state'] = 'EV Connected'
        await self.wait('charge_car', 'enable')
        await self.tick(3)
        self.co.s[PLUG]['state'] = 'EV Disconnected'
        await self.wait('charge')
        self.continued_battery()
        self.assertFalse(self.changes([ZAPPI]))
        self.assertTrue(all(float(state(self.co.s, k)) == 4500 for k in POWERS))

    async def test_early_battery_window_end_keeps_fast(self):
        self.setmode('battery_ai', 'auto_nt')
        self.co.s[PLUG]['state'] = 'EV Connected'
        self.original = self.snapshot()
        self.original[GRID_AMPS] = state(self.co.s, GRID_AMPS)
        await self.arm(self.plan(600))
        await self.wait('charge_car')
        self.at = len(self.co.hass.services.calls)
        await self.wait('car')
        self.continued_ev()
        await self.stopped(self.original)

    async def test_target_ev_before_start_never_claims_overlap(self):
        self.co.s[CAR]['state'] = '80'
        await self.start(wait=False)
        await self.wait('charge')
        self.assertFalse(self.changes([ZAPPI, GRID_AMPS]))
        self.assertTrue(all(float(state(self.co.s, k)) == 4500 for k in POWERS))
        await self.stopped(self.original)

    async def test_house_discharge_without_ev_deficit_does_not_stop_fast(self):
        await self.start()
        self.physical()
        self.co.s[n.BP]['state'] = '250'
        self.co.s[POWER['grid']]['state'] = '4150'
        await self.l.tick()
        self.co.advance()
        await self.tick(2)
        self.assertEqual(self.changes([ZAPPI, LOW]), [])
        self.assertEqual(self.l.data['phase'], 'run')
        self.assertFalse(self.l.data['action'].get('release_ev'))
