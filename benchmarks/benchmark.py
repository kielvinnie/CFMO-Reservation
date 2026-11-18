"""
Benchmarks for the complexity-analysis section of the report.

Run from the project folder:
    python benchmarks/benchmark.py            (about a minute)
    python benchmarks/benchmark.py --quick    (a few seconds, smaller sizes)

It measures three things and prints Markdown tables you can paste into the
report. Results are also saved to benchmarks/results.csv. If matplotlib is
installed (pip install matplotlib), charts are saved as PNG files too.

  1. Sorting: bubble, selection and insertion sort (O(n^2)) against merge sort
     and quicksort (O(n log n)), timed and with comparisons counted.
  2. Conflict check: linear search (O(k)) against binary search (O(log k))
     over one room's sorted day.
  3. Finding a room's day: the hash table lookup (O(1) average) against a
     linear scan of every record (O(n)).

Times depend on the computer; comparison counts do not.
"""

import csv
import math
import os
import random
import statistics
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))          # so "import core" works

from core.counter import OpCounter                 # noqa: E402
from core.dynamic_array import DynamicArray        # noqa: E402
from core.hash_table import HashTable              # noqa: E402
from core.searching import linear_search, linear_search_first, lower_bound  # noqa: E402
from core.sorting import bubble_sort, insertion_sort, merge_sort, quick_sort, selection_sort  # noqa: E402

RNG = random.Random(30)


def random_bookings(n):
    """n fake bookings as (date, start, room) keys, like the chronological sort key."""
    rooms = [f"R{i:03d}" for i in range(120)]
    return DynamicArray.from_iterable(
        (f"2026-12-{RNG.randint(1, 28):02d}", RNG.randrange(450, 1230, 30), RNG.choice(rooms)) for _ in range(n))


def timed(function, *args, repeat=3, **kwargs):
    """Median wall time in milliseconds, plus the comparisons of one run."""
    times = []
    counter = OpCounter()
    for i in range(repeat):
        c = counter if i == 0 else None
        start = time.perf_counter()
        function(*args, counter=c, **kwargs)
        times.append((time.perf_counter() - start) * 1000)
    return statistics.median(times), counter.count


def table(title, headers, rows):
    print(f"\n### {title}\n")
    print("| " + " | ".join(headers) + " |")
    print("|" + "|".join("---" for _ in headers) + "|")
    for row in rows:
        print("| " + " | ".join(str(cell) for cell in row) + " |")


def bench_sorting(quick):
    slow_sizes = (100, 250, 500) if quick else (100, 250, 500, 1000, 2000)
    fast_sizes = slow_sizes + ((2000, 5000) if quick else (5000, 10000, 20000))
    algorithms = (("Bubble sort", bubble_sort, slow_sizes), ("Selection sort", selection_sort, slow_sizes),
                  ("Insertion sort", insertion_sort, slow_sizes), ("Merge sort", merge_sort, fast_sizes),
                  ("Quicksort", quick_sort, fast_sizes))
    data = {n: random_bookings(n) for n in sorted(set(fast_sizes))}
    rows, results = [], []
    for name, sort, sizes in algorithms:
        for n in sizes:
            repeat = 1 if n >= 1000 and sort in (bubble_sort, selection_sort, insertion_sort) else 3
            ms, comparisons = timed(sort, data[n], repeat=repeat)
            rows.append((name, n, f"{ms:,.1f}", f"{comparisons:,}", f"{comparisons / (n * math.log2(n)):.2f}",
                         f"{comparisons / (n * n):.3f}"))
            results.append(("sorting", name, n, round(ms, 2), comparisons))
    table("Sorting n bookings by date and time", ("Algorithm", "n", "Time (ms)", "Comparisons",
                                                   "Comparisons / (n log2 n)", "Comparisons / n²"), rows)
    print("\nThe n log n algorithms keep a steady comparisons/(n log2 n) ratio; the n² ones keep a steady "
          "comparisons/n² ratio instead.")
    return results


def bench_conflict(quick):
    sizes = (8, 64, 512, 4096) if quick else (8, 64, 512, 4096, 32768)
    rows, results = [], []
    for k in sizes:
        # k back-to-back 30-minute bookings, already in time order.
        day = DynamicArray.from_iterable((30 * i, 30 * i + 30) for i in range(k))
        linear_counts, binary_counts = [], []
        for _ in range(200):
            start = RNG.randrange(0, 30 * k)
            end = start + 30
            linear = OpCounter()
            linear_search_first(day, lambda b: start < b[1] and end > b[0], linear)
            binary = OpCounter()
            lower_bound(len(day), lambda i: day[i][1] > start, binary)
            linear_counts.append(linear.count)
            binary_counts.append(binary.count)
        lin, bin_ = statistics.mean(linear_counts), statistics.mean(binary_counts)
        rows.append((k, f"{lin:,.1f}", f"{bin_:.1f}", f"{math.log2(k):.1f}"))
        results.append(("conflict", "linear search", k, "", round(lin, 1)))
        results.append(("conflict", "binary search", k, "", round(bin_, 1)))
    table("Conflict check over one room's day of k bookings (average of 200 random requests)",
          ("k", "Linear search checks", "Binary search checks", "log2 k"), rows)
    print("\nA real room holds at most 27 half-hour bookings a day (7:30 AM to 9:00 PM), so k stays small; "
          "larger k shows the growth rates.")
    return results


def bench_lookup(quick):
    sizes = (1000, 10000) if quick else (1000, 10000, 50000, 100000)
    rows, results = [], []
    for n in sizes:
        records = random_bookings(n)
        index = HashTable(64)
        for position, (date, start, room) in enumerate(records):
            key = f"{room}|{date}"
            day = index.get(key)
            if day is None:
                day = DynamicArray()
                index.put(key, day)
            day.append(position)
        probes, k_values, scan_checks, scan_ms, hash_ms = [], [], [], [], []
        for _ in range(100):
            date, _, room = records[RNG.randrange(n)]
            key = f"{room}|{date}"
            t0 = time.perf_counter()
            day = index.get(key)
            hash_ms.append((time.perf_counter() - t0) * 1000)
            probes.append(index.last_probes)
            k_values.append(len(day))
            counter = OpCounter()
            t0 = time.perf_counter()
            linear_search(records, lambda r: r[2] == room and r[0] == date, counter)
            scan_ms.append((time.perf_counter() - t0) * 1000)
            scan_checks.append(counter.count)
        rows.append((f"{n:,}", f"{statistics.mean(probes):.2f}", f"{statistics.mean(k_values):.1f}",
                     f"{statistics.mean(hash_ms):.4f}", f"{statistics.mean(scan_checks):,.0f}",
                     f"{statistics.mean(scan_ms):.2f}", round(index.load_factor, 2)))
        results.append(("lookup", "hash table", n, round(statistics.mean(hash_ms), 4), statistics.mean(probes)))
        results.append(("lookup", "linear scan", n, round(statistics.mean(scan_ms), 3), statistics.mean(scan_checks)))
    table("Finding one room's bookings for one day among n records",
          ("n", "Hash: keys compared", "Bookings found (k)", "Hash time (ms)", "Scan: records checked",
           "Scan time (ms)", "Load factor"), rows)
    return results


def save(results):
    path = os.path.join(HERE, "results.csv")
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(("experiment", "algorithm", "n_or_k", "time_ms", "comparisons"))
        writer.writerows(results)
    print(f"\nSaved {path}")


def charts(results):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib is not installed, so no charts were drawn (pip install matplotlib).")
        return
    fig, ax = plt.subplots(figsize=(7, 4.5))
    for name in ("Bubble sort", "Selection sort", "Insertion sort", "Merge sort", "Quicksort"):
        points = [(n, ms) for kind, algo, n, ms, _ in results if kind == "sorting" and algo == name]
        ax.plot([p[0] for p in points], [p[1] for p in points], marker="o", label=name)
    ax.set_xlabel("Number of bookings (n)")
    ax.set_ylabel("Time (ms)")
    ax.set_title("Sorting time grows as n² for the simple sorts, n log n for merge and quick")
    ax.legend()
    ax.grid(alpha=.3)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "sorting.png"), dpi=150)

    fig, ax = plt.subplots(figsize=(7, 4.5))
    for name in ("linear search", "binary search"):
        points = [(k, c) for kind, algo, k, _, c in results if kind == "conflict" and algo == name]
        ax.plot([p[0] for p in points], [p[1] for p in points], marker="o", label=name)
    ax.set_xscale("log", base=2)
    ax.set_yscale("log", base=2)
    ax.set_xlabel("Bookings in the room that day (k)")
    ax.set_ylabel("Checks per conflict test")
    ax.set_title("Linear search grows with k; binary search with log k")
    ax.legend()
    ax.grid(alpha=.3)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "conflict_check.png"), dpi=150)
    print("Saved sorting.png and conflict_check.png")


def main():
    quick = "--quick" in sys.argv
    print("EagleSpace benchmarks" + (" (quick)" if quick else ""))
    results = bench_sorting(quick) + bench_conflict(quick) + bench_lookup(quick)
    save(results)
    charts(results)


if __name__ == "__main__":
    main()
