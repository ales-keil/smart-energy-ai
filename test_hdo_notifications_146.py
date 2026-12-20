"""One general phone warning per outage, independent of physical operation."""
import unittest
from unittest.mock import AsyncMock, patch
import test_native_120 as fixture
from energie_ai_sim.live import Live, n, ZAPPI, PLUG, WALL

class HdoNotifications(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixture.Native.asyncSetUp
    setmode=fixture.Native.setmode
    arm=fixture.Native.arm
    tick=fixture.Native.tick
    until=fixture.Native.until

    async def test_stopped_alert_once_across_restart_and_new_outage(self):
        self.setmode()
        self.co.journal.options['notify_service']='notify.mobile_app_test'
        svc=self.co.hass.services
        svc.has_service=lambda domain,key:(domain,key)==('notify','mobile_app_test')
        svc.async_call=AsyncMock()
        await self.tick()
        svc.async_call.assert_not_called()
        self.co.s[n.NT]['state']='unavailable'
        await self.l.tick();await self.l.tick()
        self.assertEqual(self.l.data['mode'],'STOP')
        self.assertEqual(svc.async_call.await_count,1)
        self.assertEqual(svc.async_call.await_args.args[:2],('notify','mobile_app_test'))
        self.assertIn('HDO',svc.async_call.await_args.args[2]['message'])
        self.l=Live(self.co,self.co.journal.folder)
        await self.l.tick()
        self.assertEqual(svc.async_call.await_count,1)
        self.co.advance();await self.l.tick()
        self.co.s[n.NT]['state']='unknown';await self.l.tick()
        self.assertEqual(svc.async_call.await_count,2)
        self.assertFalse(self.l.data['snapshot'])

    async def test_missing_schedule_with_live_nt_alerts_independently(self):
        self.setmode('auto_grid')
        await self.arm()
        self.l.notify_phone=AsyncMock(return_value=True)
        self.co.s.pop(n.HDO_SCHEDULE)
        await self.tick(4)
        self.l.notify_phone.assert_awaited_once()
        self.assertIn('rozvrh HDO',self.l.notify_phone.await_args.args[1])
        self.assertIn('NT',self.l.notify_phone.await_args.args[1])
        self.assertEqual(self.l.data['mode'],'LIVE')
        self.assertFalse(self.co.hass.services.calls)

    async def test_overlapping_modes_single_warning_without_stop(self):
        self.setmode('auto_nt','house_nt','manual_charge',charge_from=self.co.t-60,charge_to=self.co.t+3600)
        await self.arm()
        self.l.notify_phone=AsyncMock(return_value=True)
        self.co.s.pop(n.HDO_SCHEDULE)
        for _ in range(6):
            self.co.s[n.NT]['state']='unavailable'
            await self.tick()
        self.l.notify_phone.assert_awaited_once()
        self.assertIn('Ruční nabíjení',self.l.notify_phone.await_args.args[1])
        self.assertEqual(self.l.data['mode'],'LIVE')
        self.assertFalse(any(k==ZAPPI for k,v,t in self.co.hass.services.calls))

    async def test_unavailable_phone_retries_without_ending_control(self):
        self.setmode('house_nt')
        await self.arm()
        self.co.journal.options['notify_service']='notify.mobile_app_test'
        self.l.notify_phone=AsyncMock(side_effect=[False,True])
        self.co.s.pop(n.HDO_SCHEDULE)
        await self.tick(5)
        self.assertEqual(self.l.notify_phone.await_count,1)
        await self.tick(12)
        self.assertEqual(self.l.notify_phone.await_count,2)
        self.assertEqual(self.l.data['mode'],'LIVE')
        self.assertEqual(self.l.data['phase'],'run')

    async def test_active_nt_loss_one_alert_while_restoring(self):
        self.setmode('auto_nt')
        self.co.s[PLUG]['state']='EV Connected'
        await self.arm();await self.until('run')
        self.l.notify_phone=AsyncMock(return_value=True)
        # Keep recovery genuinely pending while the wallbox still draws power.
        self.co.s[WALL]['state']='3200'
        for _ in range(6):
            self.co.s[n.DUR]['state']='unavailable'
            await self.tick()
        self.l.notify_phone.assert_awaited_once()
        self.assertEqual(self.l.data['mode'],'LIVE')
        self.assertEqual(self.l.data['phase'],'restore')
        self.co.s[WALL]['state']='0'
        for _ in range(4):
            self.co.s[n.DUR]['state']='unavailable'
            await self.tick()
        self.l.notify_phone.assert_awaited_once()
        self.assertEqual(self.l.data['phase'],'idle')
        self.assertFalse(self.l.data['snapshot'])
        self.assertEqual(sum(e==ZAPPI and v=='Stopped' for e,v,t in self.co.hass.services.calls),1)

    async def test_monitor_error_does_not_change_live_mode(self):
        self.setmode('house_nt');await self.arm()
        self.co.s.pop(n.HDO_SCHEDULE)
        with patch.object(self.l,'notify_phone',side_effect=RuntimeError('test')),self.assertLogs('energie_ai_sim.live',level='ERROR'):
            await self.l.tick()
        self.assertEqual(self.l.data['mode'],'LIVE')
