"""
Campus graph: buildings and the walkways between them.

Vertices are buildings; an edge joins two buildings that are next to each
other. Breadth-first search is used twice:
  * when a request conflicts, it visits buildings in order of how many
    buildings away they are, so EagleSpace suggests a free room in the same
    building first, then the neighbouring buildings, and so on;
  * on the Campus Map page, it finds the route between two buildings that
    passes through the fewest buildings.
"""

from .counter import tick
from .dynamic_array import DynamicArray
from .fifo_queue import Queue
from .hash_table import HashTable
from .stack import Stack


class Graph:
    """Undirected, unweighted graph stored as an adjacency list.

    The adjacency list is a HashTable: vertex -> DynamicArray of neighbours.

    Time complexity:
        add_vertex ............ O(1) average
        add_edge .............. O(deg) to avoid duplicate edges
        bfs ................... O(V + E)
        shortest_path ......... O(V + E)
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
        """Join ``u`` and ``v`` (both directions). Self-loops and repeats are ignored."""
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
        ``start``. Uses the FIFO Queue for the frontier and a HashTable as the
        visited set. O(V + E).
        """
        order = DynamicArray()
        if not self.has_vertex(start):
            return order
        distance = HashTable()              # visited set + distance from start
        distance.put(start, 0)
        frontier = Queue()
        frontier.enqueue(start)
        while not frontier.is_empty():
            vertex = frontier.dequeue()
            order.append((vertex, distance.get(vertex)))
            for neighbour in self.neighbours(vertex):
                tick(counter)
                if not distance.contains(neighbour):
                    distance.put(neighbour, distance.get(vertex) + 1)
                    frontier.enqueue(neighbour)
        return order

    def shortest_path(self, start, goal, counter=None):
        """The route from ``start`` to ``goal`` through the fewest buildings.

        Breadth-first search records, for each building it reaches, the
        building it came from (its parent). Walking the parents back from
        ``goal`` gives the route backwards, so each step is pushed onto a
        Stack; popping the stack then gives it front to back.

        Returns a DynamicArray of vertices from ``start`` to ``goal``, or an
        empty DynamicArray if either is unknown or they aren't connected.
        O(V + E) time, O(V) space.
        """
        route = DynamicArray()
        if not self.has_vertex(start) or not self.has_vertex(goal):
            return route
        parent = HashTable()                # visited set + where each vertex was reached from
        parent.put(start, None)
        frontier = Queue()
        frontier.enqueue(start)
        while not frontier.is_empty():
            vertex = frontier.dequeue()
            if vertex == goal:
                break
            for neighbour in self.neighbours(vertex):
                tick(counter)
                if not parent.contains(neighbour):
                    parent.put(neighbour, vertex)
                    frontier.enqueue(neighbour)
        if not parent.contains(goal):
            return route
        backwards = Stack()
        step = goal
        while step is not None:
            backwards.push(step)
            step = parent.get(step)
        while not backwards.is_empty():
            route.append(backwards.pop())
        return route
