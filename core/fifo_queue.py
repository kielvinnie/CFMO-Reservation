"""
FIFO queue for waitlists.

The CFMO guidelines say reservations are "entertained on a first-come,
first-serve basis", so each (room, date) waitlist is a queue: whoever joined
first is served first when a slot frees up.
"""

from .dynamic_array import DynamicArray
from .linked_list import LinkedList


class Queue:
    """First-in, first-out queue built on a linked list.

    Enqueue adds at the tail and dequeue removes from the head, so both are O(1).

    Time complexity: enqueue O(1), dequeue O(1), peek O(1), iteration O(n).
    Space complexity: O(n).
    """

    def __init__(self):
        self._items = LinkedList()

    def enqueue(self, item):
        """Add ``item`` to the back of the line. O(1)."""
        self._items.append(item)

    def dequeue(self):
        """Remove and return the item at the front of the line. O(1)."""
        if self._items.is_empty():
            raise IndexError("dequeue from an empty queue")
        return self._items.pop_front()

    def peek(self):
        """Return the front item without removing it. O(1)."""
        return self._items.peek_front()

    def is_empty(self):
        return self._items.is_empty()

    def __len__(self):
        return len(self._items)

    def __iter__(self):
        """Iterate from front to back without changing the queue."""
        return iter(self._items)

    def snapshot(self):
        """Copy the current order into a DynamicArray (used by undo). O(n)."""
        return DynamicArray.from_iterable(self._items)

    @classmethod
    def from_snapshot(cls, items):
        """Rebuild a queue in the order stored by ``snapshot``. O(n)."""
        queue = cls()
        for item in items:
            queue.enqueue(item)
        return queue

    def __repr__(self):
        return f"Queue(size={len(self)})"
