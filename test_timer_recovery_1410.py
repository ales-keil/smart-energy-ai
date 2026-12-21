"""Reproduce the delayed Deye clock rollback on the offline HA gateway."""
import unittest
from unittest.mock import AsyncMock, patch

import test_nt_coordination as nt
from test_live_110 import epoch, make_plan
from energie_ai_sim.live import CHARGING, TIMES, LOW, POWERS, SOCS, n, Live, state, equal
from energie_ai_sim.native_runtime import TIMER_SETTLE_S


class TimerRecovery(unittest.IsolatedAsyncioTestCase):
    setmode=nt.Coordination.setmode
    arm=nt.Coordination.arm
    wait=nt.Coordination.wait
    tick=nt.Coordination.tick
    physical=nt.Coordination.physical
    snapshot=nt.Coordination.snapshot

    async def asyncSetUp(self):
        await nt.Coordination.asyncSetUp(self)
        self.setmode('battery_ai','auto_nt')
        advance=self.co.advance
        def evening(seconds=5):
            advance(seconds)
            nt_active=epoch(16,55)<=self.co.t<epoch(19,55)
            self.co.s[n.NT]['state']='on' if nt_active else 'off'
            self.co.s[n.DUR]['state']=str(max(0,epoch(19,55)-self.co.t))
        self.co.advance=evening
        evening(epoch(16,55,8)-self.co.t)
        raw=self.co.s
        raw[n.HDO_START]['state']='16:55'
        raw[n.HDO_END]['state']='19:55'
        raw[n.SOC]['attributes'].update({'BMS Charging Current':81,'BMS Voltage':52,'BMS Max Charging Current':101})
        raw[LOW]['state']='20'
        raw[SOCS[0]]['state']='99'
        for k,h in zip(TIMES,[17,19,9,13,8,21]):raw[k]['state']=f'{h:02d}:00:00'
        self.original=self.snapshot()
        plan=make_plan('charge',epoch(16,55),epoch(19,50))
        plan['windows'][0].update(power=4.114,end_soc=70)
        await self.arm(plan)
        self.l.notify_phone=AsyncMock(return_value=True)
        self.calls=self.co.hass.services.calls

    def revert(self):
        for i in [0,2,4,5]:
            k=TIMES[i]
            self.co.s[k]['state']=self.original[k]

    async def incident(self):
        await self.wait('charge')
        self.assertEqual([state(self.co.s,k) for k in TIMES],
                         ['00:00:00','04:00:00','08:00:00','12:00:00','16:55:00','19:50:00'])
        self.assertEqual(state(self.co.s,CHARGING[4]),'Grid')
        await self.tick(12)
        self.assertTrue(self.l.data['battery_flow_confirmed'])
        self.revert()
        await self.tick()
        self.assertEqual(self.l.data['phase'],'restore')
        count=len(self.calls)
        await self.wait(None,'idle')
        self.assertEqual(self.calls[count][:2],(CHARGING[4],'Disabled'))
        self.assertFalse(self.l.data['snapshot'])
        for k,v in self.original.items():self.assertTrue(equal(state(self.co.s,k),v),k)

    async def test_exact_rollback_restored_replanned_and_measured(self):
        with patch.object(self.l,'event',AsyncMock(return_value=True)) as events:
            await self.incident()
            self.assertFalse(self.l.data['native_memory'].get('faulted_modes'))
            self.l.data['plan']['windows'][0]['power']=3.2
            await self.wait('charge','enable')
            prepared=self.l.data['action']['timer_prepared_at']
            self.co.advance(TIMER_SETTLE_S)
            self.co.s[TIMES[2]]['reported']=prepared
            await self.tick()
            self.assertEqual(sum(v=='Grid' for k,v,t in self.calls),1)
            await self.wait('charge')
            self.assertEqual(float(state(self.co.s,LOW)),99)
            self.assertEqual(float(state(self.co.s,POWERS[4])),3200)
            self.assertFalse(self.l.data.get('battery_flow_confirmed'))
            await self.tick(17)
            self.assertTrue(self.l.data['battery_flow_confirmed'])
            self.assertTrue(self.l.data['action']['timer_verified'])
            self.l.notify_phone.assert_not_awaited()
            names=[c.args[0] for c in events.await_args_list]
            self.assertIn('deye_timer_retry',names)
            self.assertIn('deye_timer_verified',names)

    async def test_bounded_retries_and_named_phone_alert(self):
        for _ in range(3):await self.incident()
        await self.tick(8)
        self.assertEqual(sum(v=='Grid' for k,v,t in self.calls),3)
        self.assertIn('battery_ai',self.l.data['native_memory']['faulted_modes'])
        self.l.notify_phone.assert_awaited_once()
        for i in [1,3,5,6]:self.assertIn(f'program_{i}_time',self.l.notify_phone.await_args.args[1])

    async def test_unknown_clock_or_power_change_cannot_retry(self):
        await self.wait('charge')
        self.revert()
        self.co.s[POWERS[1]]['state']='1700'
        await self.tick()
        self.assertIn('battery_ai',self.l.data['native_memory']['faulted_modes'])
        self.assertNotIn('timer_retry',self.l.data['native_memory'])

    async def test_no_retry_outside_nt_after_restore(self):
        await self.incident()
        self.co.s[n.NT]['state']='off'
        await self.l.tick()
        self.assertEqual(self.l.data['phase'],'idle')
        self.assertEqual(sum(v=='Grid' for k,v,t in self.calls),1)

    async def test_stop_and_restart_preserve_safety(self):
        await self.incident()
        self.l=Live(self.co,self.co.journal.folder)
        await self.wait('charge','enable')
        self.assertEqual(self.l.data['native_memory']['timer_retry']['attempt'],1)
        await self.l.command({'command':'stop'})
        await self.wait(None,'idle')
        self.assertEqual(sum(v=='Grid' for k,v,t in self.calls),1)
        self.assertEqual(self.l.data['mode'],'STOP')

    async def test_rollback_while_waiting_does_not_enable_grid(self):
        await self.wait('charge','enable')
        self.revert()
        await self.tick()
        self.assertEqual(self.l.data['phase'],'restore')
        self.assertFalse(any(v=='Grid' for k,v,t in self.calls))
        self.assertEqual(self.l.data['native_memory']['timer_retry']['attempt'],1)

    async def test_stale_clock_blocks_grid_and_reports_register(self):
        await self.wait('charge','enable')
        prepared=self.l.data['action']['timer_prepared_at']
        for _ in range(13):
            self.co.s[TIMES[3]]['reported']=prepared
            await self.tick()
            if self.l.data['phase']=='restore':break
        self.assertEqual(self.l.data['phase'],'restore')
        self.assertFalse(any(v=='Grid' for k,v,t in self.calls))
        self.assertIn('program_4_time',self.l.notify_phone.await_args.args[1])

    async def test_first_retry_timer_write_is_not_immediately_followed_by_another(self):
        await self.incident()
        for _ in range(60):
            self.physical()
            await self.l.tick()
            if (self.l.pending or {}).get('entity') in TIMES:break
            self.co.advance(1)
        self.assertIn(self.l.pending['entity'],TIMES)
        count=len(self.calls)
        for _ in range(2):
            self.co.advance(1)
            await self.l.tick()
            self.assertEqual(len(self.calls),count)
        await self.l.command({'command':'stop'})
        await self.wait(None,'idle')
