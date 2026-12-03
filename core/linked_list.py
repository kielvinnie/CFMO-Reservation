"""
Singly linked list.

Used in two places:
  * as the chain inside each hash table bucket (separate chaining), and
  * as the storage behind the FIFO Queue (BFS over the campus graph).
"""

from .counter import tick


class _Node:
    """One link in the chain: a value and a pointer to the next node."""

    __slots__ = ("value", "next")

    def __init__(self, value, next_node=None):
        self.value = value
        self.next = next_node


class LinkedList:
    """Singly linked list with head and tail pointers.

    Time complexity:
        push_front, append, pop_front ..... O(1)
        find, remove_first ................ O(n)
    Space complexity: O(n), one node per element.
    """

    def __init__(self):
        self.head = None
        self.tail = None
        self._size = 0

    def __len__(self):
        return self._size

    def is_empty(self):
        return self._size == 0

    def push_front(self, value):
        """Insert ``value`` before the current head. O(1)."""
        node = _Node(value, self.head)
        self.head = node
        if self.tail is None:
            self.tail = node
        self._size += 1

    def append(self, value):
        """Insert ``value`` after the current tail. O(1) thanks to the tail pointer."""
        node = _Node(value)
        if self.tail is None:
            self.head = self.tail = node
        else:
            self.tail.next = node
            self.tail = node
        self._size += 1

    def pop_front(self):
        """Remove and return the head value. O(1)."""
        if self.head is None:
            raise IndexError("pop from an empty linked list")
        node = self.head
        self.head = node.next
        if self.head is None:
            self.tail = None
        self._size -= 1
        return node.value

    def peek_front(self):
        if self.head is None:
            raise IndexError("peek at an empty linked list")
        return self.head.value

    def find(self, predicate, counter=None):
        """Return the first value for which ``predicate(value)`` is true, else None. O(n)."""
        node = self.head
        while node is not None:
            tick(counter)
            if predicate(node.value):
                return node.value
            node = node.next
        return None

    def remove_first(self, predicate):
        """Unlink the first value matching ``predicate`` and return it (None if absent). O(n)."""
        previous = None
        node = self.head
        while node is not None:
            if predicate(node.value):
                if previous is None:          # removing the head
                    self.head = node.next
                else:
                    previous.next = node.next
                if node is self.tail:         # removing the tail
                    self.tail = previous
                self._size -= 1
                return node.value
            previous = node
            node = node.next
        return None

    def __iter__(self):
        node = self.head
        while node is not None:
            yield node.value
            node = node.next

    def __repr__(self):
        return f"LinkedList(size={self._size})"
