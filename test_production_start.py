import asyncio
import json
import unittest
from unittest.mock import patch
import test_native_120 as base
from energie_ai_sim.live import Live, STOP

class Start(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=base.Native.asyncSetUp
    setmode=base.Native.setmode

    async def test_one_click_and_restart(self):
        self.setmode('house_nt')
        self.assertEqual(self.l.data['mode'],'STOP')
        self.co.s['input_boolean.nabijeni_auta_nizky_tarif']={'state':'off'}
        result=await self.l.command({'command':'start'})
        self.assertEqual(result['mode'],'LIVE')
        self.assertNotIn('simulation',result)
        new=Live(self.co,self.co.journal.folder)
        self.assertEqual(new.data['mode'],'STOP')
        self.assertTrue(new.mode_config()['enabled']['house_nt'])
        self.assertFalse(self.co.hass.services.calls)

    async def test_retired_modes(self):
        await self.l.persist()
        self.l.path.write_text(json.dumps(dict(self.l.data,mode='SIM',plan={'old':True})))
        new=Live(self.co,self.co.journal.folder)
        self.assertEqual(new.data['mode'],'STOP')
        self.assertFalse(new.data['plan'])
        for cmd in ('sim','unblock','simulation_recalculate'):
            with self.assertRaises(ValueError):await new.command({'command':cmd})
        self.assertFalse(self.co.hass.services.calls)

    async def test_stop_wins(self):
        self.setmode('house_nt')
        run=self.l.hass.async_add_executor_job
        async def hook(fn,*args):
            if fn==self.co.journal.activation_preview:
                await self.l.command({'command':'stop'})
            return await run(fn,*args)
        with patch.object(self.l.hass,'async_add_executor_job',hook):
            with self.assertRaisesRegex(ValueError,'změnil'):await self.l.command({'command':'start'})
        self.assertEqual(self.l.data['mode'],'STOP')
        self.assertFalse(self.co.hass.services.calls)

    async def test_conflict(self):
        self.setmode('house_nt')
        self.co.s[STOP]={'state':'off'}
        with self.assertRaises(ValueError):await self.l.command({'command':'start'})
        self.assertEqual(self.l.data['mode'],'STOP')
        self.assertFalse(self.co.hass.services.calls)

    async def test_grid_draw_does_not_confirm_charge(self):
        self.setmode('manual_charge',charge_from=self.co.t-60,charge_to=self.co.t+3600,charge_target=80)
        await self.l.command({'command':'start'})
        await base.Native.until(self,'run')
        self.co.s[base.POWER['grid']]['state']='2700'
        self.co.s[base.n.BP]['state']='0'
        await self.tick()
        self.assertIn('nepotvrdila příkon',self.l.status)
        self.co.s[base.n.BP]['state']='-2100'
        await self.tick()
        self.assertNotIn('nepotvrdila příkon',self.l.status)
        self.co.s[base.n.BP]['state']='0'
        self.l.data['flow_deadline']=self.co.t
        await self.tick()
        self.assertEqual(self.l.data['mode'],'STOP')
        self.assertEqual(self.l.data['phase'],'restore')

    tick=base.Native.tick

    async def test_preparation_reports_register_and_times_out_closed(self):
        self.setmode('manual_charge',charge_from=self.co.t-60,charge_to=self.co.t+3600,charge_target=80)
        await self.l.command({'command':'start'})
        await base.Native.until(self,'prepare')
        self.assertIn('Příprava nabíjení',self.l.public()['status'])
        self.co.hass.services.confirm=False
        await self.tick()
        key=self.l.pending['entity']
        self.assertIn(key,self.l.public()['status'])
        count=len(self.co.hass.services.calls)
        await self.tick()
        self.assertEqual(len(self.co.hass.services.calls),count)
        self.l.data['started']=self.co.t-241
        await self.tick()
        self.assertEqual(self.l.data['mode'],'STOP')
        self.assertIn(key,self.l.status)
        self.assertEqual(self.l.data['phase'],'restore')

    async def test_minute_countdown_keeps_one_transaction(self):
        # Same NT countdown and seconds as the observed incident, shifted to the fixture tariff.
        self.co.advance(base.epoch(5,50,10)-self.co.t)
        self.setmode('battery_ai')
        self.co.s[base.n.SOC]['state']='63'
        plan=base.make_plan('charge',self.co.t,base.epoch(6,24,10))
        plan['windows'][0].update(end_soc=67,power=3.699,charge_command_ceiling_kw=12)
        preview=dict(native=True,mode_config=self.l.mode_config(),settings=self.l.settings(),created=self.co.t,soc=63,id='p',plan=plan)
        with patch.object(self.co.journal,'activation_preview',return_value=preview):
            await self.l.command({'command':'start'})
        for i in range(40):
            if i==10:self.co.advance(2)
            minutes=int((base.epoch(6,30)-self.co.t)//60)
            self.co.s[base.n.DUR]['state']=str(minutes*60)
            self.co.s[base.n.SOC]['attributes'].update({'BMS Charging Current':71,'BMS Voltage':52.1 if i<10 else 52.3})
            if self.l.data['phase']=='run':self.co.s[base.n.BP]['state']='-3569'
            await self.tick()
            self.assertNotEqual(self.l.data['phase'],'restore',(i,self.l.status))
        self.assertEqual(self.l.data['phase'],'run')
        self.assertEqual(self.l.data['action']['end'],base.epoch(6,24))
        self.co.s[base.n.DUR]['state']=str((minutes-1)*60)
        await self.tick()
        self.assertEqual(self.l.data['phase'],'restore')

    async def test_bms_drop_disables_then_retries_below_fluctuations(self):
        self.setmode('battery_ai')
        plan=base.make_plan('charge',self.co.t,self.co.t+3600)
        plan['windows'][0].update(power=3.713,charge_command_ceiling_kw=12)
        attrs=self.co.s[base.n.SOC]['attributes']
        attrs.update({'BMS Charging Current':71,'BMS Voltage':52.3})
        await base.Native.arm(self,plan)
        await base.Native.until(self,'run')
        self.assertAlmostEqual(self.l.data['action']['kw'],3.713)
        attrs['BMS Voltage']=52.2
        await self.tick()
        self.assertEqual(self.l.data['phase'],'restore')
        await base.Native.until(self,'idle')
        attrs['BMS Voltage']=52.3
        await base.Native.until(self,'prepare')
        self.assertLess(self.l.data['action']['kw'],3.684)
        attrs['BMS Voltage']=51.9
        await base.Native.until(self,'run')
        attrs['BMS Charging Current']=30
        await self.tick()
        self.assertEqual(self.l.data['phase'],'restore')
