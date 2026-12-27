"""Reproducible benchmarks for NEXORA AI pure-Python DSA implementations.

Usage (from backend/):
    .venv\\Scripts\\python.exe scripts/benchmark_dsa.py
"""

import json
import random
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.dsa import BinaryMaxHeap, HashMap, HeapEntry, Trie, entry_beats, select_top_k

WORDS = [
    "algorithm",
    "analysis",
    "api",
    "assignment",
    "backend",
    "binary",
    "budget",
    "calculus",
    "capstone",
    "cloud",
    "coding",
    "database",
    "deployment",
    "design",
    "diagram",
    "documentation",
    "exam",
    "exercise",
    "fastapi",
    "finance",
    "graph",
    "hashmap",
    "heap",
    "interview",
    "lab",
    "leetcode",
    "lecture",
    "machine",
    "meeting",
    "notes",
    "optimization",
    "portfolio",
    "practice",
    "presentation",
    "project",
    "python",
    "react",
    "report",
    "research",
    "resume",
    "revision",
    "security",
    "sql",
    "study",
    "testing",
    "trie",
    "tutorial",
    "workout",
]


def _make_titles(n: int, rng: random.Random) -> list[str]:
    return [f"{rng.choice(WORDS)} {rng.choice(WORDS)} {rng.choice(WORDS)} {i}" for i in range(n)]


def benchmark_trie_vs_linear(sizes: list[int], queries: int = 200) -> list[dict]:
    rng = random.Random(42)
    prefixes = [word[:3] for word in WORDS]
    results = []

    for n in sizes:
        titles = _make_titles(n, rng)
        trie = Trie()
        for idx, title in enumerate(titles):
            trie.insert(title, task_id=idx)

        sampled_prefixes = [rng.choice(prefixes) for _ in range(queries)]

        t0 = time.perf_counter()
        for prefix in sampled_prefixes:
            trie.search_prefix(prefix, limit=10)
        trie_ms = (time.perf_counter() - t0) * 1000.0

        t1 = time.perf_counter()
        for prefix in sampled_prefixes:
            matches = [title for title in titles if any(tok.startswith(prefix) for tok in title.split())]
            matches.sort()
            _ = matches[:10]
        linear_ms = (time.perf_counter() - t1) * 1000.0

        results.append(
            {
                "n_tasks": n,
                "queries": queries,
                "trie_dfs_total_ms": round(trie_ms, 3),
                "linear_scan_total_ms": round(linear_ms, 3),
                "trie_avg_us_per_query": round((trie_ms * 1000.0) / queries, 2),
                "linear_avg_us_per_query": round((linear_ms * 1000.0) / queries, 2),
                "trie_nodes": trie.node_count,
            }
        )
    return results


def benchmark_top_k_vs_full_sort(sizes: list[int], k: int = 5, repeats: int = 20) -> list[dict]:
    rng = random.Random(99)
    results = []

    for n in sizes:
        entries = [
            HeapEntry(
                task_id=i,
                priority_score=round(rng.uniform(1.0, 10.0), 2),
                deadline_ts=rng.choice([None, rng.uniform(1000.0, 1_000_000.0)]),
            )
            for i in range(n)
        ]

        t0 = time.perf_counter()
        for _ in range(repeats):
            _ = select_top_k(entries, k=k)
        topk_ms = (time.perf_counter() - t0) * 1000.0

        t1 = time.perf_counter()
        for _ in range(repeats):
            sorted_entries = sorted(
                entries,
                key=lambda e: (-e.priority_score, float("inf") if e.deadline_ts is None else e.deadline_ts, e.task_id),
            )
            _ = sorted_entries[:k]
        full_sort_ms = (time.perf_counter() - t1) * 1000.0

        results.append(
            {
                "n_tasks": n,
                "k": k,
                "repeats": repeats,
                "top_k_heap_ms": round(topk_ms, 3),
                "full_sort_ms": round(full_sort_ms, 3),
            }
        )
    return results


def benchmark_heap_and_hashmap(sizes: list[int]) -> list[dict]:
    rng = random.Random(123)
    results = []

    for n in sizes:
        entries = [
            HeapEntry(
                task_id=i,
                priority_score=round(rng.uniform(1.0, 10.0), 2),
                deadline_ts=rng.uniform(1000.0, 500_000.0),
            )
            for i in range(n)
        ]

        heap = BinaryMaxHeap()
        t0 = time.perf_counter()
        heap.build_heap(entries)
        build_ms = (time.perf_counter() - t0) * 1000.0

        # Peek O(1)
        t1 = time.perf_counter()
        for _ in range(1000):
            top = heap.peek()
            assert top is not None
        peek_1000_ms = (time.perf_counter() - t1) * 1000.0

        # Update 200 random tasks O(log n)
        update_ids = [rng.randrange(n) for _ in range(200)]
        t2 = time.perf_counter()
        for tid in update_ids:
            heap.update(HeapEntry(task_id=tid, priority_score=round(rng.uniform(1.0, 10.0), 2), deadline_ts=2000.0))
        update_200_ms = (time.perf_counter() - t2) * 1000.0

        # HashMap insertion (starting at default capacity=16 so resizing happens)
        # with realistic string keys, compared against Python dict and linear scan.
        string_keys = [f"task:u{i % 7}:{rng.choice(WORDS)}:{i}" for i in range(n)]
        hm: HashMap[str, HeapEntry] = HashMap()  # default capacity=16, load_factor_threshold=0.75
        t_hm_ins = time.perf_counter()
        for key, entry in zip(string_keys, entries):
            hm.put(key, entry)
        hm_insert_ms = (time.perf_counter() - t_hm_ins) * 1000.0

        py_dict: dict[str, HeapEntry] = {}
        t_dict_ins = time.perf_counter()
        for key, entry in zip(string_keys, entries):
            py_dict[key] = entry
        dict_insert_ms = (time.perf_counter() - t_dict_ins) * 1000.0

        lookup_keys = [rng.choice(string_keys) for _ in range(1000)]

        t3 = time.perf_counter()
        for key in lookup_keys:
            assert hm.get(key) is not None
        hm_lookup_ms = (time.perf_counter() - t3) * 1000.0

        t_dict_get = time.perf_counter()
        for key in lookup_keys:
            assert py_dict.get(key) is not None
        dict_lookup_ms = (time.perf_counter() - t_dict_get) * 1000.0

        pairs = list(zip(string_keys, entries))
        t4 = time.perf_counter()
        for key in lookup_keys:
            for k_row, _ in pairs:
                if k_row == key:
                    break
        linear_lookup_ms = (time.perf_counter() - t4) * 1000.0

        # Sanity check invariant for first pop pair
        a = heap.pop()
        b = heap.pop()
        if a and b:
            assert entry_beats(a, b)

        results.append(
            {
                "n_tasks": n,
                "heap_build_ms": round(build_ms, 3),
                "heap_1000_peeks_ms": round(peek_1000_ms, 3),
                "heap_200_updates_ms": round(update_200_ms, 3),
                "hashmap_insert_ms": round(hm_insert_ms, 3),
                "dict_insert_ms": round(dict_insert_ms, 3),
                "hashmap_1000_lookups_ms": round(hm_lookup_ms, 3),
                "dict_1000_lookups_ms": round(dict_lookup_ms, 3),
                "linear_1000_lookups_ms": round(linear_lookup_ms, 3),
                "hashmap_stats": hm.stats(),
            }
        )
    return results


def main() -> None:
    report = {
        "python_version": sys.version.split()[0],
        "trie_vs_linear": benchmark_trie_vs_linear([100, 1000, 5000]),
        "top_k_vs_full_sort": benchmark_top_k_vs_full_sort([500, 2000, 10000], k=5),
        "heap_and_hashmap": benchmark_heap_and_hashmap([100, 1000, 5000]),
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
