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
        plan_id=self.l.data['plan_id']
        new=Live(self.co,self.co.journal.folder)
        self.assertEqual(new.public()['mode'],'LIVE')
        self.assertTrue(new.public()['restart_pending'])
        self.assertTrue(new.mode_config()['enabled']['house_nt'])
        self.assertFalse(self.co.hass.services.calls)
        await new.tick()
        self.assertEqual(new.data['mode'],'LIVE')
        self.assertFalse(new.public()['restart_pending'])
        self.assertEqual(new.data['plan_id'],plan_id)
        self.assertFalse(self.co.hass.services.calls)

    async def test_shutdown_preserves_live_and_does_not_resume_until_new_instance(self):
        self.setmode('house_nt')
        await self.l.command({'command':'start'})
        await self.l.shutdown()
        self.assertTrue(json.loads(self.l.path.read_text())['restart_resume'])
        await self.l.tick()
        self.assertEqual(self.l.data['mode'],'STOP')
        self.assertFalse(self.co.hass.services.calls)
        self.l=Live(self.co,self.co.journal.folder)
        await self.l.tick()
        self.assertEqual(self.l.data['mode'],'LIVE')
        await base.Native.until(self,'run')

    async def test_explicit_stop_stays_stopped_after_shutdown_and_restart(self):
        self.setmode('house_nt')
        await self.l.command({'command':'start'})
        await self.l.command({'command':'stop'})
        await self.l.shutdown()
        self.l=Live(self.co,self.co.journal.folder)
        self.assertEqual(self.l.public()['mode'],'STOP')
        self.assertFalse(self.l.restart_pending)
        await self.l.tick()
        self.assertFalse(self.co.hass.services.calls)

    async def test_wait_for_late_sources_and_cancel_resume(self):
        from energie_ai_sim.live import ALARMS
        self.setmode('house_nt')
        await self.l.command({'command':'start'})
        self.l=Live(self.co,self.co.journal.folder)
        alarm=self.co.s.pop(ALARMS[0])
        self.co.startup_complete=False
        await self.l.tick()
        self.assertTrue(self.l.restart_pending)
        self.assertEqual(self.l.data['mode'],'STOP')
        self.co.startup_complete=True
        await self.l.tick()
        self.assertTrue(self.l.restart_pending)
        self.assertIn('Alarm',self.l.status)
        self.assertFalse(self.co.hass.services.calls)
        await self.l.persist()
        self.l=Live(self.co,self.co.journal.folder)
        self.co.s[ALARMS[0]]=alarm
        await self.l.tick()
        self.assertEqual(self.l.data['mode'],'LIVE')
        self.l=Live(self.co,self.co.journal.folder)
        await self.l.command({'command':'stop'})
        self.l=Live(self.co,self.co.journal.folder)
        await self.l.tick()
        self.assertEqual(self.l.data['mode'],'STOP')
        self.assertFalse(self.l.restart_pending)
        self.assertFalse(self.co.hass.services.calls)

    async def test_retired_modes(self):
        await self.l.persist()
        self.l.path.write_text(json.dumps(dict(self.l.data,mode='SIM',native=True,restart_resume=True,plan={'old':True})))
        new=Live(self.co,self.co.journal.folder)
        self.assertEqual(new.data['mode'],'STOP')
        self.assertFalse(new.data['plan'])
        self.assertFalse(new.restart_pending)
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
        from energie_ai_sim.live import CHARGING
        self.setmode('house_nt')
        self.co.s[CHARGING[0]]['state']='Grid'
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
        self.assertEqual(self.l.data['mode'],'LIVE')
        self.assertIn('manual_charge',self.l.data['native_memory']['faulted_modes'])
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
        self.assertEqual(self.l.data['mode'],'LIVE')
        self.assertIn('manual_charge',self.l.data['native_memory']['faulted_modes'])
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

    async def test_old_nonphysical_plan_private_archive(self):
        self.setmode('house_nt')
        await self.l.persist()
        historical=dict(self.l.data,mode='SIM',plan={'historical':True},plan_id='old',run_id='old')
        self.l.path.write_text(json.dumps(historical))
        new=Live(self.co,self.l.folder)
        self.assertFalse(new.corrupt)
        self.assertEqual(new.data['mode'],'STOP')
        self.assertEqual(new.data['plan'],{})
        self.assertIsNone(new.data['plan_id'])
        copies=list((new.folder/'backup').glob('controller_before_production_*.json'))
        self.assertEqual(len(copies),1)
        self.assertEqual(json.loads(copies[0].read_text()),historical)
        await new.tick()
        self.assertFalse(self.co.hass.services.calls)
        await new.command({'command':'start'})
        self.assertEqual(new.data['mode'],'LIVE')

    async def test_old_nonphysical_journal_with_recovery_is_not_applied(self):
        from energie_ai_sim.live import LOW
        await self.l.persist()
        original=json.dumps(dict(self.l.data,mode='SIM',snapshot={LOW:'25'}))
        self.l.path.write_text(original)
        new=Live(self.co,self.l.folder)
        self.assertTrue(new.corrupt)
        self.assertEqual(new.data['mode'],'STOP')
        await new.tick()
        with self.assertRaises(ValueError):await new.command({'command':'start'})
        self.assertEqual(new.path.read_text(),original)
        self.assertFalse(self.co.hass.services.calls)

    async def test_one_click_after_transient_error(self):
        from types import SimpleNamespace
        from energie_ai_sim.live import ALARMS
        from energie_ai_sim.runtime_audit import runtime_checks,summarize_checks
        self.setmode('house_nt')
        self.co.live=self.l
        self.l.task=SimpleNamespace(done=lambda:False)
        self.l.error='Dřívější chyba potvrzení'
        def controller_check():
            rows=runtime_checks(self.co,self.co.t,lambda value:value)
            return next(row for row in rows if row['name']=='Řadič a obnovovací žurnál')
        row=controller_check()
        self.assertEqual(row['status'],'WARNING')
        self.assertFalse(summarize_checks([row])['blockers'])
        self.co.production_blockers=lambda:summarize_checks([controller_check()])['blockers']
        self.co.s[ALARMS[0]]['state']='on'
        with self.assertRaises(ValueError):await self.l.command({'command':'start'})
        self.assertFalse(self.co.hass.services.calls)
        self.co.s[ALARMS[0]]['state']='off'
        await self.l.command({'command':'start'})
        self.assertEqual(self.l.data['mode'],'LIVE')
        self.assertEqual(self.l.error,'')
        self.assertFalse(self.co.hass.services.calls)

    async def test_old_physical_snapshot_restores_but_cannot_start(self):
        import tempfile
        from test_live_110 import FakeCo, epoch
        from energie_ai_sim.live import CHARGING,TIMES,POWERS,SOCS,TOU,GRID,state,equal
        with tempfile.TemporaryDirectory() as folder:
            co=FakeCo(folder,epoch(2));self.co=co
            old=Live(co,co.journal.folder)
            snap={k:state(co.s,k) for k in CHARGING+TIMES+POWERS+SOCS+[TOU,GRID]}
            co.s[CHARGING[0]]['state']='Grid'
            historical=dict(old.data,mode='LIVE',native=False,phase='run',snapshot=snap,action={'mode':'charge'})
            old.path.parent.mkdir(parents=True,exist_ok=True)
            old.path.write_text(json.dumps(historical))
            new=Live(co,co.journal.folder)
            self.assertEqual(new.data['mode'],'STOP')
            with self.assertRaises(ValueError):await new.command({'command':'start'})
            for _ in range(120):
                await new.tick();co.advance()
                if not new.data['snapshot']:break
            self.assertFalse(new.data['snapshot'])
            self.assertTrue(all(equal(state(co.s,k),v) for k,v in snap.items()))
            self.assertTrue(co.hass.services.calls)
            self.assertFalse(any(value=='Grid' for _,value,_ in co.hass.services.calls))
            with self.assertRaises(ValueError):await new.command({'command':'start'})

    async def test_production_samples_do_not_compare_old_controller(self):
        import copy
        from contextlib import closing
        from energie_ai_sim.compare import REF
        self.co.s[REF]={'state':'ok','reported':self.co.t,'attributes':{'ai':{'windows':[]}}}
        row=self.co.journal.tick(copy.deepcopy(self.co.s),self.co.t)['row']
        self.assertIn('candidate_action',row)
        self.assertIsNone(row['candidate_action'])
        self.assertTrue({'sim','legacy','match','execution_code'}.isdisjoint(row))
        with closing(self.co.journal.connect()) as db:
            self.assertEqual(db.execute('SELECT matched FROM samples').fetchall(),[(None,)])

    async def test_historical_options_do_not_change_config_revision_or_pause(self):
        from energie_ai_sim.migration import migrate_options,standalone_options
        self.setmode('house_nt')
        opts=migrate_options({},self.co.journal.options)
        opts['paused']=True;opts['alerts']=False
        opts['paired']=False;opts['read_model']=False
        for key in ('stop','ref','owner','controller','auto','home','cartarget'):opts['entities'].pop(key,None)
        self.assertEqual(standalone_options({},opts),opts)
        self.co.journal.options=opts
        await self.l.command({'command':'start'})
        await base.Native.until(self,'run')
        self.assertEqual(self.l.data['mode'],'LIVE')

class RetiredSources(unittest.TestCase):
    def test_old_automation_roles_are_never_collected(self):
        from energie_ai_sim.adapter import mapping
        from energie_ai_sim.fields import FIELDS,MAPPED
        old={key:'sensor.retired_'+key for key in ('stop','ref','owner','controller','auto','home')}
        for paired in (False,True):
            self.assertEqual(mapping(dict(paired=paired,entities=dict(old,soc='sensor.real_soc'))),
                             {MAPPED['soc']:'sensor.real_soc'})
        self.assertNotIn('legacy',FIELDS)

    def test_historical_aliases_read_only(self):
        from energie_ai_sim.fields import archived_inputs,MAPPED,HISTORICAL_INPUTS
        from energie_ai_sim.adapter import mapping
        old=HISTORICAL_INPUTS['amps'];data={'state':'42'}
        self.assertEqual(archived_inputs({old:data})[MAPPED['amps']],data)
        self.assertNotIn(old,mapping(dict(paired=False,entities={'soc':'sensor.actual_soc'})))
