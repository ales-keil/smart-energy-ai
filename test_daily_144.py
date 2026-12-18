"""Daily request, real planner and SQLite, no device transport."""
import copy
import datetime as dt
import json
import tempfile
import unittest
from unittest.mock import patch
from test_live_110 import FakeCo, epoch, make_plan
from test_shared_controller_132 import setup_frame
from energie_ai_sim.live import Live, DEFAULT, PRICE, n
from energie_ai_sim.simulation_runtime import SimulatedLive, simulation_step
from energie_ai_sim.storage_runtime import activate
from energie_ai_sim import daily_plan as daily
from energie_ai_sim.adaptive_runtime import update


def iso(t):
    return dt.datetime.fromtimestamp(t,n.TZ).isoformat()


class Daily(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        raw,t,opts,cfg=setup_frame('battery_ai')
        self.co=FakeCo(tmp.name,t)
        self.co.s=raw
        self.co.journal.options=opts
        settings,cfg,_=activate(self.co.journal,DEFAULT,cfg)
        self.parent=Live(self.co,self.co.journal.folder)
        self.parent.data.update(settings=settings,mode_config=cfg)
        self.co.advance(epoch(14,30)-t)
        self.end=int(epoch(0)+86400)
        self.old=make_plan('hold',epoch(13),self.end)
        self.sim=SimulatedLive(self.parent,self.old,self.co.t)
        clock=patch('energie_ai_sim.live.time.time',side_effect=lambda:self.co.t)
        clock.start()
        self.addCleanup(clock.stop)

    def prices(self):
        self.co.s[PRICE]['attributes'].update({iso(t):6000 for t in range(self.end,self.end+86400,900)})

    async def run_update(self,controller=None):
        await update(controller or self.sim,copy.deepcopy(self.co.s),self.co.t)
        self.assertFalse(self.co.hass.services.calls)

    def test_schedule(self):
        t=epoch(14,30)
        self.assertFalse(daily.schedule({},DEFAULT,t-1))
        self.assertFalse(daily.schedule({},dict(DEFAULT,auto_doplnit=False),t))
        self.assertFalse(daily.schedule({},dict(DEFAULT,auto_doplnit_minuta=900),t))
        s=daily.schedule({},DEFAULT,t)
        self.assertEqual(s['pending'],'2026-12-07')
        self.assertEqual(daily.schedule(s,DEFAULT,self.end+60),s)
        for day,hours in [('2026-03-28',23),('2026-10-24',25)]:
            start=dt.datetime.combine(dt.date.fromisoformat(day)+dt.timedelta(days=1),dt.time(),n.TZ)
            self.assertEqual(daily.target(day)-start.timestamp(),hours*3600)

    async def test_late_prices_retry_and_restore(self):
        await self.parent.persist()
        await self.run_update()
        self.assertEqual(self.sim.data['plan'],self.old)
        self.prices()
        self.co.advance(299)
        await self.run_update()
        self.assertEqual(self.sim.data['plan'],self.old)
        self.co.advance(1)
        await self.run_update()
        self.assertEqual(self.sim.data['plan']['horizon_end'],self.end+86400,self.sim.data['adaptive_status'])
        self.assertEqual(self.sim.data['plan']['created'],self.co.t)
        self.assertEqual((await daily.load(self.sim))['schedule'],{'done':'2026-12-07'})
        new=Live(self.co,self.co.journal.folder)
        with patch.object(self.co.journal,'activation_preview',side_effect=AssertionError('unexpected preview')):
            await simulation_step(new)
        self.assertEqual(new.simulator.data['plan_id'],self.sim.data['plan_id'])
        self.assertFalse(self.co.hass.services.calls)

    async def test_live_and_sim_same_full_replan_once(self):
        self.prices()
        self.parent.data.update(copy.deepcopy(self.sim.data))
        for controller in (self.parent,self.sim):
            await self.run_update(controller)
            self.assertEqual(controller.data['plan'].get('adaptive_reason'),'daily',controller.data['adaptive_status'])
            self.assertEqual(controller.data['plan']['created'],epoch(14,30))
        self.assertEqual(self.parent.data['plan_id'],self.sim.data['plan_id'])
        self.co.advance(301)
        await self.run_update()
        with self.co.journal.storage.transaction() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM plan_runs WHERE status='accepted'").fetchone()[0],2)
        self.assertEqual(Live(self.co,self.co.journal.folder).data['mode'],'STOP')

    async def test_missing_hdo_then_midnight_restart(self):
        self.prices()
        await self.parent.persist()
        await daily.confirmed(self.sim)
        rows=self.co.s[n.HDO_SCHEDULE]['attributes']['schedule']
        last=rows.pop()
        await self.run_update()
        self.assertEqual(self.sim.data['plan'],self.old)
        self.parent.data['mode']='SIM'
        self.assertEqual((await daily.diagnostic(self.parent,None,self.co.t))['reason'],'wait_hdo')
        rows.append(last)
        self.co.advance(self.end+60-self.co.t)
        new=Live(self.co,self.co.journal.folder)
        await simulation_step(new)
        self.assertIsNotNone(new.simulator,new.status)
        self.assertEqual(new.simulator.data['plan']['horizon_end'],self.end+86400,new.simulator.data['adaptive_status'])
        self.assertEqual(new.simulator.data['plan']['created'],self.co.t)
        self.assertFalse(self.co.hass.services.calls)

    async def test_audit_failure_remains_pending(self):
        self.prices()
        with patch.object(self.co.journal,'finish_calculation',side_effect=OSError('disk')):
            with self.assertRaises(OSError):
                await self.run_update()
        self.assertEqual(self.sim.data['plan'],self.old)
        self.assertEqual((await daily.load(self.sim))['schedule']['pending'],'2026-12-07')

        status=await daily.diagnostic(self.parent,dict(mode='SIM',id='old',plan=self.old),self.co.t)
        self.assertEqual(status['reason'],'audit_error')
        self.assertIsNone(status['last_success'])

    async def test_active_transaction_and_own_plan(self):
        self.prices()
        self.sim.data.update(phase='run',snapshot={'x':1},action={'kind':'house'})
        await self.run_update()
        self.assertEqual(self.sim.data['plan'],self.old)
        self.sim.data.update(phase='idle',snapshot={},action=None)
        self.sim.data['plan']['own_plan']={'approved':True,'end':self.end}
        self.co.advance(300)
        await self.run_update()
        self.assertEqual(self.sim.data['plan']['created'],self.old['created'])
        self.assertIn('pending',(await daily.load(self.sim))['schedule'])

    async def test_revalidation_keeps_pending(self):
        self.prices()
        changed=copy.deepcopy(self.co.s)
        changed[n.SOC]['state']='60'
        with patch.object(self.sim,'raw',return_value=changed):
            await self.run_update()
        self.assertEqual(self.sim.data['plan'],self.old)
        self.assertIn('pending',(await daily.load(self.sim))['schedule'])
        self.co.advance(300)
        await self.run_update()
        self.assertIn('done',(await daily.load(self.sim))['schedule'])

    async def test_complete_day_before_clock_and_missing_quarter(self):
        self.prices()
        self.co.advance(-10)
        await self.run_update()
        self.assertEqual(self.sim.data['plan'],self.old)
        self.co.advance(10)
        attrs=self.co.s[PRICE]['attributes']
        slot=iso(self.end+900)
        del attrs[slot]
        await self.run_update()
        self.assertEqual(self.sim.data['plan'],self.old)
        self.assertEqual((await daily.load(self.sim))['schedule']['attempt'],epoch(14,30))
        attrs[slot]=-10
        attrs[iso(self.end)]=0
        self.co.advance(300)
        await self.run_update()
        self.assertEqual(self.sim.data['plan']['created'],self.co.t,self.sim.data['adaptive_status'])

    async def test_failed_sqlite_checkpoint_rolls_back_audit(self):
        self.prices()
        await daily.confirmed(self.sim)
        with self.co.journal.storage.transaction(write=True) as db:
            db.execute("""CREATE TRIGGER reject_daily BEFORE INSERT ON monitor
                WHEN NEW.key='daily_plan_sim' AND NEW.value LIKE '%"done"%'
                BEGIN SELECT RAISE(ABORT,'disk fault'); END""")
        import sqlite3
        with self.assertRaises(sqlite3.IntegrityError):
            await self.run_update()
        with self.co.journal.storage.transaction() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM plan_runs WHERE status='accepted'").fetchone()[0],0)
        new=Live(self.co,self.co.journal.folder)
        self.assertIn('pending',(await daily.load(new))['schedule'])
        self.assertEqual((await daily.load(new))['plan'],self.old)

    async def test_disabled_or_stopped_never_arms(self):
        self.prices()
        self.parent.data.update(mode='STOP',native=True)
        await self.parent.tick()
        self.assertEqual(self.parent.data['mode'],'STOP')
        self.assertFalse(self.co.hass.services.calls)
        self.sim.data['settings']=dict(DEFAULT,auto_doplnit=False)
        await self.run_update()
        self.assertEqual(self.sim.data['plan'],self.old)
        self.assertNotIn('pending',(await daily.load(self.sim)).get('schedule',{}))

    async def test_daily_status_survives_restart_and_matches_approval(self):
        self.parent.data['mode']='SIM'
        await self.run_update()
        self.parent._daily_records={}
        before=await daily.diagnostic(self.parent,None,self.co.t)
        self.assertEqual(before['reason'],'wait_prices',before)
        self.assertEqual(before['next_at'],self.co.t+300)
        self.assertIsNone(before['last_success'])
        self.prices()
        self.co.advance(300)
        await self.run_update()
        plan=copy.deepcopy(self.sim.data['plan'])
        plan['own_plan']=dict(approved=True,start=self.end,end=self.end+86400)
        saved=dict(id=self.sim.data['plan_id'],mode='SIM',plan=plan)
        after=await daily.diagnostic(self.parent,saved,self.co.t)
        self.assertEqual(after['last_success'],self.co.t)
        self.assertEqual(after['next_at'],epoch(14,30)+86400)
        self.assertNotIn('reason',after)
        self.assertEqual(after['protected_interval'],dict(start=self.end,end=self.end+86400))
        self.parent.data['mode']='STOP'
        stopped=await daily.diagnostic(self.parent,saved,self.co.t)
        self.assertNotIn('next_at',stopped)
        self.assertEqual(stopped['plan_id'],saved['id'])

    def test_next_clock_dst(self):
        for day,hour,minute in [('2026-03-29',3,0),('2026-10-25',2,30)]:
            now=dt.datetime.combine(dt.date.fromisoformat(day),dt.time(),n.TZ)
            self.assertEqual(daily.next_time({},150,now.timestamp()),now.replace(hour=hour,minute=minute).timestamp())

    async def test_report_preserves_earlier_wait_after_success(self):
        from energie_ai_sim.github_diagnostics import report
        await self.run_update()
        self.prices()
        self.co.advance(300)
        await self.run_update()
        files,partial,_=report(self.co.journal.folder,self.co.t)
        self.assertFalse(partial)
        runs=[json.loads(line) for name,part in files.items() if name.startswith('plan-runs-')
              for line in part.splitlines()]
        self.assertEqual([(r['created'],r['reason'],r['status']) for r in runs],
                         [(epoch(14,35),'daily_confirmed','accepted'),
                          (epoch(14,30),'wait_prices','rejected')])
        self.assertTrue(all(r['audit']['replay_context']['daily_due']=='2026-12-07' for r in runs))
