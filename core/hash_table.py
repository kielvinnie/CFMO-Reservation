"""
Hash table with separate chaining (proposal data structure #2).

EagleSpace's main index uses the key "ROOM|DATE" (for example
"CTC 102|2026-12-03"). The value is that room's bookings for that day, so the
conflict check only has to look at k bookings instead of all n records.

Collisions are handled by chaining through linked lists, as in the proposal:
every bucket points to the first node of a singly linked list, and each node
holds one key, its value and a link to the next node. When the table gets
more than 75% full it doubles its bucket count and re-inserts every entry
(rehashing).
"""

from .dynamic_array import DynamicArray


class _Node:
    """One link in a bucket's chain: a key, its value, and the next node (or None)."""

    __slots__ = ("key", "value", "next")

    def __init__(self, key, value, next_node=None):
        self.key = key
        self.value = value
        self.next = next_node


class HashTable:
    """String-keyed hash table using separate chaining with linked lists.

    Time complexity (n entries, m buckets, load factor a = n / m):
        put / get / remove ....... O(1) on average (O(1 + a)); O(n) worst case
                                   if every key lands in the same bucket
        resize (rehash) .......... O(n), happens only when a > 0.75
        iteration ................ O(n + m)
    Space complexity: O(n + m).
    """

    MAX_LOAD_FACTOR = 0.75

    def __init__(self, capacity=16):
        if capacity < 1:
            raise ValueError("capacity must be at least 1")
        self._capacity = capacity
        self._buckets = [None] * capacity   # raw block; each slot is None or the first node of a chain
        self._size = 0
        self.resize_count = 0
        self.last_probes = 0                # entries compared during the last lookup

    # ------------------------------------------------------------ hashing
    @staticmethod
    def hash_string(text, bucket_count):
        """Polynomial rolling hash: h = h * 31 + code(ch), kept to 32 bits.

        Written by hand (instead of Python's built-in ``hash``) so the same key
        always lands in the same bucket, which keeps the Under the Hood page and
        the tests repeatable. O(length of text).
        """
        h = 0
        for ch in text:
            h = (h * 31 + ord(ch)) & 0xFFFFFFFF
        return h % bucket_count

    def _bucket_index(self, key):
        return self.hash_string(str(key), self._capacity)

    # ----------------------------------------------------------- basics
    def __len__(self):
        return self._size

    @property
    def capacity(self):
        """Number of buckets."""
        return self._capacity

    @property
    def load_factor(self):
        return self._size / self._capacity

    def _find_entry(self, key):
        """Walk the bucket's chain to the node for ``key`` (or None), counting probes.

        O(1 + chain length).
        """
        self.last_probes = 0
        node = self._buckets[self._bucket_index(key)]
        while node is not None:
            self.last_probes += 1
            if node.key == key:
                return node
            node = node.next
        return None

    def put(self, key, value):
        """Insert or replace the value stored under ``key``. O(1) average.

        A new key becomes the first node of its bucket's chain (O(1)).
        """
        node = self._find_entry(key)
        if node is not None:
            node.value = value
            return
        index = self._bucket_index(key)
        self._buckets[index] = _Node(key, value, self._buckets[index])
        self._size += 1
        if self.load_factor > self.MAX_LOAD_FACTOR:
            self._resize(2 * self._capacity)

    def get(self, key, default=None):
        """Return the value stored under ``key`` (or ``default``). O(1) average."""
        entry = self._find_entry(key)
        return default if entry is None else entry.value

    def contains(self, key):
        return self._find_entry(key) is not None

    def __contains__(self, key):
        return self.contains(key)

    def remove(self, key):
        """Delete ``key``. Returns True if it was present. O(1) average.

        Walks the chain keeping the previous node, then links around the
        node being removed.
        """
        index = self._bucket_index(key)
        previous, node = None, self._buckets[index]
        while node is not None and node.key != key:
            previous, node = node, node.next
        if node is None:
            return False
        if previous is None:
            self._buckets[index] = node.next      # removing the first node
        else:
            previous.next = node.next
        self._size -= 1
        return True

    def _resize(self, new_capacity):
        """Move every node into a table with ``new_capacity`` buckets. O(n + m)."""
        old_buckets = self._buckets
        self._capacity = new_capacity
        self._buckets = [None] * new_capacity
        for node in old_buckets:
            while node is not None:
                following = node.next
                index = self._bucket_index(node.key)
                node.next = self._buckets[index]  # relink at the front of its new chain
                self._buckets[index] = node
                node = following
        self.resize_count += 1

    # --------------------------------------------------------- iteration
    def items(self):
        """Yield (key, value) pairs, bucket by bucket along each chain. O(n + m)."""
        for node in self._buckets:
            while node is not None:
                yield node.key, node.value
                node = node.next

    def keys(self):
        for key, _ in self.items():
            yield key

    def values(self):
        for _, value in self.items():
            yield value

    # ------------------------------------------------------ diagnostics
    def bucket_lengths(self):
        """Return a DynamicArray with the chain length of every bucket. O(n + m)."""
        lengths = DynamicArray(self._capacity)
        for node in self._buckets:
            length = 0
            while node is not None:
                length += 1
                node = node.next
            lengths.append(length)
        return lengths

    def longest_chain(self):
        longest = 0
        for length in self.bucket_lengths():
            if length > longest:
                longest = length
        return longest

    def used_buckets(self):
        used = 0
        for node in self._buckets:
            if node is not None:
                used += 1
        return used

    def __repr__(self):
        return f"HashTable(size={self._size}, buckets={self._capacity})"
