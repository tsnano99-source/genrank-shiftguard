"""Boundary-value tests for shiftguard_core.stats_engine (unittest).

Run from the project root:
    python3 -m unittest discover -s shiftguard_core -p "test_*.py" -v
"""

from __future__ import annotations

import math
import unittest

from shiftguard_core.stats_engine import (
    BASELINE_DELTA_THRESHOLD,
    INSUFFICIENT_SAMPLE,
    NOISE,
    ROBUST_Z_THRESHOLD,
    SIGNAL,
    Z_95,
    classify_shift,
    mad_robust_z_score,
    median,
    median_absolute_deviation,
    spearman_rho,
    wilson_score_interval,
    wilson_separated,
)


class WilsonTests(unittest.TestCase):
    def test_default_z_is_95_percent(self):
        self.assertAlmostEqual(Z_95, 1.959963984540054, places=15)

    def test_five_of_five_lower_bound_is_56_6_percent(self):
        w = wilson_score_interval(5, 5)
        self.assertAlmostEqual(w.lower, 0.565518, places=5)
        self.assertEqual(w.upper, 1.0)  # never exceeds 1
        self.assertLess(w.lower, w.center)

    def test_zero_of_five_upper_bound_is_43_4_percent(self):
        w = wilson_score_interval(0, 5)
        self.assertEqual(w.lower, 0.0)
        self.assertAlmostEqual(w.upper, 0.434482, places=5)

    def test_one_of_one(self):
        w = wilson_score_interval(1, 1)
        self.assertAlmostEqual(w.lower, 0.206549, places=5)
        self.assertEqual(w.upper, 1.0)

    def test_symmetry_around_half(self):
        w = wilson_score_interval(50, 100)
        self.assertAlmostEqual(w.lower, 1.0 - w.upper, places=12)
        self.assertAlmostEqual(w.center, 0.5, places=12)

    def test_small_sample_real_case(self):
        one = wilson_score_interval(1, 126)
        many = wilson_score_interval(29, 126)
        self.assertAlmostEqual(one.lower, 0.001402, places=5)
        self.assertAlmostEqual(one.upper, 0.043587, places=5)
        self.assertAlmostEqual(many.lower, 0.165301, places=5)
        self.assertAlmostEqual(many.upper, 0.310984, places=5)
        self.assertFalse(one.overlaps(many))

    def test_n_zero_is_safe_and_uninformative(self):
        w = wilson_score_interval(0, 0)
        self.assertEqual((w.lower, w.upper, w.center), (0.0, 1.0, 0.5))
        self.assertEqual(w.as_dict()["point"], None)
        # an n=0 interval overlaps everything (never a basis for separation)
        other = wilson_score_interval(10, 126)
        self.assertTrue(w.overlaps(other))
        self.assertFalse(wilson_separated(w, other))

    def test_invalid_counts_raise(self):
        with self.assertRaises(ValueError):
            wilson_score_interval(-1, 10)
        with self.assertRaises(ValueError):
            wilson_score_interval(11, 10)

    def test_interval_always_inside_unit_range(self):
        for n in (1, 2, 3, 10, 126, 1000):
            for k in range(0, n + 1):
                w = wilson_score_interval(k, n)
                self.assertGreaterEqual(w.lower, 0.0)
                self.assertLessEqual(w.upper, 1.0)
                self.assertLessEqual(w.lower, w.center)
                self.assertLessEqual(w.center, w.upper)

    def test_separation_helper_handles_none(self):
        a = wilson_score_interval(29, 126)
        self.assertIsNone(wilson_separated(a, None))
        self.assertIsNone(wilson_separated(None, None))


class RobustZTests(unittest.TestCase):
    def test_median_odd_even(self):
        self.assertEqual(median([3, 1, 2]), 2)
        self.assertEqual(median([4, 1, 3, 2]), 2.5)

    def test_mad_basic(self):
        self.assertEqual(median_absolute_deviation([1, 2, 3, 4, 100]), 1.0)
        self.assertEqual(median_absolute_deviation([1, 2, 3, 4, 5], 3), 1.0)

    def test_formula(self):
        rz = mad_robust_z_score([1, 2, 3, 4, 5], 10)
        self.assertEqual(rz.status, "ok")
        self.assertAlmostEqual(rz.median, 3.0)
        self.assertAlmostEqual(rz.mad, 1.0)
        self.assertAlmostEqual(rz.z, 0.6745 * (10 - 3) / 1.0, places=12)
        self.assertAlmostEqual(rz.z, 4.7215, places=4)
        self.assertTrue(rz.is_outlier())
        self.assertFalse(rz.is_outlier(5.0))

    def test_negative_direction(self):
        rz = mad_robust_z_score([10, 11, 12, 13, 14], 1)
        self.assertLess(rz.z, 0)
        self.assertTrue(rz.is_outlier(ROBUST_Z_THRESHOLD))

    def test_insufficient_sample_below_four(self):
        for vals in ([], [5], [5, 6], [5, 6, 7]):
            rz = mad_robust_z_score(vals, 99)
            self.assertEqual(rz.status, "insufficient_sample")
            self.assertIsNone(rz.z)
            self.assertFalse(rz.is_outlier())
        self.assertEqual(mad_robust_z_score([5], 99).n, 1)

    def test_exactly_four_points_is_enough(self):
        rz = mad_robust_z_score([10, 10, 11, 12], 50)
        self.assertEqual(rz.status, "ok")
        self.assertEqual(rz.n, 4)
        self.assertTrue(rz.is_outlier())

    def test_zero_mad_stable(self):
        rz = mad_robust_z_score([7, 7, 7, 7, 7], 7)
        self.assertEqual(rz.status, "zero_mad_stable")
        self.assertEqual(rz.z, 0.0)
        self.assertEqual(rz.mad, 0.0)
        self.assertFalse(rz.is_outlier())

    def test_zero_mad_shift_is_outlier_without_division_by_zero(self):
        rz = mad_robust_z_score([7, 7, 7, 7, 7], 9)
        self.assertEqual(rz.status, "zero_mad_shift")
        self.assertIsNone(rz.z)
        self.assertEqual(rz.mad, 0.0)
        self.assertTrue(rz.is_outlier())

    def test_zero_mad_but_too_few_points_stays_insufficient(self):
        rz = mad_robust_z_score([7, 7, 7], 9)
        self.assertEqual(rz.status, "insufficient_sample")
        self.assertFalse(rz.is_outlier())


class SpearmanTests(unittest.TestCase):
    def test_perfect_monotone(self):
        self.assertAlmostEqual(spearman_rho([1, 2, 3, 4], [10, 20, 30, 40]), 1.0)
        self.assertAlmostEqual(spearman_rho([1, 2, 3, 4], [4, 3, 2, 1]), -1.0)

    def test_non_linear_monotone_is_still_one(self):
        self.assertAlmostEqual(spearman_rho([1, 2, 3, 4, 5], [1, 4, 9, 16, 25]), 1.0)

    def test_ties_use_average_ranks(self):
        # x ranks = [1, 2.5, 2.5, 4], y ranks = [1, 2, 3, 4]
        self.assertAlmostEqual(spearman_rho([1, 2, 2, 3], [1, 2, 3, 4]), 0.9486832980505138, places=12)

    def test_constant_series_is_undefined(self):
        self.assertIsNone(spearman_rho([1, 1, 1], [1, 2, 3]))
        self.assertIsNone(spearman_rho([1, 2, 3], [5, 5, 5]))

    def test_too_short_is_undefined(self):
        self.assertIsNone(spearman_rho([1], [2]))
        self.assertIsNone(spearman_rho([], []))

    def test_length_mismatch_raises(self):
        with self.assertRaises(ValueError):
            spearman_rho([1, 2, 3], [1, 2])


class ClassifyShiftTests(unittest.TestCase):
    def _intervals(self):
        narrow_a = wilson_score_interval(60, 100)  # [0.502, 0.691]
        narrow_b = wilson_score_interval(10, 100)  # [0.056, 0.172]
        overlap_a = wilson_score_interval(10, 126)
        overlap_b = wilson_score_interval(7, 126)
        return narrow_a, narrow_b, overlap_a, overlap_b

    def test_small_delta_is_noise_and_not_a_baseline_alarm(self):
        res = classify_shift(1, [10, 11, 10, 12, 11], 30)
        self.assertEqual(res.label, NOISE)
        self.assertFalse(res.baseline_alarm)
        self.assertIn("delta_below_baseline_threshold", res.reasons)

    def test_baseline_threshold_is_two(self):
        self.assertEqual(BASELINE_DELTA_THRESHOLD, 2)
        res = classify_shift(-2, [10, 11, 10, 12, 11], 30)
        self.assertTrue(res.baseline_alarm)

    def test_insufficient_history(self):
        res = classify_shift(-5, [10, 11, 12], 30)
        self.assertEqual(res.label, INSUFFICIENT_SAMPLE)
        self.assertTrue(res.baseline_alarm)
        self.assertTrue(res.reasons[0].startswith("insufficient_history"))

    def test_robust_z_below_threshold_is_noise(self):
        res = classify_shift(-2, [10, 11, 10, 12, 11], 8)  # z = 0.6745*(8-11)/1.0 = -2.02
        self.assertEqual(res.label, NOISE)
        self.assertIn("robust_z_below_threshold:3.5", res.reasons[0])

    def test_outlier_with_overlapping_wilson_is_noise(self):
        _, _, a, b = self._intervals()
        res = classify_shift(
            -4, [10, 10, 11, 12, 13], 40, wilson_self=a, wilson_rival=b
        )
        self.assertEqual(res.label, NOISE)
        self.assertFalse(res.wilson_separated)
        self.assertIn("wilson_ci_overlap", res.reasons)

    def test_outlier_with_disjoint_wilson_is_signal(self):
        a, b, _, _ = self._intervals()
        res = classify_shift(
            -4, [10, 10, 11, 12, 13], 40, wilson_self=a, wilson_rival=b
        )
        self.assertEqual(res.label, SIGNAL)
        self.assertTrue(res.wilson_separated)
        self.assertIn("wilson_ci_disjoint", res.reasons)

    def test_missing_wilson_abstains_by_default(self):
        res = classify_shift(-4, [10, 10, 11, 12, 13], 40)
        self.assertEqual(res.label, SIGNAL)
        self.assertIsNone(res.wilson_separated)
        self.assertIn("wilson_interval_unavailable_abstained", res.reasons)

    def test_missing_wilson_strict_policy_is_insufficient(self):
        res = classify_shift(
            -4, [10, 10, 11, 12, 13], 40, wilson_missing_policy="insufficient"
        )
        self.assertEqual(res.label, INSUFFICIENT_SAMPLE)
        self.assertIn("wilson_interval_unavailable", res.reasons)

    def test_ablation_disable_wilson_gate(self):
        _, _, a, b = self._intervals()
        res = classify_shift(
            -4, [10, 10, 11, 12, 13], 40, wilson_self=a, wilson_rival=b, use_wilson=False
        )
        self.assertEqual(res.label, SIGNAL)

    def test_ablation_disable_mad_gate(self):
        a, b, _, _ = self._intervals()
        # tiny robust z, but MAD gate disabled -> Wilson disjoint still yields SIGNAL
        res = classify_shift(
            -2, [10, 11, 10, 12, 11], 11, wilson_self=a, wilson_rival=b, use_mad=False
        )
        self.assertEqual(res.label, SIGNAL)

    def test_zero_mad_shift_fires(self):
        res = classify_shift(-3, [5, 5, 5, 5, 5], 8)
        self.assertEqual(res.label, SIGNAL)
        self.assertEqual(res.robust.status, "zero_mad_shift")

    def test_zero_mad_stable_does_not_fire(self):
        res = classify_shift(-3, [5, 5, 5, 5, 5], 5)
        self.assertEqual(res.label, NOISE)

    def test_result_is_json_friendly(self):
        a, b, _, _ = self._intervals()
        d = classify_shift(-4, [10, 10, 11, 12, 13], 40, wilson_self=a, wilson_rival=b).as_dict()
        self.assertEqual(d["label"], SIGNAL)
        self.assertIn("z", d["robust"])


if __name__ == "__main__":
    unittest.main()
