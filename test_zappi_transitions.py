"""Cloud timing, real controller checkpoint and fake HA services."""
import json
import unittest
from unittest.mock import patch

import test_native_120 as fixture
from energie_ai_sim.live import ALARMS, LOW, PLUG, WALL, ZAPPI
from energie_ai_sim.automation_modes.common import CAR
from energie_ai_sim import native_runtime as runtime


class ZappiTransitions(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = fixture.Native.asyncSetUp
    setmode = fixture.Native.setmode
    arm = fixture.Native.arm
    tick = fixture.Native.tick
    until = fixture.Native.until
    stop = fixture.Native.stop

    def calls(self):
        return [v for k, v, _ in self.co.hass.services.calls if k == ZAPPI]

    def events(self, kind):
        records = map(json.loads, self.l.event_path.read_text().splitlines())
        return [row for row in records if row['event'] == kind]

    async def request(self):
        self.setmode('auto_nt')
        self.co.s[PLUG]['state'] = 'EV Connected'
        await self.arm()
        await self.until('enable')
        self.co.hass.services.confirm = False
        await self.tick()
        self.assertEqual(self.calls(), ['Fast'])
        return self.l.pending['first']

    async def confirm(self, delay):
        start = await self.request()
        while self.co.t < start + delay:
            await self.tick()
        self.co.hass.services.confirm = True
        self.co.s[ZAPPI]['state'] = 'Fast'
        await self.tick()
        self.assertIsNone(self.l.pending)
        self.assertEqual(self.l.data['phase'], 'run')
        self.assertEqual(self.calls(), ['Fast'])
        self.assertEqual(self.l.data['car_flow_since'], start + delay)
        self.assertEqual(self.l.data['car_flow_deadline'], start + delay + 180)
        self.assertFalse(self.l.data.get('car_flow_confirmed'))

    async def test_fast_35s(self):
        await self.confirm(35)
        await self.stop()

    async def test_fast_70s(self):
        await self.confirm(70)
        await self.stop()

    async def test_fast_150s_zero_draw_then_low_power(self):
        await self.confirm(150)
        await self.tick(35)
        self.assertFalse(self.events('zappi_flow_timeout'))
        await self.tick(40)
        timeout, = self.events('zappi_flow_timeout')
        self.assertEqual(timeout['elapsed_s'], 180)
        self.assertEqual(timeout['power_w'], 0)
        self.assertTrue(timeout['enabled'] and timeout['connected'])
        self.assertLess(timeout['ev_soc'], timeout['target_soc'])
        self.assertEqual(self.calls(), ['Fast'])
        self.co.s[WALL]['state'] = '240'
        await self.tick(2)
        self.assertTrue(self.l.data['car_flow_confirmed'])
        self.assertEqual(len(self.events('car_flow_confirmed')), 1)
        self.co.s[WALL]['state'] = '0'
        await self.stop()
        self.assertEqual(self.calls(), ['Fast', 'Stopped'])

    async def test_power_does_not_confirm_mode(self):
        await self.request()
        self.co.s[WALL]['state'] = '7100'
        self.co.s[ZAPPI]['state'] = 'unavailable'
        self.co.s[PLUG]['state'] = 'Charging'
        await self.tick(38)
        self.assertIsNotNone(self.l.pending)
        self.assertNotIn('car_flow_since', self.l.data)
        self.assertEqual(self.calls(), ['Fast'])
        self.co.s[ZAPPI]['state'] = 'Fast'
        await self.tick(2)
        self.assertTrue(self.l.data['car_flow_confirmed'])

    async def test_ack_during_retry_audit(self):
        await self.request()
        original = self.l.event

        async def late(kind, **fields):
            if kind == 'command' and fields.get('attempt') == 2:
                self.co.s[ZAPPI]['state'] = 'Fast'
            return await original(kind, **fields)

        with patch.object(self.l, 'event', late):
            await self.tick(38)
        self.assertEqual(self.calls(), ['Fast'])
        self.assertEqual(self.l.data['phase'], 'run')
        self.assertIsNone(self.l.pending)

    async def test_last_read_at_540s_wins(self):
        start = await self.request()
        await self.tick(107)
        self.assertEqual(self.co.t, start + 540)
        stale = self.l.raw()
        self.co.s[ZAPPI]['state'] = 'Fast'
        await runtime.wait_fast(self.l, stale, self.co.t, self.l.mode_config(), self.l.data['action'])
        self.assertEqual(self.l.data['phase'], 'run')
        self.assertEqual(self.calls(), ['Fast'] * 3)
        self.assertFalse(self.events('zappi_mode_timeout'))

    async def test_timeout_does_not_loop(self):
        await self.request()
        await self.tick(108)
        timeout, = self.events('zappi_mode_timeout')
        self.assertEqual(timeout['reason_code'], 'fast_mode_timeout')
        self.assertEqual(timeout['elapsed_s'], 540)
        self.co.hass.services.confirm = True
        await self.tick(50)
        self.assertEqual(self.l.data['mode'], 'LIVE')
        self.assertEqual(self.l.data['phase'], 'idle')
        self.assertEqual(self.calls().count('Fast'), 3)

    async def test_alarm_preempts_wait_for_draw(self):
        await self.confirm(35)
        self.co.s[ALARMS[0]]['state'] = 'on'
        await self.until('idle')
        self.assertEqual(self.calls(), ['Fast', 'Stopped'])
        stop, = self.events('zappi_stop_requested')
        self.assertIn('Alarm', stop['reason'])
        self.assertEqual(stop['actual_mode'], 'Fast')
        self.assertEqual(stop['owner'], 'auto_nt')

    async def test_target_during_wait_for_draw(self):
        await self.confirm(70)
        self.co.s[CAR]['state'] = '80'
        await self.until('idle')
        stop, = [e for e in self.events('command') if e['value'] == 'Stopped']
        self.assertEqual(stop['reason_code'], 'target_reached')
        self.assertGreaterEqual(stop['ev_soc'], stop['target_soc'])
        self.assertEqual(self.calls(), ['Fast', 'Stopped'])

    async def test_stop_already_acknowledged_during_retry(self):
        await self.confirm(35)
        self.co.hass.services.confirm = False
        await self.l.command({'command': 'stop'})
        await self.tick(36)
        original = self.l.event

        async def late(kind, **fields):
            if kind == 'command' and fields.get('attempt') == 2:
                self.co.s[ZAPPI]['state'] = 'Stopped'
            return await original(kind, **fields)

        with patch.object(self.l, 'event', late):
            await self.tick()
        self.co.hass.services.confirm = True
        await self.until('idle')
        self.assertEqual(self.calls(), ['Fast', 'Stopped'])
        self.assertEqual(self.events('zappi_stop_requested')[0]['reason_code'], 'central_stop')
        self.assertEqual(float(self.co.s[LOW]['state']), 25)

    async def test_disconnect_preempts_wait_for_draw(self):
        await self.confirm(35)
        self.co.s[PLUG]['state'] = 'EV Disconnected'
        await self.until('idle', limit=8)
        self.assertEqual(self.calls(), ['Fast', 'Stopped'])
        self.assertEqual(self.events('zappi_stop_requested')[0]['reason_code'], 'ev_disconnected')

    async def test_already_fast_does_not_send_or_claim_foreign_charger(self):
        self.setmode('auto_nt')
        self.co.s[PLUG]['state'] = 'EV Connected'
        await self.arm()
        await self.until('enable')
        self.co.s[ZAPPI]['state'] = 'Fast'
        await self.tick(3)
        self.assertFalse(self.calls())
        self.assertFalse(self.l.data['action']['fast_issued'])
        await self.l.command({'command': 'stop'})
        await self.tick(3)
        self.assertFalse(self.calls())
        self.assertEqual(float(self.co.s[LOW]['state']), 99)
        self.co.s[ZAPPI]['state'] = 'Stopped'
        await self.until('idle')

    async def test_exactly_180s_ack_needs_no_retry(self):
        await self.confirm(180)
        await self.stop()
