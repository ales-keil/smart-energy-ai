"""Optional two-tank config without commands or mandatory upgrade fields."""
import unittest
from energie_ai_sim.tuv_config import NUM,validate,active
from energie_ai_sim.setup_sources import selectable,duplicate_measurements
from energie_ai_sim.migration import migrate_options

def options():
    # Synthetic test values only; not defaults for owner's installation.
    o={k:(d if d is not None else lo) for k,(d,lo,hi) in NUM.items()}
    o.update(summer=True,tuv_enabled=True,tuv_house_includes=True,tuv_hydraulic_confirmed=True,tuv_b2_enabled=True,
             tuv_b1_max=70,tuv_b2_min=35,tuv_b2_max=65,tuv_b2_target=60,tuv_evening_minute=1080,
             tuv_b1_l=150,tuv_b2_l=150,tuv_pump_w=50,tuv_delta_on=5,tuv_delta_off=2,tuv_transfer_reserve=3,
             tuv_temp_hysteresis=2,tuv_nt_target=50,tuv_manual_target=55,tuv_b1_max_run_s=7200,
             tuv_pump_max_run_s=7200,tuv_transfer_kw=2,tuv_efficiency=95,
             entities={k:'sensor.test_'+k for k in ('water','water2','heater','pump_power','pv','house','battery','grid')})
    o['entities'].update(heater_switch='switch.test_b1',pump_switch='switch.test_pump')
    return o

class TuvConfig(unittest.TestCase):
    def test_disabled_upgrade_and_unknown(self):
        old=migrate_options({},dict(summer=True,water_target=55))
        self.assertFalse(active(old))
        self.assertIsNone(validate(old)['tuv_b1_l'])
        with self.assertRaises(ValueError):validate(dict(old,tuv_enabled=True))
    def test_complete_and_invalid(self):
        o=options()
        self.assertTrue(active(o))
        self.assertEqual(validate(o)['tuv_b1_min'],43)
        for k,v in [('tuv_b1_max',40),('tuv_b2_target',80),('tuv_delta_off',6),('tuv_nt_target',42),
                    ('tuv_b1_min_run_s',8000),('tuv_house_includes',False),('tuv_b2_l',None),('tuv_windows','bad'),
                    ('tuv_evening_minute',1080.5),('water_target',85),('tuv_efficiency',float('nan'))]:
            with self.subTest(k=k),self.assertRaises(ValueError):validate(dict(o,**{k:v}))
    def test_mapping_roles(self):
        o=options()
        self.assertTrue(selectable('pump_switch','switch.test',{},'off'))
        self.assertFalse(selectable('pump_switch','input_boolean.test',{},'off'))
        self.assertTrue(selectable('water2','sensor.test',{'unit_of_measurement':'°C'},'45'))
        self.assertFalse(selectable('water2','sensor.test',{'unit_of_measurement':'W'},'45'))
        e=dict(o['entities'],pump_switch=o['entities']['heater_switch'])
        self.assertTrue(duplicate_measurements(e))
        with self.assertRaises(ValueError):validate(dict(o,entities=e))

    def test_configuration_roundtrip_without_new_required_mapping(self):
        import tempfile
        from energie_ai_sim.journal import Journal
        from energie_ai_sim.live import DEFAULT
        from energie_ai_sim.mode_coordinator import DEFAULT as MODES
        from energie_ai_sim.storage_runtime import activate,encode_config,decode_config
        o=options()
        _,_,recovered,_=decode_config(encode_config(DEFAULT,MODES,o))
        self.assertEqual(recovered,o)
        old={'paired':False,'summer':False,'entities':{}}
        _,_,recovered,_=decode_config(encode_config(DEFAULT,MODES,old))
        self.assertEqual(recovered,old)

    def test_circulation_threshold_validation(self):
        from energie_ai_sim.tuv_config import circulation_thresholds
        o=options()
        q=validate(o)
        self.assertEqual(circulation_thresholds(q),(60,55))
        with self.assertRaises(ValueError):validate(dict(o,tuv_pump_start_below_max=15,tuv_pump_stop_below_max=10))
        with self.assertRaises(ValueError):validate(dict(o,tuv_b1_max=54,water_target=50,tuv_b2_target=48,tuv_manual_target=50))
