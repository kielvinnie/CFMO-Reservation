"""
LIFO stack (last in, first out).

Used by Graph.shortest_path (Dijkstra) on the Campus Map page: the route
between two buildings is found goal-first, so each step is pushed onto a stack and popped
off again to read the route from start to goal.
"""

from .dynamic_array import DynamicArray


class Stack:
    """Last-in, first-out stack built on a DynamicArray (the top is the end).

    Time complexity: push O(1) amortised, pop O(1), peek O(1).
    Space complexity: O(n).
    """

    def __init__(self):
        self._items = DynamicArray()

    def push(self, item):
        """Put ``item`` on top. O(1) amortised."""
        self._items.append(item)

    def pop(self):
        """Remove and return the top item. O(1)."""
        if self._items.is_empty():
            raise IndexError("pop from an empty stack")
        return self._items.pop()

    def peek(self):
        """Return the top item without removing it. O(1)."""
        if self._items.is_empty():
            raise IndexError("peek at an empty stack")
        return self._items.get(len(self._items) - 1)

    def is_empty(self):
        return self._items.is_empty()

    def __len__(self):
        return len(self._items)

    def __iter__(self):
        """Iterate from the top of the stack down to the bottom."""
        i = len(self._items) - 1
        while i >= 0:
            yield self._items.get(i)
            i -= 1

    def __repr__(self):
        return f"Stack(size={len(self)})"
