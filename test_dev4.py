"""Targeted regressions for native coexistence, planning, mapping and history."""
import asyncio,copy,datetime as dt,json,tempfile,unittest,zipfile
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
import test_native_120 as fixtures
from test_live_110 import epoch,make_plan
from energie_ai_sim.live import Live,DEFAULT,n,POWERS,CHARGING,LOW,ZAPPI,PLUG,WALL,EXPORT,PRICE,state
from energie_ai_sim.native_runtime import overlap_safe,overlap_start_safe,house_action
from energie_ai_sim.automation_modes import sale
from energie_ai_sim.device_profile import aliases
from energie_ai_sim.journal import Journal,pack,unpack
from energie_ai_sim.monitoring import put,get
from energie_ai_sim.mode_coordinator import DEFAULT as MODES
from energie_ai_sim.engine import site_stats,energy_accounts
from energie_ai_sim.adaptive_runtime import propose

class Overlap(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixtures.Native.asyncSetUp
    setmode=fixtures.Native.setmode
    arm=fixtures.Native.arm
    tick=fixtures.Native.tick
    until=fixtures.Native.until
    stop=fixtures.Native.stop
    async def prepare(self):
        self.setmode('auto_nt','manual_charge',charge_from=self.co.t-60,charge_to=self.co.t+3600,charge_target=80,charge_kw=10)
        self.co.s[n.SOC]['attributes']['BMS Charging Current']=100
        self.co.s[n.SOC]['attributes']['BMS Max Charging Current']=100
        self.co.s[PLUG]['state']='EV Connected';await self.arm()
        for _ in range(120):
            await self.tick()
            if any(state(self.co.s,k)=='Grid' for k in CHARGING):
                self.co.s[n.BP]['state']='-2900'
            if self.l.data.get('native_memory',{}).get('overlap_since'):return
        self.fail(self.l.status+' '+str(self.l.data['phase']))
    async def test_measured_3kw_before_fast_and_restore(self):
        await self.prepare();safe=self.l.data['native_memory']['overlap_since']
        self.assertEqual(self.l.data['action']['kind'],'charge_car')
        self.assertTrue(all(float(state(self.co.s,k))<=3000 for k in POWERS))
        self.assertEqual(state(self.co.s,ZAPPI),'Stopped')
        await self.until('run');fast=[t for e,v,t in self.co.hass.services.calls if e==ZAPPI and v=='Fast'];self.assertGreaterEqual(fast[0]-safe,30)
        await self.stop();self.assertEqual(float(state(self.co.s,LOW)),25);self.assertEqual(state(self.co.s,ZAPPI),'Stopped');self.assertTrue(all(state(self.co.s,k)=='Disabled' for k in CHARGING));self.assertTrue(all(float(state(self.co.s,k))==12000 for k in POWERS))
    async def test_timeout_without_fast_does_not_command_a_foreign_charger(self):
        await self.prepare()
        self.co.s[n.BP]['state']='-3540'
        await self.until('restore')
        self.assertIn('3540 W',self.l.public()['last_overlap']['reason'])
        self.assertIn('3000 W',self.l.public()['last_overlap']['reason'])
        self.assertFalse(self.l.data['action']['fast_issued'])
        self.co.s[ZAPPI]['state']='Fast'
        await self.tick(10)
        self.assertTrue(all(state(self.co.s,k)=='Disabled' for k in CHARGING))
        self.assertEqual(self.l.data['phase'],'restore')
        self.assertTrue(self.l.data['snapshot'])
        self.assertFalse(any(k==ZAPPI for k,v,t in self.co.hass.services.calls))
        self.co.s[ZAPPI]['state']='Stopped'
        self.co.s[n.BP]['state']='0'
        await self.until('idle',limit=30)
        self.assertEqual(float(state(self.co.s,LOW)),25)
        self.assertFalse(any(k==ZAPPI for k,v,t in self.co.hass.services.calls))
        await self.until('run',limit=20)
        self.assertEqual(self.l.data['action']['kind'],'car')
        self.assertTrue(all(state(self.co.s,k)=='Disabled' for k in CHARGING))

    async def test_limit_exceeded_blocks_fast(self):
        await self.prepare();self.co.s[n.BP]['state']='-3800'
        await self.tick(25);self.assertFalse(any(e==ZAPPI and v=='Fast' for e,v,t in self.co.hass.services.calls));self.assertEqual(self.l.data['phase'],'restore')
    async def test_overlimit_in_run_starts_restore(self):
        await self.prepare();await self.until('run');self.co.s[n.BP]['state']='-3500';await self.tick();self.assertEqual(self.l.data['phase'],'restore')
    async def test_stale_flow_not_accepted(self):
        await self.prepare();raw=self.l.raw();raw[n.BP]['reported']=self.co.t-91
        self.assertFalse(overlap_safe(raw,self.co.t,self.l.data['action']))
    async def test_notification_only_explicit_mobile_app(self):
        self.co.journal.options['notify_service']='notify.mobile_app_test'
        calls=[]
        async def service(domain,service,data,blocking):calls.append((domain,service,data))
        self.co.hass.services.async_call=service;self.co.hass.services.has_service=lambda d,s:True
        self.assertTrue(await self.l.notify_phone('Test','Test'));self.assertEqual(calls[0][:2],('notify','mobile_app_test'))
        self.co.journal.options['notify_service']='switch.turn_on';self.assertFalse(await self.l.notify_phone('Test','Test'));self.assertEqual(len(calls),1)


    async def test_exact_cap_and_observation_gap(self):
        await self.prepare()
        raw=self.l.raw();action=self.l.data['action'];mem=self.l.data['native_memory']
        raw[n.BP]['state']='-3001'
        self.assertFalse(overlap_safe(raw,self.co.t,action))
        raw[n.BP]['state']='-2900'
        self.assertFalse(overlap_start_safe(raw,self.co.t+31,action,mem))

    async def test_cached_register_report_cannot_enable_fast(self):
        from energie_ai_sim.native_runtime import overlap_readback
        await self.prepare()
        raw=self.l.raw();mem=self.l.data['native_memory'];action=self.l.data['action']
        for k in POWERS:
            raw[k]['reported']=mem['overlap_prepared_at']
        self.assertFalse(overlap_readback(raw,self.co.t,POWERS,mem['overlap_prepared_at']))
        self.assertFalse(overlap_start_safe(raw,self.co.t,action,mem))

    async def test_restore_revalidates_grid_after_audit_before_power_write(self):
        await self.prepare();await self.until('run')
        await self.l.command({'command':'stop'})
        t=self.co.t
        for key in CHARGING:self.co.s[key].update(state='Disabled',reported=t)
        self.co.s[ZAPPI].update(state='Stopped',reported=t)
        self.co.s[WALL].update(state='0',reported=t)
        self.co.s[PLUG].update(state='EV Connected',reported=t)
        self.l.data.update(native_disable_since=t-190,native_stop_since=t-190,native_stop_report=t)
        original=self.l.event
        async def change_after_audit(kind,**detail):
            result=await original(kind,**detail)
            if kind=='command':
                self.co.s[CHARGING[0]].update(state='Grid',reported=t)
            return result
        before=len(self.co.hass.services.calls)
        with patch.object(self.l,'event',side_effect=change_after_audit):
            with self.assertRaisesRegex(ValueError,'Závislé registry'):
                await self.l.send(self.l.raw(),POWERS[0],12000,restoring=True)
        self.assertEqual(len(self.co.hass.services.calls),before)
        self.assertIsNone(self.l.pending)
        self.assertTrue(self.l.data['snapshot'])
        await self.tick()
        self.assertEqual(state(self.co.s,CHARGING[0]),'Disabled')
        self.assertTrue(self.l.data['snapshot'])

    async def test_all_six_grid_reports_required(self):
        from energie_ai_sim.native_runtime import overlap_readback
        await self.prepare()
        raw=self.l.raw();mem=self.l.data['native_memory']
        raw[CHARGING[-1]]['reported']=mem['overlap_enabled_at']
        self.assertFalse(overlap_readback(raw,self.co.t,CHARGING,mem['overlap_enabled_at']))
        self.assertFalse(overlap_start_safe(raw,self.co.t,self.l.data['action'],mem))

class Handoffs(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixtures.Native.asyncSetUp
    setmode=fixtures.Native.setmode
    arm=fixtures.Native.arm
    tick=fixtures.Native.tick
    until=fixtures.Native.until
    stop=fixtures.Native.stop

    def physical(self):
        # Explicit test double for device physics; no production writes here.
        grid=any(state(self.co.s,k)=='Grid' for k in CHARGING)
        fast=state(self.co.s,ZAPPI)=='Fast'
        power=min(float(state(self.co.s,k)) for k in POWERS)
        self.co.s[n.BP]['state']=str(-min(4500,power*.95) if grid else 0)
        self.co.s[WALL]['state']='3000' if fast else '0'
        self.co.s[PLUG]['state']='Charging' if fast else 'EV Connected'
        if grid and fast:self.assertLessEqual(power,3000)

    def battery_setup(self):
        self.co.s[n.SOC]['attributes']['BMS Charging Current']=100
        self.co.s[n.SOC]['attributes']['BMS Max Charging Current']=100
        self.co.s[PLUG]['state']='EV Connected'
        return dict(charge_from=self.co.t-60,charge_to=self.co.t+3600,charge_target=80,charge_kw=10)

    async def wait_kind(self,kind,limit=250):
        for _ in range(limit):
            await self.tick();self.physical()
            if self.l.data['phase']=='run' and self.l.data['action']['kind']==kind:return
        self.fail(self.l.status+' '+str(self.l.data['phase']))

    async def test_battery_first_then_car(self):
        self.setmode('manual_charge',**self.battery_setup());await self.arm();await self.wait_kind('charge')
        self.assertGreater(abs(float(state(self.co.s,n.BP))),3000)
        before=len(self.co.hass.services.calls)
        await self.l.command({'command':'set_mode_enabled','key':'auto_grid','value':True})
        await self.wait_kind('charge_car')
        self.assertFalse(any(k in CHARGING for k,v,t in self.co.hass.services.calls[before:]))
        self.assertTrue(all(float(state(self.co.s,k))<=3000 for k in POWERS))
        self.assertEqual(float(self.l.data['snapshot'][LOW]),25)
        self.assertEqual(state(self.co.s,ZAPPI),'Fast')

    async def test_car_first_then_battery(self):
        self.setmode('auto_grid',**self.battery_setup());await self.arm();await self.wait_kind('car')
        self.assertEqual(state(self.co.s,ZAPPI),'Fast')
        await self.l.command({'command':'set_mode_enabled','key':'manual_charge','value':True})
        before=len(self.co.hass.services.calls)
        await self.wait_kind('charge_car')
        calls=self.co.hass.services.calls[before:]
        self.assertFalse(any(e==ZAPPI for e,v,t in calls))
        self.assertEqual(state(self.co.s,ZAPPI),'Fast')
        grid_at=next(i for i,(e,v,t) in enumerate(calls) if e in CHARGING and v=='Grid')
        for power in POWERS:
            self.assertTrue(any(e==power and float(v)<=3000 for e,v,t in calls[:grid_at]))
        self.assertEqual(float(self.l.data['snapshot'][LOW]),25.0)

    async def test_house_to_car_and_back_keeps_original_snapshot(self):
        self.setmode('house_nt');self.co.s[PLUG]['state']='EV Connected';await self.arm();await self.wait_kind('house')
        self.assertEqual(float(state(self.co.s,LOW)),99)
        await self.l.command({'command':'set_mode_enabled','key':'auto_grid','value':True})
        await self.wait_kind('car')
        self.assertEqual(float(self.l.data['snapshot'][LOW]),25)
        await self.l.command({'command':'stop_car_modes'})
        await self.wait_kind('house')
        self.assertEqual(self.l.data['snapshot'],{LOW:'25'})
        self.assertFalse(any(e==LOW and float(v)==25 for e,v,t in self.co.hass.services.calls))
        await self.stop();self.assertEqual(float(state(self.co.s,LOW)),25)

    async def test_sale_price_stop_restores_configured_export_and_latches(self):
        self.setmode('manual_sale',sale_price_limit=True,sale_min_price=5000,sale_after=10)
        await self.arm();await self.wait_kind('sell')
        self.co.s[PRICE]['state']='4000'
        await self.until('idle')
        self.assertEqual(float(state(self.co.s,EXPORT)),10)
        self.assertEqual(float(state(self.co.s,LOW)),25)
        self.assertTrue(self.l.data['native_memory']['sale_done'])
        self.co.s[PRICE]['state']='6000';await self.tick(3)
        self.assertEqual(self.l.data['phase'],'idle')
        await self.l.command({'command':'set_mode_enabled','key':'manual_sale','value':False})
        await self.l.command({'command':'set_mode_enabled','key':'manual_sale','value':True})
        self.assertNotIn('sale_done',self.l.data['native_memory'])


class Data(unittest.TestCase):
    def test_house_cutoff_uses_earliest_confirmed_nt_end(self):
        t=epoch(2);h=dict(valid=True,conflict=False,live_fresh=True,nt=True,remaining=10,current_end=t+600,windows=[{'start':t,'end':t+360}])
        self.assertEqual(house_action(h,t)['end'],t+60)
        h['windows'][0]['end']=t+300;self.assertIsNone(house_action(h,t))

    def test_map_aliases_reject_duplicate_and_wrong_domain(self):
        self.assertEqual(aliases({'device_registers':{LOW:'number.other_low'}})[LOW],'number.other_low')
        for value in (ZAPPI,POWERS[0]):
            with self.assertRaises(ValueError):aliases({'device_registers':{LOW:value}})
    def test_existing_own_history_survives_without_legacy_import(self):
        from contextlib import closing
        with tempfile.TemporaryDirectory() as d:
            j=Journal(d,{});source=Path(d)/'packages/energie_ai/data';source.mkdir(parents=True)
            legacy=source/'energie_bilance_site_data.json';legacy.write_text('{"schema":2,"days":{}}')
            with closing(j.connect()) as c,c:put(c,'site_ledger',{'days':{'2026-12-06':{'cost':4}}})
            reopened=Journal(d,{})
            with closing(reopened.connect()) as c:self.assertEqual(get(c,'site_ledger')['days']['2026-12-06']['cost'],4)
            self.assertEqual(legacy.read_text(),'{"schema":2,"days":{}}')
    def test_limited_export_does_not_prune(self):
        with tempfile.TemporaryDirectory() as d:
            j=Journal(d,{});j.local_settings=dict(DEFAULT,export_obdobi='24 hodin')
            with closing(j.connect()) as c,c:
                for t in (epoch(2)-100*86400,epoch(2)):c.execute('INSERT INTO samples(ts,data,matched) VALUES(?,?,?)',(t,pack({'ts':t}),None))
            with zipfile.ZipFile(j.export()) as z:
                csv=z.read('porovnani.csv').decode('utf-8-sig');self.assertEqual(len(csv.splitlines()),2)
            with closing(j.connect()) as c:self.assertEqual(c.execute('SELECT count(*) FROM samples').fetchone()[0],2)
    def test_adaptive_no_invalid_hdo(self):
        raw,opts=fixtures.fixtures(epoch(2)) if callable(getattr(fixtures,'fixtures',None)) else (None,None)
        opts['paired']=False;raw[n.NT]['reported']=epoch(2)-181
        cfg=copy.deepcopy(MODES);p=make_plan('charge',epoch(2),epoch(3));q,why=propose(raw,epoch(2),opts,cfg,dict(DEFAULT,auto_doplnit=True),p,{}, {},None,'idle');self.assertIsNone(q)
    def test_reference_after_charge_replans_approved_horizon(self):
        from energie_ai_sim.live import own_states,trusted_prices
        from energie_ai_sim.mode_coordinator import inject
        from energie_ai_sim.engine import energy_plan_policy as policy
        from tools import historical_battery_decision as ref
        cfg=copy.deepcopy(MODES);settings=dict(DEFAULT,prepocet_po=True);t=epoch(2)
        raw,opts=fixtures.fixtures(t);opts['paired']=False;s=inject(own_states(raw,t,opts,settings),t,cfg)
        old=policy.commercial_plan(s,ref.hdo_info(s,t),trusted_prices(s,t),{},t)
        t=epoch(6,30);raw,opts=fixtures.fixtures(t);opts['paired']=False
        ctx={'adaptive':{'session':True,'owner':'ai','started':epoch(2),'last_charging':t-5}}
        q,why=propose(raw,t,opts,cfg,settings,old,ctx,{},None,'idle')
        self.assertIsNotNone(q,why);self.assertEqual(q['adaptive_reason'],'after');self.assertEqual(q['horizon_end'],old['horizon_end']);self.assertTrue(q['elapsed_plan'])
    def test_replan_cannot_change_active_power_or_window(self):
        t=epoch(2);raw,opts=fixtures.fixtures(t);opts['paired']=False
        old=make_plan('charge',t-900,t+3600);cfg=copy.deepcopy(MODES);settings=dict(DEFAULT,prepocet_behem=True)
        action={'kind':'charge','owners':['battery_ai'],'end':t+3600};q=copy.deepcopy(old);q['windows'][0]['start']=t;q['windows'][0]['power']=3
        with patch('energie_ai_sim.adaptive_runtime.adapt.observe',return_value='during'),patch('energie_ai_sim.adaptive_runtime.adapt.apply',return_value=({'plan':q},True)):
            result,why=propose(raw,t,opts,cfg,settings,old,{}, {},action,'run');self.assertIsNone(result);self.assertIn('pojistka',why)
            q['windows'][0]['power']=2;result,why=propose(raw,t,opts,cfg,settings,old,{}, {},action,'run');self.assertEqual(result['windows'][0],old['windows'][0])
