"""
Operation counter.

Every search and sort in the core accepts an optional ``OpCounter``. Each time
the algorithm compares two keys it calls ``tick()``. The web app shows these
counts on the Under the Hood page, and the benchmarks use them to compare
algorithms without depending on the speed of the computer.
"""


class OpCounter:
    """Counts basic operations (usually key comparisons)."""

    def __init__(self):
        self.count = 0

    def tick(self, amount=1):
        """Record ``amount`` more operations. O(1)."""
        self.count += amount

    def reset(self):
        """Start counting from zero again. O(1)."""
        self.count = 0

    def __repr__(self):
        return f"OpCounter(count={self.count})"


def tick(counter, amount=1):
    """Tick ``counter`` if one was given. Lets callers pass ``None``."""
    if counter is not None:
        counter.tick(amount)
