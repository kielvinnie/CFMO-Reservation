"""
Campus graph and breadth-first search (an addition beyond the proposal).

Vertices are buildings; an edge joins two buildings that are next to each
other. When a request conflicts, breadth-first search lists buildings in
order of building hops: how many edges away they are from the requested
room's building (same building = 0, a neighbour = 1, and so on).

Hops are not metres or walking time. Every edge counts the same, and the
distances stored in data/buildings.json are not used, so a 1-hop building may
be farther on foot than a 2-hop one. EagleSpace describes the results as
"ordered by building hops", not "closest".

The graph is built only from the proposal structures: a HashTable maps each
building to a DynamicArray of its neighbours (an adjacency list), and BFS
keeps its frontier in a DynamicArray.
"""

from .counter import tick
from .dynamic_array import DynamicArray
from .hash_table import HashTable


class Graph:
    """Undirected graph stored as an adjacency list.

    The adjacency list is a HashTable: vertex -> DynamicArray of neighbours.

    Time complexity:
        add_vertex ............ O(1) average
        add_edge .............. O(deg) to avoid duplicate edges
        neighbours ............ O(1) average
        bfs ................... O(V + E)
    Space complexity: O(V + E).
    """

    def __init__(self):
        self._adjacency = HashTable()
        self._vertices = DynamicArray()     # remembers insertion order
        self._edge_count = 0

    def add_vertex(self, vertex):
        if not self._adjacency.contains(vertex):
            self._adjacency.put(vertex, DynamicArray())
            self._vertices.append(vertex)

    def has_vertex(self, vertex):
        return self._adjacency.contains(vertex)

    def add_edge(self, u, v):
        """Join ``u`` and ``v`` in both directions. Self-loops and repeats are ignored."""
        if u == v:
            return
        self.add_vertex(u)
        self.add_vertex(v)
        u_list = self._adjacency.get(u)
        for existing in u_list:
            if existing == v:
                return
        u_list.append(v)
        self._adjacency.get(v).append(u)
        self._edge_count += 1

    def neighbours(self, vertex):
        return self._adjacency.get(vertex, DynamicArray())

    def vertices(self):
        return self._vertices.copy()

    @property
    def vertex_count(self):
        return len(self._vertices)

    @property
    def edge_count(self):
        return self._edge_count

    def bfs(self, start, counter=None):
        """Breadth-first search from ``start``.

        Returns a DynamicArray of (vertex, distance) pairs in the order the
        vertices were visited, where distance is the number of edges from
        ``start``.

        The frontier is a DynamicArray read from the front with an index
        (``head``): new buildings are appended at the back and taken from the
        front, so they come out first-in, first-out. A HashTable is the
        visited set and remembers each building's distance.

        O(V + E) time, O(V) extra space.
        """
        order = DynamicArray()
        if not self.has_vertex(start):
            return order
        distance = HashTable()              # visited set + distance from start
        distance.put(start, 0)
        frontier = DynamicArray()
        frontier.append(start)
        head = 0                            # next building to take from the frontier
        while head < len(frontier):
            vertex = frontier[head]
            head += 1
            order.append((vertex, distance.get(vertex)))
            for neighbour in self.neighbours(vertex):
                tick(counter)
                if not distance.contains(neighbour):
                    distance.put(neighbour, distance.get(vertex) + 1)
                    frontier.append(neighbour)
        return order
