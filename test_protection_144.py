"""Approved own days and daily maintenance with offline controller fixtures."""
import copy
import threading
import unittest
import test_daily_144 as base
from test_live_110 import epoch
from test_own_runtime_143 import approved,block
from energie_ai_sim.variant_selection import save,controller_state
from energie_ai_sim.variant_generation import generate_audited
from energie_ai_sim.adaptive_runtime import propose
from energie_ai_sim.planning_runtime import candidate
from energie_ai_sim import daily_plan,variant_scope
from energie_ai_sim.live import Live,DEFAULT,n
from energie_ai_sim.simulation_runtime import simulation_step


class Protection(unittest.IsolatedAsyncioTestCase):
    setUp=base.Daily.setUp
    prices=base.Daily.prices
    run_update=base.Daily.run_update

    def args(self):
        return self.co.s,self.co.t,self.co.journal.options,self.parent.mode_config()

    async def test_saved_pause_restart(self):
        l=self.co.live=self.parent
        self.co.closed=False
        await l.persist()
        self.co.s[base.PRICE]['attributes'].update({base.iso(t):9000 for t in range(int(epoch(21)),int(epoch(22)),900)})
        blocks=[block(epoch(17),epoch(18)),block(epoch(21),epoch(21,30),"sell")]
        snapshot=dict(now=self.co.t,mode='SIM',inputs=self.co.collect(True),options=self.co.journal.options,
                      settings=l.settings(),mode_config=l.mode_config(),config_revision=self.co.journal.config_revision,
                      reference={},controller=controller_state(None),variant_days=[0],variant_method='own',own_blocks=blocks)
        r=generate_audited(self.co.journal,snapshot,1,'own',threading.Event())
        self.assertEqual(r['count'],1,r['reason'])
        self.co.variant_batch=dict(run_id=r['run_id'],snapshot_id=r['snapshot_id'],mode='SIM',generation=l.generation)
        body=dict(mode='SIM',run_id=r['run_id'],snapshot_id=r['snapshot_id'],candidate_id=r['candidates'][0]['id'],confirm_own=True)
        self.assertTrue((await save(self.co,body))['accepted'])
        sim=l.simulator
        old=copy.deepcopy(sim.data['plan'])
        self.prices()
        await self.run_update(sim)
        q=sim.data['plan']
        self.assertEqual(q['horizon_end'],self.end+86400,sim.data['adaptive_status'])
        self.assertEqual(old['own_plan'],q['own_plan'])
        self.assertEqual(old['windows'],[w for w in q['windows'] if w['end']<=self.end])
        self.assertEqual(next(w['mode'] for w in q['windows'] if w['start']<=epoch(20)<w['end']),'hold')
        self.assertTrue(all(w.get('conditional') for w in q['windows'] if w['start']>=self.end))
        new=Live(self.co,self.co.journal.folder)
        await simulation_step(new)
        self.assertEqual(new.simulator.data['plan'],q)
        self.assertFalse(self.co.hass.services.calls)

    async def test_tomorrow_protected(self):
        self.prices()
        today,_=candidate(*self.args(),DEFAULT,{},variant_days=[0])
        old=approved(*self.args(),[],[1],reference=today)
        self.sim.data['plan']=copy.deepcopy(old)
        await self.run_update()
        q=self.sim.data['plan']
        self.assertEqual(q.get('adaptive_reason'),'daily',self.sim.data['adaptive_status'])
        self.assertEqual(old['own_plan'],q['own_plan'])
        self.assertEqual([w for w in old['windows'] if w['start']>=self.end],[w for w in q['windows'] if w['start']>=self.end])

    async def test_both_protected(self):
        self.prices()
        old=approved(*self.args(),[],[0,1])
        self.sim.data['plan']=copy.deepcopy(old)
        await self.run_update()
        self.assertEqual(self.sim.data['plan'],old)

    async def test_conflict_and_active_transaction(self):
        self.prices()
        old=approved(*self.args(),[],[0])
        self.sim.data.update(plan=copy.deepcopy(old),phase='run',snapshot={'x':1},action={'kind':'charge'})
        await self.run_update()
        self.assertEqual(self.sim.data['plan'],old)
        self.assertEqual(self.sim.data['action'],{'kind':'charge'})
        self.sim.data.update(phase='idle',snapshot={},action=None)
        old['windows'][0]['mode']='sell'
        self.sim.data['plan']=copy.deepcopy(old)
        self.co.advance(300)
        await self.run_update()
        self.assertEqual(self.sim.data['plan'],old)
        self.assertIn('pending',(await daily_plan.load(self.sim))['schedule'])

    def test_midnight_conditional_with_extension_disabled(self):
        self.prices()
        today,_=candidate(*self.args(),DEFAULT,{},variant_days=[0])
        ai,_=candidate(*self.args(),DEFAULT,{},variant_days=[1],variant_reference=today)
        own=approved(*self.args(),[],[1],reference=today)
        self.co.advance(self.end-self.co.t)
        settings=dict(DEFAULT,auto_doplnit=False)
        self.co.s[n.SOC]['state']='55'
        q,why=propose(*self.args(),settings,own,{}, {},None,'idle')
        self.assertIsNone(q)
        self.assertIn('Vlastní plán',why)
        q,why=propose(*self.args(),settings,ai,{}, {},None,'idle')
        self.assertIsNotNone(q,why)
        self.assertEqual(q['horizon_end'],ai['horizon_end'])
        self.assertFalse(q['windows'][0].get('conditional'))
        self.assertNotIn('own_plan',q)

    def test_rollover_preserves_absolute_approval(self):
        self.prices()
        today,_=candidate(*self.args(),DEFAULT,{},variant_days=[0])
        own=approved(*self.args(),[],[1],reference=today)
        scope=variant_scope.context(self.end+60,[1],own)
        self.assertEqual(scope['protected'],own['own_plan'])
        self.assertEqual(scope['retained'],own['windows'])

    def test_selecting_ai_on_free_day_keeps_intents(self):
        self.prices()
        own=approved(*self.args(),[block(epoch(17),epoch(18))])
        plan,_=candidate(*self.args(),DEFAULT,{},variant_days=[1],variant_reference=own)
        self.assertEqual(plan['own_plan'],own['own_plan'])
        self.assertEqual(plan['windows'][:len(own['windows'])],own['windows'])
        self.assertTrue(plan['own_plan']['charge_intents'])
        self.assertIsNot(plan['own_plan'],own['own_plan'])
