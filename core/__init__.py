"""
EagleSpace core package.

Everything in this package is plain Python with no Django imports, so it can be
tested on its own (``python -m unittest discover tests``) and explained in the
report without framework noise.

Data structures (written by hand):
    dynamic_array.DynamicArray   - every reservation record; each room's day;
                                   the hash table's chains; the BFS frontier
    hash_table.HashTable         - "ROOM|DATE" -> that day's bookings;
                                   room code -> Room; the graph's adjacency list
    graph.Graph                  - campus buildings, for "nearest free room"

Algorithms:
    searching.linear_search      - searching records; the conflict check; room filters
    sorting.merge_sort           - every ordered list in the app
    graph.Graph.bfs              - visit buildings nearest-first

The graph and BFS are themselves built from the DynamicArray and HashTable.

Python's built-in list is used only as a raw fixed-size block inside these
classes. ``dict``, ``set``, ``sorted()``, ``list.sort()``, ``heapq``, ``bisect``
and ``collections`` are never used for searching, sorting or indexing.
"""
