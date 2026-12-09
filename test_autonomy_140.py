"""Opt-in autonomy, tolerance evidence and backwards-compatible revisions."""
import copy
import tempfile
import unittest
from test_live_110 import DEFAULT, MODE_DEFAULT, fixtures, epoch
from energie_ai_sim.live import clean_settings, own_states, n
from energie_ai_sim.engine import energy_adaptive as adapt, energy_preferences as pref
from energie_ai_sim.engine.adaptive_policy import NEW_DEFAULTS, EVIDENCE_SOURCE, evidence_context, learned_tolerance, resolve
from energie_ai_sim.adaptive_runtime import input_changes
from energie_ai_sim.storage_runtime import activate, archive_configuration, decode_config, save_checkpoint
from energie_ai_sim.revisions import Revisions
from energie_ai_sim.journal import Journal


class Autonomy140(unittest.TestCase):
    def setUp(self):
        self.t=epoch(2)
        self.settings=clean_settings(DEFAULT)
        self.opts={'paired':False,'entities':{'soc':'sensor.test_soc'}}
        self.key=evidence_context(self.opts,self.settings)

    def model(self,errors):
        return {'soc_error':{'n':1000,'mae':99,'qualified_recent':[
            dict(at=self.t-i*900,reported=self.t-i*900,error=error,
                 boundary=str(i),context=self.key,source=EVIDENCE_SOURCE)
            for i,error in enumerate(errors)]}}

    def test_ceiling_and_legacy(self):
        settings=dict(self.settings,prepocet_behem=True,prepocet_po=True,
                      prepocet_vstupy=True,odchylka_rezim=pref.MAJOR,notify_odchylka=True)
        for profile,during,after,react in (
            ('Vlastní',True,True,pref.MAJOR),('LOW',False,False,pref.NOTIFY),
            ('MED',False,False,pref.MAJOR),('HIGH',False,True,pref.MAJOR),
            ('EXTRA HIGH',True,True,pref.MAJOR)):
            cfg=dict(settings,ai_autonomy=profile);before=copy.deepcopy(cfg)
            effective,info=resolve(cfg,{},self.t,self.key)
            self.assertEqual(cfg,before)
            self.assertEqual((effective['prepocet_behem'],effective['prepocet_po'],effective['prepocet_vstupy'],effective['odchylka_rezim']),(during,after,after,react))
            for key in ('auto_doplnit','auto_doplnit_minuta','notify_odchylka','nabijeni_kw','prodej_kw','min_soc','ekonomika'):
                self.assertEqual(effective[key],cfg[key])
        legacy={k:v for k,v in settings.items() if k not in NEW_DEFAULTS}
        self.assertEqual(resolve(legacy,{},self.t,self.key)[0],legacy)
        off=dict(settings,ai_autonomy='EXTRA HIGH',prepocet_behem=False,prepocet_vstupy=False,prepocet_po=False,odchylka_rezim=pref.NOTIFY)
        self.assertEqual(resolve(off,{},self.t,self.key)[0],off)

    def test_evidence_context_missing_config(self):
        self.assertIsNone(evidence_context(self.opts,None))
        self.assertIsNone(evidence_context({},self.settings))
        self.assertIsNone(evidence_context({'entities':[]},self.settings))
        self.assertIsNone(evidence_context(self.opts,dict(self.settings,kapacita=float('nan'))))

    def test_evidence_and_fallback(self):
        cfg=dict(self.settings,ai_autonomy='EXTRA HIGH',odchylka_auto=True)
        self.assertEqual(resolve(cfg,{'soc_error':{'n':1000,'mae':.1}},self.t,self.key)[1]['used_threshold'],5)
        self.assertIsNone(learned_tolerance(self.model([1]*11),self.t,self.key)['value'])
        good=self.model([1]*12)
        _,info=resolve(cfg,good,self.t,self.key)
        self.assertEqual((info['learned_threshold'],info['used_threshold'],info['evidence_count']),(2,2,12))
        self.assertEqual(resolve(cfg,self.model([20]*12),self.t,self.key)[1]['used_threshold'],5)
        self.assertEqual(resolve(dict(cfg,odchylka_soc=1),good,self.t,self.key)[1]['used_threshold'],1)
        self.assertEqual(resolve(dict(cfg,ai_autonomy='HIGH'),good,self.t,self.key)[1]['used_threshold'],5)
        self.assertEqual(resolve(dict(cfg,odchylka_auto=False),good,self.t,self.key)[1]['used_threshold'],5)
        self.assertIsNone(learned_tolerance(good,self.t,'different')['value'])
        stale=copy.deepcopy(good)
        for item in stale['soc_error']['qualified_recent']:
            item['at']-=31*86400;item['reported']-=31*86400
        self.assertIsNone(learned_tolerance(stale,self.t,self.key)['value'])
        duplicate=copy.deepcopy(good)
        for item in duplicate['soc_error']['qualified_recent']:
            item['reported']=self.t
        self.assertIsNone(learned_tolerance(duplicate,self.t,self.key)['value'])
        self.assertIsNone(learned_tolerance(self.model([float('nan')]*12),self.t,self.key)['value'])

    def test_actual_boundary_and_dedupe(self):
        model={}
        for i in range(12):
            t=self.t+i*900
            s,opts=fixtures(t);s=own_states(s,t,opts,self.settings)
            plan={'windows':[dict(mode='sell',start=t-900,end=t,end_soc=41)]}
            self.assertIsNotNone(adapt.soc_observe(model,s,plan,t,evidence_key=self.key))
            self.assertIsNone(adapt.soc_observe(model,s,plan,t,evidence_key=self.key))
        self.assertEqual(learned_tolerance(model,t,self.key)['value'],2)
        s,opts=fixtures(t+900);s=own_states(s,t+900,opts,self.settings)
        plan={'windows':[dict(mode='sell',start=t,end=t+900,end_soc=41,conditional=True)]}
        unqualified={}
        adapt.soc_observe(unqualified,s,plan,t+900,evidence_key=self.key)
        self.assertNotIn('qualified_recent',unqualified['soc_error'])

    def test_inclusive_threshold(self):
        effective,_=resolve(dict(self.settings,ai_autonomy='EXTRA HIGH',odchylka_auto=True),self.model([1]*12),self.t,self.key)
        before=dict(prices={},nt='on',ends=[],soc=40,house=700,pv=0,bms=3)
        for soc,expected in ((41.99,False),(42,True),(38,True),(38.01,False),(None,True)):
            self.assertEqual('SOC' in input_changes(before,dict(before,soc=soc),self.t,effective),expected)

    def test_during_permission_blocks_test_and_power_trigger(self):
        raw,opts=fixtures(self.t)
        settings=dict(self.settings,prepocet_behem=True,odchylka_rezim=pref.REPLAN)
        s=own_states(raw,self.t,opts,settings)
        s[n.BP]['state']='-2000'
        context=dict(phase='charge',charge_owner='ai',adaptive=dict(session=True,last_attempt=self.t-3600),
                     charge_test_replan=True,plan_deviation=dict(notified=True,code='power',mode='charge',start=self.t-60,end=self.t+60,actual_kw=1,planned_kw=3))
        blocked=copy.deepcopy(context)
        self.assertIsNone(adapt.observe(blocked,s,self.t,'tick',allow_during=False))
        self.assertNotIn('charge_test_replan',blocked)
        self.assertEqual(adapt.observe(copy.deepcopy(context),s,self.t,'tick',allow_during=True),'during')


class OldConfiguration140(unittest.TestCase):
    def test_old_revision_archive_upgrade_and_selective_restore(self):
        opts={'paired':False,'entities':{'soc':'sensor.test_soc'}}
        with tempfile.TemporaryDirectory() as folder:
            j=Journal(folder,copy.deepcopy(opts))
            settings=dict(DEFAULT,odchylka_soc=7.25,auto_doplnit=False,auto_doplnit_minuta=937)
            _,_,initial=activate(j,settings,MODE_DEFAULT)
            config=copy.deepcopy(j.revisions.current()['config'])
            for key in NEW_DEFAULTS:config['adaptive'].pop('setting:'+key)
            historical=Revisions(j.storage,lambda value:value)
            old=historical.save(config,expected=initial,source='1.3.10_fixture')
            old_settings,modes,options,_=decode_config(config)
            for key in NEW_DEFAULTS:old_settings.pop(key)
            manifest=dict(files={'comparison.sqlite':{}},settings=old_settings,mode_config=modes,options=options,config_revision=old,model_revision=None)
            self.assertEqual(archive_configuration(j.folder,manifest)[0],config)
            invalid=copy.deepcopy(manifest);invalid['settings'].pop('odchylka_soc')
            with self.assertRaises(ValueError):archive_configuration(j.folder,invalid)
            restarted=Journal(folder,copy.deepcopy(opts))
            actual,actual_modes,new=activate(restarted,DEFAULT,MODE_DEFAULT)
            self.assertNotEqual(old,new)
            self.assertEqual(restarted.revisions.get(old)['config'],config)
            self.assertEqual(actual,dict(old_settings,**NEW_DEFAULTS))
            self.assertEqual(restarted.revisions.get(new)['source'],'settings_140_upgrade')
            actual.update(ai_autonomy='HIGH',odchylka_auto=True,kapacita=51)
            checkpoint={'mode':'SIM','snapshot':{},'pending':None,'settings':actual,'mode_config':actual_modes}
            save_checkpoint(restarted,restarted.folder/'live_state.json',checkpoint,actual,actual_modes)
            preview=restarted.revisions.preview_restore(old,['adaptive'],expected=restarted.config_revision)
            restored=decode_config(preview['config'])[0]
            self.assertEqual(restored['ai_autonomy'],'Vlastní')
            self.assertIs(restored['odchylka_auto'],False)
            self.assertEqual(restored['odchylka_soc'],7.25)
            self.assertEqual(restored['kapacita'],51)


class BoundaryReview140(unittest.TestCase):
    def test_remaining_plan_impact(self):
        from energie_ai_sim.engine.adaptive_policy import review_boundary
        t=1000
        plan={'sale_floor':30,'windows':[dict(mode='sell',start=t,end=t+900,end_soc=35)]}
        self.assertFalse(review_boundary(plan,t,79,80,5)['needs_replan'])
        self.assertTrue(review_boundary(plan,t,74,80,5)['needs_replan'])
        self.assertFalse(review_boundary({'windows':[]},t,50,80,5)['needs_replan'])
        self.assertTrue(review_boundary(plan,t,87,80,5)['needs_replan'])
        self.assertTrue(review_boundary(dict(plan,sale_floor=35),t,79,80,5)['needs_replan'])

    def test_managed_learning_does_not_grant_replan_permission(self):
        c=Autonomy140();c.setUp()
        cfg=dict(c.settings,ai_autonomy='LOW',odchylka_auto=False)
        effective,info=resolve(cfg,c.model([1]*12),c.t,c.key,managed=True)
        self.assertEqual(info['used_threshold'],2)
        self.assertEqual(effective['odchylka_rezim'],pref.NOTIFY)
        self.assertFalse(effective['prepocet_vstupy'])
        self.assertEqual(resolve(cfg,{},c.t,c.key,managed=True)[1]['used_threshold'],5)
