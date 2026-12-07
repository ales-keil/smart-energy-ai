"""Targeted regressions for native coexistence, planning, mapping and history."""
import asyncio,copy,datetime as dt,json,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
import test_native_120 as fixtures
from test_live_110 import epoch,make_plan
from energie_ai_sim.live import Live,DEFAULT,n,POWERS,CHARGING,LOW,ZAPPI,PLUG,state
from energie_ai_sim.native_runtime import overlap_safe
from energie_ai_sim.device_profile import aliases
from energie_ai_sim.journal import Journal,pack,unpack
from energie_ai_sim.monitoring import put,get
from energie_ai_sim.history_import import import_history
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

class Data(unittest.TestCase):
    def test_map_aliases_reject_duplicate_and_wrong_domain(self):
        self.assertEqual(aliases({'device_registers':{LOW:'number.other_low'}})[LOW],'number.other_low')
        for value in (ZAPPI,POWERS[0]):
            with self.assertRaises(ValueError):aliases({'device_registers':{LOW:value}})
    def test_closed_days_import_and_no_duplicate(self):
        with tempfile.TemporaryDirectory() as d:
            j=Journal(d,{});source=Path(d)/'packages/energie_ai/data';source.mkdir(parents=True)
            row=site_stats.blank();row.update(seconds=3600,import_kwh=1,import_nt_kwh=1,cost=3.5)
            trade=energy_accounts.blank();trade.update(buy_kwh=1,cost=3.5,confirmed_seconds=3600)
            (source/'energie_bilance_site_data.json').write_text(json.dumps({'schema':2,'days':{'2026-12-05':row,'2026-12-06':row,'2026-12-07':row}}))
            (source/'baterie_ai_statistiky.json').write_text(json.dumps({'schema':2,'days':{'2026-12-05':trade}}))
            with j.connect() as c:put(c,'site_ledger',{'days':{'2026-12-06':dict(row,cost=4)}})
            report=import_history(j,DEFAULT,MODES,epoch(2));self.assertEqual(report['report']['site_ledger']['imported'],1)
            report=import_history(j,DEFAULT,MODES,epoch(2));self.assertEqual(report['report']['site_ledger']['imported'],0)
            with j.connect() as c:self.assertEqual(get(c,'site_ledger')['days']['2026-12-06']['cost'],4);self.assertEqual(get(c,'live_ledger')['days']['2026-12-05']['cost'],3.5)
    def test_limited_export_does_not_prune(self):
        with tempfile.TemporaryDirectory() as d:
            j=Journal(d,{});j.local_settings=dict(DEFAULT,export_obdobi='24 hodin')
            with j.connect() as c:
                for t in (epoch(2)-100*86400,epoch(2)):c.execute('INSERT INTO samples(ts,data,matched) VALUES(?,?,?)',(t,pack({'ts':t}),None))
            with zipfile.ZipFile(j.export()) as z:
                csv=z.read('porovnani.csv').decode('utf-8-sig');self.assertEqual(len(csv.splitlines()),2)
            with j.connect() as c:self.assertEqual(c.execute('SELECT count(*) FROM samples').fetchone()[0],2)
    def test_adaptive_no_invalid_hdo(self):
        raw,opts=fixtures.fixtures(epoch(2)) if callable(getattr(fixtures,'fixtures',None)) else (None,None)
        opts['paired']=False;raw[n.NT]['reported']=epoch(2)-181
        cfg=copy.deepcopy(MODES);p=make_plan('charge',epoch(2),epoch(3));q,why=propose(raw,epoch(2),opts,cfg,dict(DEFAULT,auto_doplnit=True),p,{}, {},None,'idle');self.assertIsNone(q)
    def test_reference_after_charge_replans_approved_horizon(self):
        from energie_ai_sim.live import own_states,trusted_prices
        from energie_ai_sim.mode_coordinator import inject
        from energie_ai_sim.engine import energy_plan_policy as policy,controller264 as ref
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
