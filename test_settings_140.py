"""N14-02: lossless grouping and original settings/revision compatibility."""
import copy
import tempfile
import unittest

# Existing offline bootstrap, including the Home Assistant test stubs.
from test_live_110 import DEFAULT, MODE_DEFAULT
from energie_ai_sim.live import NUM, SELECT, BOOL, clean_settings
from energie_ai_sim.mode_coordinator import NUM as MODE_NUM, BOOL as MODE_BOOL, clean
from energie_ai_sim.settings_presentation import (
    SETTING_GROUPS, MODE_GROUPS, COMBINED_FIELDS, _coverage, presentation_schema,
)
from energie_ai_sim.storage_runtime import encode_config, decode_config, activate, save_checkpoint
from energie_ai_sim.journal import Journal


class SettingsCompatibility140(unittest.TestCase):
    def setUp(self):
        self.options = {'paired': False, 'entities': {'soc': 'sensor.test_soc'}}
        self.settings = clean_settings(DEFAULT)
        self.modes = clean(MODE_DEFAULT)

    def test_exact_coverage_and_no_duplicate_roles(self):
        self.assertEqual(len(set(DEFAULT)-{'grid_limit_w','grid_overlap_w','ai_autonomy','odchylka_auto','sale_duration','battery_saving','battery_saving_budget','weekly_policy','weekly_target_soc','weekly_interval_days','weekly_start_minute','weekly_end_minute'}), 42)
        self.assertEqual(len(DEFAULT), 54)
        self.assertEqual(DEFAULT['weekly_policy'], 'Dosavadní 95 %')
        self.assertEqual(DEFAULT['battery_saving'], 'LOW')
        self.assertEqual(DEFAULT['battery_saving_budget'], 0)
        self.assertEqual(DEFAULT['sale_duration'], '30 min')
        self.assertEqual(DEFAULT['ai_autonomy'], 'Vlastní')
        self.assertIs(DEFAULT['odchylka_auto'], False)
        self.assertEqual(len(set(MODE_DEFAULT['parameters'])-{'battery_ai_policy'}), 24)
        self.assertEqual(len(MODE_DEFAULT['parameters']), 25)
        self.assertEqual(MODE_DEFAULT['parameters']['battery_ai_policy'],'manual')
        self.assertEqual(MODE_GROUPS['battery_ai'],('battery_ai_policy',))
        self.assertTrue(_coverage(SETTING_GROUPS, DEFAULT))
        self.assertTrue(_coverage(MODE_GROUPS, MODE_DEFAULT['parameters']))
        self.assertEqual(set(SETTING_GROUPS), {'basic', 'manual', 'advanced', 'night', 'weekly', 'model', 'ai', 'diagnostics'})
        self.assertIn('ekonomika', SETTING_GROUPS['basic'])
        self.assertNotIn('ekonomika', SETTING_GROUPS['advanced'])
        self.assertEqual(SETTING_GROUPS['basic'][:2],('auto_doplnit','auto_doplnit_minuta'))
        self.assertEqual(set(SETTING_GROUPS['manual']),{'strategie_nabijeni','strategie_prodeje'})
        self.assertEqual(COMBINED_FIELDS['daily_extension'],
                         ('auto_doplnit', 'auto_doplnit_minuta'))
        self.assertEqual(len(SELECT['strategie_nabijeni']), 5)
        self.assertEqual(len(SELECT['strategie_prodeje']), 5)
        self.assertEqual(len(SELECT['ekonomika']), 4)
        meta = presentation_schema()
        meta['groups']['basic'].clear()
        self.assertTrue(presentation_schema()['groups']['basic'])

    def roundtrip(self, settings, modes):
        raw = encode_config(settings, modes, self.options)
        restored, restored_modes, opts, layout = decode_config(raw)
        self.assertEqual(restored, clean_settings(settings))
        self.assertEqual(restored_modes, clean(modes))
        self.assertEqual(opts, self.options)
        self.assertEqual(encode_config(restored, restored_modes, opts, layout), raw)

    def test_every_original_setting_and_mode_choice(self):
        for key, choices in SELECT.items():
            for value in choices:
                with self.subTest(key=key, value=value):
                    self.roundtrip(dict(self.settings, **{key: value}), self.modes)
        for key in BOOL:
            for value in (False, True):
                with self.subTest(key=key, value=value):
                    self.roundtrip(dict(self.settings, **{key: value}), self.modes)
        for key, (_, lo, hi) in NUM.items():
            for value in (lo, hi, (lo + hi) / 2):
                with self.subTest(key=key, value=value):
                    self.roundtrip(dict(self.settings, **{key: value}), self.modes)
        for key, (_, lo, hi, _) in MODE_NUM.items():
            for value in (lo, hi, (lo + hi) / 2):
                with self.subTest(key=key, value=value):
                    m = copy.deepcopy(self.modes)
                    m['parameters'][key] = value
                    if key == 'auto_fve_min':
                        m['parameters']['auto_fve_hysteresis'] = 1
                    elif key == 'auto_fve_hysteresis':
                        m['parameters']['auto_fve_min'] = 0
                    self.roundtrip(self.settings, m)
        for key in MODE_BOOL:
            for value in (False, True):
                with self.subTest(key=key, value=value):
                    m = copy.deepcopy(self.modes)
                    m['parameters'][key] = value
                    self.roundtrip(self.settings, m)

    def test_upgrade_before_grid_fields(self):
        cfg=encode_config(dict(DEFAULT,nabijeni_kw=7.6),self.modes,self.options)
        del cfg['battery']['setting:grid_limit_w']
        with self.assertRaises(ValueError):
            decode_config(cfg)
        del cfg['battery']['setting:grid_overlap_w']
        restored=decode_config(cfg)[0]
        self.assertEqual(restored,dict(DEFAULT,nabijeni_kw=7.6,grid_limit_w=18000,grid_overlap_w=5000))

    def test_legacy_revision_and_restart_keep_exact_values(self):
        # Same persisted 1.3.10 schema; existing non-default and disabled-time
        # configuration must stay intact. No new profile applied on upgrade.
        settings = dict(self.settings, auto_doplnit=False,
                        auto_doplnit_minuta=937, odchylka_soc=7.25,
                        kapacita=51.25, strategie_nabijeni=SELECT['strategie_nabijeni'][4],
                        strategie_prodeje=SELECT['strategie_prodeje'][2],
                        ekonomika=SELECT['ekonomika'][1])
        modes = copy.deepcopy(self.modes)
        modes['parameters']['sale_power'] = 4601
        with tempfile.TemporaryDirectory() as folder:
            j = Journal(folder, copy.deepcopy(self.options))
            saved, mode_saved, first = activate(j, settings, modes)
            self.assertEqual(saved, clean_settings(settings))
            self.assertEqual(mode_saved, clean(modes))
            checkpoint = {'mode': 'SIM', 'snapshot': {}, 'pending': None,
                          'settings': saved, 'mode_config': mode_saved}
            save_checkpoint(j, j.folder / 'live_state.json', checkpoint, saved, mode_saved)
            self.assertEqual(j.config_revision, first)
            restarted = Journal(folder, copy.deepcopy(self.options))
            actual, actual_modes, revision = activate(restarted, DEFAULT, MODE_DEFAULT)
            self.assertEqual(actual, clean_settings(settings))
            self.assertEqual(actual_modes, clean(modes))
            self.assertEqual(revision, first)
            self.assertEqual(decode_config(restarted.revisions.get(first)['config'])[:2],
                             (actual, actual_modes))

    def test_validation_is_not_weakened(self):
        for key, value in [('odchylka_soc', 0), ('odchylka_soc', 51),
                           ('auto_doplnit', 'false'), ('ekonomika', 'LOW')]:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                clean_settings(dict(self.settings, **{key: value}))
        with self.assertRaises(ValueError):
            clean_settings(dict(self.settings, invented_profile='HIGH'))
