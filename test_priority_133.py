"""Unit and native decision regression tests for stabilization step 07."""
import copy
import itertools
import unittest

from energie_ai_sim.priority_matrix import (
    MODES, CAR_MODES, RESOURCES, resolve,
)
from energie_ai_sim.native_runtime import decision_frame
from energie_ai_sim.live import DEFAULT
from test_shared_controller_132 import setup_frame


class PriorityMatrixTests(unittest.TestCase):
    def test_all_boolean_combinations_have_deterministic_rank(self):
        for bits in itertools.product((False, True), repeat=len(MODES)):
            requested = dict(zip(MODES, bits))
            cars = sum(requested[k] for k in CAR_MODES)
            if cars > 1:
                with self.assertRaises(ValueError):
                    resolve(requested)
                continue
            result = resolve(requested)
            active = tuple(k for k in MODES if requested[k])
            self.assertEqual(result["primary"], active[0] if active else None)
            self.assertEqual(result, resolve(copy.deepcopy(requested)))
            self.assertEqual(result["car"], next((k for k in CAR_MODES if requested[k]), None))
            self.assertEqual(result["exclusive"], result["primary"] == "manual_sale")
            self.assertTrue(set(result["candidate_coowners"]) <= set(active))
            self.assertTrue(set(result["deferred"]) <= set(active))
            if result["exclusive"]:
                self.assertEqual(result["candidate_coowners"], ())
                self.assertEqual(set(result["deferred"]), set(active) - {"manual_sale"})
            if result["primary"] == "house_nt":
                charge = next((k for k in ("manual_charge", "battery_ai") if requested[k]), None)
                self.assertEqual(result["candidate_coowners"], (charge,) if charge else ())
                if charge:
                    self.assertIn(charge, result["deferred"])

    def test_manual_charge_beats_battery_ai(self):
        result = resolve({"manual_charge": True, "battery_ai": True})
        self.assertEqual(result["primary"], "manual_charge")
        self.assertIn("battery_ai", result["deferred"])

    def test_house_compatible_with_car_but_not_unbounded_battery(self):
        result = resolve({
            "auto_nt": True, "house_nt": True,
            "manual_charge": True, "battery_ai": True,
        })
        self.assertEqual(result["primary"], "auto_nt")
        self.assertEqual(result["candidate_coowners"], ("house_nt", "manual_charge"))
        self.assertIn("manual_charge", result["deferred"])
        self.assertIn("battery_ai", result["deferred"])

    def test_bad_request_fails_closed(self):
        for bad in (None, [], {"auto_nt": 1}, {"unknown": True},
                    {"auto_nt": True, "auto_grid": True}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                resolve(bad)

    def test_every_mode_has_an_explicit_resource_contract(self):
        self.assertEqual(set(RESOURCES), set(MODES))
        self.assertIn("export", RESOURCES["manual_sale"])
        self.assertIn("zappi", RESOURCES["auto_nt"])


class NativePriorityTests(unittest.TestCase):
    def test_house_reserve_shares_compatible_manual_charge(self):
        raw, t, opts, cfg = setup_frame(
            "house_nt", charge_from=1730000000, charge_to=4102444800, charge_target=80
        )
        cfg["enabled"]["manual_charge"] = True
        result = decision_frame(raw, t, opts, cfg, DEFAULT, {}, {})
        self.assertEqual(result["blockers"], [])
        self.assertEqual(result["action"]["kind"], "charge")
        self.assertEqual(result["action"]["owners"], ["manual_charge", "house_nt"])
        from energie_ai_sim.live import LOW
        self.assertEqual(result["action"]["values"][LOW], 99)
        raw[LOW]["state"] = "99"
        ready = decision_frame(raw, t, opts, cfg, DEFAULT, {}, {})
        self.assertEqual(ready["action"]["kind"], "charge")
        raw[LOW]["state"] = "90"
        blocked = decision_frame(raw, t, opts, cfg, DEFAULT, {}, {})
        self.assertEqual(blocked["action"]["kind"], "house")
        self.assertEqual(blocked["action"]["owners"], ["house_nt"])

    def test_sale_does_not_fall_back_to_house_on_failed_safety(self):
        raw, t, opts, cfg = setup_frame("house_nt")
        cfg["enabled"]["manual_sale"] = True
        # The sale evaluator has a valid SOC request, but the BMS may
        # decline the physical sale. It must not silently run house mode.
        result = decision_frame(raw, t, opts, cfg, DEFAULT, {}, {})
        self.assertEqual(result["blockers"], [])
        self.assertNotEqual(
            (result["action"] or {}).get("kind"), "house",
        )
        self.assertTrue(
            result["action"] is None or
            result["action"]["owners"] == ["manual_sale"]
        )

    def test_car_and_house_share_only_a_single_native_action(self):
        raw, t, opts, cfg = setup_frame("auto_nt")
        cfg["enabled"]["house_nt"] = True
        from energie_ai_sim.live import PLUG
        raw[PLUG]["state"] = "EV Connected"
        first = decision_frame(raw, t, opts, cfg, DEFAULT, {}, {})
        # An independently requested household reserve need not wait for FAST.
        self.assertEqual(first["action"]["owners"], ["house_nt"])
        second_raw = copy.deepcopy(raw)
        for row in second_raw.values():
            row["reported"] = t + 30
        second = decision_frame(
            second_raw, t + 30, opts, cfg, DEFAULT, {}, first["memory"]
        )
        self.assertEqual(second["blockers"], [])
        self.assertEqual(second["action"]["kind"], "car")
        self.assertEqual(second["action"]["owners"], ["auto_nt", "house_nt"])
        from energie_ai_sim.live import LOW
        self.assertEqual(second["action"]["values"][LOW], 99)

    def test_waiting_car_never_takes_over_unowned_fast_or_grid(self):
        from energie_ai_sim.live import PLUG, ZAPPI, CHARGING, n
        raw,t,opts,cfg=setup_frame("auto_nt")
        cfg["enabled"]["house_nt"]=True
        raw[PLUG]["state"]="EV Connected"
        raw[ZAPPI]["state"]="Fast"
        self.assertIsNone(decision_frame(raw,t,opts,cfg,DEFAULT,{}, {})["action"])
        raw[ZAPPI]["state"]="Stopped"
        raw[CHARGING[0]]["state"]="Grid"
        self.assertIsNone(decision_frame(raw,t,opts,cfg,DEFAULT,{}, {})["action"])
        raw[CHARGING[0]]["state"]="Disabled"
        raw[n.BP]["state"]="-1000"
        self.assertIsNone(decision_frame(raw,t,opts,cfg,DEFAULT,{}, {})["action"])

    def test_manual_sale_exclusive_even_with_car_and_manual_charge(self):
        from energie_ai_sim.live import PLUG, EXPORT, LOW
        raw,t,opts,cfg=setup_frame("manual_sale",charge_from=1730000000,charge_to=4102444800)
        cfg["enabled"].update(auto_nt=True,house_nt=True,manual_charge=True,battery_ai=True)
        raw[PLUG]["state"]="EV Connected"
        result=decision_frame(raw,t,opts,cfg,DEFAULT,{}, {})
        self.assertEqual(result["action"]["owners"], ["manual_sale"])
        self.assertEqual(set(result["action"]["values"]),{LOW,EXPORT})

    def test_retired_helper_does_not_block_current_priorities(self):
        raw, t, opts, cfg = setup_frame("house_nt")
        from energie_ai_sim.live import STOP
        expected = decision_frame(raw, t, opts, cfg, DEFAULT, {}, {})
        self.assertIsNotNone(expected["action"])
        raw[STOP] = {"state": "on", "reported": t}
        result = decision_frame(raw, t, opts, cfg, DEFAULT, {}, {})
        self.assertEqual(result, expected)


if __name__ == "__main__":
    unittest.main()
