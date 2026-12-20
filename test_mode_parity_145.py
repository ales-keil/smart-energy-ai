"""Regression cases for independent modes and slow cloud readback."""
import copy
import unittest
from unittest.mock import patch
import test_native_120 as fixture
from energie_ai_sim.live import Live, ZAPPI, PLUG, WALL, LOW, EXPORT, CHARGING, n, state
from energie_ai_sim.native_runtime import decision_frame
from energie_ai_sim.automation_modes.common import CAR
from test_live_110 import epoch

class ModeParity(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixture.Native.asyncSetUp
    setmode=fixture.Native.setmode
    arm=fixture.Native.arm
    tick=fixture.Native.tick
    until=fixture.Native.until
    stop=fixture.Native.stop

    async def delayed(self,delay,unavailable=False):
        self.setmode('auto_nt')
        self.co.s[PLUG]['state']='EV Connected'
        await self.arm()
        original=self.co.hass.services.async_call
        async def hold(domain,service,data,blocking):
            if data.get('entity_id')==ZAPPI and data.get('option')=='Fast':
                self.co.hass.services.calls.append((ZAPPI,'Fast',self.co.t))
                return
            return await original(domain,service,data,blocking)
        self.co.hass.services.async_call=hold
        first=None
        for _ in range(150):
            await self.tick()
            fast=[t for e,v,t in self.co.hass.services.calls if e==ZAPPI and v=='Fast']
            if fast:first=fast[0]
            if first is not None and delay is not None and self.co.t-first>=delay:
                self.co.s[ZAPPI]['state']='Fast'
            elif first is not None and unavailable:self.co.s[ZAPPI]['state']='unavailable'
            if self.l.data['phase']=='run' or self.l.data['phase']=='restore':break
        return first,[t-first for e,v,t in self.co.hass.services.calls if e==ZAPPI and v=='Fast']

    async def test_fast_arrives_after_second_retry(self):
        first,attempts=await self.delayed(420)
        self.assertEqual(attempts,[0,180,360])
        self.assertEqual(self.l.data['phase'],'run')
        self.assertEqual(self.l.data['mode'],'LIVE')
        await self.stop()

    async def test_fast_arrives_after_120s(self):
        _,attempts=await self.delayed(120)
        self.assertEqual(attempts,[0])
        self.assertEqual(self.l.data['phase'],'run')
        await self.stop()

    async def test_three_failed_fast_attempts_do_not_stop_integration(self):
        notices=[]
        async def notify(title,message):notices.append(message);return True
        self.l.notify_phone=notify
        _,attempts=await self.delayed(None)
        self.assertEqual(attempts,[0,180,360])
        self.assertEqual(self.l.data['phase'],'restore')
        self.assertEqual(self.l.data['mode'],'LIVE')
        self.assertIn('auto_nt',self.l.data['native_memory']['faulted_modes'])
        self.assertTrue(any('540 s' in x for x in notices))
        await self.until('idle')
        self.assertEqual(float(state(self.co.s,LOW)),25)
        self.assertEqual(self.l.data['mode'],'LIVE')
        self.assertTrue(self.l.mode_config()['enabled']['auto_nt'])

    async def test_one_unavailable_zappi_does_not_stop_car(self):
        self.setmode('auto_nt')
        self.co.s[PLUG]['state']='EV Connected'
        await self.arm();await self.until('run')
        self.co.s[ZAPPI]['state']='unavailable';await self.tick()
        self.assertEqual(self.l.data['phase'],'run')
        self.assertEqual(self.l.data['mode'],'LIVE')
        self.co.s[ZAPPI]['state']='Fast'
        await self.tick()
        self.assertEqual(self.l.data['phase'],'run')
        await self.stop()

    async def test_missing_hdo_waits_and_resumes(self):
        self.setmode('auto_nt')
        self.co.s[PLUG]['state']='EV Connected'
        saved=copy.deepcopy(self.co.s[n.HDO_SCHEDULE])
        await self.arm()
        self.co.s.pop(n.HDO_SCHEDULE)
        for _ in range(10):
            self.co.s[n.NT]['state']='unavailable'
            await self.tick()
        self.assertEqual(self.l.data['mode'],'LIVE')
        self.assertFalse(any(e==ZAPPI and v=='Fast' for e,v,_ in self.co.hass.services.calls))
        self.co.s[n.HDO_SCHEDULE]=saved;self.co.advance()
        await self.until('run')
        self.assertEqual(state(self.co.s,ZAPPI),'Fast')
        await self.stop()

    async def test_manual_charge_unknown_hdo_warns_without_stopping(self):
        self.setmode('manual_charge',charge_from=self.co.t-60,charge_to=self.co.t+3600,charge_target=80)
        self.co.s.pop(n.HDO_SCHEDULE)
        messages=[]
        async def notify(title,message):messages.append(message);return True
        self.l.notify_phone=notify
        await self.arm();await self.until('run')
        self.co.s[n.BP]['state']='-2000'
        for _ in range(10):
            self.co.s[n.NT]['state']='unavailable'
            await self.tick()
        self.assertEqual(self.l.data['mode'],'LIVE')
        self.assertEqual(self.l.data['phase'],'run')
        self.assertTrue(any('Ruční nabíjení: HDO' in x for x in messages))
        self.assertEqual(sum('Ruční nabíjení: HDO' in x for x in messages),1)
        await self.stop()

    async def test_manual_sale_independent_limits_and_hdo(self):
        self.setmode('manual_sale',sale_low_soc=10,sale_min_soc=30,sale_soc_limit=True,sale_after=150)
        self.co.s.pop(n.HDO_SCHEDULE)
        await self.arm();await self.until('run')
        self.assertEqual(float(state(self.co.s,LOW)),10)
        self.assertEqual(self.l.data['action']['target'],30)
        self.co.s[n.SOC]['state']='30'
        await self.until('idle')
        self.assertEqual(self.l.data['mode'],'LIVE')
        self.assertEqual(float(state(self.co.s,LOW)),25)
        self.assertEqual(float(state(self.co.s,EXPORT)),150)

    async def test_sale_no_optional_conditions_preserved(self):
        self.setmode('manual_sale',sale_low_soc=10,sale_soc_limit=False,sale_price_limit=False,sale_duration_limit=False,sale_window=False)
        await self.arm();await self.until('run')
        self.assertEqual(float(state(self.co.s,LOW)),10)
        await self.stop()

    async def test_failed_car_does_not_block_house_after_restore(self):
        self.setmode('auto_nt','house_nt')
        self.co.s[PLUG]['state']='EV Connected'
        await self.arm();await self.until('run')
        # House may precede the car while it establishes physical safety.
        for _ in range(150):
            if self.l.data.get('action',{}).get('kind')=='car' and self.l.data['phase']=='run':break
            await self.tick()
        self.assertEqual(self.l.data['action']['kind'],'car')
        self.co.s[ZAPPI]['state']='Stopped'
        for _ in range(150):
            await self.tick()
            if self.l.data.get('action',{}).get('kind')=='house' and self.l.data['phase']=='run':break
        self.assertEqual(self.l.data['mode'],'LIVE')
        self.assertEqual(self.l.data['action']['kind'],'house')
        self.assertIn('auto_nt',self.l.data['native_memory']['faulted_modes'])
        await self.stop()


    async def test_ai_waiting_plan_does_not_block_manual_charge(self):
        self.setmode('battery_ai','manual_charge',charge_from=self.co.t-60,charge_to=self.co.t+3600,charge_target=80)
        saved=self.co.s.pop(n.HDO_SCHEDULE)
        await self.arm()
        self.assertEqual(self.l.data['mode'],'LIVE')
        self.assertTrue(self.l.data['plan'].get('awaiting_inputs'))
        await self.until('run')
        self.assertEqual(self.l.data['action']['owners'],['manual_charge'])
        self.co.s[n.HDO_SCHEDULE]=saved
        await self.stop()

    async def test_stop_retries_three_times_and_does_not_restore_low_soc(self):
        self.setmode('auto_nt')
        self.co.s[PLUG]['state']='EV Connected'
        await self.arm();await self.until('run')
        original=self.co.hass.services.async_call
        async def hold(domain,service,data,blocking):
            if data.get('entity_id')==ZAPPI and data.get('option')=='Stopped':
                self.co.hass.services.calls.append((ZAPPI,'Stopped',self.co.t));return
            return await original(domain,service,data,blocking)
        self.co.hass.services.async_call=hold
        self.co.s[CAR]['state']='80'
        await self.until('restore')
        await self.tick(122)
        attempts=[t for e,v,t in self.co.hass.services.calls if e==ZAPPI and v=='Stopped']
        self.assertEqual([x-attempts[0] for x in attempts],[0,180,360])
        self.assertEqual(float(state(self.co.s,LOW)),99)
        self.assertEqual(self.l.data['mode'],'LIVE')
        self.assertEqual(self.l.data['phase'],'restore')
        self.assertTrue(self.l.pending)
        self.co.s[ZAPPI]['state']='Stopped'
        await self.until('idle')
        self.assertEqual(float(state(self.co.s,LOW)),25)

    async def test_manual_charge_in_vt_gives_notification_and_runs(self):
        self.co.t=epoch(8,15)
        self.co.advance()
        self.setmode('manual_charge',charge_from=self.co.t-60,charge_to=self.co.t+3600,charge_target=80)
        notices=[]
        async def notify(title,message):notices.append(message);return True
        self.l.notify_phone=notify
        await self.arm();await self.until('run')
        self.assertEqual(self.l.data['mode'],'LIVE')
        self.assertTrue(any('vysoký tarif' in x for x in notices))
        await self.stop()

    async def test_unavailable_cloud_retries_known_fast_goal_with_physical_quiet(self):
        _,attempts=await self.delayed(420,unavailable=True)
        self.assertEqual(attempts,[0,180,360])
        self.assertEqual(self.l.data['phase'],'run')
        self.assertEqual(self.l.data['mode'],'LIVE')
        await self.stop()

    async def test_low_soc_is_register_not_unselected_sale_stop(self):
        self.setmode('manual_sale',sale_low_soc=10,sale_soc_limit=False,sale_price_limit=False,sale_duration_limit=False,sale_window=False)
        await self.arm();await self.until('run')
        self.co.s[n.SOC]['state']='10'
        self.co.s[n.BP]['state']='0'
        await self.tick(65)
        self.assertEqual(self.l.data['phase'],'run')
        self.assertEqual(float(state(self.co.s,LOW)),10)
        await self.stop()
