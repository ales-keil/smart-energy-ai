"""Regression tests for the 1.1.1 findings; all hardware calls are mock calls."""
import csv
import io
import sqlite3
import unittest
import zipfile
from contextlib import closing
from test_live_110 import (Controller, fixtures, epoch, make_plan, Live, DEFAULT, n,
    CHARGING, POWERS, PRICE, EXPORT, STOP, action_for, own_states, state, Journal,
    tempfile, pathlib, copy, json)
from energie_ai_sim.journal import pack, unpack
from energie_ai_sim.const import VERSION
from energie_ai_sim.live import trusted_prices

# Do not import Controller directly into module-level namespace for discovery.
BaseController = Controller
del Controller

class StabilityController(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=BaseController.asyncSetUp
    tick=BaseController.tick
    arm_direct=BaseController.arm_direct
    run_until=BaseController.run_until
    async def test_unavailable_program_does_not_block_disable(self):
        self.arm_direct()
        await self.run_until('run')
        active = next(e for e in CHARGING if state(self.co.s,e)=='Grid')
        unavailable = next(e for e in CHARGING if e!=active)
        self.co.s[unavailable]['state']='unavailable'
        await self.l.command({'command':'stop'})
        await self.tick(4)
        self.assertEqual(state(self.co.s,active),'Disabled')
        self.assertTrue(self.l.data['snapshot'])
        self.assertIn(unavailable,self.l.status)
        self.co.s[unavailable]['state']='Disabled'
        await self.run_until('idle')
        self.assertFalse(self.l.data['snapshot'])

    async def test_stale_running_register(self):
        self.arm_direct();await self.run_until('run')
        self.co.s[POWERS[0]]['reported']=self.co.t-301
        await self.l.tick()
        self.assertEqual(self.l.data['mode'],'LIVE')
        self.assertEqual(self.l.data['phase'],'restore')
        self.assertTrue(self.l.data['snapshot'])

    async def test_hdo_conflict_during_run(self):
        self.arm_direct();await self.run_until('run')
        original=copy.deepcopy(self.l.data['plan'])
        schedule=self.co.s[n.HDO_SCHEDULE]['attributes']['schedule']
        self.co.s[n.HDO_SCHEDULE]['attributes']['schedule']=[dict(x,tariff='VT') for x in schedule]
        await self.l.tick()
        self.assertEqual(self.l.data['phase'],'restore')
        self.assertEqual(self.l.data['plan'],original)
        await self.run_until('idle')
        self.assertTrue(all(state(self.co.s,e)=='Disabled' for e in CHARGING))

    async def test_closing_rejects_all_commands(self):
        self.l.closing=True
        for command in ('stop','sim','settings','arm','preview','ack_error','import'):
            with self.assertRaisesRegex(ValueError,'ukončuje'):
                await self.l.command({'command':command})
        self.assertFalse(self.co.hass.services.calls)

    async def test_restore_unconfirmed_program_does_not_block_others(self):
        self.arm_direct();await self.run_until('run')
        active=next(e for e in CHARGING if state(self.co.s,e)=='Grid')
        other=next(e for e in CHARGING if e!=active)
        self.co.s[other]['state']='Grid'
        # Fail confirmation for first restoration write; after timeout a different program must be disabled.
        first=min(active,other,key=CHARGING.index)
        second=other if first==active else active
        real=self.co.hass.services.async_call
        async def service(domain,service,data,blocking):
            if data['entity_id']==first:
                self.co.hass.services.confirm=False
                try:await real(domain,service,data,blocking)
                finally:self.co.hass.services.confirm=True
            else:await real(domain,service,data,blocking)
        self.co.hass.services.async_call=service
        await self.l.command({'command':'stop'})
        await self.tick(16)
        self.assertEqual(state(self.co.s,second),'Disabled')
        self.assertTrue(self.l.data['snapshot'])
        self.assertEqual(state(self.co.s,first),'Grid')
        self.co.hass.services.async_call=real
        await self.run_until('idle')

    async def test_transition_dedup_and_command_ids(self):
        self.arm_direct();await self.run_until('run')
        await self.l.publish_transition();await self.l.publish_transition()
        records=[json.loads(line) for line in self.l.event_path.read_text().splitlines()]
        self.assertEqual(len([r for r in records if r['event']=='transition']),1)
        commands={r['command_id'] for r in records if r['event']=='command'}
        confirmations={r['command_id'] for r in records if r['event']=='confirmed'}
        self.assertTrue(commands);self.assertEqual(commands,confirmations)
        self.assertTrue(all('previous' in r for r in records if r['event']=='command'))

    async def test_changed_register_mapping_logs_and_preserves_snapshot(self):
        self.arm_direct();await self.run_until('run')
        from energie_ai_sim.live import GRID
        self.co.journal.options['device_registers']={GRID:'switch.changed_grid'}
        await self.l.tick();await self.l.publish_transition()
        self.assertTrue(self.l.data['snapshot'])
        self.assertIn('ztracen',self.co.journal.live_context['status'])

del BaseController

class StabilityPure(unittest.TestCase):
    def test_gap_hdo_blocks_start(self):
        t=epoch(2);s,o=fixtures(t)
        s[n.HDO_SCHEDULE]['attributes']['schedule']=[x for x in s[n.HDO_SCHEDULE]['attributes']['schedule'] if x['tariff']!='NT']
        action,reason=action_for(make_plan('charge',t,t+3600),own_states(s,t,o,DEFAULT),s,t,DEFAULT)
        self.assertIsNone(action);self.assertIn('HDO',reason)

    def test_stale_price_blocks_sale(self):
        t=epoch(8,15);s,o=fixtures(t);s[n.SOC]['state']='50';s[PRICE]['reported']=t-86400
        action,reason=action_for(make_plan('sell',t,t+1800),own_states(s,t,o,DEFAULT),s,t,DEFAULT)
        self.assertIsNone(action);self.assertIn('cena',reason)

    def test_negative_current_price_blocks_sale(self):
        t=epoch(8,15);s,o=fixtures(t);s[n.SOC]['state']='50'
        iso=lambda q:n.dt.datetime.fromtimestamp(q,n.TZ).isoformat()
        s[PRICE]['attributes'].update({iso(t):-1000,iso(t+900):20000})
        action,reason=action_for(make_plan('sell',t,t+1800),own_states(s,t,o,DEFAULT),s,t,DEFAULT)
        self.assertIsNone(action);self.assertIn('Záporná',reason)

    def test_journal_upgrade_and_cumulative_exports(self):
        with tempfile.TemporaryDirectory() as folder:
            t=epoch(2);s,o=fixtures(t);j=Journal(folder,o)
            j.runtime_mode='LIVE'
            j.live_context=dict(plan_id='approved',run_id='run',phase='run',action='charge',target=65,kw=2)
            r=j.tick(copy.deepcopy(s),t)['row']
            self.assertEqual(r['version'],VERSION);self.assertEqual(r['live_plan_id'],'approved')
            self.assertEqual(r['live_run_id'],'run');self.assertIn(n.SOC,r['input_quality'])
            old=t-91*86400
            with closing(j.connect()) as c,c:
                c.execute('INSERT INTO samples(ts,data,matched) VALUES(?,?,?)',(old,pack({'ts':old,'version':'1.1.0','old_field':7}),None))
            path=j.export()
            with zipfile.ZipFile(path) as z:
                rows=list(csv.DictReader(io.StringIO(z.read('porovnani.csv').decode('utf-8-sig')),delimiter=';'))
                self.assertEqual(len(rows),2);self.assertEqual(rows[0]['old_field'],'7');self.assertEqual(rows[1]['live_plan_id'],'approved')
            second=j.export()
            self.assertNotEqual(path,second);self.assertTrue(pathlib.Path(path).exists())
            self.assertEqual(len(list(j.folder.glob('energie_ai_sim_export_*.zip'))),2)
            with closing(j.connect()) as c:self.assertEqual(c.execute('SELECT count(*) FROM samples').fetchone()[0],2)
            self.assertTrue(j.model_path.exists())
            # Restart reads same model and the surviving sample.
            self.assertEqual(Journal(folder,o).tick(copy.deepcopy(s),t+1)['row']['count'],2)

    def test_version_migration_preserves_recovery(self):
        from test_live_110 import FakeCo
        with tempfile.TemporaryDirectory() as folder:
            co=FakeCo(folder,epoch(2));path=pathlib.Path(folder)/'energie_ai_sim_data';path.mkdir()
            original={'version':'1.1.0','mode':'LIVE','phase':'run','snapshot':{EXPORT:'20'},'action':{'mode':'sell'},'settings':dict(DEFAULT),'plan':{'windows':[]}}
            (path/'live_state.json').write_text(json.dumps(original))
            live=Live(co,path)
            self.assertEqual(live.data['version'],VERSION);self.assertEqual(live.data['mode'],'STOP')
            self.assertEqual(live.data['snapshot'],original['snapshot'])

if __name__=='__main__':unittest.main()
