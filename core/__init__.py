"""
EagleSpace core package.

Everything in this package is plain Python with no Django imports, so it can be
tested on its own (``python -m unittest discover tests``) and explained in the
report without framework noise.

Data structures (all written by hand):
    dynamic_array.DynamicArray   - stores every reservation record          (proposal)
    hash_table.HashTable         - (room, date) -> that day's bookings        (proposal)
    linked_list.LinkedList       - hash table chains, queue nodes
    fifo_queue.Queue             - BFS frontier; level-by-level tree walk
    stack.Stack                  - reverses a BFS route (campus map)
    min_heap.MinHeap             - next upcoming bookings
    bst.BinarySearchTree         - room directory keyed by room code
    graph.Graph                  - campus buildings for "nearest free room"

Algorithms:
    searching.linear_search      - search records; conflict check            (proposal)
    sorting.merge_sort           - chronological / by-room listings          (proposal)
    searching.lower_bound        - binary search on a sorted day schedule
    sorting.insert_sorted        - one insertion-sort pass per new booking
    sorting.quick_sort           - sort results by number of participants
    sorting.bubble_sort / selection_sort / insertion_sort - benchmark baselines
    graph.Graph.bfs              - visit buildings nearest-first
    graph.Graph.shortest_path    - Dijkstra: shortest walk between two buildings

Python's built-in list is used only as a raw fixed-size block inside these
classes. ``dict``, ``set``, ``sorted()``, ``list.sort()``, ``heapq``, ``bisect``
and ``collections`` are never used for searching, sorting or indexing.
"""
