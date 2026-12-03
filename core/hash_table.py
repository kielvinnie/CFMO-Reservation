"""
Hash table with separate chaining (proposal data structure #2).

EagleSpace's main index uses the key "ROOM|DATE" (for example
"CTC 102|2026-12-03"). The value is that room's bookings for that day, so the
conflict check only has to look at k bookings instead of all n records.

Collisions are handled by chaining: every bucket holds a chain of entries,
and each chain is a DynamicArray (proposal data structure #1). When the table
gets more than 75% full it doubles its bucket count and re-inserts every
entry (rehashing).
"""

from .dynamic_array import DynamicArray


class _Entry:
    """A key-value pair stored inside a bucket's chain."""

    __slots__ = ("key", "value")

    def __init__(self, key, value):
        self.key = key
        self.value = value


class HashTable:
    """String-keyed hash table using separate chaining.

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
        self._buckets = [None] * capacity   # raw block; each slot is None or a DynamicArray chain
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
        """Return the entry for ``key`` or None, counting probes. O(1 + chain length)."""
        self.last_probes = 0
        chain = self._buckets[self._bucket_index(key)]
        if chain is None:
            return None
        for entry in chain:
            self.last_probes += 1
            if entry.key == key:
                return entry
        return None

    def put(self, key, value):
        """Insert or replace the value stored under ``key``. O(1) average."""
        entry = self._find_entry(key)
        if entry is not None:
            entry.value = value
            return
        index = self._bucket_index(key)
        if self._buckets[index] is None:
            self._buckets[index] = DynamicArray()
        self._buckets[index].append(_Entry(key, value))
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
        """Delete ``key``. Returns True if it was present. O(1) average."""
        index = self._bucket_index(key)
        chain = self._buckets[index]
        if chain is None:
            return False
        position = -1
        for i in range(len(chain)):           # linear search along the chain
            if chain[i].key == key:
                position = i
                break
        if position == -1:
            return False
        chain.remove_at(position)
        if chain.is_empty():
            self._buckets[index] = None
        self._size -= 1
        return True

    def _resize(self, new_capacity):
        """Move every entry into a table with ``new_capacity`` buckets. O(n + m)."""
        old_buckets = self._buckets
        self._capacity = new_capacity
        self._buckets = [None] * new_capacity
        self._size = 0
        for chain in old_buckets:
            if chain is None:
                continue
            for entry in chain:
                index = self._bucket_index(entry.key)
                if self._buckets[index] is None:
                    self._buckets[index] = DynamicArray()
                self._buckets[index].append(entry)
                self._size += 1
        self.resize_count += 1

    # --------------------------------------------------------- iteration
    def items(self):
        """Yield (key, value) pairs in bucket order. O(n + m)."""
        for chain in self._buckets:
            if chain is None:
                continue
            for entry in chain:
                yield entry.key, entry.value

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
        for chain in self._buckets:
            lengths.append(0 if chain is None else len(chain))
        return lengths

    def longest_chain(self):
        longest = 0
        for length in self.bucket_lengths():
            if length > longest:
                longest = length
        return longest

    def used_buckets(self):
        used = 0
        for chain in self._buckets:
            if chain is not None:
                used += 1
        return used

    def __repr__(self):
        return f"HashTable(size={self._size}, buckets={self._capacity})"
