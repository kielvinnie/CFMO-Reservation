"""
Binary search tree for the room directory.

Every room is stored under its code ("CTC 102", "SOM 111", ...). The tree
answers "does this room exist and how big is it?" during validation, and an
in-order traversal lists the rooms A to Z for the Room Directory.

The room file is already in alphabetical order. Inserting it one room at a time
would build a tree as tall as a linked list (O(n) search), so the directory is
built with ``build_balanced``: the middle room becomes the root, recursively.
"""

from .counter import tick
from .dynamic_array import DynamicArray
from .fifo_queue import Queue


def normalize_key(code):
    """Room codes are compared case-insensitively and with single spaces."""
    return " ".join(str(code).split()).casefold()


class _TreeNode:
    __slots__ = ("key", "value", "left", "right")

    def __init__(self, key, value):
        self.key = key
        self.value = value
        self.left = None
        self.right = None


class BinarySearchTree:
    """Binary search tree with the invariant: left subtree < node < right subtree.

    Time complexity (h = height):
        search / insert ......... O(h): O(log n) when balanced, O(n) when skewed
        build_balanced .......... O(n) from an already sorted array
        in-order traversal ...... O(n)
    Space complexity: O(n) nodes, plus O(h) recursion stack.
    """

    def __init__(self):
        self.root = None
        self._size = 0

    def __len__(self):
        return self._size

    # ---------------------------------------------------------------- search
    def search(self, key, counter=None):
        """Return the value stored under ``key`` or None.

        Start at the root; go left if the target is smaller, right if larger,
        until the key is found or we fall off the tree. O(h).
        """
        target = normalize_key(key)
        node = self.root
        while node is not None:
            tick(counter)
            if target == node.key:
                return node.value
            node = node.left if target < node.key else node.right
        return None

    def contains(self, key):
        return self.search(key) is not None

    # ---------------------------------------------------------------- insert
    def insert(self, key, value):
        """Insert ``value`` under ``key`` (recursive). Duplicate keys are refused. O(h)."""
        self.root = self._insert(self.root, normalize_key(key), value)
        self._size += 1

    def _insert(self, node, key, value):
        if node is None:                       # base case: empty spot found
            return _TreeNode(key, value)
        if key == node.key:
            raise KeyError(f"duplicate key: {key}")
        if key < node.key:
            node.left = self._insert(node.left, key, value)
        else:
            node.right = self._insert(node.right, key, value)
        return node

    @classmethod
    def build_balanced(cls, sorted_pairs):
        """Build a height-balanced tree from (key, value) pairs sorted by key.

        The middle pair becomes the root; the left half builds the left
        subtree and the right half the right subtree, recursively. O(n).
        """
        tree = cls()
        previous = None
        for key, _ in sorted_pairs:
            current = normalize_key(key)
            if previous is not None and current <= previous:
                raise ValueError("pairs must be sorted by key with no duplicates")
            previous = current

        def build(lo, hi):
            if lo > hi:                          # base case: empty range
                return None
            mid = (lo + hi) // 2
            key, value = sorted_pairs[mid]
            node = _TreeNode(normalize_key(key), value)
            node.left = build(lo, mid - 1)
            node.right = build(mid + 1, hi)
            return node

        tree.root = build(0, len(sorted_pairs) - 1)
        tree._size = len(sorted_pairs)
        return tree

    # ------------------------------------------------------------- traversal
    def in_order(self):
        """Values in ascending key order (left, node, right). O(n)."""
        result = DynamicArray()

        def visit(node):
            if node is None:
                return
            visit(node.left)
            result.append(node.value)
            visit(node.right)

        visit(self.root)
        return result

    def pre_order(self):
        """Values in node, left, right order. O(n)."""
        result = DynamicArray()

        def visit(node):
            if node is None:
                return
            result.append(node.value)
            visit(node.left)
            visit(node.right)

        visit(self.root)
        return result

    def post_order(self):
        """Values in left, right, node order. O(n)."""
        result = DynamicArray()

        def visit(node):
            if node is None:
                return
            visit(node.left)
            visit(node.right)
            result.append(node.value)

        visit(self.root)
        return result

    def filter_in_order(self, predicate):
        """In-order values for which ``predicate(value)`` is true. O(n)."""
        result = DynamicArray()
        for value in self.in_order():
            if predicate(value):
                result.append(value)
        return result

    def height(self):
        """Number of nodes on the longest root-to-leaf path (empty tree = 0). O(n)."""

        def h(node):
            if node is None:
                return 0
            left, right = h(node.left), h(node.right)
            return 1 + (left if left > right else right)

        return h(self.root)

    def levels(self, max_depth=3):
        """Keys level by level (breadth-first), for drawing the top of the tree.

        Returns a DynamicArray of levels; each level is a DynamicArray of
        values (None marks an empty spot so the drawing keeps its shape).
        """
        result = DynamicArray()
        if self.root is None:
            return result
        queue = Queue()
        queue.enqueue((self.root, 0))
        current_depth = -1
        level = None
        while not queue.is_empty():
            node, depth = queue.dequeue()
            if depth >= max_depth:
                break
            if depth != current_depth:
                level = DynamicArray()
                result.append(level)
                current_depth = depth
            level.append(None if node is None else node.value)
            if depth + 1 < max_depth:
                queue.enqueue((None if node is None else node.left, depth + 1))
                queue.enqueue((None if node is None else node.right, depth + 1))
        return result
