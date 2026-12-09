"""Choice feedback is atomic with accepted selection and not physical learning."""
import copy
import tempfile
import unittest
from unittest.mock import patch
from energie_ai_sim.engine.user_preferences import vote,summarize
from energie_ai_sim.preference_runtime import empty,feedback,load,KEY
from energie_ai_sim.monitoring import put
from energie_ai_sim.journal import Journal
from energie_ai_sim.storage_runtime import activate
from energie_ai_sim.live import DEFAULT
from energie_ai_sim.mode_coordinator import DEFAULT as MODES
from test_live_110 import epoch

def metrics(value,through,blocks,reserve=10):
    return dict(complete=True,total_value_kc=value,battery_throughput_dc_kwh=through,sale_blocks=blocks,closing_usable_dc_kwh=reserve)

def record(t,ident='r',single=False):
    a=dict(id='a',status='candidate',metrics=metrics(20,10,2))
    b=dict(id='b',status='candidate',metrics=metrics(19,5,2))
    return dict(now=t,mode='SIM',settings=DEFAULT,options={},mode_config=MODES,
                revision_id=1,stored_result={'recommended_id':'a'},stored_variants=[a] if single else [a,b])

class Preference(unittest.TestCase):
    def test_vote_requires_tradeoff_and_complete(self):
        a,b=metrics(20,10,2),metrics(19,5,2)
        self.assertEqual(vote(b,[a]),{'throughput':1.})
        self.assertEqual(vote(a,[b]),{'value':1.})
        self.assertEqual(vote(a,[metrics(19,11,3)]),{})
        self.assertEqual(vote(a,[]),{})
        self.assertEqual(vote(a,[dict(b,complete=False)]),{})
    def test_feedback_and_disabled_reset_and_rollback(self):
        with tempfile.TemporaryDirectory() as d:
            j=Journal(d,{'paired':False})
            activate(j,DEFAULT,MODES)
            physical=copy.deepcopy(j.model()[0])
            at=epoch(2)
            with j.storage.transaction(write=True) as db:
                r=record(at)
                result=dict(run_id='r',snapshot_id='s',candidate_id='b')
                f=feedback(db,r,result,'šetřit baterii',at)
                self.assertTrue(f['informative'])
                self.assertFalse(f['physical_confirmed'])
                self.assertIsNone(f['actual_result'])
                self.assertEqual(f['selected_id'],'b')
                self.assertEqual(len(f['offered']),2)
                self.assertFalse(feedback(db,r,dict(result,run_id='r2'),'',at+1)['informative'])
                self.assertFalse(feedback(db,record(at+900,single=True),dict(result,run_id='r3',candidate_id='a'),'',at+900)['informative'])
                s=load(db);s['enabled']=False;put(db,KEY,s)
                self.assertFalse(feedback(db,record(at+1800),dict(result,run_id='r4'),'',at+1800)['informative'])
                self.assertEqual(len(load(db)['samples']),1)
            with self.assertRaises(RuntimeError):
                with j.storage.transaction(write=True) as db:
                    feedback(db,r,dict(result,run_id='r5'),'',at)
                    raise RuntimeError('rollback')
            with j.storage.transaction() as db:
                self.assertEqual(load(db)['total'],4)
            self.assertEqual(j.model()[0],physical)
    def test_repeated_independent_and_conflicting_evidence(self):
        s=empty();t=epoch(2)
        for i in range(5):
            s['samples'].append(dict(context='ctx',at=t+i*86400,day=str(i),votes={'throughput':1.}))
        self.assertEqual(summarize(s,'ctx',t+4*86400)['learned'],'throughput')
        self.assertIsNone(summarize(s,'different',t+4*86400)['learned'])
        self.assertIsNone(summarize(s,'ctx',t+100*86400)['learned'])
        for i in range(5,9):
            s['samples'].append(dict(context='ctx',at=t+i*86400,day=str(i),votes={'value':1.}))
        self.assertIsNone(summarize(s,'ctx',t+8*86400)['learned'])

class PreferenceApplication(unittest.TestCase):
    def make_plan(self,through,blocks,value=20,reserve=10):
        return dict(windows=[dict(start=0,end=1800,mode='sell',power=2)],horizon_end=3600,
                    economic_projection=dict(metrics(value,through,blocks,reserve),house_avoided_kc=4,sale_setpoints=blocks),
                    economics=dict(ok=True,net=value))
    def test_holdout_and_hard_guards(self):
        from energie_ai_sim.engine.user_preferences import KEY,select
        from energie_ai_sim.engine import energy_preferences as pref
        base=('původní',self.make_plan(10,2))
        alt=('šetrnější',self.make_plan(4,2))
        settings={pref.SALE:{'state':pref.AI}}
        s=empty();t=epoch(2)
        for i in range(5):s['samples'].append(dict(context='ctx',at=t+i*86400,day=str(i),votes={'throughput':1.}))
        evidence=dict(summarize(s,'ctx',t+5*86400),enabled=True)
        learned={KEY:evidence}
        picked,info=select(base,[base,alt],learned,settings,True,True)
        self.assertEqual(picked,alt);self.assertTrue(info['applied'])
        for bad in (self.make_plan(4,2,19),self.make_plan(4,2,20,9),dict(alt[1],analysis_only=True),dict(alt[1],economics={'ok':False,'net':20}),dict(alt[1],windows=[dict(start=0,end=1800,mode='sell',power=4.61)])):
            self.assertEqual(select(base,[base,('bad',bad)],learned,settings,True,True)[0],base)
        self.assertEqual(select(base,[base,alt],learned,{pref.SALE:{'state':pref.PEAK}},True,True)[0],base)
        self.assertEqual(select(base,[base,alt],learned,settings,True,False)[0],base)
        self.assertEqual(select(base,[base,alt],{KEY:dict(evidence,enabled=False)},settings,True,True)[0],base)
        for key,value in [('input_select.nt_baterie_ai_autonomy','LOW'),('input_select.nt_baterie_battery_saving','HIGH')]:
            self.assertEqual(select(base,[base,alt],learned,dict(settings,**{key:{'state':value}}),True,True)[0],base)
    def test_reset_preserves_physical_and_audit(self):
        from energie_ai_sim.preference_runtime import configure,status,attach,planning_evidence
        from energie_ai_sim.planning_history import read_runs
        with tempfile.TemporaryDirectory() as d:
            j=Journal(d,{'paired':False})
            settings,cfg,_=activate(j,DEFAULT,MODES)
            physical=copy.deepcopy(j.model()[0])
            at=epoch(2)
            with j.storage.transaction(write=True) as db:
                r=record(at);r.update(settings=settings,options=j.options,mode_config=cfg)
                feedback(db,r,dict(run_id='r',snapshot_id='s',candidate_id='b'),'',at)
                evidence=planning_evidence(db,settings,j.options,cfg,at)
                self.assertEqual(evidence['samples'],1)
                self.assertNotEqual(attach(physical,evidence),physical)
            first=status(j,settings,cfg,at)
            out=configure(j,settings,cfg,dict(action='enabled',enabled=False,expected=first['revision']),at,'SIM')
            self.assertFalse(out['enabled'])
            with self.assertRaises(ValueError):configure(j,settings,cfg,dict(action='reset',confirm='reset_preferences',expected=first['revision']),at,'SIM')
            out=configure(j,settings,cfg,dict(action='reset',confirm='reset_preferences',expected=out['revision']),at,'SIM')
            self.assertEqual(out['samples'],0);self.assertEqual(out['total'],1)
            self.assertEqual(j.model()[0],physical)
            with j.storage.transaction() as db:self.assertEqual(len([r for r in read_runs(db) if r.get('trigger')=='preference_config']),2)

    def test_context_override_and_real_planner_replay(self):
        import threading
        from test_shared_controller_132 import setup_frame
        from energie_ai_sim.preference_runtime import context,attach
        from energie_ai_sim.engine import energy_preferences as pref
        from energie_ai_sim.engine.user_preferences import KEY as PLAN_KEY
        from energie_ai_sim.storage_runtime import store_model
        from energie_ai_sim.planning_history import read_runs,replay
        from energie_ai_sim.variant_generation import generate_audited,fingerprint
        raw,t,opts,cfg=setup_frame('battery_ai')
        with tempfile.TemporaryDirectory() as d:
            j=Journal(d,opts)
            settings,cfg,_=activate(j,dict(DEFAULT,strategie_prodeje=pref.AI),cfg)
            base_context=context(settings,j.options,cfg)
            self.assertEqual(base_context,context(dict(settings,strategie_prodeje=pref.PEAK,ai_autonomy='LOW',battery_saving='HIGH'),j.options,cfg))
            self.assertNotEqual(base_context,context(dict(settings,kapacita=settings['kapacita']+1),j.options,cfg))
            physical={'test_evidence':1}
            model_id=store_model(j.storage,physical)
            with j.storage.transaction(write=True) as db:
                for i in range(5):
                    at=t-(5-i)*86400
                    r=record(at);r.update(settings=settings,options=j.options,mode_config=cfg)
                    feedback(db,r,dict(run_id='training-'+str(i),snapshot_id='s',candidate_id='b'),'',at)
            augmented,_=j.planning_model(settings,cfg,t)
            self.assertEqual(augmented[PLAN_KEY]['learned'],'throughput')
            j.record_calculation(dict(calculation_id='model-reference-test',now=t,mode='SIM',trigger='test',model=augmented,status='completed'))
            with j.storage.transaction() as db:
                stored=next(read_runs(db,'model-reference-test'))
                self.assertEqual(stored['model_id'],model_id)
                self.assertEqual(stored['model'],augmented)
            snap=dict(now=t,mode='SIM',inputs=raw,options=j.options,settings=settings,mode_config=cfg,
                      config_revision=j.config_revision,reference={},controller={})
            batch=generate_audited(j,snap,1,'real-replay',threading.Event())
            self.assertEqual(batch['count'],1,batch['reason'])
            p=batch['candidates'][0]['plan']
            self.assertEqual(p['user_preference']['learned'],'throughput')
            with j.storage.transaction() as db:stored=next(read_runs(db,batch['run_id']))
            self.assertEqual(stored['model_id'],model_id)
            self.assertEqual(fingerprint(replay(stored)),fingerprint(p))
            self.assertEqual(j.model()[0],physical)
