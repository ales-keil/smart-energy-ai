"""Manual selection safety: exact plan, stale inputs, no device writes."""
import asyncio
import copy
import tempfile
import threading
import unittest
from unittest.mock import patch,AsyncMock
from test_live_110 import FakeCo
from test_shared_controller_132 import setup_frame
from energie_ai_sim.live import Live,DEFAULT,n
from energie_ai_sim.storage_runtime import activate,store_model
from energie_ai_sim.variant_generation import generate_audited
from energie_ai_sim.variant_selection import save,controller_state
from energie_ai_sim.planning_history import read_runs

class Selection(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        raw,t,opts,cfg=setup_frame('battery_ai')
        self.co=FakeCo(self.tmp.name,t);self.co.s=raw;self.co.closed=False
        self.co.journal.options=opts
        settings,cfg,_=activate(self.co.journal,DEFAULT,cfg)
        self.live=self.co.live=Live(self.co,self.co.journal.folder)
        self.live.data.update(settings=settings,mode_config=cfg)
        clock=patch('energie_ai_sim.live.time.time',side_effect=lambda:self.co.t)
        clock.start();self.addCleanup(clock.stop)
    def batch(self):
        l=self.live;mode=l.data['mode'];controller=l.simulator if mode=='SIM' else l
        data=controller.data if controller is not None else {}
        snapshot=dict(now=self.co.t,mode=mode,inputs=self.co.collect(True),
                      options=copy.deepcopy(self.co.journal.options),settings=l.settings(),mode_config=l.mode_config(),
                      config_revision=self.co.journal.config_revision,reference=data.get('plan') or {},controller=controller_state(controller))
        r=generate_audited(self.co.journal,snapshot,1,'test',threading.Event())
        self.assertEqual(r['count'],1,r['reason'])
        self.plan=r['candidates'][0]['plan']
        body=dict(mode=mode,run_id=r['run_id'],snapshot_id=r['snapshot_id'],candidate_id=r['candidates'][0]['id'])
        self.co.variant_batch=dict(run_id=r['run_id'],snapshot_id=r['snapshot_id'],mode=mode,generation=l.generation)
        return body
    async def test_exact_sim_and_concurrent_retry(self):
        body=self.batch()
        with patch('energie_ai_sim.variant_generation.candidate',side_effect=AssertionError('no replan')):
            a,b=await asyncio.gather(save(self.co,body),save(self.co,body))
        self.assertTrue(a['accepted'] and b['accepted'])
        self.assertEqual(sum(x['applied_now'] for x in (a,b)),1)
        self.assertEqual(self.live.simulator.data['plan'],self.plan)
        self.assertEqual(self.live.data['mode'],'SIM')
        self.assertFalse(self.co.hass.services.calls)
        with self.co.journal.storage.transaction() as db:
            rows=[r for r in read_runs(db) if r.get('trigger')=='variant_selection']
        self.assertEqual(len(rows),1);self.assertTrue(rows[0]['adopted'])
        self.assertEqual(rows[0]['stored_result']['plan'],self.plan)
        f=rows[0]['stored_result']['preference_feedback']
        self.assertEqual(f['selected_id'],body['candidate_id'])
        from energie_ai_sim.planning_history import replay
        from energie_ai_sim.preference_runtime import status
        self.assertEqual(replay(rows[0]),self.plan)
        self.assertEqual(status(self.co.journal,self.live.settings(),self.live.mode_config(),self.co.t,True)['history'][0]['selected_id'],body['candidate_id'])
        self.assertFalse(f['informative'])
        from energie_ai_sim.preference_runtime import load
        with self.co.journal.storage.transaction() as db:self.assertEqual(load(db)['total'],1)
    async def test_stale_soc_model_and_token(self):
        body=self.batch()
        self.co.s[n.SOC]['state']='90'
        with self.assertRaises(ValueError):await save(self.co,body)
        self.assertIsNone(self.live.simulator)
        self.co.s[n.SOC]['state']='40'
        body=self.batch()
        store_model(self.co.journal.storage,{'capacity_estimates':[30,30,30]})
        with self.assertRaises(ValueError):await save(self.co,body)
        self.assertIsNone(self.live.simulator)
        self.assertFalse(self.co.hass.services.calls)
    async def test_routine_learning_does_not_invalidate_exact_candidate(self):
        body=self.batch()
        model,_=self.co.journal.model()
        model.update(updated=self.co.t,capacity_sample={'time':self.co.t},load={'2':{'n':2,'kw':0.7}})
        store_model(self.co.journal.storage,model)
        self.co.advance(120)
        result=await save(self.co,body)
        self.assertTrue(result['accepted'])
        self.assertEqual(self.live.simulator.data['plan'],self.plan)
        self.assertFalse(self.co.hass.services.calls)

    async def test_unavailable_model_rejected_not_confused_with_learning(self):
        body=self.batch()
        with patch.object(self.co.journal,'model',return_value=({},'Vlastní model nedostupný – bez přepsání')):
            with self.assertRaisesRegex(ValueError,'model není dostupný'):
                await save(self.co,body)
        self.assertIsNone(self.live.simulator)
        self.assertFalse(self.co.hass.services.calls)

    async def test_normal_fresh_reports_allow_selection(self):
        body=self.batch()
        self.co.advance(30)
        r=await save(self.co,body)
        self.assertTrue(r['accepted'])
        self.assertEqual(self.live.simulator.data['plan'],self.plan)
        self.assertFalse(self.co.hass.services.calls)
    async def test_preference_changed_after_generation_rejected(self):
        from energie_ai_sim.charge_preference import configure
        body=self.batch()
        configure(self.co.journal,self.live.mode_config(),dict(action='set',expected=0,start_ts=self.co.t+900,end_ts=self.co.t+1800),self.co.t,'SIM')
        with self.assertRaisesRegex(ValueError,'preference nabíjení'):await save(self.co,body)
        self.assertIsNone(self.live.simulator)
        self.assertFalse(self.co.hass.services.calls)
    async def test_stop_and_forged_ids(self):
        body=self.batch()
        with self.assertRaises(ValueError):await save(self.co,dict(body,candidate_id='forged'))
        await self.live.command({'command':'stop'})
        with self.assertRaises(ValueError):await save(self.co,body)
        self.assertEqual(self.live.data['mode'],'STOP')
        self.assertFalse(self.co.hass.services.calls)
    async def test_live_exact_and_active_transaction(self):
        await self.live.command({'command':'preview'})
        await self.live.command({'command':'arm','id':self.live.preview['id'],'confirm':'OSTRY PROVOZ','ack_exclusive':True,'ack_sale_risk':True})
        body=self.batch()
        old=copy.deepcopy(self.live.data['plan'])
        self.live.data['phase']='prepare'
        with self.assertRaises(ValueError):await save(self.co,body)
        self.assertEqual(self.live.data['plan'],old)
        self.live.data['phase']='idle'
        r=await save(self.co,body)
        self.assertTrue(r['applied_now'])
        self.assertEqual(self.live.data['plan'],self.plan)
        self.assertFalse(self.co.hass.services.calls)
    async def test_audit_failure_rolls_back(self):
        body=self.batch()
        with patch('energie_ai_sim.variant_selection.finish',side_effect=OSError('disk')):
            with self.assertRaises(OSError):await save(self.co,body)
        self.assertIsNone(self.live.simulator)
        self.assertFalse(self.co.hass.services.calls)

    async def test_restart_does_not_reactivate_selection(self):
        await self.live.persist()
        body=self.batch()
        first=await save(self.co,body)
        self.assertTrue(first['applied_now'])
        self.co.live=Live(self.co,self.co.journal.folder)
        self.co.variant_batch=None
        again=await save(self.co,body)
        self.assertTrue(again['already_saved'])
        self.assertFalse(again['applied_now'])
        self.assertIsNone(self.co.live.simulator)
        self.assertEqual(self.co.live.data['mode'],'SIM')
        self.assertFalse(self.co.hass.services.calls)

    async def test_transaction_completed_between_generation_and_save(self):
        await self.live.command({'command':'preview'})
        await self.live.command({'command':'arm','id':self.live.preview['id'],'confirm':'OSTRY PROVOZ','ack_exclusive':True,'ack_sale_risk':True})
        body=self.batch()
        old=copy.deepcopy(self.live.data['plan'])
        self.live.data['done'].append('other-window:finished')
        with self.assertRaisesRegex(ValueError,'transakce'):
            await save(self.co,body)
        self.assertEqual(self.live.data['plan'],old)
        self.assertFalse(self.co.hass.services.calls)

    async def test_own_requires_explicit_confirmation_and_preserves_exact_windows(self):
        l=self.live;now=self.co.t
        snapshot=dict(now=now,mode='SIM',inputs=self.co.collect(True),options=copy.deepcopy(self.co.journal.options),settings=l.settings(),mode_config=l.mode_config(),config_revision=self.co.journal.config_revision,reference={},controller=controller_state(None),variant_days=[0],variant_method='own',own_blocks=[dict(start=int(now),end=int(now+1800),mode='charge')])
        r=generate_audited(self.co.journal,snapshot,1,'own',threading.Event())
        self.assertEqual(r['count'],1,r['reason'])
        body=dict(mode='SIM',run_id=r['run_id'],snapshot_id=r['snapshot_id'],candidate_id=r['candidates'][0]['id'])
        self.co.variant_batch=dict(run_id=r['run_id'],snapshot_id=r['snapshot_id'],mode='SIM',generation=l.generation)
        with self.assertRaisesRegex(ValueError,'výslovné potvrzení'):await save(self.co,body)
        self.assertIsNone(l.simulator)
        with self.assertRaises(ValueError):await save(self.co,dict(body,confirm_own=True,candidate_id='forged'))
        result=await save(self.co,dict(body,confirm_own=True))
        self.assertTrue(result['accepted'])
        approved=l.simulator.data['plan']
        self.assertTrue(approved['own_plan']['approved'])
        self.assertEqual(approved['windows'],r['candidates'][0]['plan']['windows'])
        self.assertFalse(self.co.hass.services.calls)
        with self.co.journal.storage.transaction() as db:
            record=next(read_runs(db,r['run_id']))
        self.assertEqual(record['own_blocks'],snapshot['own_blocks'])

    async def test_own_live_selection_stop_and_restart(self):
        await self.live.command({'command':'preview'})
        await self.live.command({'command':'arm','id':self.live.preview['id'],'confirm':'OSTRY PROVOZ','ack_exclusive':True,'ack_sale_risk':True})
        l=self.live;now=self.co.t
        snapshot=dict(now=now,mode='LIVE',inputs=self.co.collect(True),options=copy.deepcopy(self.co.journal.options),settings=l.settings(),mode_config=l.mode_config(),config_revision=self.co.journal.config_revision,reference=copy.deepcopy(l.data['plan']),controller=controller_state(l),variant_days=[0],variant_method='own',own_blocks=[dict(start=int(now),end=int(now+1800),mode='charge')])
        r=generate_audited(self.co.journal,snapshot,1,'own-live',threading.Event())
        self.assertEqual(r['count'],1,r['reason'])
        body=dict(mode='LIVE',run_id=r['run_id'],snapshot_id=r['snapshot_id'],candidate_id=r['candidates'][0]['id'],confirm_own=True)
        self.co.variant_batch=dict(run_id=r['run_id'],snapshot_id=r['snapshot_id'],mode='LIVE',generation=l.generation)
        self.assertTrue((await save(self.co,body))['accepted'])
        approved=copy.deepcopy(l.data['plan'])
        self.assertEqual(approved['windows'],r['candidates'][0]['plan']['windows'])
        self.assertTrue(approved['own_plan']['approved'])
        self.assertFalse(self.co.hass.services.calls)
        restarted=Live(self.co,self.co.journal.folder)
        self.assertEqual(restarted.data['mode'],'STOP')
        self.assertEqual(restarted.data['plan'],approved)
        await l.command({'command':'stop'})
        self.assertEqual(l.data['mode'],'STOP')
        self.assertFalse(self.co.hass.services.calls)
