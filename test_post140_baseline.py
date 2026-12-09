"""Regression of the issued 1.4.0 baseline, updated for FIX-140-01.
Only the *economic HDO input* is made incomplete; the real candidate and DP
are not replaced. This synthetic input is not the owner's private HA data.
"""
import copy
import sqlite3
import tempfile
import unittest
from contextlib import closing
from unittest.mock import patch

from test_shared_controller_132 import setup_frame
from test_variants_140 import snapshot
from energie_ai_sim import planning_runtime
from energie_ai_sim.engine import economic_projection
from energie_ai_sim.journal import Journal, pack, unpack
from energie_ai_sim.live import DEFAULT
from energie_ai_sim.variant_generation import generate


class Baseline140(unittest.TestCase):
    def test_real_solver_continues_with_incomplete_economic_coverage(self):
        raw, t, opts, cfg = setup_frame('battery_ai')
        from energie_ai_sim.engine import nt_baterie as n
        raw[n.SOC]['state'] = '95'
        settings = dict(DEFAULT, kapacita=50, nt_do99=False, rezerva_dum=False)
        snap = dict(snapshot(), now=t, inputs=raw, options=opts,
                    mode_config=cfg, settings=settings)
        before = copy.deepcopy(snap)
        original_inputs = planning_runtime.inputs

        def without_common_economic_coverage(states, now):
            b, h, prices, spot, errors = original_inputs(states, now)
            # Keep actual HDO validity/windows and price guards intact, but
            # withhold the normalized calendar needed by common valuation.
            h = dict(h, calendar_intervals=[])
            return b, h, prices, spot, errors

        for count in (1,5,10):
            with self.subTest(count=count),patch.object(planning_runtime, 'inputs',
                              side_effect=without_common_economic_coverage):
                result, attempts = generate(snap, count)
            self.assertEqual(snap, before)
            self.assertEqual(result['requested'], count)
            self.assertGreaterEqual(result['count'],1,result['reason'])
            self.assertLessEqual(result['count'],count)
            if count>1:
                self.assertGreater(len(attempts),1)
                self.assertGreater(result['count'],1,[x.get('reason') for x in attempts])
            self.assertEqual(len({x['fingerprint'] for x in result['candidates']}),result['count'])
            self.assertIsNone(economic_projection.rank(result['candidates'][0]['plan']))
            self.assertIn('Neúplná společná ekonomika', result['reason'])
            self.assertTrue(all(x['metrics']['total_value_kc'] is None for x in result['candidates'] if not x['metrics']['complete']))
            print('FIX140_REAL_VARIANTS',count,result['count'],result['search_summary'])

    def test_existing_samples_index_and_read_only_missing_values(self):
        with tempfile.TemporaryDirectory() as root:
            journal = Journal(root, {'paired': False})
            with closing(journal.connect()) as db, db:
                db.executemany('INSERT INTO samples(ts,data,matched) VALUES(?,?,?)', [
                    (100., pack({'ts': 100., 'soc': 50., 'grid': 0.}), None),
                    (130., pack({'ts': 130., 'soc': None, 'grid': -1.}), None),
                    (160., pack({'ts': 160., 'soc': 49.}), None),
                ])
            with closing(sqlite3.connect(journal.path.resolve().as_uri()+'?mode=ro',
                                         uri=True)) as db:
                sql = ('SELECT ts,id,data FROM samples WHERE ts>=? AND ts<? '
                       'ORDER BY ts,id')
                explain = db.execute('EXPLAIN QUERY PLAN '+sql, (100., 160.)).fetchall()
                self.assertIn('sample_time', str(explain))
                rows = [(ts, unpack(data)) for ts, _, data in
                        db.execute(sql, (100., 160.))]
                self.assertEqual([x[0] for x in rows], [100., 130.])
                self.assertEqual(rows[0][1]['grid'], 0.)
                self.assertIsNone(rows[1][1]['soc'])
                self.assertNotIn('heater_kw', rows[1][1])
                with self.assertRaises(sqlite3.OperationalError):
                    db.execute('DELETE FROM samples')
