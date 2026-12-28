"""NT coexistence and handoffs, using only the synthetic HA gateway."""
import copy
from datetime import datetime
import unittest

import test_native_120 as base
from energie_ai_sim import native_runtime as rt
from energie_ai_sim.live import CHARGING, GRID, GRID_AMPS, LOW, EXPORT, POWERS, SOCS, TIMES, TOU, PRICE, ZAPPI, PLUG, WALL, Live, equal, n, state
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
        if fast and grid and self.l.data['phase']=='run' and not self.l.data['action'].get('grid_change'):
            ceiling=self.l.data['action']['kw']*1000
            self.assertLessEqual(max(float(state(raw, k)) for k in POWERS), ceiling+.01)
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

    async def test_deye_timer_granularity_and_real_register_drift(self):
        self.setmode('battery_ai')
        self.co.advance(base.epoch(2,36,45)-self.co.t)
        plan=self.plan(base.epoch(5,4)-self.co.t)
        plan['windows'][0]['start']=base.epoch(2,36)
        await self.arm(plan)
        await self.wait('charge')
        self.assertEqual(self.l.data['action']['end'],base.epoch(5,4))
        clocks=[state(self.co.s,k) for k in TIMES]
        self.assertIn('02:36:00',clocks)
        self.assertIn('05:04:00',clocks)
        self.assertEqual(len(set(clocks)),6)
        for k in TIMES:
            h,m,_=state(self.co.s,k).split(':')
            self.co.s[k]['state']=f'{h}:{int(m)//5*5:02d}:00'
        await self.tick(8)
        self.assertEqual(self.l.data['action']['end'],base.epoch(5))
        self.assertTrue(self.l.data['native_memory']['deye_five_minutes'])
        self.assertEqual(self.l.data['phase'],'run')
        self.assertEqual(self.l.data['plan']['windows'],plan['windows'])
        self.co.s[TIMES[0]]['state']='00:05:00'
        await self.tick()
        self.assertEqual(self.l.data['phase'],'restore')
        self.assertIn('battery_ai',self.l.data['native_memory']['faulted_modes'])
        await self.wait(None,'idle')
        self.l.data['native_memory']['faulted_modes']['auto_nt']='other'
        await self.l.command({'command':'set_battery_mode','value':'off'})
        self.assertIn('battery_ai',self.l.data['native_memory']['faulted_modes'])
        await self.l.command({'command':'set_battery_mode','value':'ai'})
        self.assertEqual(self.l.data['native_memory']['faulted_modes'],{'auto_nt':'other'})

    async def test_five_minute_device_cannot_extend_or_repeat_the_tail(self):
        self.setmode('battery_ai')
        self.co.advance(base.epoch(2,36)-self.co.t)
        plan=self.plan(base.epoch(5,4)-self.co.t)
        plan['windows'][0]['start']=self.co.t
        await self.arm(plan)
        self.l.data.setdefault('native_memory',{})['deye_five_minutes']=True
        await self.wait('charge')
        self.assertEqual(self.l.data['action']['end'],base.epoch(5))
        self.assertTrue(all(int(state(self.co.s,k)[3:5])%5==0 for k in TIMES))
        self.co.s[TIMES[2]]['state']='05:05:00'
        await self.tick()
        self.assertEqual(self.l.data['phase'],'restore')
        raw=self.co.s
        self.co.advance(base.epoch(5)-self.co.t)
        projected=rt.decision_frame(raw,self.co.t,self.co.journal.options,self.l.mode_config(),
                                    self.l.settings(),plan,{'deye_five_minutes':True})
        self.assertIsNone(projected['action'])

    async def test_same_charge_after_car_stops_has_no_deye_writes(self):
        self.co.s[GRID_AMPS]["state"]="45"  # Lower than 2500 W / 52.1 V, no A change to undo.
        self.setmode('battery_ai','auto_nt','house_nt')
        self.co.s[PLUG]['state']='EV Connected'
        original=self.snapshot()
        plan=self.plan(3600)
        plan['windows'][0]['power']=2.5
        await self.arm(plan)
        await self.wait('charge_car')
        self.co.s[ZAPPI]['state']='Stopped'
        self.co.s[PLUG]['state']='Charge complete'
        self.co.s[rt.CAR]['state']='80'
        count=len(self.co.hass.services.calls)
        await self.wait('charge',limit=1)
        await self.tick(4)
        self.assertEqual(self.l.data['phase'],'run')
        self.assertEqual(self.l.data['action']['owners'],['battery_ai','house_nt'])
        self.assertNotIn(ZAPPI,self.l.data['snapshot'])
        self.assertEqual(self.l.data['snapshot'][LOW],original[LOW])
        self.assertEqual(self.co.hass.services.calls[count:],[])
        await self.stopped(original)

    async def test_already_stopped_ev_releases_battery_plan(self):
        self.setmode('battery_ai','auto_nt','house_nt')
        self.co.s[PLUG]['state']='EV Connected'
        self.co.s[n.SOC]['attributes'].update({'BMS Charging Current':100,'BMS Max Charging Current':100})
        plan=self.plan(3600)
        await self.arm(plan)
        await self.wait('charge_car')
        self.co.s[ZAPPI]['state']='Stopped'
        await self.l.command({'command':'stop_car_modes'})
        count=len(self.co.hass.services.calls)
        await self.wait('charge',limit=52)
        self.assertIn('battery_ai',self.l.data['action']['owners'])
        self.assertEqual(self.l.data['plan']['windows'],plan['windows'])
        self.assertTrue(any(state(self.co.s,k)=='Grid' for k in CHARGING))
        self.assertFalse(any(e==ZAPPI for e,v,t in self.co.hass.services.calls[count:]))
        self.assertFalse(any(e in CHARGING for e,v,t in self.co.hass.services.calls[count:]))
        self.assertTrue(all(float(state(self.co.s,k))==4500 for k in POWERS))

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

    async def test_car_deadline_leaves_independent_battery_timer(self):
        self.setmode('battery_ai','auto_nt','house_nt',auto_nt_stop=20)
        self.co.advance(base.epoch(6)-self.co.t)
        self.co.s[PLUG]['state']='EV Connected'
        original=self.snapshot()
        await self.arm(self.plan(1800))
        await self.wait('charge_car')
        action=self.l.data['action']
        self.assertEqual(action['ev_end'],base.epoch(6,10))
        self.assertEqual(action['end'],base.epoch(6,25))
        slots=list(zip((state(self.co.s,k) for k in TIMES),(state(self.co.s,k) for k in CHARGING)))
        self.assertIn(('06:25:00','Disabled'),slots)
        self.assertFalse(any(clock>='06:25:00' and mode=='Grid' for clock,mode in slots))
        count=len(self.co.hass.services.calls)
        while self.co.t<base.epoch(6,10):
            self.co.advance(min(120,base.epoch(6,10)-self.co.t))
            await self.tick()
        await self.wait('charge')
        self.assertEqual(state(self.co.s,ZAPPI),'Stopped')
        self.assertFalse(any(k in CHARGING+TIMES for k,v,_ in self.co.hass.services.calls[count:]))
        await self.stopped(original)

    async def test_missing_forecast_allows_manual_charge_and_house(self):
        self.setmode('house_nt','manual_charge',charge_from=self.co.t-60,charge_to=self.co.t+1800,charge_target=80)
        original=self.snapshot()
        await self.arm()
        self.co.s.pop(n.HDO_SCHEDULE)
        await self.wait('charge')
        self.assertEqual(float(state(self.co.s,LOW)),99)
        self.assertTrue(any(key in CHARGING and value=='Grid' for key,value,_ in self.co.hass.services.calls))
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
