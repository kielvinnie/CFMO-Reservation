"""
Merge sort (proposal algorithm #2).

Every ordered list in EagleSpace comes from merge sort:
  * reservations by date and time, by room, or by participants
  * each room's bookings for one day, kept in start-time order
  * the next five upcoming bookings on the dashboard
  * rooms A-Z, rooms by size within a building, and buildings A-Z

It is stable (equal keys keep their order) and always O(n log n).

merge_sort takes a ``key`` function (like Python's ``sorted``) and an optional
OpCounter, and returns a NEW DynamicArray, leaving the input unchanged.
"""

from .counter import tick
from .dynamic_array import DynamicArray


def _identity(item):
    return item


# ---------------------------------------------------------------------------
# Merge sort
# ---------------------------------------------------------------------------
def merge_sort(array, key=_identity, counter=None):
    """Return a sorted copy of ``array`` using merge sort (recursive).

    1. Base case: 0 or 1 element is already sorted.
    2. Split the array into two halves.
    3. Sort each half recursively.
    4. Merge the two sorted halves by repeatedly taking the smaller front item.

    Time O(n log n) in the best, average and worst case.
    Space O(n) for the merged arrays (plus O(log n) recursion depth).
    """
    n = len(array)
    if n <= 1:
        return array.copy()
    mid = n // 2
    left = DynamicArray(mid)
    right = DynamicArray(n - mid)
    for i in range(mid):
        left.append(array[i])
    for i in range(mid, n):
        right.append(array[i])
    return _merge(merge_sort(left, key, counter), merge_sort(right, key, counter), key, counter)


def _merge(left, right, key, counter):
    """Merge two sorted arrays into one sorted array. O(len(left) + len(right))."""
    result = DynamicArray(len(left) + len(right))
    i = j = 0
    while i < len(left) and j < len(right):
        tick(counter)
        # Take from the right only if it is strictly smaller: ties come from
        # the left half first, which is what makes merge sort stable.
        if key(right[j]) < key(left[i]):
            result.append(right[j])
            j += 1
        else:
            result.append(left[i])
            i += 1
    while i < len(left):
        result.append(left[i])
        i += 1
    while j < len(right):
        result.append(right[j])
        j += 1
    return result
