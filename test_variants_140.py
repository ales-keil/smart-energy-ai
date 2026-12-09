"""Manual variant generation regressions, without any HA transport."""
import copy
import tempfile
import threading
import unittest
from unittest.mock import patch
from test_live_110 import epoch
from energie_ai_sim.variant_generation import generate, generate_audited, fingerprint, count_checked
from energie_ai_sim.planning_history import read_runs
from energie_ai_sim.live import DEFAULT
from energie_ai_sim.mode_coordinator import DEFAULT as MODES

def snapshot():
    return dict(now=epoch(2),mode='SIM',inputs={},options={},settings=copy.deepcopy(DEFAULT),
                mode_config=copy.deepcopy(MODES),model={},reference={'windows':[]},
                config_revision=None,controller={})

def plan(t,power=1.,complete=True):
    return dict(created=t,horizon_end=t+3600,capacity_kwh=40,
                windows=[dict(start=t,end=t+1800,mode='sell',power=power,end_soc=70),
                         dict(start=t+1800,end=t+3600,mode='hold',power=0,end_soc=70)],
                economics=dict(ok=True,net=10),
                economic_projection=dict(complete=complete,total_value_kc=20,
                    house_avoided_kc=5,closing_usable_dc_kwh=20,
                    battery_throughput_dc_kwh=4,sale_blocks=1,sale_setpoints=1),
                reason='syntetická varianta')

class Variants(unittest.TestCase):
    def test_counts_and_immutable_snapshot(self):
        for count in (1,2,5,10):
            snap=snapshot();old=copy.deepcopy(snap);calls=[]
            def solver(raw,t,opts,cfg,settings,model,**kwargs):
                calls.append(kwargs)
                raw['modified']=True;settings['prodej_kw']=99
                return plan(t,1+len(calls)*.1),70
            with patch('energie_ai_sim.variant_generation.candidate',side_effect=solver):
                result,rows=generate(snap,count)
            self.assertEqual(snap,old)
            self.assertEqual(result['count'],count)
            self.assertEqual(len({x['fingerprint'] for x in result['candidates']}),count)
            self.assertEqual(result['recommended_id'],result['candidates'][0]['id'])
            self.assertEqual(len(calls),count)
            self.assertTrue(all(x['deadline']==calls[0]['deadline'] for x in calls))
    def test_duplicates_and_reference_not_counted(self):
        snap=snapshot();p=plan(snap['now']);snap['reference']=p
        with patch('energie_ai_sim.variant_generation.candidate',return_value=(p,70)):
            result,rows=generate(snap,10)
        self.assertEqual(result['count'],1)
        self.assertFalse(result['complete'])
        self.assertTrue(any(x['status']=='duplicate' for x in rows))
        self.assertEqual(result['reference'],p)
        altered=dict(p,reason='jiný název')
        self.assertEqual(fingerprint(p),fingerprint(altered))
    def test_invalid_and_incomplete(self):
        snap=snapshot();p=plan(snap['now'],complete=False)
        with patch('energie_ai_sim.variant_generation.candidate',return_value=(p,70)) as solver:
            result,_=generate(snap,5)
        self.assertEqual(result['count'],1)
        self.assertGreater(solver.call_count,1)
        self.assertTrue(result['economics_incomplete'])
        self.assertIsNone(result['candidates'][0]['metrics']['total_value_kc'])
        with patch('energie_ai_sim.variant_generation.candidate',return_value=(dict(p,analysis_only=True),70)):
            result,_=generate(snap,5)
        self.assertEqual(result['status'],'rejected')
        for bad in (0,11,True,1.5,'5'):
            with self.assertRaises(ValueError):count_checked(bad)
    def test_incomplete_distinct_plans_not_ranked(self):
        snap=snapshot();calls=[]
        def solver(raw,t,opts,cfg,settings,model,**kwargs):
            calls.append(kwargs)
            return plan(t,1+len(calls)*.1,complete=False),70
        with patch('energie_ai_sim.variant_generation.candidate',side_effect=solver):
            result,rows=generate(snap,5)
        self.assertEqual(result['count'],5)
        self.assertTrue(result['economics_incomplete'])
        self.assertTrue(all(x['metrics']['total_value_kc'] is None for x in result['candidates']))
        self.assertEqual(len({x['fingerprint'] for x in result['candidates']}),5)
        self.assertTrue(any(x.get('charge_strategy') for x in calls))
        self.assertTrue(all(x['settings_evidence']['changes_global_settings'] is False for x in result['candidates']))
    def test_timeout_cancel_and_hard_limits(self):
        snap=snapshot();p=plan(snap['now']);event=threading.Event()
        with patch('energie_ai_sim.variant_generation.candidate',side_effect=[(p,70),TimeoutError()]):
            result,rows=generate(snap,5)
        self.assertEqual(result['count'],1)
        self.assertEqual(rows[-1]['status'],'incomplete')
        def solver(*args,**kwargs):
            event.set();return p,70
        with patch('energie_ai_sim.variant_generation.candidate',side_effect=solver):
            result,_=generate(snap,5,cancel=event)
        self.assertEqual(result['status'],'cancelled')
        self.assertFalse(result['candidates'])
        with patch('energie_ai_sim.variant_generation.candidate',return_value=(plan(snap['now'],4.61),70)):
            result,_=generate(snap,1)
        self.assertEqual(result['status'],'rejected')
    def test_real_solver_single(self):
        from test_shared_controller_132 import setup_frame
        raw,t,opts,cfg=setup_frame('battery_ai')
        snap=dict(snapshot(),now=t,inputs=raw,options=opts,mode_config=cfg)
        result,_=generate(snap,1)
        self.assertEqual(result['count'],1,result['reason'])
        self.assertEqual(result['candidates'][0]['plan']['created'],t)

class Audit(unittest.TestCase):
    def test_batch_and_regeneration_without_adoption(self):
        from energie_ai_sim.journal import Journal
        from energie_ai_sim.storage_runtime import activate
        with tempfile.TemporaryDirectory() as d:
            j=Journal(d,{'paired':False})
            settings,cfg,revision=activate(j,DEFAULT,MODES)
            snap=dict(snapshot(),settings=settings,mode_config=cfg,options=j.options,config_revision=j.config_revision)
            old=copy.deepcopy(j.plan);p=plan(snap['now']);q=plan(snap['now'],1.2)
            with patch('energie_ai_sim.variant_generation.candidate',side_effect=[(p,70),(q,70)]):
                result=generate_audited(j,snap,2,'first',threading.Event())
            with patch('energie_ai_sim.variant_generation.candidate',return_value=(p,70)):
                again=generate_audited(j,snap,1,'second',threading.Event(),result['run_id'])
            self.assertEqual(j.plan,old)
            self.assertNotEqual(result['run_id'],again['run_id'])
            with j.storage.transaction() as db:
                records=list(read_runs(db))
            self.assertEqual(len(records),4)
            batch=next(x for x in records if x['run_id']==result['run_id'])
            self.assertFalse(batch['adopted'])
            self.assertEqual(batch['stored_variants'][1]['plan'],q)
            self.assertEqual(batch['stored_result']['recommended_id'],result['recommended_id'])
            self.assertTrue(j.storage.check(full=True))
