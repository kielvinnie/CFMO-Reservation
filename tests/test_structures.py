"""Tests for the hand-written data structures."""

import random
import unittest

from core.bst import BinarySearchTree
from core.dynamic_array import DynamicArray
from core.fifo_queue import Queue
from core.graph import Graph
from core.hash_table import HashTable
from core.linked_list import LinkedList
from core.min_heap import MinHeap
from core.stack import Stack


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


class LinkedListTests(unittest.TestCase):
    def test_append_push_pop(self):
        items = LinkedList()
        items.append(2)
        items.push_front(1)
        items.append(3)
        self.assertEqual(list(items), [1, 2, 3])
        self.assertEqual(items.pop_front(), 1)
        self.assertEqual(len(items), 2)

    def test_remove_head_middle_and_tail(self):
        items = LinkedList()
        for value in "abcde":
            items.append(value)
        self.assertEqual(items.remove_first(lambda v: v == "a"), "a")    # head
        self.assertEqual(items.remove_first(lambda v: v == "c"), "c")    # middle
        self.assertEqual(items.remove_first(lambda v: v == "e"), "e")    # tail
        self.assertIsNone(items.remove_first(lambda v: v == "z"))
        items.append("f")                       # tail pointer must still be right
        self.assertEqual(list(items), ["b", "d", "f"])

    def test_find(self):
        items = LinkedList()
        for value in (5, 8, 13):
            items.append(value)
        self.assertEqual(items.find(lambda v: v > 6), 8)
        self.assertIsNone(items.find(lambda v: v > 100))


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

    def test_resizes_when_more_than_three_quarters_full(self):
        table = HashTable(capacity=4)
        for i in range(4):
            table.put(str(i), i)
        self.assertEqual(table.capacity, 8)
        self.assertEqual(table.resize_count, 1)
        self.assertEqual(sorted(table.keys()), ["0", "1", "2", "3"])

    def test_hash_is_deterministic(self):
        self.assertEqual(HashTable.hash_string("SOM 111|2026-12-01", 64),
                         HashTable.hash_string("SOM 111|2026-12-01", 64))


class QueueAndStackTests(unittest.TestCase):
    def test_queue_is_first_in_first_out(self):
        queue = Queue()
        for name in ("Ana", "Ben", "Cara"):
            queue.enqueue(name)
        self.assertEqual(queue.peek(), "Ana")
        self.assertEqual([queue.dequeue() for _ in range(3)], ["Ana", "Ben", "Cara"])
        with self.assertRaises(IndexError):
            queue.dequeue()

    def test_queue_snapshot_round_trip(self):
        queue = Queue()
        for i in range(3):
            queue.enqueue(i)
        copy = Queue.from_snapshot(queue.snapshot())
        self.assertEqual(list(copy), [0, 1, 2])

    def test_stack_is_last_in_first_out(self):
        stack = Stack()
        for i in range(3):
            stack.push(i)
        self.assertEqual(list(stack), [2, 1, 0])    # top first
        self.assertEqual(stack.pop(), 2)
        self.assertEqual(stack.peek(), 1)
        stack.pop()
        stack.pop()
        with self.assertRaises(IndexError):
            stack.pop()


class MinHeapTests(unittest.TestCase):
    def test_push_pop_returns_sorted_order(self):
        rng = random.Random(1)
        values = [rng.randint(0, 1000) for _ in range(200)]
        heap = MinHeap()
        for i, value in enumerate(values):
            heap.push((value, i), value)
        popped = [heap.pop()[1] for _ in range(len(values))]
        self.assertEqual(popped, sorted(values))
        with self.assertRaises(IndexError):
            heap.pop()

    def test_heapify_builds_valid_heap(self):
        pairs = [((v, i), v) for i, v in enumerate([9, 4, 7, 1, 8, 2])]
        heap = MinHeap.heapify(pairs)
        self.assertEqual(heap.peek()[1], 1)
        self.assertEqual([heap.pop()[1] for _ in range(6)], [1, 2, 4, 7, 8, 9])


class BinarySearchTreeTests(unittest.TestCase):
    def setUp(self):
        codes = sorted(f"R{i:03d}" for i in range(127))
        self.tree = BinarySearchTree.build_balanced(
            DynamicArray.from_iterable((code.casefold(), code) for code in codes))
        self.codes = codes

    def test_balanced_build_has_log_height(self):
        self.assertEqual(len(self.tree), 127)
        self.assertEqual(self.tree.height(), 7)            # log2(128) = 7

    def test_search_hits_and_misses(self):
        self.assertEqual(self.tree.search("R042"), "R042")
        self.assertEqual(self.tree.search("r042"), "R042")  # case-insensitive
        self.assertIsNone(self.tree.search("R999"))

    def test_in_order_is_alphabetical(self):
        self.assertEqual(self.tree.in_order().to_list(), self.codes)
        self.assertEqual(len(self.tree.pre_order()), 127)
        self.assertEqual(len(self.tree.post_order()), 127)

    def test_inserting_sorted_keys_makes_a_tall_tree(self):
        skewed = BinarySearchTree()
        for code in self.codes[:20]:
            skewed.insert(code, code)
        self.assertEqual(skewed.height(), 20)               # why we build it balanced
        with self.assertRaises(KeyError):
            skewed.insert("R000", "dup")


class GraphTests(unittest.TestCase):
    def test_bfs_visits_nearest_first(self):
        graph = Graph()
        for u, v in [("A", "B"), ("A", "C"), ("B", "D"), ("C", "D"), ("D", "E")]:
            graph.add_edge(u, v)
        graph.add_edge("A", "B")                            # repeated edge is ignored
        order = graph.bfs("A").to_list()
        self.assertEqual(order[0], ("A", 0))
        self.assertEqual(set(order[1:3]), {("B", 1), ("C", 1)})
        self.assertEqual(order[3], ("D", 2))
        self.assertEqual(order[4], ("E", 3))
        self.assertEqual(graph.edge_count, 5)

    def test_bfs_from_unknown_vertex_is_empty(self):
        self.assertEqual(len(Graph().bfs("Nowhere")), 0)

    def test_shortest_path_takes_the_shortest_walk(self):
        graph = Graph()
        for u, v, metres in (("CTC", "SOM", 40), ("SOM", "Faura", 130), ("CTC", "SEC", 75),
                             ("SEC", "Schmitt", 105), ("Schmitt", "Faura", 60), ("CTC", "Faura", 300)):
            graph.add_edge(u, v, metres)
        # CTC-Faura directly is 300 m; via SOM it's 170 m; via SEC and Schmitt it's 240 m.
        route, metres = graph.shortest_path("CTC", "Faura")
        self.assertEqual(list(route), ["CTC", "SOM", "Faura"])
        self.assertEqual(metres, 170)
        route, metres = graph.shortest_path("Faura", "CTC")
        self.assertEqual(list(route), ["Faura", "SOM", "CTC"])
        self.assertEqual(graph.shortest_path("SOM", "SOM")[1], 0)
        self.assertEqual(list(graph.shortest_path("SOM", "SOM")[0]), ["SOM"])

    def test_fewer_buildings_is_not_always_shorter(self):
        graph = Graph()
        graph.add_edge("A", "D", 500)                     # one long hop
        graph.add_edge("A", "B", 100)
        graph.add_edge("B", "C", 100)
        graph.add_edge("C", "D", 100)                     # three short hops: 300 m
        self.assertEqual(list(graph.shortest_path("A", "D")[0]), ["A", "B", "C", "D"])
        self.assertEqual(graph.weight("D", "A"), 500)

    def test_shortest_path_when_there_is_no_route(self):
        graph = Graph()
        graph.add_edge("A", "B")
        graph.add_vertex("Island")
        self.assertIsNone(graph.shortest_path("A", "Island")[1])
        self.assertEqual(len(graph.shortest_path("A", "Island")[0]), 0)
        self.assertEqual(len(graph.shortest_path("A", "Nowhere")[0]), 0)

if __name__ == "__main__":
    unittest.main()
