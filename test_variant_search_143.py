"""Variant search on a representative no-sale/missing-tomorrow case.
Synthetic fixture, not the owner's private diagnostic data."""
import copy, unittest
from unittest.mock import patch
from test_variants_140 import snapshot,plan
from test_shared_controller_132 import setup_frame
from energie_ai_sim.live import DEFAULT,PRICE,n
from energie_ai_sim.variant_generation import generate,coverage_notice,timing_search
from energie_ai_sim.engine import energy_preferences as pref
from energie_ai_sim.variant_scope import bounds

class Search143(unittest.TestCase):
    def test_ai_search_uses_charge_and_real_timing_alternatives(self):
        snap=dict(snapshot(),variant_days=[0,1],variant_method='ai')
        t=snap['now']
        p=plan(t)
        p['windows'][0].update(mode='charge',power=2.,end_soc=70)
        p['variant_scope']=dict(start=t,end=bounds(t,[0,1])[1],complete=False)
        old=copy.deepcopy(snap);calls=[]
        def solver(raw,now,opts,cfg,settings,model,**kw):
            calls.append(kw)
            q=copy.deepcopy(p)
            if kw.get('charge_strategy')==pref.SMART:
                q['windows'][0]['power']=2.5
            if kw.get('variant_blocked_trade'):
                q['windows']=[dict(start=t,end=t+900,mode='hold',power=0,end_soc=70),dict(start=t+900,end=t+2700,mode='charge',power=2,end_soc=70),dict(start=t+2700,end=t+3600,mode='hold',power=0,end_soc=70)]
            return q,70
        with patch('energie_ai_sim.variant_generation.candidate',side_effect=solver):
            result,rows=generate(snap,3)
        self.assertEqual(result['count'],3,result['reason'])
        self.assertEqual(snap,old)
        self.assertTrue(any(x.get('variant_blocked_trade') for x in calls))
        self.assertIn('Zítřejší ceny',result['reason'])
        self.assertEqual(len({x['fingerprint'] for x in result['candidates']}),3)

    def test_no_fake_variants_when_all_safe_choices_identical(self):
        snap=dict(snapshot(),variant_days=[0,1],variant_method='ai')
        p=plan(snap['now']);p['windows'][0]['mode']='charge'
        with patch('energie_ai_sim.variant_generation.candidate',return_value=(p,70)):
            result,rows=generate(snap,10)
        self.assertEqual(result['count'],1)
        self.assertGreater(result['search_summary']['duplicates'],0)
        self.assertGreater(result['search_summary']['skipped'],0)
        self.assertIn('nemá prodejní okno',result['reason'])

    def test_real_solver_missing_tomorrow_low_soc(self):
        raw,t,opts,cfg=setup_frame('battery_ai')
        raw[n.SOC]['state']='29'
        for key in list(raw[PRICE]['attributes']):
            if 'T' in key:raw[PRICE]['attributes'][key]=6000
        settings=dict(DEFAULT,min_cena=7.,nt_do99=True,bms_plan=True)
        snap=dict(snapshot(),now=t,inputs=raw,options=opts,mode_config=cfg,settings=settings,variant_days=[0,1],variant_method='ai')
        result,rows=generate(snap,3)
        self.assertGreaterEqual(result['count'],1,result['reason'])
        self.assertIn('Zítřejší ceny',result['reason'])
        mid=bounds(t,[0])[1]
        for c in result['candidates']:
            self.assertLessEqual(c['plan']['horizon_end'],mid)
            self.assertFalse(any(w['mode']=='sell' for w in c['plan']['windows']))
        self.assertEqual(len({x['fingerprint'] for x in result['candidates']}),result['count'])
