"""Time-limited soft preference, SQLite, real solver and no service effects."""
import copy
import tempfile
import unittest
from test_live_110 import DEFAULT,FakeCo
from test_shared_controller_132 import setup_frame
from energie_ai_sim.charge_preference import configure,status,snapshot,attach,MODEL_KEY
from energie_ai_sim.storage_runtime import activate
from energie_ai_sim.live import Live
from energie_ai_sim.planning_runtime import candidate
from energie_ai_sim.planning_history import read_runs
from energie_ai_sim.mode_coordinator import change_battery_mode

class ChargePreference(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.raw,self.t,self.opts,self.cfg=setup_frame('battery_ai')
        self.co=FakeCo(self.tmp.name,self.t);self.co.s=self.raw;self.co.journal.options=self.opts
        self.j=self.co.journal
        activate(self.j,DEFAULT,self.cfg)
        self.live=Live(self.co,self.j.folder)

    def set_interval(self,a,b,expected=0):
        return configure(self.j,self.cfg,dict(action='set',start_ts=a,end_ts=b,expected=expected),self.t,'LIVE')

    def test_persistence_cancel_expiry_and_audit(self):
        a=self.t+900;b=a+1800
        saved=self.set_interval(a,b);p=saved['preference']
        self.assertEqual(saved['status'],'active')
        self.assertEqual(status(self.j,self.cfg,b)['status'],'expired')
        self.assertEqual(status(self.j,change_battery_mode(self.cfg,'off'),self.t)['status'],'blocked')
        with self.assertRaises(ValueError):self.set_interval(a,b)
        with self.j.storage.transaction() as db:
            snap=snapshot(db,self.opts,self.cfg,self.t)
        self.assertEqual(snap['preference'],p)
        self.assertEqual(attach({},snap)[MODEL_KEY],p)
        self.assertEqual(self.j.planning_model(DEFAULT,self.cfg,self.t)[0][MODEL_KEY],p)
        out=configure(self.j,self.cfg,dict(action='cancel',id=p['id'],expected=1),self.t,'STOP')
        self.assertEqual(out['status'],'cancelled')
        with self.j.storage.transaction() as db:
            self.assertIsNone(snapshot(db,self.opts,self.cfg,self.t)['preference'])
            self.assertEqual(sum(r.get('trigger')=='charge_interval_preference' for r in read_runs(db)),2)
        self.assertNotIn(MODEL_KEY,self.j.model()[0])
        self.assertFalse(self.co.hass.services.calls)

    def test_validation_and_stop(self):
        for a,b in ((self.t-1,self.t+1),(self.t+900,self.t+800),(self.t+900,self.t+3*86400),(True,self.t+3600)):
            with self.assertRaises(ValueError):self.set_interval(a,b)
        with self.assertRaises(ValueError):
            configure(self.j,self.cfg,dict(action='set',start_ts=self.t+900,end_ts=self.t+1800,expected=0),self.t,'STOP')
        self.assertEqual(status(self.j,self.cfg,self.t)['status'],'none')

    def test_real_solver_nt_preference_changes_objective(self):
        from energie_ai_sim.engine import nt_baterie as n
        self.raw[n.SOC]['state']='20'
        settings=dict(DEFAULT,nt_do99=False,rezerva_dum=False)
        base,_=candidate(self.raw,self.t,self.opts,self.cfg,settings,{})
        windows=[w for w in base['windows'] if w['mode']=='charge' and w['end']>self.t+60]
        self.assertTrue(windows,base['reason'])
        w=windows[0]
        a=max(self.t+1,w['start']);b=min(w['end'],a+900)
        self.set_interval(a,b)
        model=self.j.planning_model(settings,self.cfg,self.t)[0]
        selected,_=candidate(self.raw,self.t,self.opts,self.cfg,settings,model)
        report=selected['charge_interval_preference']
        self.assertEqual(report['status'],'applied',report)
        self.assertGreater(report['planned_hours'],0)
        self.assertGreater(selected['objective_score'],base['objective_score'])
        self.assertFalse(self.co.hass.services.calls)

    def test_real_solver_vt_preference_never_authorizes_charge(self):
        from test_live_110 import epoch
        self.set_interval(epoch(8),epoch(9))
        model=self.j.planning_model(DEFAULT,self.cfg,self.t)[0]
        before=copy.deepcopy(DEFAULT)
        plan,_=candidate(self.raw,self.t,self.opts,self.cfg,DEFAULT,model)
        report=plan['charge_interval_preference']
        self.assertEqual(report['status'],'blocked')
        self.assertEqual(report['planned_hours'],0)
        self.assertTrue(all(w['mode']!='charge' or w['end']<=epoch(8) or w['start']>=epoch(9) for w in plan['windows']))
        self.assertEqual(DEFAULT,before)
        self.assertFalse(self.co.hass.services.calls)
