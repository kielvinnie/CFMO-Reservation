"""
Sorting algorithms.

merge_sort (proposal algorithm #2)
    Used for every listing: chronological order and grouped by room. It is
    stable (equal keys keep their order) and always O(n log n).

quick_sort
    Used to sort search results by number of participants. Average
    O(n log n), not stable. A three-way partition keeps it fast when many rows
    share the same value.

insert_sorted
    One pass of insertion sort. Each room's day is already sorted, so adding
    one booking only needs to shift it into place: O(k).

bubble_sort, selection_sort, insertion_sort
    O(n^2) baselines, used by the benchmarks for the complexity analysis.

All sorts take a ``key`` function (like Python's ``sorted``) and an optional
OpCounter, and return a NEW DynamicArray, leaving the input unchanged.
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


# ---------------------------------------------------------------------------
# Quicksort
# ---------------------------------------------------------------------------
def quick_sort(array, key=_identity, counter=None):
    """Return a sorted copy of ``array`` using quicksort (recursive, in place on the copy).

    The middle element is the pivot. A three-way partition splits the range
    into  < pivot | == pivot | > pivot  and only the outer parts recurse.

    Time O(n log n) on average, O(n^2) in the worst case.
    Space O(log n) recursion depth on average. Not stable.
    """
    result = array.copy()
    _quick_sort(result, 0, len(result) - 1, key, counter)
    return result


def _swap(array, i, j):
    temp = array[i]
    array[i] = array[j]
    array[j] = temp


def _quick_sort(array, lo, hi, key, counter):
    if lo >= hi:                                # base case: 0 or 1 element
        return
    pivot = key(array[(lo + hi) // 2])
    lt, i, gt = lo, lo, hi
    # Invariant: [lo, lt) < pivot, [lt, i) == pivot, (gt, hi] > pivot
    while i <= gt:
        value = key(array[i])
        tick(counter)
        if value < pivot:
            _swap(array, lt, i)
            lt += 1
            i += 1
        elif pivot < value:
            _swap(array, i, gt)
            gt -= 1
        else:
            i += 1
    _quick_sort(array, lo, lt - 1, key, counter)
    _quick_sort(array, gt + 1, hi, key, counter)


# ---------------------------------------------------------------------------
# Insertion sort
# ---------------------------------------------------------------------------
def insert_sorted(array, value, key=_identity, counter=None):
    """Insert ``value`` into an already sorted ``array`` (in place); return its index.

    This is one pass of insertion sort: append at the end, then shift larger
    items one step right until the new item's spot is found. Stable.
    Time O(k) for k items, O(1) when the new item belongs at the end.
    """
    array.append(value)
    i = len(array) - 1
    value_key = key(value)
    while i > 0:
        tick(counter)
        if key(array[i - 1]) > value_key:
            array[i] = array[i - 1]
            i -= 1
        else:
            break
    array[i] = value
    return i


def insertion_sort(array, key=_identity, counter=None):
    """Return a sorted copy using insertion sort. Time O(n^2) worst, O(n) if already sorted."""
    result = DynamicArray(max(1, len(array)))
    for item in array:
        insert_sorted(result, item, key, counter)
    return result


# ---------------------------------------------------------------------------
# Bubble sort and selection sort (benchmark baselines)
# ---------------------------------------------------------------------------
def bubble_sort(array, key=_identity, counter=None):
    """Return a sorted copy using bubble sort.

    Repeatedly swaps neighbours that are out of order; stops early when a pass
    makes no swaps. Time O(n^2) worst, O(n) if already sorted. Stable.
    """
    result = array.copy()
    n = len(result)
    for end in range(n - 1, 0, -1):
        swapped = False
        for i in range(end):
            tick(counter)
            if key(result[i + 1]) < key(result[i]):
                _swap(result, i, i + 1)
                swapped = True
        if not swapped:
            break
    return result


def selection_sort(array, key=_identity, counter=None):
    """Return a sorted copy using selection sort.

    Each pass finds the smallest remaining item and swaps it into place.
    Time O(n^2) in every case. Not stable.
    """
    result = array.copy()
    n = len(result)
    for i in range(n - 1):
        smallest = i
        for j in range(i + 1, n):
            tick(counter)
            if key(result[j]) < key(result[smallest]):
                smallest = j
        if smallest != i:
            _swap(result, i, smallest)
    return result
