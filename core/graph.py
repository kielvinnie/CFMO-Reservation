"""
Campus graph: buildings and the walkways between them.

Vertices are buildings; an edge joins two buildings that are next to each
other and stores the distance between them in metres.
  * When a request conflicts, breadth-first search visits buildings in order
    of how many buildings away they are, so EagleSpace suggests a free room in
    the same building first, then the neighbouring buildings, and so on.
  * On the Campus Map page, Dijkstra's algorithm finds the shortest walk
    between two buildings.
"""

from .counter import tick
from .dynamic_array import DynamicArray
from .fifo_queue import Queue
from .hash_table import HashTable
from .min_heap import MinHeap
from .stack import Stack


class Graph:
    """Undirected graph stored as an adjacency list, with a length on each edge.

    The adjacency list is a HashTable: vertex -> DynamicArray of neighbours.

    Time complexity:
        add_vertex ............ O(1) average
        add_edge .............. O(deg) to avoid duplicate edges
        bfs ................... O(V + E)
        shortest_path ......... O((V + E) log V), Dijkstra with a MinHeap
    Space complexity: O(V + E).
    """

    def __init__(self):
        self._adjacency = HashTable()
        self._vertices = DynamicArray()     # remembers insertion order
        self._edge_count = 0
        self._weights = HashTable()         # "u|v" -> length of that edge

    def add_vertex(self, vertex):
        if not self._adjacency.contains(vertex):
            self._adjacency.put(vertex, DynamicArray())
            self._vertices.append(vertex)

    def has_vertex(self, vertex):
        return self._adjacency.contains(vertex)

    def add_edge(self, u, v, weight=1):
        """Join ``u`` and ``v`` (both directions) with an edge of length ``weight``.

        Self-loops and repeats are ignored.
        """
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
        self._weights.put(u + "|" + v, weight)
        self._weights.put(v + "|" + u, weight)
        self._edge_count += 1

    def weight(self, u, v):
        """Length of the edge between ``u`` and ``v``. O(1) average."""
        return self._weights.get(u + "|" + v)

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
        """The shortest walk from ``start`` to ``goal`` (Dijkstra's algorithm).

        A MinHeap always hands back the unvisited building with the smallest
        distance so far; its links are then "relaxed": if going through it
        reaches a neighbour more cheaply, that neighbour's distance and parent
        (the building it is reached from) are updated. When ``goal`` comes off
        the heap its distance is final.

        Walking the parents back from ``goal`` gives the route backwards, so
        each step is pushed onto a Stack and popped off again to read it
        from start to goal.

        Returns (route, metres): a DynamicArray of vertices from ``start`` to
        ``goal`` and the total length, or an empty route and None if either
        is unknown or they aren't connected. O((V + E) log V) time, O(V) space.
        """
        route = DynamicArray()
        if not self.has_vertex(start) or not self.has_vertex(goal):
            return route, None
        best = HashTable()                  # vertex -> shortest distance found so far
        parent = HashTable()                # vertex -> vertex it is reached from
        done = HashTable()                  # vertices whose distance is final
        best.put(start, 0)
        parent.put(start, None)
        heap = MinHeap(counter)
        heap.push(0, start)
        while not heap.is_empty():
            distance, vertex = heap.pop()
            if done.contains(vertex):
                continue                    # an older, longer entry for this vertex
            done.put(vertex, True)
            if vertex == goal:
                break
            for neighbour in self.neighbours(vertex):
                tick(counter)
                candidate = distance + self.weight(vertex, neighbour)
                if not best.contains(neighbour) or candidate < best.get(neighbour):
                    best.put(neighbour, candidate)
                    parent.put(neighbour, vertex)
                    heap.push(candidate, neighbour)
        if not done.contains(goal):
            return route, None
        backwards = Stack()
        step = goal
        while step is not None:
            backwards.push(step)
            step = parent.get(step)
        while not backwards.is_empty():
            route.append(backwards.pop())
        return route, best.get(goal)
