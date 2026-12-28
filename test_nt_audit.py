"""NT audit on synthetic states. No network, private export or real HA services."""
import copy
from datetime import datetime
import unittest

import test_native_120 as base
from energie_ai_sim import native_runtime as runtime
from energie_ai_sim.engine import energy_plan_policy as policy
from energie_ai_sim.live import (
    CHARGING, GRID, LOW, POWERS, PRICE, SOCS, TIMES, TOU, Live, equal, n, state,
)


class NtAudit(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = base.Native.asyncSetUp
    setmode = base.Native.setmode
    arm = base.Native.arm
    until = base.Native.until
    tick = base.Native.tick

    def charge(self):
        return base.make_plan('charge', self.co.t - 60, self.co.t + 3600)

    def decision(self, plan):
        return runtime.decision_frame(
            self.co.s, self.co.t, self.co.journal.options, self.l.mode_config(),
            self.l.settings(), plan, {},
        )

    async def test_price_outage_after_approval_allows_nt_but_not_sale(self):
        self.setmode('battery_ai')
        plan = self.charge()
        await self.arm(plan)
        self.co.s.pop(PRICE)
        sale = base.make_plan('sell', self.co.t - 60, self.co.t + 900)
        frame = self.decision(sale)
        self.assertIsNone(frame['action'])
        self.assertIn('cen', frame['reason'])
        await self.until('run')
        self.assertTrue(any(state(self.co.s, e) == 'Grid' for e in CHARGING))
        self.co.s[n.BP]['state'] = '-1700'
        await self.tick()
        self.assertEqual(self.l.data['phase'], 'run')
        self.assertEqual(self.l.data['plan']['windows'], plan['windows'])

    async def test_own_window_retains_its_price_check_and_approval(self):
        from test_own_runtime_143 import approved, block

        self.setmode('battery_ai')
        t = self.co.t
        plan = approved(self.co.s, t, self.co.journal.options, self.l.mode_config(),
                        [block(t, t + 3600)])
        frozen = copy.deepcopy(plan)
        self.assertIsNotNone(self.decision(plan)['action'])
        prices = self.co.s.pop(PRICE)
        frame = self.decision(plan)
        self.assertIsNone(frame['action'])
        self.assertIn('cen', frame['reason'])
        self.co.s[PRICE] = prices
        self.assertIsNotNone(self.decision(plan)['action'])
        self.assertEqual(plan, frozen)

    async def test_missing_price_does_not_authorize_unapproved_windows(self):
        self.setmode('battery_ai')
        self.co.s.pop(PRICE)
        for override in ({'conditional': True}, {'analysis_only': True},
                         {'start': self.co.t + 60}, {'end': self.co.t}):
            with self.subTest(override=override):
                plan = self.charge()
                plan['windows'][0].update(override)
                self.assertIsNone(self.decision(plan)['action'])
        self.assertFalse(self.co.hass.services.calls)

    async def test_nt_measurements_and_bms_still_required_for_charge(self):
        self.setmode('battery_ai')
        self.co.s.pop(PRICE)
        plan = self.charge()
        self.assertIsNotNone(self.decision(plan)['action'])
        for key, change in (
            (n.NT, {'state': 'off'}), (n.NT, {'reported': self.co.t - 181}),
            (n.DUR, {'state': 'unknown'}), (n.DUR, {'reported': self.co.t - 181}),
            (n.SOC, {'state': '65'}), (n.SOC, {'state': 'unknown'}),
            (n.SOC, {'attributes': {**self.co.s[n.SOC]['attributes'], 'BMS Charging Current': 0}}),
        ):
            with self.subTest(key=key, change=change):
                original = self.co.s[key]
                self.co.s[key] = {**original, **change}
                self.assertIsNone(self.decision(plan)['action'])
                self.co.s[key] = original

    async def test_strict_trade_needs_its_approved_future_sale_quote(self):
        self.setmode('battery_ai')
        self.l.data['settings'] = {**self.l.settings(), 'ekonomika': policy.MODES[0]}
        t, sale = self.co.t, base.epoch(8)
        plan = self.charge()
        plan['sale_floor'] = 35
        plan['windows'].extend(base.make_plan('sell', sale, sale + 900)['windows'])
        plan['approved_prices'] = {str(int(sale)): 16500}
        plan['economics'] = dict(strategy=policy.MODES[0], enabled=True, ok=True,
                                 scope='day', minimum=10, buy_price=3.5,
                                 cycles=[dict(start=t, end=sale + 900)])
        attrs = self.co.s[PRICE]['attributes']
        attrs.pop(datetime.fromtimestamp(t, n.TZ).isoformat())
        frame = self.decision(plan)
        self.assertIsNotNone(frame['action'], frame['reason'])
        attrs.pop(datetime.fromtimestamp(sale, n.TZ).isoformat())
        frame = self.decision(plan)
        self.assertIsNone(frame['action'])
        self.assertIn('Výkupní cena', frame['reason'])

    async def test_published_current_nt_suffices_without_tomorrow(self):
        self.setmode('battery_ai')
        rows = self.co.s[n.HDO_SCHEDULE]['attributes']['schedule']
        del rows[2:]  # Only today's initial VT and the current NT remain.
        frame = self.decision(self.charge())
        self.assertIsNotNone(frame['action'], frame['reason'])
        rows[1]['tariff'] = 'VT'
        conflict = self.decision(self.charge())
        self.assertIsNone(conflict['action'])
        self.assertIn('HDO', conflict['reason'])

    async def test_countdown_rollover_is_not_a_shorter_approved_window(self):
        # Same approved window and six clock values on both sides of the minute.
        self.setmode('battery_ai')
        self.co.advance(base.epoch(5, 50, 37) - self.co.t)
        plan = base.make_plan('charge', self.co.t - 60, base.epoch(6, 24, 55))
        for seconds, minutes in ((0, 39), (25, 38)):
            self.co.advance(seconds)
            self.co.s[n.DUR]['state'] = str(minutes * 60)
            action = self.decision(plan)['action']
            self.assertIsNotNone(action)
            self.assertEqual(action['end'], base.epoch(6, 24))
            clocks = [action['values'][k] for k in TIMES]
            if seconds == 0:
                first = clocks
            else:
                self.assertEqual(clocks, first)
        self.co.s[n.DUR]['state'] = str(37 * 60)
        self.assertEqual(self.decision(plan)['action']['end'], base.epoch(6, 23))

    async def test_prepare_grid_then_restart_waits_for_all_six_reports(self):
        self.setmode('battery_ai')
        raw = self.co.s
        raw[GRID]['state'] = 'off'
        for i, key in enumerate(POWERS):
            raw[key]['state'] = str(8000 + 100 * i)
            raw[key]['attributes']['step'] = 100
            raw[SOCS[i]]['state'] = str(20 + i)
        raw[n.SOC]['attributes'].update({'BMS Charging Current': 51, 'BMS Voltage': 52.1})
        plan = self.charge()
        plan['windows'][0]['power'] = 4
        keys = set(POWERS + SOCS + TIMES + CHARGING + [TOU, GRID, LOW])
        original = {key: state(raw, key) for key in keys}
        await self.arm(plan)
        await self.until('enable')
        self.assertEqual(self.l.data['snapshot'], original)
        self.assertTrue(all(state(raw, key) == 'Disabled' for key in CHARGING))
        self.assertTrue(all(equal(state(raw, key), 2600) for key in POWERS))
        self.assertEqual(state(raw, GRID), 'on')
        self.assertEqual(state(raw, TOU), 'Week')
        await self.until('run')
        enabled = [key for key in CHARGING if state(raw, key) == 'Grid']
        self.assertTrue(enabled)
        for key, soc in zip(CHARGING, SOCS):
            self.assertTrue(equal(state(raw, soc), self.l.data['action']['target'] if key in enabled else original[soc]))
        calls = self.co.hass.services.calls
        self.assertEqual([k for k, v, _ in calls if k in CHARGING and v == 'Grid'], enabled)
        first_restore = len(calls)
        self.l = Live(self.co, self.co.journal.folder)
        self.assertEqual(self.l.data['mode'], 'STOP')
        for _ in range(12):
            await self.tick()
            if 'native_disable_since' in self.l.data:
                break
        since = self.l.data['native_disable_since']
        self.assertTrue(all(state(raw, key) == 'Disabled' for key in CHARGING))
        self.assertEqual([(k, v) for k, v, _ in calls[first_restore:]],
                         [(key, 'Disabled') for key in enabled])
        for key in CHARGING:
            with self.subTest(stale=key):
                count = len(calls)
                raw[key]['reported'] = since
                await self.tick()
                self.assertEqual(len(calls), count)
                self.assertEqual(self.l.data['snapshot'], original)
        await self.until('idle')
        self.assertFalse(self.l.data['snapshot'])
        self.assertTrue(all(equal(state(raw, key), v) for key, v in original.items()))
        self.assertFalse(any(k in CHARGING and v == 'Grid' for k, v, _ in calls[first_restore:]))

    async def test_prepare_write_waits_for_a_new_report_before_grid(self):
        self.setmode('battery_ai')
        await self.arm(self.charge())
        await self.until('prepare')
        await self.tick()
        pending = self.l.pending.copy()
        key = pending['entity']
        self.assertTrue(equal(state(self.co.s, key), pending['value']))
        count = len(self.co.hass.services.calls)
        self.co.s[key]['reported'] = pending['at']
        await self.tick()
        self.assertEqual(self.l.pending, pending)
        self.assertEqual(len(self.co.hass.services.calls), count)
        self.assertTrue(all(state(self.co.s, key) == 'Disabled' for key in CHARGING))
        await self.until('run')

    async def test_live_nt_lost_during_prepare_restores_without_enabling_grid(self):
        self.setmode('battery_ai')
        await self.arm(self.charge())
        await self.until('prepare')
        original = copy.deepcopy(self.l.data['snapshot'])
        await self.tick()
        self.assertIsNotNone(self.l.pending)
        self.co.s[n.NT]['state'] = 'off'
        await self.tick()
        self.assertEqual(self.l.data['phase'], 'restore')
        await self.until('idle')
        self.assertTrue(all(equal(state(self.co.s, k), v) for k, v in original.items()))
        self.assertFalse(any(k in CHARGING and v == 'Grid' for k, v, _ in self.co.hass.services.calls))
