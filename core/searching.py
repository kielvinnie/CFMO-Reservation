"""
Searching algorithms.

linear_search (proposal algorithm #1)
    Checks every record against the user's criteria. It needs no ordering, so
    one function serves searches by room, date or requester. O(n).

lower_bound / binary_search
    Work on a sorted array and halve the range each step. EagleSpace keeps
    each room's day sorted by start time, so binary search can find where a
    new booking would go in O(log k) instead of O(k).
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


def lower_bound(size, goes_right, counter=None):
    """Binary search for the first index i in [0, size) where ``goes_right(i)`` is true.

    ``goes_right`` must be monotonic over the range: False ... False True ... True.
    Returns ``size`` if it is never true.

    Each step looks at the middle index and throws away half of the range.
    Time O(log size), extra space O(1).
    """
    lo, hi = 0, size
    while lo < hi:
        mid = (lo + hi) // 2
        tick(counter)
        if goes_right(mid):
            hi = mid          # the answer is mid or to its left
        else:
            lo = mid + 1      # the answer is to the right of mid
    return lo


def binary_search(sorted_array, target, key=None, counter=None):
    """Classic binary search: return the index of ``target`` or -1.

    ``sorted_array`` must be sorted by ``key``. Time O(log n), space O(1).
    """
    if key is None:
        def key(item):
            return item
    lo, hi = 0, len(sorted_array) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        value = key(sorted_array[mid])
        tick(counter)
        if value == target:
            return mid
        if value < target:
            lo = mid + 1
        else:
            hi = mid - 1
    return -1
