"""Tests for the hand-written data structures."""

import unittest

from core.dynamic_array import DynamicArray
from core.graph import Graph
from core.hash_table import HashTable


class DynamicArrayTests(unittest.TestCase):
    def test_append_past_capacity_doubles(self):
        arr = DynamicArray(4)
        for i in range(5):
            arr.append(i)
        self.assertEqual(len(arr), 5)
        self.assertEqual(arr.capacity, 8)
        self.assertEqual(arr.resize_count, 1)
        self.assertEqual(arr.to_list(), [0, 1, 2, 3, 4])

    def test_index_out_of_range_raises(self):
        arr = DynamicArray.from_iterable([1, 2, 3])
        with self.assertRaises(IndexError):
            arr.get(3)
        with self.assertRaises(IndexError):
            arr.get(-1)
        with self.assertRaises(IndexError):
            DynamicArray().pop()

    def test_insert_and_remove_shift_elements(self):
        arr = DynamicArray.from_iterable(["a", "c", "d"])
        arr.insert_at(1, "b")
        self.assertEqual(arr.to_list(), ["a", "b", "c", "d"])
        self.assertEqual(arr.remove_at(0), "a")
        self.assertEqual(arr.to_list(), ["b", "c", "d"])
        self.assertEqual(arr.pop(), "d")
        self.assertEqual(arr.to_list(), ["b", "c"])

    def test_copy_is_independent(self):
        arr = DynamicArray.from_iterable([1, 2])
        clone = arr.copy()
        clone.append(3)
        clone[0] = 99
        self.assertEqual(arr.to_list(), [1, 2])


class HashTableTests(unittest.TestCase):
    def test_put_get_update_remove(self):
        table = HashTable()
        table.put("CTC 102|2026-12-03", "first")
        table.put("CTC 102|2026-12-03", "second")
        self.assertEqual(table.get("CTC 102|2026-12-03"), "second")
        self.assertEqual(len(table), 1)
        self.assertIsNone(table.get("missing"))
        self.assertEqual(table.get("missing", 0), 0)
        self.assertTrue(table.remove("CTC 102|2026-12-03"))
        self.assertFalse(table.remove("CTC 102|2026-12-03"))
        self.assertEqual(len(table), 0)

    def test_forced_collisions_still_work(self):
        # Huge load factor limit so the single bucket never resizes.
        table = HashTable(capacity=1)
        table.MAX_LOAD_FACTOR = 1000
        for i in range(20):
            table.put(f"key{i}", i)
        self.assertEqual(table.longest_chain(), 20)
        for i in range(20):
            self.assertEqual(table.get(f"key{i}"), i)
        table.remove("key7")
        self.assertIsNone(table.get("key7"))
        self.assertEqual(table.get("key8"), 8)

    def test_collisions_are_chained_in_a_linked_list(self):
        table = HashTable(capacity=1)                       # every key shares bucket 0
        table.MAX_LOAD_FACTOR = 1000
        for key in ("a", "b", "c"):
            table.put(key, key.upper())
        first = table._buckets[0]
        self.assertEqual((first.key, first.next.key, first.next.next.key), ("c", "b", "a"))   # newest first
        self.assertIsNone(first.next.next.next)
        # Remove the middle, the first and the last node of the chain.
        for key, left in (("b", ["c", "a"]), ("c", ["a"]), ("a", [])):
            self.assertTrue(table.remove(key))
            chain, node = [], table._buckets[0]
            while node is not None:
                chain.append(node.key)
                node = node.next
            self.assertEqual(chain, left)
        self.assertEqual(table.used_buckets(), 0)

    def test_resizes_when_more_than_three_quarters_full(self):
        table = HashTable(capacity=4)
        for i in range(4):
            table.put(str(i), i)
        self.assertEqual(table.capacity, 8)
        self.assertEqual(table.resize_count, 1)
        for key in ("0", "1", "2", "3"):
            self.assertEqual(table.get(key), int(key))            # every key survived the rehash

    def test_hash_is_deterministic(self):
        self.assertEqual(HashTable.hash_string("SOM 111|2026-12-01", 64),
                         HashTable.hash_string("SOM 111|2026-12-01", 64))


class GraphTests(unittest.TestCase):
    def test_bfs_visits_buildings_in_order_of_hops(self):
        graph = Graph()
        for u, v in [("A", "B"), ("A", "C"), ("B", "D"), ("C", "D"), ("D", "E")]:
            graph.add_edge(u, v)
        graph.add_edge("A", "B")                            # repeated edge is ignored
        order = graph.bfs("A").to_list()
        self.assertEqual(order[0], ("A", 0))
        self.assertEqual(order[1:3], [("B", 1), ("C", 1)])         # neighbours, in the order they were linked
        self.assertEqual(order[3], ("D", 2))
        self.assertEqual(order[4], ("E", 3))
        self.assertEqual(graph.edge_count, 5)

    def test_bfs_from_unknown_vertex_is_empty(self):
        self.assertEqual(len(Graph().bfs("Nowhere")), 0)

    def test_bfs_reaches_only_connected_buildings(self):
        graph = Graph()
        graph.add_edge("A", "B")
        graph.add_edge("B", "C")
        graph.add_vertex("Island")
        self.assertEqual(graph.bfs("A").to_list(), [("A", 0), ("B", 1), ("C", 2)])
        self.assertEqual(graph.bfs("Island").to_list(), [("Island", 0)])

    def test_self_loops_are_ignored(self):
        graph = Graph()
        graph.add_edge("A", "A")
        self.assertEqual(graph.edge_count, 0)
        self.assertFalse(graph.has_vertex("A"))
