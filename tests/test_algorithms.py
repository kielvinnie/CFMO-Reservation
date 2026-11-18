"""Tests for the searching and sorting algorithms."""

import math
import random
import unittest

from core.counter import OpCounter
from core.dynamic_array import DynamicArray
from core.searching import binary_search, linear_search, linear_search_first, lower_bound
from core.sorting import bubble_sort, insert_sorted, insertion_sort, merge_sort, quick_sort, selection_sort
from core.timeutil import clock, overlaps, span, to_minutes

SORTS = (merge_sort, quick_sort, insertion_sort, bubble_sort, selection_sort)


def arr(values):
    return DynamicArray.from_iterable(values)


class SortingTests(unittest.TestCase):
    CASES = {
        "empty": [],
        "one item": [7],
        "already sorted": [1, 2, 3, 4, 5],
        "reversed": [5, 4, 3, 2, 1],
        "duplicates": [3, 1, 3, 2, 1, 3],
    }

    def test_every_sort_handles_edge_cases(self):
        for sort in SORTS:
            for name, values in self.CASES.items():
                with self.subTest(sort=sort.__name__, case=name):
                    self.assertEqual(sort(arr(values)).to_list(), sorted(values))

    def test_every_sort_matches_random_data(self):
        rng = random.Random(30)
        for sort in SORTS:
            values = [rng.randint(0, 50) for _ in range(300)]
            with self.subTest(sort=sort.__name__):
                self.assertEqual(sort(arr(values)).to_list(), sorted(values))

    def test_sorts_leave_input_unchanged(self):
        values = [3, 1, 2]
        data = arr(values)
        for sort in SORTS:
            sort(data)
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

    def test_insert_sorted_places_item_and_returns_index(self):
        data = arr([1, 3, 5])
        self.assertEqual(insert_sorted(data, 4), 2)
        self.assertEqual(insert_sorted(data, 0), 0)
        self.assertEqual(insert_sorted(data, 9), 5)
        self.assertEqual(data.to_list(), [0, 1, 3, 4, 5, 9])

    def test_insert_sorted_is_stable_for_equal_keys(self):
        data = arr([(1, "a"), (2, "b")])
        insert_sorted(data, (1, "c"), key=lambda p: p[0])
        self.assertEqual(data.to_list(), [(1, "a"), (1, "c"), (2, "b")])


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

    def test_binary_search(self):
        data = arr([2, 4, 6, 8, 10, 12])
        self.assertEqual(binary_search(data, 2), 0)
        self.assertEqual(binary_search(data, 12), 5)
        self.assertEqual(binary_search(data, 8), 3)
        self.assertEqual(binary_search(data, 7), -1)
        self.assertEqual(binary_search(arr([]), 1), -1)

    def test_lower_bound(self):
        data = [1, 3, 3, 5, 9]
        self.assertEqual(lower_bound(len(data), lambda i: data[i] >= 3), 1)
        self.assertEqual(lower_bound(len(data), lambda i: data[i] >= 0), 0)
        self.assertEqual(lower_bound(len(data), lambda i: data[i] >= 10), 5)
        counter = OpCounter()
        lower_bound(1024, lambda i: i >= 700, counter)
        self.assertLessEqual(counter.count, 11)              # about log2(1024)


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


if __name__ == "__main__":
    unittest.main()
