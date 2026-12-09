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
