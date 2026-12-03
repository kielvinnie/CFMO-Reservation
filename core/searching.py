"""
Linear search (proposal algorithm #1).

Checks items one by one against a condition. It needs no ordering, so one
function serves every search in EagleSpace:
  * searching reservations by room, date, requester or status     O(n)
  * the conflict check over one room's bookings for one day        O(k)
  * filtering the room directory by building and size              O(r)

linear_search returns every match; linear_search_first stops at the first.
"""

from .counter import tick
from .dynamic_array import DynamicArray


def linear_search(array, predicate, counter=None):
    """Return a DynamicArray of every element for which ``predicate`` is true.

    Visits each of the n elements exactly once.
    Time O(n). Extra space O(m) for the m matches.
    """
    matches = DynamicArray()
    for item in array:
        tick(counter)
        if predicate(item):
            matches.append(item)
    return matches


def linear_search_first(array, predicate, counter=None):
    """Return the first element for which ``predicate`` is true, or None.

    Stops as soon as a match is found. Time O(n) worst case, O(1) extra space.
    """
    for item in array:
        tick(counter)
        if predicate(item):
            return item
    return None
