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
