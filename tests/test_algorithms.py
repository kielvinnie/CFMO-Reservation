"""Tests for the searching and sorting algorithms."""

import math
import random
import unittest

from core.counter import OpCounter
from core.dynamic_array import DynamicArray
from core.hash_table import HashTable
from core.searching import linear_search, linear_search_first
from core.sorting import merge_sort
from core.timeutil import clock, overlaps, span, to_minutes


def arr(values):
    return DynamicArray.from_iterable(values)


def in_order(values):
    """True if every item is no bigger than the one after it."""
    for i in range(len(values) - 1):
        if values[i] > values[i + 1]:
            return False
    return True


def tally(values):
    """How many times each value appears (to check nothing was lost or added)."""
    counts = HashTable()
    for value in values:
        counts.put(str(value), counts.get(str(value), 0) + 1)
    return counts


class SortingTests(unittest.TestCase):
    CASES = {
        # input -> expected output
        "empty": ([], []),
        "one item": ([7], [7]),
        "already sorted": ([1, 2, 3, 4, 5], [1, 2, 3, 4, 5]),
        "reversed": ([5, 4, 3, 2, 1], [1, 2, 3, 4, 5]),
        "duplicates": ([3, 1, 3, 2, 1, 3], [1, 1, 2, 3, 3, 3]),
    }

    def test_merge_sort_handles_edge_cases(self):
        for name, (values, expected) in self.CASES.items():
            with self.subTest(case=name):
                self.assertEqual(merge_sort(arr(values)).to_list(), expected)

    def test_merge_sort_on_random_data(self):
        rng = random.Random(30)
        for size in (2, 3, 17, 300):
            values = [rng.randint(0, 50) for _ in range(size)]
            result = merge_sort(arr(values)).to_list()
            with self.subTest(size=size):
                self.assertTrue(in_order(result))
                self.assertEqual(len(result), size)
                before, after = tally(values), tally(result)
                for value in values:
                    self.assertEqual(before.get(str(value)), after.get(str(value)))

    def test_merge_sort_with_a_key_and_descending_order(self):
        values = [("b", 3), ("a", 10), ("c", 1)]
        result = merge_sort(arr(values), key=lambda pair: -pair[1]).to_list()
        self.assertEqual(result, [("a", 10), ("b", 3), ("c", 1)])

    def test_merge_sort_leaves_input_unchanged(self):
        values = [3, 1, 2]
        data = arr(values)
        merge_sort(data)
        self.assertEqual(data.to_list(), values)

    def test_merge_sort_is_stable(self):
        # (key, original order): equal keys must keep their original order.
        pairs = [(2, "a"), (1, "b"), (2, "c"), (1, "d"), (2, "e")]
        result = merge_sort(arr(pairs), key=lambda p: p[0]).to_list()
        self.assertEqual(result, [(1, "b"), (1, "d"), (2, "a"), (2, "c"), (2, "e")])

    def test_merge_sort_comparisons_are_n_log_n(self):
        n = 1024
        counter = OpCounter()
        merge_sort(arr(random.Random(2).sample(range(10 * n), n)), counter=counter)
        self.assertLessEqual(counter.count, n * math.log2(n))


class SearchingTests(unittest.TestCase):
    def test_linear_search_returns_every_match(self):
        data = arr([5, 12, 7, 12, 3])
        counter = OpCounter()
        self.assertEqual(linear_search(data, lambda v: v == 12, counter).to_list(), [12, 12])
        self.assertEqual(counter.count, 5)
        self.assertEqual(linear_search(data, lambda v: v > 100).to_list(), [])

    def test_linear_search_first_stops_early(self):
        counter = OpCounter()
        self.assertEqual(linear_search_first(arr([1, 8, 9]), lambda v: v > 5, counter), 8)
        self.assertEqual(counter.count, 2)
        self.assertIsNone(linear_search_first(arr([]), lambda v: True))


class TimeTests(unittest.TestCase):
    def test_overlap_rule_from_the_proposal(self):
        existing = (to_minutes("13:30"), to_minutes("14:30"))
        cases = {
            ("13:00", "14:00"): True,    # partial overlap at the start
            ("14:00", "15:00"): True,    # partial overlap at the end
            ("13:45", "14:15"): True,    # inside
            ("13:00", "15:00"): True,    # covering
            ("13:30", "14:30"): True,    # exactly the same
            ("12:30", "13:30"): False,   # ends when the other starts
            ("14:30", "15:30"): False,   # starts when the other ends
        }
        for (start, end), expected in cases.items():
            with self.subTest(start=start, end=end):
                self.assertEqual(overlaps(to_minutes(start), to_minutes(end), *existing), expected)

    def test_clock_formatting(self):
        self.assertEqual(clock(870), "2:30 PM")
        self.assertEqual(clock(720), "12:00 PM")
        self.assertEqual(clock(450), "7:30 AM")
        self.assertEqual(span(810, 870), "1:30–2:30 PM")
        self.assertEqual(span(660, 750), "11:00 AM–12:30 PM")

    def test_impossible_times_are_refused(self):
        self.assertEqual(to_minutes("23:59"), 1439)
        for text in ("25:00", "12:60", "-1:00", "noon"):
            with self.assertRaises(ValueError, msg=text):
                to_minutes(text)


if __name__ == "__main__":
    unittest.main()
