"""Qualified physical thermal evidence, optional wattmeters and isolated reset."""
import unittest
import copy
import tempfile
from unittest.mock import patch
from energie_ai_sim.tuv_learning import sample,load,effective,configure,KEY,summary
from energie_ai_sim.tuv_config import validate,circulation_thresholds
from energie_ai_sim.tuv_simulation import observe
from energie_ai_sim.journal import Journal
from energie_ai_sim.live import DEFAULT
from energie_ai_sim.mode_coordinator import DEFAULT as MODES
from energie_ai_sim.storage_runtime import activate
from energie_ai_sim.fields import MAPPED
from energie_ai_sim.compare import POWER
from test_tuv_simulation_140 import frame

class TuvLearning(unittest.TestCase):
    def test_physical_manual_sessions_and_reset(self):
        raw,t,o,cfg,p=frame(62,35,pv=5,house=3.05,grid=-1.95)
        raw[MAPPED['heater_switch']]['state']='on';raw[MAPPED['pump_switch']]['state']='on'
        raw[MAPPED['heater']]['state']='2000';raw[MAPPED['pump_power']]['state']='50'
        with tempfile.TemporaryDirectory() as d:
            j=Journal(d,o);activate(j,DEFAULT,MODES)
            physical=copy.deepcopy(j.model()[0])
            def tick(db,at,mode,session,i):
                for v in raw.values():v['reported']=at
                raw[MAPPED['water']]['state']=str(62-i*.02)
                raw[MAPPED['water2']]['state']=str(35+i*.10)
                ctl=dict(mode=mode,at=at,source='FVE',manual=True,confirmed={'b1':'b'+session,'pump':'p'+session})
                return sample(db,raw,at,o,cfg,mode,ctl)
            with j.storage.transaction(write=True) as db:
                for i in range(7):r=tick(db,t+i*30,'SIM','sim',i)
                self.assertEqual(r['qualified'],0)
                for k in range(2):
                    for i in range(5):r=tick(db,t+600+k*600+i*30,'LIVE',str(k),i)
                self.assertGreaterEqual(r['manual'],5)
                self.assertIsNotNone(r['transfer']['value'])
                self.assertEqual(r['measured_samples'],r['qualified'])
                self.assertGreater(r['energy_24h']['b1_measured_kwh'],0)
                self.assertEqual(r['energy_24h']['b1_estimated_kwh'],0)
                q=validate(o);adjusted=effective(q,r,'AI')
                self.assertGreaterEqual(circulation_thresholds(adjusted)[0],circulation_thresholds(q)[0])
                self.assertEqual(effective(q,r,'Teploty'),q)
                self.assertEqual(q['tuv_b1_max'],adjusted['tuv_b1_max'])
            result=configure(j,dict(action='learning_reset',confirm='reset_tuv_learning',expected=r['revision']),t+1400,'STOP')
            self.assertEqual(result['qualified'],0)
            self.assertTrue(result['history'])
            self.assertEqual(j.model()[0],physical)
    def test_optional_watts_are_estimated_not_measured(self):
        raw,t,o,cfg,p=frame(62,35,pv=5,house=3.05,grid=-1.95)
        o['entities'].pop('heater');o['entities'].pop('pump_power')
        raw[MAPPED['heater_switch']]['state']='on';raw[MAPPED['pump_switch']]['state']='on'
        with tempfile.TemporaryDirectory() as d:
            j=Journal(d,o);activate(j,DEFAULT,MODES)
            with j.storage.transaction(write=True) as db:
                for i in range(4):
                    at=t+i*30
                    for row in raw.values():row['reported']=at
                    raw[MAPPED['water2']]['state']=str(35+i*.1)
                    out=sample(db,raw,at,o,cfg,'LIVE',dict(mode='LIVE',at=at,source='FVE',manual=True,confirmed={'b1':'b','pump':'p'}))
                self.assertGreater(out['qualified'],0)
                self.assertEqual(out['measured_samples'],0)
                self.assertEqual(out['energy_24h']['b1_measured_kwh'],0)
                self.assertGreater(out['energy_24h']['b1_estimated_kwh'],0)
                self.assertIsNone(out['transfer']['value'])
