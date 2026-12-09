"""Pure TUV interlock, source and approval tests. No real device."""
import unittest
from energie_ai_sim.tuv_control import decide,settings,recovery
from energie_ai_sim.tuv_config import validate
from test_tuv_simulation_140 import frame
from energie_ai_sim.tuv_simulation import observe
class TuvControl(unittest.TestCase):
    def setup(self):
        s,t,o,cfg,p=frame(62,35)
        q=validate(o)
        ob=observe(s,t,o,cfg)
        return t,o,q,ob,dict(b1_enabled=True,b2_mode='Teploty'),dict(stable={'b1':120,'both':120})
    def test_interlock_and_budget(self):
        t,o,q,ob,ctl,m=self.setup()
        self.assertTrue(decide(q,ob,ctl,m,t)['b1'])
        self.assertFalse(decide(q,ob,ctl,m,t)['pump'])
        ob['heater_on']=True
        self.assertTrue(decide(q,ob,ctl,m,t)['pump'])
        self.assertFalse(decide(q,dict(ob,available_kw=.2),ctl,m,t)['b1'])
        self.assertFalse(decide(q,dict(ob,t1=54,pump_on=True),ctl,m,t)['pump'])
        self.assertFalse(decide(q,dict(ob,battery_kw=1),ctl,m,t)['b1'])
        self.assertFalse(decide(q,ob,ctl,m,t,blocked=True)['b1'])
    def test_manual_b1_only_and_four_modes(self):
        t,o,q,ob,ctl,m=self.setup()
        ob.update(heater_on=True,t1=60)
        q['tuv_manual_target']=68
        m['manual_b1']={'end':t+60}
        self.assertTrue(decide(q,ob,ctl,m,t)['b1'])
        self.assertFalse(decide(q,ob,ctl,m,t)['pump'])
        ctl['b2_mode']='Manuál';m['manual_pump']={'end':t+30}
        self.assertTrue(decide(q,ob,ctl,m,t)['pump'])
        self.assertFalse(decide(q,ob,ctl,m,t+31)['pump'])
        ctl['b2_mode']='Vypnuto'
        self.assertFalse(decide(q,ob,ctl,m,t)['pump'])
    def test_nt_scope_and_expiry(self):
        t,o,q,ob,ctl,m=self.setup()
        q['tuv_nt_target']=68
        ob.update(heater_on=True,available_kw=0.,t1=61)
        m['approval']=dict(end=t+60,nt_end=t+120,circulation=False)
        self.assertEqual(decide(q,ob,ctl,m,t,t+120)['source'],'NT')
        self.assertFalse(decide(q,ob,ctl,m,t,t+120)['pump'])
        m['approval']['circulation']=True
        self.assertTrue(decide(q,ob,ctl,m,t,t+120)['pump'])
        self.assertFalse(decide(q,ob,ctl,m,t+61,t+120)['b1'])
        self.assertFalse(decide(q,ob,ctl,m,t,None)['b1'])
    def test_recovery_identity(self):
        with self.assertRaises(ValueError):recovery({'tuv_owned':{'b1':{'entity':'number.test','want':'on','sent':1,'started':1}}})
        self.assertEqual(recovery({}),{})
