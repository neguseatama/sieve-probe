"""The engine: distances, the parity noise, ranks and the status words.

Every value here is an exact fraction on top of the fixed-point logarithm,
so the expectations below are hand-written numbers (six decimals, round
half-up) or exact fraction comparisons.
"""

import sys
import unittest
from fractions import Fraction as F
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from sieve_probe.engine import (  # noqa: E402
    allowance_word, average_distance, common_cells, compare, jsd_cell,
    parity_noise, ranks_and_nearest)
from sieve_probe.fixedmath import format6  # noqa: E402
from sieve_probe.inputs import Observation  # noqa: E402


def side(mapping):
    """Probabilities from {answer: count} with the given total."""
    total = sum(mapping.values())
    return {answer: F(count, total) for answer, count in mapping.items()}


def observation_with(samples):
    """An Observation from [(cell, sample index, answer)] triples."""
    record = Observation()
    for cell, index, answer in samples:
        record.add_sample(cell, index, answer)
    return record


class CellDistance(unittest.TestCase):
    """PB-T01: equal distributions sit at 0, disjoint ones at exactly 1."""

    def test_identical_distributions_have_distance_zero(self):
        one = side({"a": 3, "b": 1})
        self.assertEqual(jsd_cell(one, one), F(0))
        self.assertEqual(format6(jsd_cell(one, one)), "0.000000")

    def test_disjoint_distributions_have_distance_one(self):
        left = side({"a": 5})
        right = side({"b": 5})
        self.assertEqual(jsd_cell(left, right), F(1))
        self.assertEqual(format6(jsd_cell(left, right)), "1.000000")

    def test_disjoint_two_cell_average_stays_one(self):
        cells = ["x", "y"]
        left = {cell: side({"a": 2}) for cell in cells}
        right = {cell: side({"b": 2}) for cell in cells}
        self.assertEqual(average_distance(left, right, cells), F(1))


class HandExample(unittest.TestCase):
    """PB-T02: the hand-calculated example and its symmetry."""

    HALF = side({"a": F(1, 2), "b": F(1, 2)})
    ALL = side({"a": 1})

    def test_hand_example_is_0_311278(self):
        value = jsd_cell(self.HALF, self.ALL)
        self.assertEqual(format6(value), "0.311278")

    def test_symmetry_is_exact(self):
        self.assertEqual(jsd_cell(self.HALF, self.ALL),
                         jsd_cell(self.ALL, self.HALF))

    def test_symmetry_over_three_cells_is_exact(self):
        cells = ["x", "y", "z"]
        left = {cell: side({"a": 2, "b": 1}) for cell in cells}
        right = {cell: side({"a": 1, "b": 3}) for cell in cells}
        self.assertEqual(average_distance(left, right, cells),
                         average_distance(right, left, cells))


class CommonCellRule(unittest.TestCase):
    """PB-T05: a cell that one reference fills with few samples drops out
    for everyone (the total across all inputs stays below the threshold)."""

    def _records(self):
        observation = observation_with(
            [("x", i, "a") for i in range(9)]
            + [("y", i, "a") for i in range(9)])
        first = observation_with(
            [("x", i, "a") for i in range(9)]
            + [("y", i, "a") for i in range(9)])
        # the second reference holds one sample in x and nine in y
        second = observation_with(
            [("x", 0, "b")] + [("y", i, "b") for i in range(9)])
        return observation, first, second

    def test_the_low_cell_is_excluded_for_every_input(self):
        observation, first, second = self._records()
        cells = common_cells(observation, [first, second], 20)
        self.assertEqual(cells, ["y"])

    def test_a_cell_missing_in_one_reference_is_excluded(self):
        observation = observation_with([("x", i, "a") for i in range(10)])
        full = observation_with([("x", i, "a") for i in range(10)])
        partial = observation_with([])  # holds no cells at all
        self.assertEqual(common_cells(observation, [full, partial], 20), [])

    def test_the_threshold_counts_all_inputs_together(self):
        observation = observation_with([("x", i, "a") for i in range(10)])
        other = observation_with([("x", i, "a") for i in range(10)])
        self.assertEqual(common_cells(observation, [other], 20), ["x"])
        self.assertEqual(common_cells(observation, [other], 21), [])


class ParityNoise(unittest.TestCase):
    """PB-T04: the even/odd split, with the expected values written out.

    Cell one holds a,b,a,b: the even samples are all a, the odd ones all b,
    so the split distance is exactly 1. Cell two holds a,a,a,b: the even
    samples are all a, the odd ones are half a and half b, which is the
    hand example (0.31127812445913283). The mean over both cells is
    0.6556390622295664, printed as 0.655639.
    """

    def _observation(self):
        return observation_with(
            [("c1", 0, "a"), ("c1", 1, "b"), ("c1", 2, "a"), ("c1", 3, "b"),
             ("c2", 0, "a"), ("c2", 1, "a"), ("c2", 2, "a"), ("c2", 3, "b")])

    def test_single_disjoint_split_is_exactly_one(self):
        record = observation_with(
            [("c1", 0, "a"), ("c1", 1, "b"), ("c1", 2, "a"), ("c1", 3, "b")])
        self.assertEqual(parity_noise(record.cells, ["c1"]), F(1))

    def test_two_cell_mean_matches_the_written_value(self):
        record = self._observation()
        value = parity_noise(record.cells, ["c1", "c2"])
        self.assertEqual(format6(value), "0.655639")

    def test_a_uniform_record_has_no_noise(self):
        record = observation_with([("c", i, "a") for i in range(20)])
        self.assertEqual(parity_noise(record.cells, ["c"]), F(0))


class Allowance(unittest.TestCase):
    """PB-T06: the boundary of d <= s_obs + s_ref, both sides of it."""

    BASE = F(3, 10)

    def test_equal_to_the_allowance_is_within(self):
        self.assertEqual(allowance_word(self.BASE, self.BASE, F(0)),
                         "within_noise_allowance")
        self.assertEqual(allowance_word(self.BASE, F(1, 5), F(1, 10)),
                         "within_noise_allowance")

    def test_just_above_is_beyond(self):
        above = self.BASE + F(1, 10 ** 12)
        self.assertEqual(allowance_word(above, self.BASE, F(0)),
                         "beyond_noise_allowance")

    def test_just_below_is_within(self):
        below = self.BASE - F(1, 10 ** 12)
        self.assertEqual(allowance_word(below, self.BASE, F(0)),
                         "within_noise_allowance")


class Ranks(unittest.TestCase):
    """PB-T07: ranks on the shared cells and the 1e-9 tie rule."""

    def test_ties_below_the_threshold_share_the_rank(self):
        names = ["a", "b", "c"]
        distances = [F(1, 3), F(1, 3) + F(1, 10 ** 12), F(2, 3)]
        ranks, nearest = ranks_and_nearest(names, distances)
        self.assertEqual(ranks, [1, 1, 3])
        self.assertEqual(nearest, {"a", "b"})

    def test_a_difference_of_exactly_1e9_is_not_a_tie(self):
        names = ["a", "b"]
        distances = [F(1, 3), F(1, 3) + F(1, 10 ** 9)]
        ranks, nearest = ranks_and_nearest(names, distances)
        self.assertEqual(ranks, [1, 2])
        self.assertEqual(nearest, {"a"})

    def test_just_below_the_threshold_is_a_tie(self):
        names = ["a", "b"]
        gap = F(1, 10 ** 9) - F(1, 10 ** 15)
        ranks, nearest = ranks_and_nearest(names, [F(1, 3), F(1, 3) + gap])
        self.assertEqual(ranks, [1, 1])
        self.assertEqual(nearest, {"a", "b"})

    def test_equal_distances_order_by_name(self):
        names = ["b", "a"]
        ranks, nearest = ranks_and_nearest(names, [F(1, 3), F(1, 3)])
        self.assertEqual(ranks, [1, 1])
        self.assertEqual(nearest, {"a", "b"})


class CompareFlow(unittest.TestCase):
    """The full comparison on small records, including too few samples."""

    def _pair(self, answers_obs="a", answers_ref="a"):
        observation = observation_with(
            [("c%d" % c, i, answers_obs) for c in range(10)
             for i in range(20)])
        reference = observation_with(
            [("c%d" % c, i, answers_ref) for c in range(10)
             for i in range(20)])
        reference.name = "only"
        return observation, reference

    def test_identical_records_are_within_and_declared(self):
        observation, reference = self._pair()
        result = compare(observation, [reference], "only", 20, 8)
        self.assertEqual(result["status"], "within_noise_allowance")
        self.assertEqual(result["nearest"], "nearest_is_declared")
        self.assertEqual(format6(result["s_obs"]), "0.000000")

    def test_disjoint_records_are_beyond(self):
        observation, reference = self._pair("a", "b")
        result = compare(observation, [reference], "only", 20, 8)
        self.assertEqual(result["status"], "beyond_noise_allowance")
        self.assertEqual(format6(result["references"][0]["distance"]),
                         "1.000000")

    def test_too_few_cells_reports_the_status_without_distances(self):
        observation = observation_with(
            [("c1", i, "a") for i in range(20)])
        reference = observation_with(
            [("c1", i, "a") for i in range(20)])
        reference.name = "only"
        result = compare(observation, [reference], "only", 20, 8)
        self.assertEqual(result["status"], "too_few_samples")
        self.assertEqual(result["nearest"], "too_few_samples")
        self.assertNotIn("references", result)

    def test_a_low_total_cell_is_dropped_for_every_reference(self):
        # cell c9 holds 9 samples in the observation and 10 in the reference,
        # so the total of 19 stays below the threshold and c9 drops for all
        observation = observation_with(
            [("c%d" % c, i, "a") for c in range(9) for i in range(20)]
            + [("c9", i, "a") for i in range(9)])
        reference = observation_with(
            [("c%d" % c, i, "a") for c in range(9) for i in range(20)]
            + [("c9", i, "a") for i in range(10)])
        reference.name = "only"
        result = compare(observation, [reference], "only", 20, 8)
        self.assertEqual(result["cells"],
                         ["c%d" % c for c in range(9)])


if __name__ == "__main__":
    unittest.main()
