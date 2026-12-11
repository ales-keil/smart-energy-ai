"""FIX-141-02/06: actual horizon, immutable reference and search methods."""
import copy
import datetime as dt
import unittest
from unittest.mock import patch
from test_variants_140 import snapshot,plan
from energie_ai_sim.variant_generation import generate,searches
from energie_ai_sim.variant_scope import checked,bounds,context,validate_retained
from energie_ai_sim.planning_runtime import candidate
from energie_ai_sim.planning_history import TZ

class Scope141(unittest.TestCase):
    def test_strict_scope_and_dst(self):
        for bad in ([],[0,0],[2],[True],'both'):
            with self.assertRaises(ValueError):checked(bad,'ai')
        with self.assertRaises(ValueError):checked([0],'fake')
        self.assertEqual(checked([1,0],'combinations'),([0,1],'combinations'))
        now=dt.datetime(2026,10,24,12,tzinfo=TZ).timestamp()
        start,end,mid=bounds(now,[1])
        self.assertEqual(start,mid)
        self.assertEqual(end-start,25*3600)
    def test_methods_and_counts(self):
        for method in ('ai','combinations'):
            for count in (1,2,5,10):
                snap=dict(snapshot(),variant_days=[0,1],variant_method=method);original=copy.deepcopy(snap);calls=[]
                def solve(raw,t,opts,cfg,settings,model,**kw):
                    calls.append(kw);return plan(t,1+len(calls)*.1),70
                with patch('energie_ai_sim.variant_generation.candidate',side_effect=solve):
                    result,_=generate(snap,count)
                self.assertEqual(result['count'],count)
                self.assertEqual(snap,original)
                self.assertEqual(result['variant_method'],method)
                self.assertTrue(all(x['variant_days']==[0,1] for x in calls))
                if count>1:self.assertEqual(any(x.get('charge_strategy') for x in calls),method=='combinations')
        self.assertGreater(len(list(searches('combinations'))),19)
    def test_continue_after_first_rejected_and_keep_guard(self):
        snap=dict(snapshot(),variant_days=[0,1],variant_method='combinations')
        p=plan(snap['now'])
        with patch('energie_ai_sim.variant_generation.candidate',side_effect=[ValueError('first rejected'),(p,70)]):
            result,rows=generate(snap,1)
        self.assertEqual(result['count'],1)
        self.assertTrue(result['candidates'][0]['recommended'])
        self.assertEqual(rows[0]['status'],'rejected')
    def test_actual_today_and_tomorrow_solver(self):
        from test_shared_controller_132 import setup_frame
        from energie_ai_sim.live import DEFAULT,PRICE
        raw,t,opts,cfg=setup_frame('battery_ai')
        before=copy.deepcopy(raw)
        today,_=candidate(raw,t,opts,cfg,DEFAULT,{},variant_days=[0],variant_reference={})
        _,mid,_=bounds(t,[0])
        self.assertEqual(today['horizon_end'],mid)
        self.assertEqual(today['windows'][0]['start'],t)
        validate_retained(today,t,{},[0])
        self.assertEqual(raw,before)
        raw[PRICE]['attributes'].update({dt.datetime.fromtimestamp(q,TZ).isoformat():6000 for q in range(int(mid),int(mid+86400),900)})
        tomorrow,_=candidate(raw,t,opts,cfg,DEFAULT,{},variant_days=[1],variant_reference=today)
        self.assertEqual(tomorrow['windows'][:len(today['windows'])],today['windows'])
        self.assertEqual(tomorrow['variant_scope']['opening_soc'],today['windows'][-1]['end_soc'])
        self.assertEqual(tomorrow['horizon_end'],bounds(t,[1])[1])
        validate_retained(tomorrow,t,today,[1])
        bad=copy.deepcopy(tomorrow);bad['windows'][0]['power']+=1
        with self.assertRaises(ValueError):validate_retained(bad,t,today,[1])
        both,_=candidate(raw,t,opts,cfg,DEFAULT,{},variant_days=[0,1],variant_reference={})
        self.assertEqual(both['horizon_end'],bounds(t,[1])[1])
        self.assertTrue(any(w['end']==mid for w in both['windows']))
        self.assertFalse(any(w['start']<mid<w['end'] for w in both['windows']))
        replanned,_=candidate(raw,t,opts,cfg,DEFAULT,{},variant_days=[0],variant_reference=both)
        validate_retained(replanned,t,both,[0])
        self.assertEqual([w for w in replanned['windows'] if w['start']>=mid],[w for w in both['windows'] if w['start']>=mid])
    def test_missing_reference_and_crossing_midnight(self):
        now=snapshot()['now'];_,mid,_=bounds(now,[0])
        with self.assertRaises(ValueError):context(now,[1],{})
        ref={'windows':[dict(start=now,end=mid+3600,mode='hold',power=0,end_soc=50)]}
        for d in ([0],[1]):
            with self.assertRaises(ValueError):context(now,d,ref)
