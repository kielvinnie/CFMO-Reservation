"""
Dynamic array (proposal data structure #1).

EagleSpace stores every reservation record in a DynamicArray. A record's
reference number comes from its position (ES-0001 is position 0), so looking a
record up by reference is a single O(1) index access.

Python's list is used only as a raw, fixed-size block of slots
(``[None] * capacity``). Growing, shifting and copying are all done here by hand
so that their cost is visible and can be analysed.
"""


class DynamicArray:
    """A growable array that doubles its capacity when it runs out of room.

    Time complexity:
        get / set by index ........ O(1)
        append .................... O(1) amortised, O(n) on the append that resizes
        pop (from the end) ........ O(1)
        insert_at / remove_at ..... O(n), because later elements shift
        iteration ................. O(n)
    Space complexity:
        O(capacity); after the first resize n <= capacity <= 2n, so O(n).
    """

    def __init__(self, capacity=4):
        if capacity < 1:
            raise ValueError("capacity must be at least 1")
        self._capacity = capacity
        self._size = 0
        self._block = [None] * capacity   # raw fixed-size storage
        self.resize_count = 0             # how many times we had to grow

    # ------------------------------------------------------------------ basics
    def __len__(self):
        return self._size

    @property
    def capacity(self):
        """Number of slots currently reserved (used + free)."""
        return self._capacity

    def is_empty(self):
        return self._size == 0

    def _check_index(self, index):
        if not 0 <= index < self._size:
            raise IndexError(f"index {index} is out of range for an array of size {self._size}")

    def get(self, index):
        """Return the element at ``index``. O(1)."""
        self._check_index(index)
        return self._block[index]

    def set(self, index, value):
        """Replace the element at ``index``. O(1)."""
        self._check_index(index)
        self._block[index] = value

    # Allow arr[i] and arr[i] = x for readability (no slicing).
    def __getitem__(self, index):
        return self.get(index)

    def __setitem__(self, index, value):
        self.set(index, value)

    # ------------------------------------------------------------ growing
    def _resize(self, new_capacity):
        """Copy every element into a new block of ``new_capacity`` slots. O(n)."""
        new_block = [None] * new_capacity
        for i in range(self._size):
            new_block[i] = self._block[i]
        self._block = new_block
        self._capacity = new_capacity
        self.resize_count += 1

    def append(self, value):
        """Add ``value`` at the end, doubling the capacity first if full.

        O(1) amortised: a resize copies n elements, but it happens only after
        n cheap appends, so the average cost per append stays constant.
        """
        if self._size == self._capacity:
            self._resize(2 * self._capacity)
        self._block[self._size] = value
        self._size += 1

    def pop(self):
        """Remove and return the last element. O(1)."""
        if self._size == 0:
            raise IndexError("pop from an empty array")
        self._size -= 1
        value = self._block[self._size]
        self._block[self._size] = None
        return value

    def insert_at(self, index, value):
        """Insert ``value`` at ``index``, shifting later elements right. O(n)."""
        if not 0 <= index <= self._size:
            raise IndexError(f"cannot insert at {index} in an array of size {self._size}")
        if self._size == self._capacity:
            self._resize(2 * self._capacity)
        i = self._size
        while i > index:                    # shift right, from the back
            self._block[i] = self._block[i - 1]
            i -= 1
        self._block[index] = value
        self._size += 1

    def remove_at(self, index):
        """Remove and return the element at ``index``, shifting left. O(n)."""
        self._check_index(index)
        value = self._block[index]
        for i in range(index, self._size - 1):
            self._block[i] = self._block[i + 1]
        self._size -= 1
        self._block[self._size] = None
        return value

    def clear(self):
        """Remove every element but keep the current capacity. O(n)."""
        for i in range(self._size):
            self._block[i] = None
        self._size = 0

    # ---------------------------------------------------------- iteration
    def __iter__(self):
        for i in range(self._size):
            yield self._block[i]

    def copy(self):
        """Return a new DynamicArray holding the same elements. O(n)."""
        result = DynamicArray(self._capacity)
        for value in self:
            result.append(value)
        return result

    @classmethod
    def from_iterable(cls, items):
        """Build a DynamicArray from any iterable. O(n)."""
        result = cls()
        for item in items:
            result.append(item)
        return result

    def to_list(self):
        """Return a plain Python list. Used only at the edges (templates, JSON)."""
        return [value for value in self]

    def __repr__(self):
        return f"DynamicArray(size={self._size}, capacity={self._capacity})"
