"""Approved NT charge through the native gateway and readback. Synthetic HA only."""
import copy
from datetime import datetime
import unittest
from unittest.mock import patch

import test_native_120 as base
from energie_ai_sim import native_runtime as runtime
from energie_ai_sim.live import (
    CHARGING, EXPORT, GRID, LOW, POWERS, SOCS, SOLAR, TIMES, TOU, Live, equal, n, state,
)


class NtCharge(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = base.Native.asyncSetUp
    setmode = base.Native.setmode
    arm = base.Native.arm
    until = base.Native.until
    tick = base.Native.tick

    def plan(self, duration=420):
        return base.make_plan('charge', self.co.t - 60, self.co.t + duration)

    def decision(self, plan, existing=None):
        return runtime.decision_frame(
            self.co.s, self.co.t, self.co.journal.options, self.l.mode_config(),
            self.l.settings(), plan, {}, existing,
        )

    def registers(self):
        return {k: state(self.co.s, k) for k in CHARGING + TIMES + SOCS + POWERS + [GRID, TOU, LOW]}

    async def restored(self, original):
        await self.until('idle')
        self.assertFalse(self.l.data['snapshot'])
        self.assertFalse(self.l.pending)
        for k, v in original.items():
            self.assertTrue(equal(state(self.co.s, k), v), k)

    async def through_deadline(self, end):
        self.co.s[n.BP]['state'] = '-1700'
        count = len(self.co.hass.services.calls)
        for seconds in (181, 180, 179, 90, 59, 1):
            self.co.advance(end - seconds - self.co.t)
            await self.l.tick()
            self.assertEqual(self.l.data['phase'], 'run', (seconds, self.l.status))
            self.assertEqual(self.l.data['action']['end'], end)
            self.assertEqual(len(self.co.hass.services.calls), count)
        self.co.advance(1)
        await self.l.tick()
        self.assertEqual(self.l.data['phase'], 'restore')
        await self.tick()
        key, value, _ = self.co.hass.services.calls[count]
        self.assertIn(key, CHARGING)
        self.assertEqual(value, 'Disabled')

    async def test_minimum_time_is_for_new_snapshot_only(self):
        self.setmode('battery_ai')
        self.assertIsNone(self.decision(self.plan(179))['action'])
        self.assertIsNotNone(self.decision(self.plan(180))['action'])
        original = self.registers()
        plan = self.plan()
        await self.arm(plan)
        await self.until('run')
        await self.through_deadline(plan['windows'][0]['end'])
        await self.restored(original)
        self.assertEqual(self.l.data['mode'], 'LIVE')

    async def test_shortest_start_can_complete_preparation(self):
        self.setmode('battery_ai')
        plan = self.plan(180)
        await self.arm(plan)
        await self.until('run')
        self.assertLess(self.co.t, plan['windows'][0]['end'])
        self.assertTrue(any(state(self.co.s, k) == 'Grid' for k in CHARGING))

    async def test_manual_charge_reaches_its_time_limit(self):
        end = self.co.t + 420
        self.setmode('manual_charge', charge_from=self.co.t - 60, charge_to=end, charge_target=80)
        original = self.registers()
        await self.arm()
        await self.until('run')
        await self.through_deadline(end)
        await self.restored(original)

    async def test_missing_schedule_after_approval_through_restore(self):
        self.setmode('battery_ai')
        self.co.advance(base.epoch(6, 18) - self.co.t)
        plan = self.plan(1200)
        original = self.registers()
        await self.arm(plan)
        schedule = self.co.s.pop(n.HDO_SCHEDULE)
        await self.until('run')
        self.co.s[n.HDO_SCHEDULE] = schedule
        self.co.s[n.HDO_VALID]['state'] = 'unavailable'
        await self.through_deadline(base.epoch(6, 25))
        await self.restored(original)
        self.assertEqual(self.l.data['plan']['windows'], plan['windows'])
        self.assertEqual(self.l.data['mode'], 'LIVE')

    async def test_future_outage_and_return_do_not_change_commitment(self):
        self.setmode('battery_ai')
        plan = self.plan()
        await self.arm(plan)
        await self.until('run')
        self.co.s[n.BP]['state'] = '-1900'
        before = copy.deepcopy(self.l.data['action'])
        rows = self.co.s[n.HDO_SCHEDULE]['attributes']['schedule']
        rows[-1]['end'] = 'broken'
        await self.tick()
        self.assertEqual(self.l.data['phase'], 'run')
        self.co.s[n.HDO_VALID]['state'] = datetime.fromtimestamp(self.co.t - 1, n.TZ).isoformat()
        del rows[-1]
        await self.tick()
        self.assertEqual(self.l.data['phase'], 'run')
        self.co.s[n.HDO_VALID]['state'] = datetime.fromtimestamp(self.co.t + 86400, n.TZ).isoformat()
        await self.tick()
        self.assertEqual(self.l.data['action'], before)
        self.assertEqual(self.l.data['phase'], 'run')
        self.co.s[n.HDO_SCHEDULE]['attributes']['schedule'] = []
        self.co.s[n.NT]['state'] = 'off'
        await self.tick()
        self.assertEqual(self.l.data['phase'], 'restore')
        await self.restored(self.l.data['snapshot'])

    async def test_bad_future_cannot_hide_a_current_conflict(self):
        self.setmode('battery_ai')
        plan = self.plan()
        rows = self.co.s[n.HDO_SCHEDULE]['attributes']['schedule']
        rows[-1] = None
        self.assertIsNotNone(self.decision(plan)['action'])
        current = rows[1]
        for change in (dict(tariff='VT'), dict(tariff='?'),
                       dict(end=datetime.fromtimestamp(base.epoch(6), n.TZ).isoformat())):
            with self.subTest(change=change):
                rows[1] = {**current, **change}
                self.assertIsNone(self.decision(plan)['action'])
        rows[1] = current
        rows.append(current)
        self.assertIsNone(self.decision(plan)['action'])

    async def test_only_confirmed_nt_during_outage(self):
        self.setmode('battery_ai')
        self.co.s.pop(n.HDO_SCHEDULE)
        self.co.s.pop(n.HDO_VALID)
        plan = self.plan()
        self.assertIsNotNone(self.decision(plan)['action'])
        for key, change in (
            (n.NT, dict(state='off')), (n.NT, dict(state='unknown')),
            (n.DUR, dict(state='unavailable')), (n.DUR, dict(state='0')),
            (n.DUR, dict(state='300')), (n.DUR, dict(state='NaN')),
            (n.NT, dict(reported=self.co.t - 181)), (n.DUR, dict(reported=self.co.t - 181)),
            (n.HDO_END, dict(state='05:00')),
        ):
            with self.subTest(key=key, change=change):
                with patch.dict(self.co.s, {key: {**self.co.s[key], **change}}):
                    self.assertIsNone(self.decision(plan)['action'])
        self.co.s.pop(n.HDO_END)
        self.co.s[n.DUR]['state'] = '00:10:20'
        self.assertEqual(self.decision(plan)['action']['end'], self.co.t + 300)

    async def test_auto_sale_waits_but_manual_charge_independent_of_forecast(self):
        self.setmode('battery_ai')
        self.co.s.pop(n.HDO_SCHEDULE)
        await self.arm(self.plan())
        self.assertEqual(self.l.data['mode'],'LIVE')
        self.assertFalse(self.co.hass.services.calls)
        self.assertIsNone(self.decision(base.make_plan('sell', self.co.t - 60, self.co.t + 900))['action'])
        self.setmode('battery_ai', 'house_nt')
        shared = self.decision(self.plan())['action']
        self.assertEqual(shared['owners'], ['battery_ai', 'house_nt'])
        self.assertEqual(shared['values'][LOW], 99)
        self.setmode('battery_ai', 'manual_charge', charge_from=self.co.t - 60,
                     charge_to=self.co.t + 900, charge_target=80)
        self.assertEqual(self.decision(self.plan())['action']['owners'],['manual_charge'])

    async def test_own_approved_interval_during_forecast_outage(self):
        from test_own_runtime_143 import approved, block

        self.setmode('battery_ai')
        t = self.co.t
        plan = approved(self.co.s, t, self.co.journal.options, self.l.mode_config(),
                        [block(t, t + 900)])
        frozen = copy.deepcopy(plan)
        await self.arm(plan)
        self.co.s.pop(n.HDO_SCHEDULE)
        await self.until('run')
        self.assertEqual(self.l.data['action']['end'], t + 900)
        self.assertEqual(self.l.data['action']['target'], 99)
        self.assertEqual(plan, frozen)

    async def test_unsupported_week_and_foreign_program_cannot_be_taken(self):
        self.setmode('battery_ai')
        self.co.s[TOU].update(state='Disabled', attributes={'options': ['Disabled']})
        with self.assertRaisesRegex(ValueError, 'Week'):
            await self.arm(self.plan())
        self.co.s[TOU]['attributes']['options'].append('Week')
        self.co.s[CHARGING[2]]['state'] = 'Generator'
        with self.assertRaisesRegex(ValueError, 'Disabled'):
            await self.arm(self.plan())
        self.assertFalse(self.co.hass.services.calls)

    async def test_disabled_week_and_grid_restore_after_target(self):
        self.setmode('battery_ai')
        raw = self.co.s
        raw[TOU]['state'] = 'Disabled'
        raw[GRID]['state'] = 'off'
        for i, key in enumerate(SOCS):
            raw[key]['state'] = str(26 + i)
        original = self.registers()
        await self.arm(self.plan())
        await self.until('enable')
        self.assertEqual(self.l.data['snapshot'], original)
        self.assertTrue(equal(state(raw,LOW),99))
        for mode,key in zip(CHARGING,SOCS):
            active=self.l.data['action']['values'][mode]=='Grid'
            self.assertTrue(equal(state(raw,key),65 if active else original[key]))
        self.assertEqual(state(raw, TOU), 'Week')
        self.assertEqual(state(raw, GRID), 'on')
        self.assertTrue(all(state(raw, k) == 'Disabled' for k in CHARGING))
        await self.until('run')
        raw[n.SOC]['state'] = '65'
        await self.tick()
        self.assertEqual(self.l.data['phase'], 'restore')
        self.assertIn('Cíl', self.l.status)
        await self.restored(original)
        count = len(self.co.hass.services.calls)
        await self.tick(3)
        self.assertEqual(len(self.co.hass.services.calls), count)

    async def test_distinct_reasons_for_no_bms_power_target_and_low(self):
        self.setmode('battery_ai')
        p = self.plan()
        self.co.s[n.SOC]['attributes']['BMS Charging Current'] = 0
        self.assertIn('BMS', self.decision(p)['reason'])
        self.co.s[n.SOC]['attributes']['BMS Charging Current'] = 40
        self.co.s[LOW]['state'] = '99'
        self.assertEqual(self.decision(p)['action']['values'][LOW],99)
        self.co.s[LOW]['state'] = '90'
        self.assertIn('Low SOC', self.decision(p)['reason'])
        self.co.s[LOW]['state'] = '25'
        self.co.s[n.SOC]['state'] = '65'
        self.assertIn('Cíl', self.decision(p)['reason'])

    async def test_solar_flow_can_coexist_only_with_confirmed_surplus(self):
        self.setmode('battery_ai')
        await self.arm(self.plan())
        raw = self.co.s
        raw[n.BP]['state'] = '-1100'
        raw[base.POWER['pv']]['state'] = '2300'
        raw[base.POWER['grid']]['state'] = '1500'
        await self.tick()
        self.assertFalse(self.l.data['snapshot'])
        raw[base.POWER['grid']]['state'] = '0'
        raw[base.POWER['pv']]['reported'] = self.co.t - 301
        await self.tick()
        self.assertFalse(self.l.data['snapshot'])
        raw[base.POWER['pv']]['state'] = '500'
        await self.tick()
        self.assertFalse(self.l.data['snapshot'])
        raw[base.POWER['pv']]['state'] = '2300'
        await self.until('run')
        self.assertTrue(any(state(raw, k) == 'Grid' for k in CHARGING))

    async def test_register_fault_restore_and_retry(self):
        self.setmode('battery_ai')
        await self.arm(self.plan(1800))
        await self.until('run')
        self.co.s[SOCS[2]]['state']='48'
        await self.tick()
        self.assertEqual(self.l.data['phase'],'restore')
        issues=self.l.public()['register_issues']
        before=next(r for r in issues if r['at'] and r['entity']==SOCS[2])
        self.assertEqual((before['was'],before['expected']),('48','20'))
        await self.until('idle')
        row=next(r for r in self.l.public()['register_issues'] if r.get('operation')=='retry')
        self.assertIn('battery_ai',self.l.data['native_memory']['faulted_modes'])
        await self.l.command(dict(command='repair_register',token=row['token']))
        self.assertNotIn('battery_ai',self.l.data['native_memory']['faulted_modes'])
        with self.assertRaises(ValueError):await self.l.command(dict(command='repair_register',token=row['token']))
        await self.until('run')

    async def test_disable_only_selected_program(self):
        self.setmode('battery_ai')
        await self.arm(self.plan(1200))
        for k in CHARGING[:2]:self.co.s[k]['state']='Grid'
        row=next(r for r in self.l.public()['register_issues'] if r['entity']==CHARGING[1])
        with self.assertRaises(ValueError):await self.l.command(dict(command='repair_register',token='bad'))
        await self.l.command(dict(command='repair_register',token=row['token'],value='Grid',entity=CHARGING[0]))
        self.assertEqual(self.co.hass.services.calls[-1][:2],(CHARGING[1],'Disabled'))
        await self.until('idle')
        self.assertEqual(state(self.co.s,CHARGING[0]),'Grid')

    async def test_changed_prepared_register_between_audit_and_grid(self):
        self.setmode('battery_ai')
        await self.arm(self.plan())
        await self.until('enable')
        event = self.l.event

        async def change_after_audit(name, **details):
            result = await event(name, **details)
            if name == 'command' and details['value'] == 'Grid':
                self.co.s[POWERS[-1]]['state'] = '12000'
            return result

        with patch.object(self.l, 'event', side_effect=change_after_audit):
            await self.l.tick()
            self.assertEqual(self.l.data['phase'],'restore')
            self.assertEqual(self.l.data['mode'],'LIVE')
            self.assertIn('Grid',self.l.status)
        self.assertFalse(any(k in CHARGING and v == 'Grid' for k, v, _ in self.co.hass.services.calls))
        # Simulate a restart before the failed intent can be cleared.
        original = self.l.data['snapshot']
        self.l = Live(self.co, self.co.journal.folder)
        await self.restored(original)
        self.assertEqual(self.l.enabled_mode, 'LIVE')

    async def test_export_off_does_not_require_enabling_sale(self):
        self.setmode('battery_ai')
        self.co.s[SOLAR]['state'] = 'off'
        plan = self.plan()
        self.assertIsNone(self.decision(base.make_plan('sell', self.co.t - 60, self.co.t + 900))['action'])
        with patch.dict(self.co.s[SOLAR], state='unavailable'):
            self.assertIsNone(self.decision(plan)['action'])
        with patch.dict(self.co.s[EXPORT], state='4601'):
            with self.assertRaisesRegex(ValueError, 'exportní limit'):
                await self.arm(plan)
        await self.arm(plan)
        await self.until('run')
        self.assertEqual(state(self.co.s, SOLAR), 'off')
        self.assertFalse(any(k in (SOLAR, EXPORT) for k, _, _ in self.co.hass.services.calls))

    async def test_only_new_battery_report_can_confirm_flow(self):
        self.setmode('battery_ai')
        await self.arm(self.plan(1800))
        await self.until('run')
        original = self.l.data['snapshot']
        t = self.co.t
        self.co.s[n.BP].update(state='-1650', reported=t - 10)
        await self.tick()
        self.assertIn('nepotvrdila příkon', self.l.status)
        await self.tick()
        self.assertIn('1650 W', self.l.status)
        report = t + 5
        # A stale battery meter cannot provide Grid headroom, even before
        # the distinct five-minute no-flow timeout is reached.
        self.co.advance(report + 100 - self.co.t)
        self.co.s[n.BP]['reported'] = report
        await self.l.tick()
        self.assertEqual(self.l.data['phase'],'restore')
        self.assertEqual(self.l.data['mode'],'LIVE')
        self.assertFalse(self.l.data['native_memory']['grid_control']['valid'])
        await self.restored(original)

    async def test_short_window_after_restart_does_not_arm_grid(self):
        self.setmode('battery_ai')
        plan=self.plan()
        await self.arm(plan)
        await self.until('enable')
        self.l=Live(self.co,self.co.journal.folder)
        await self.until('idle')
        self.co.advance(plan['windows'][0]['end']-self.co.t-120)
        await self.tick(3)
        self.assertFalse(any(v=='Grid' for _,v,_ in self.co.hass.services.calls))
        self.assertEqual(self.l.data['phase'],'idle')

    async def test_restart_after_unconfirmed_grid_compensates_before_registers(self):
        self.setmode('battery_ai')
        raw = self.co.s
        raw[TOU]['state'] = 'Disabled'
        raw[GRID]['state'] = 'off'
        original = self.registers()
        # Seven more writes + readbacks must leave a full 180 s for the restart.
        await self.arm(self.plan(600))
        await self.until('enable')
        services = self.co.hass.services
        services.confirm = False
        await self.tick()
        key = self.l.pending['entity']
        self.assertIn(key, CHARGING)
        self.assertEqual(self.l.pending['value'], 'Grid')
        self.assertEqual(state(raw, key), 'Disabled')
        self.l = Live(self.co, self.co.journal.folder)
        services.confirm = True
        count = len(services.calls)
        await self.tick()
        self.assertEqual(services.calls[count][:2], (key, 'Disabled'))
        await self.restored(original)
        self.assertTrue(self.l.restart_pending)
        self.assertFalse(any(v == 'Grid' for _, v, _ in services.calls[count:]))
        await self.until('run')
        self.assertEqual(self.l.data['mode'], 'LIVE')
        self.assertTrue(any(v == 'Grid' for _, v, _ in services.calls[count:]))

    async def test_live_countdown_shortens_during_forecast_outage(self):
        self.setmode('battery_ai')
        self.co.advance(base.epoch(6, 12) - self.co.t)
        plan = self.plan(1600)
        await self.arm(plan)
        await self.until('run')
        original = self.l.data['snapshot']
        self.assertEqual(self.l.data['action']['end'], base.epoch(6, 25))
        self.co.s.pop(n.HDO_SCHEDULE)
        self.co.s[n.DUR]['state'] = str(base.epoch(6, 29) - self.co.t)
        await self.tick()
        self.assertEqual(self.l.data['phase'], 'restore')
        self.assertIn('Zkrátil', self.l.status)
        await self.restored(original)
        self.assertEqual(self.l.data['plan']['windows'], plan['windows'])

    async def test_start_builds_its_own_plan_before_outage_and_stop(self):
        from energie_ai_sim.engine import energy_preferences as pref

        # No patched activation preview. Use the actual planner and live gateway.
        self.setmode('battery_ai')
        raw = self.co.s
        raw[TOU]['state'] = 'Disabled'
        raw[GRID]['state'] = 'off'
        raw[SOLAR]['state'] = 'off'
        raw[n.SOC]['state'] = '27'
        self.l.data['settings'] = dict(self.l.settings(), strategie_nabijeni=pref.MAX_NT)
        original = self.registers()
        result = await self.l.command({'command': 'start'})
        self.assertEqual(result['mode'], 'LIVE')
        self.assertEqual(result['plan']['windows'][0]['mode'], 'charge')
        raw.pop(n.HDO_SCHEDULE)
        await self.until('run')
        raw[n.BP]['state'] = '-1500'
        await self.tick()
        self.assertIn('1500 W', self.l.status)
        await self.l.command({'command': 'stop'})
        await self.restored(original)
        self.assertEqual(self.l.data['mode'], 'STOP')

    async def test_self_check_distinguishes_saved_charge_from_new_plan(self):
        from energie_ai_sim.runtime_audit import runtime_checks

        self.setmode('battery_ai')
        self.co.live = self.l
        await self.arm(self.plan())
        self.co.s.pop(n.HDO_SCHEDULE)
        await self.until('run')

        def conditions():
            rows = runtime_checks(self.co, self.co.t, lambda value: value)
            return next(row for row in rows if row['name'] == 'Podmínky produkce')

        row = conditions()
        self.assertEqual(row['status'], 'OK')
        self.assertIn('živý NT', row['detail'])
        await self.l.command({'command': 'stop'})
        await self.until('idle')
        self.assertEqual(conditions()['status'], 'OK')
        self.assertIn('HDO', conditions()['detail'])
