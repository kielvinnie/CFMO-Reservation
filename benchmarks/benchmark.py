"""
Benchmarks for the complexity-analysis section of the report.

Run from the project folder:
    python benchmarks/benchmark.py            (about half a minute)
    python benchmarks/benchmark.py --quick    (a few seconds, smaller sizes)

It measures the four structures and algorithms from the proposal and prints
Markdown tables you can paste into the report. Results are also saved to
benchmarks/results.csv. If matplotlib is installed (pip install matplotlib),
charts are saved as PNG files too.

  1. Merge sort: time and comparisons as n grows, against n log2 n.
  2. Dynamic array: how many elements the doublings copy per append (amortised O(1)).
  3. Conflict check: the hash table lookup of one room's day plus a linear
     search over its k bookings, against a linear search of all n records.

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
from core.searching import linear_search           # noqa: E402
from core.sorting import merge_sort                 # noqa: E402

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
    sizes = (100, 500, 1000, 5000) if quick else (100, 500, 1000, 5000, 10000, 20000, 50000)
    rows, results = [], []
    for n in sizes:
        ms, comparisons = timed(merge_sort, random_bookings(n))
        rows.append((f"{n:,}", f"{ms:,.1f}", f"{comparisons:,}", f"{n * math.log2(n):,.0f}",
                     f"{comparisons / (n * math.log2(n)):.2f}"))
        results.append(("sorting", "merge sort", n, round(ms, 2), comparisons))
    table("Merge sort: n bookings by date and time", ("n", "Time (ms)", "Comparisons", "n log2 n",
                                                     "Comparisons / (n log2 n)"), rows)
    print("\nThe ratio stays roughly constant (just under 1) as n grows, which is what O(n log n) predicts.")
    return results


def bench_array(quick):
    sizes = (10, 100, 1000, 10000) if quick else (10, 100, 1000, 10000, 100000, 1000000)
    rows, results = [], []
    for n in sizes:
        array = DynamicArray()                  # starts with room for 4
        start = time.perf_counter()
        for i in range(n):
            array.append(i)
        ms = (time.perf_counter() - start) * 1000
        copies = 4 * (2 ** array.resize_count - 1)   # each doubling copies the old capacity
        rows.append((f"{n:,}", array.resize_count, f"{array.capacity:,}", f"{copies:,}", f"{copies / n:.2f}",
                     f"{1000 * ms / n:.3f}"))
        results.append(("append", "dynamic array", n, round(ms, 2), copies))
    table("Dynamic array: appending n records", ("n", "Doublings", "Final capacity", "Elements copied",
                                                 "Copies per append", "Time per append (µs)"), rows)
    print("\nCopies per append never reaches 2, however large n gets: appending is O(1) amortised.")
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
            linear_search(records, lambda r: r[2] == room and r[0] == date, counter)   # without the hash table
            scan_ms.append((time.perf_counter() - t0) * 1000)
            scan_checks.append(counter.count)
        rows.append((f"{n:,}", f"{statistics.mean(probes):.2f}", f"{statistics.mean(k_values):.1f}",
                     f"{statistics.mean(hash_ms):.4f}", f"{statistics.mean(scan_checks):,.0f}",
                     f"{statistics.mean(scan_ms):.2f}", round(index.load_factor, 2)))
        results.append(("lookup", "hash table", n, round(statistics.mean(hash_ms), 4), statistics.mean(probes)))
        results.append(("lookup", "linear scan", n, round(statistics.mean(scan_ms), 3), statistics.mean(scan_checks)))
    table("Conflict check: finding one room's bookings for one day among n records",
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
    points = [(n, ms) for kind, _, n, ms, _ in results if kind == "sorting"]
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.plot([p[0] for p in points], [p[1] for p in points], marker="o", label="Merge sort")
    ax.set_xlabel("Number of bookings (n)")
    ax.set_ylabel("Time (ms)")
    ax.set_title("Merge sort time grows as n log n")
    ax.legend()
    ax.grid(alpha=.3)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "sorting.png"), dpi=150)

    fig, ax = plt.subplots(figsize=(7, 4.5))
    for name, label in (("hash table", "Hash table lookup"), ("linear scan", "Linear search of every record")):
        points = [(n, ms) for kind, algo, n, ms, _ in results if kind == "lookup" and algo == name]
        ax.plot([p[0] for p in points], [p[1] for p in points], marker="o", label=label)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("Reservations stored (n)")
    ax.set_ylabel("Time (ms)")
    ax.set_title("Finding a room's day: O(1) hash lookup against an O(n) scan")
    ax.legend()
    ax.grid(alpha=.3)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "lookup.png"), dpi=150)
    print("Saved sorting.png and lookup.png")


def main():
    quick = "--quick" in sys.argv
    print("EagleSpace benchmarks" + (" (quick)" if quick else ""))
    results = bench_sorting(quick) + bench_array(quick) + bench_lookup(quick)
    save(results)
    charts(results)


if __name__ == "__main__":
    main()
