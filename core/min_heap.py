"""
Binary min-heap (priority queue).

The dashboard shows the next five upcoming bookings. Instead of sorting all
n future bookings (O(n log n)), EagleSpace builds a min-heap in O(n) and pops
the five smallest in O(5 log n).

Items are (key, value) pairs; the smallest key is always at the top. Keys are
tuples such as (date, start_minute, reference_number), so two different items
never have equal keys.
"""

from .counter import tick
from .dynamic_array import DynamicArray


class MinHeap:
    """Array-based binary min-heap.

    For the item at index i: parent = (i - 1) // 2, children = 2i + 1 and 2i + 2.

    Time complexity:
        push / pop ............ O(log n)
        peek .................. O(1)
        heapify (build) ....... O(n), bottom-up
    Space complexity: O(n).
    """

    def __init__(self, counter=None):
        self._data = DynamicArray()
        self.counter = counter

    def __len__(self):
        return len(self._data)

    def is_empty(self):
        return len(self._data) == 0

    def _less(self, i, j):
        """True if the key at i is smaller than the key at j (one comparison)."""
        tick(self.counter)
        return self._data.get(i)[0] < self._data.get(j)[0]

    def _swap(self, i, j):
        temp = self._data.get(i)
        self._data.set(i, self._data.get(j))
        self._data.set(j, temp)

    def _sift_up(self, i):
        while i > 0:
            parent = (i - 1) // 2
            if self._less(i, parent):
                self._swap(i, parent)
                i = parent
            else:
                break

    def _sift_down(self, i):
        n = len(self._data)
        while True:
            left, right = 2 * i + 1, 2 * i + 2
            smallest = i
            if left < n and self._less(left, smallest):
                smallest = left
            if right < n and self._less(right, smallest):
                smallest = right
            if smallest == i:
                break
            self._swap(i, smallest)
            i = smallest

    def push(self, key, value):
        """Add ``value`` with priority ``key``. O(log n)."""
        self._data.append((key, value))
        self._sift_up(len(self._data) - 1)

    def peek(self):
        """Return (key, value) with the smallest key, without removing it. O(1)."""
        if self.is_empty():
            raise IndexError("peek at an empty heap")
        return self._data.get(0)

    def pop(self):
        """Remove and return (key, value) with the smallest key. O(log n)."""
        if self.is_empty():
            raise IndexError("pop from an empty heap")
        top = self._data.get(0)
        last = self._data.pop()
        if not self.is_empty():
            self._data.set(0, last)
            self._sift_down(0)
        return top

    @classmethod
    def heapify(cls, pairs, counter=None):
        """Build a heap from (key, value) pairs in O(n).

        Sift down every non-leaf node, starting from the last one. Most nodes
        are near the bottom and move only a little, which is why the total
        work is linear rather than O(n log n).
        """
        heap = cls(counter)
        for pair in pairs:
            heap._data.append(pair)
        i = len(heap._data) // 2 - 1
        while i >= 0:
            heap._sift_down(i)
            i -= 1
        return heap

    def as_array(self):
        """The heap's internal array, top first (for the Under the Hood page)."""
        return self._data.copy()

    def __repr__(self):
        return f"MinHeap(size={len(self)})"
