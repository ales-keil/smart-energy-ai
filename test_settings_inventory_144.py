"""One definition per limit and round-trip of pre-1.4.4 values."""
import unittest
import copy
import test_live_110
from test_tuv_config_140 import options
from energie_ai_sim import fields,live,mode_coordinator as modes,tuv_config as tuv
from energie_ai_sim.migration import standalone_options
from energie_ai_sim.storage_runtime import encode_config,decode_config
from energie_ai_sim.settings_presentation import MODE_GROUPS,SETTING_GROUPS,_coverage


class Inventory(unittest.TestCase):
    def test_setup_and_ha_share_limits(self):
        for key,row in fields.PARAMS.items():
            self.assertEqual(row[:3],live.NUM[key])
        self.assertTrue(_coverage(SETTING_GROUPS,live.DEFAULT))
        self.assertTrue(_coverage(MODE_GROUPS,modes.DEFAULT['parameters']))
        self.assertFalse(tuv.panel_owns_numbers({}))
        self.assertFalse(tuv.panel_owns_numbers({'summer':True,'tuv_enabled':True}))
        self.assertTrue(tuv.panel_owns_numbers(options()))
        self.assertEqual(tuv.PANEL_NUM,{**tuv.NUM,**tuv.BASE_NUM})

    def test_fresh_and_143_revision(self):
        for fresh in (True,False):
            cfg=copy.deepcopy(modes.DEFAULT)
            s=dict(live.DEFAULT)
            o=standalone_options({},{} if fresh else options())
            if not fresh:
                o.update(nabijeni_kw=7,tuv_transient_s=42)
                s.update(nabijeni_kw=6,prodej_kw=9,ucinnost_cyklu=82,ucinnost=91,
                         auto_doplnit=False,auto_doplnit_minuta=877,odchylka_auto=True)
                cfg['parameters'].update(battery_ai_policy='ai',charge_kw=4,sale_power=8000,
                                         auto_nt_target=67,auto_fve_target=74,auto_grid_target=90)
            before=copy.deepcopy((s,cfg,o))
            encoded=encode_config(s,cfg,o)
            self.assertEqual(decode_config(encoded)[:3],before)
            self.assertEqual((s,cfg,o),before)
            self.assertEqual(encode_config(*decode_config(encoded)),encoded)
            self.assertEqual(live.cap_kw(s['prodej_kw']),4.6)
