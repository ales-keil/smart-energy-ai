"""NT coexistence and handoffs, using only the synthetic HA gateway."""
import copy
from datetime import datetime
import unittest

import test_native_120 as base
from energie_ai_sim import native_runtime as rt
from energie_ai_sim.live import CHARGING, GRID, LOW, EXPORT, POWERS, SOCS, TIMES, TOU, PRICE, ZAPPI, PLUG, WALL, Live, equal, n, state
from energie_ai_sim.compare import POWER


class Coordination(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = base.Native.asyncSetUp
    setmode = base.Native.setmode
    arm = base.Native.arm

    def snapshot(self):
        return {key: state(self.co.s, key) for key in CHARGING + TIMES + POWERS + SOCS + [TOU, GRID, LOW, EXPORT, ZAPPI]}

    def plan(self, seconds=1800):
        p = base.make_plan('charge', self.co.t - 60, self.co.t + seconds)
        p['windows'][0].update(power=4.5, end_soc=80)
        return p

    def physical(self):
        # Independent device response and fresh reports on each cycle.
        raw = self.co.s
        grid = any(state(raw, k) == 'Grid' for k in CHARGING)
        fast = state(raw, ZAPPI) == 'Fast'
        pv = float(state(raw, POWER['pv']))
        charge = min(float(state(raw, k)) for k in POWERS) if grid else max(0, pv - 900)
        raw[n.BP]['state'] = str(-charge)
        raw[WALL]['state'] = '3500' if fast else '0'
        if state(raw, PLUG) != 'EV Disconnected':
            raw[PLUG]['state'] = 'Charging' if fast else 'EV Connected'
        if fast and grid:
            self.assertLessEqual(max(float(state(raw, k)) for k in POWERS), 3000)
        raw[POWER['grid']]['state'] = str((3500 if fast else 0) + max(0, 900 + charge - pv))

    async def tick(self, count=1):
        for _ in range(count):
            self.physical()
            await self.l.tick()
            self.co.advance()

    async def wait(self, kind, phase='run', limit=250):
        for _ in range(limit):
            await self.tick()
            if self.l.data['phase'] == phase and (self.l.data.get('action') or {}).get('kind') == kind:
                return
        self.fail(f"{kind}/{phase}: {self.l.data['phase']} {self.l.status}")

    async def stopped(self, original):
        await self.l.command({'command': 'stop'})
        await self.wait(None, 'idle')
        self.assertFalse(self.l.data['snapshot'])
        self.assertFalse(self.l.pending)
        for key, value in original.items():
            self.assertTrue(equal(state(self.co.s, key), value), key)

    async def test_house_and_approved_charge_share_snapshot_and_restore(self):
        self.setmode('house_nt', 'battery_ai')
        original = self.snapshot()
        plan = self.plan()
        await self.arm(plan)
        await self.wait('charge')
        self.assertEqual(self.l.data['action']['owners'], ['battery_ai', 'house_nt'])
        self.assertEqual(float(state(self.co.s, LOW)), 99)
        self.assertEqual(self.l.data['snapshot'][LOW], original[LOW])
        self.assertEqual(self.l.data['plan']['windows'], plan['windows'])
        self.assertEqual(self.l.data['action']['target'], 80)
        self.co.s[n.SOC]['state'] = '80'
        await self.wait('house')
        self.assertEqual(self.l.data['snapshot'], {LOW: original[LOW]})
        self.assertFalse(any(key == LOW and float(value) == float(original[LOW]) for key, value, _ in self.co.hass.services.calls))
        # A completed ordinary AI window may not repeatedly claim the house
        # reserve merely because the measured SOC falls by one percent.
        count=len(self.co.hass.services.calls)
        self.co.s[n.SOC]['state']='79'
        await self.tick(10)
        self.assertEqual(self.l.data['action']['kind'],'house')
        self.assertEqual(self.l.data['phase'],'run')
        self.assertEqual(len(self.co.hass.services.calls),count)
        await self.stopped(original)

    async def test_house_first_then_charge_with_original_low_and_restart(self):
        self.setmode('house_nt', 'battery_ai')
        original = self.snapshot()
        t = self.co.t
        p = self.plan(2700)
        p['windows'][0]['start'] = t + 300
        await self.arm(p)
        await self.wait('house')
        for _ in range(60):
            await self.tick()
        await self.wait('charge')
        self.assertEqual(self.l.data['snapshot'][LOW], original[LOW])
        self.assertEqual(float(state(self.co.s, LOW)), 99)
        self.l = Live(self.co, self.co.journal.folder)
        self.assertTrue(self.l.restart_pending)
        await self.wait(None, 'idle')
        for key, value in original.items():
            self.assertTrue(equal(state(self.co.s, key), value), key)
        await self.wait('charge')
        self.assertEqual(self.l.data['mode'], 'LIVE')
        self.assertTrue(equal(self.l.data['snapshot'][LOW], original[LOW]))
        await self.stopped(original)

    async def test_house_does_not_override_real_low_soc(self):
        self.setmode('house_nt', 'battery_ai')
        self.co.s[LOW]['state'] = '90'
        original = self.snapshot()
        await self.arm(self.plan())
        await self.wait('house')
        self.assertEqual(float(state(self.co.s, LOW)), 99)
        self.assertFalse(any(key in CHARGING and value == 'Grid' for key, value, _ in self.co.hass.services.calls))
        await self.stopped(original)

    async def test_manual_charge_and_house_use_user_target(self):
        self.setmode('house_nt', 'manual_charge', charge_from=self.co.t-60, charge_to=self.co.t+1800, charge_target=80, charge_kw=5)
        original = self.snapshot()
        await self.arm()
        await self.wait('charge')
        self.assertEqual(self.l.data['action']['owners'], ['manual_charge','house_nt'])
        self.assertEqual(self.l.data['action']['target'], 80)
        await self.stopped(original)

    async def test_combined_keeps_running_in_final_minutes(self):
        self.setmode('battery_ai','auto_nt','house_nt')
        self.co.s[PLUG]['state'] = 'EV Connected'
        original = self.snapshot()
        plan = self.plan(420)
        await self.arm(plan)
        await self.wait('charge_car')
        self.assertEqual(self.l.data['snapshot'][LOW], original[LOW])
        end = self.l.data['action']['end']
        count = len(self.co.hass.services.calls)
        for remaining in (181, 180, 179, 91, 90, 89, 30, 1):
            self.co.advance(end-remaining-self.co.t)
            self.physical()
            await self.l.tick()
            self.assertEqual(self.l.data['phase'],'run',(remaining,self.l.status))
            self.assertEqual(self.l.data['action']['end'],end)
            self.assertEqual(len(self.co.hass.services.calls),count)
        await self.stopped(original)

    async def test_house_and_car_countdown_precision(self):
        # An integer-minute HDO sensor rolls over during a running transaction.
        self.setmode('house_nt','auto_nt')
        self.co.s[PLUG]['state']='EV Connected'
        original = self.snapshot()
        await self.arm()
        await self.wait('car')
        self.co.advance(7)
        end = self.l.data['action']['end']
        calls = len(self.co.hass.services.calls)
        for _ in range(20):
            self.co.s[n.DUR]['state'] = str(int((base.epoch(6,30)-self.co.t)//60)*60)
            await self.tick()
            self.assertEqual(self.l.data['phase'],'run',self.l.status)
            self.assertEqual(self.l.data['action']['end'],end)
            self.assertEqual(len(self.co.hass.services.calls),calls)
        await self.stopped(original)

    async def test_future_manual_sale_does_not_block_approved_charge(self):
        self.setmode('battery_ai','manual_sale',sale_window=True,sale_from=self.co.t+3600,sale_to=self.co.t+7200)
        original = self.snapshot()
        plan = self.plan()
        await self.arm(plan)
        await self.wait('charge')
        self.assertEqual(self.l.data['action']['owners'],['battery_ai'])
        await self.stopped(original)

    async def test_house_and_charge_survive_forecast_failure_after_approval(self):
        self.setmode('house_nt','battery_ai')
        original = self.snapshot()
        plan = self.plan()
        await self.arm(plan)
        self.co.s.pop(n.HDO_SCHEDULE)
        await self.wait('charge')
        self.assertEqual(self.l.data['action']['owners'],['battery_ai','house_nt'])
        self.assertEqual(float(state(self.co.s, LOW)),99)
        self.co.s[n.NT]['state']='off'
        self.physical()
        await self.l.tick()
        self.assertEqual(self.l.data['phase'],'restore')
        await self.stopped(original)

    async def test_manual_sale_interrupts_everyone_and_returns_original_low(self):
        self.setmode('battery_ai','house_nt','auto_grid')
        self.co.s[PLUG]['state']='EV Connected'
        original=self.snapshot()
        await self.arm(self.plan(3600))
        await self.wait('charge_car')
        count=len(self.co.hass.services.calls)
        await self.l.command({'command':'set_mode_enabled','key':'manual_sale','value':True})
        await self.wait('sell',limit=320)
        self.assertEqual(self.l.data['action']['owners'],['manual_sale'])
        self.assertTrue(equal(self.l.data['snapshot'][LOW],original[LOW]))
        self.assertEqual(state(self.co.s,ZAPPI),'Stopped')
        self.assertTrue(all(state(self.co.s,key)=='Disabled' for key in CHARGING))
        self.assertFalse(any(key==ZAPPI and value=='Fast' for key,value,_ in self.co.hass.services.calls[count:]))
        self.assertGreater(float(state(self.co.s,EXPORT)),20)
        await self.l.command({'command':'set_mode_enabled','key':'manual_sale','value':False})
        await self.wait('charge_car',limit=320)
        self.assertTrue(equal(self.l.data['snapshot'][LOW],original[LOW]))
        await self.stopped(original)

    async def test_power_from_pv_does_not_block_car_without_grid_program(self):
        self.setmode('auto_fve',auto_fve_min=25,auto_fve_hysteresis=5)
        self.co.s[PLUG]['state']='EV Connected'
        self.co.s[POWER['pv']]['state']='2400'
        original=self.snapshot()
        await self.arm()
        await self.wait('car')
        self.assertEqual(state(self.co.s,ZAPPI),'Fast')
        await self.tick(3)
        self.assertEqual(self.l.data['phase'],'run',self.l.status)
        self.assertTrue(all(state(self.co.s,key)=='Disabled' for key in CHARGING))
        await self.stopped(original)

    async def test_car_deadline_caps_the_device_timer(self):
        self.setmode('battery_ai','auto_nt','house_nt',auto_nt_stop=20)
        self.co.advance(base.epoch(6)-self.co.t)
        self.co.s[PLUG]['state']='EV Connected'
        original=self.snapshot()
        await self.arm(self.plan(1800))
        await self.wait('charge_car')
        action=self.l.data['action']
        self.assertEqual(action['end'],base.epoch(6,10))
        # The physical grid program also ends at 06:10, not the AI end.
        slots=list(zip((state(self.co.s,k) for k in TIMES),(state(self.co.s,k) for k in CHARGING)))
        self.assertIn(('06:10:00','Disabled'),slots)
        self.assertFalse(any(clock>='06:10:00' and mode=='Grid' for clock,mode in slots))
        await self.stopped(original)

    async def test_missing_forecast_defers_manual_charge_but_keeps_house(self):
        self.setmode('house_nt','manual_charge',charge_from=self.co.t-60,charge_to=self.co.t+1800,charge_target=80)
        original=self.snapshot()
        await self.arm()
        self.co.s.pop(n.HDO_SCHEDULE)
        await self.wait('house')
        self.assertEqual(float(state(self.co.s,LOW)),99)
        self.assertFalse(any(key in CHARGING and value=='Grid' for key,value,_ in self.co.hass.services.calls))
        await self.stopped(original)

    async def test_confirmed_earlier_house_deadline_still_ends_transaction(self):
        self.setmode('house_nt')
        original=self.snapshot()
        await self.arm()
        await self.wait('house')
        self.co.s[n.DUR]['state']=str(base.epoch(6,29)-self.co.t)
        self.physical()
        await self.l.tick()
        self.assertEqual(self.l.data['phase'],'restore')
        await self.stopped(original)
