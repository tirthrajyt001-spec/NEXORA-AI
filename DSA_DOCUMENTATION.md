# NEXORA AI — Data Structures & Algorithms Documentation

> **Core Principle:** Every single algorithm in this document is implemented from scratch in pure Python (zero FastAPI / SQLAlchemy imports inside `app/dsa/`), actively wired into live FastAPI endpoints, unit-tested, isolated per authenticated user, and benchmarked with real reproducible measurements. No unused or fake algorithms exist.

---

## 1. Architecture & Per-User Isolation

All DSA modules live under `backend/app/dsa/` and are orchestrated per user by [`DSARegistry`](file:///c:/Users/nisha/Downloads/NIRVIX_AI/backend/app/services/dsa_service.py):

```text
DSARegistry (thread-safe via threading.RLock)
  └── _workspaces: HashMap[user_id -> UserDSAWorkspace]
        ├── priority_queue: TaskPriorityQueue (BinaryMaxHeap + HashMap position index)
        ├── trie:           Trie (TrieNode + iterative DFS + HashMap token tracker)
        ├── task_map:       HashMap[task_id -> cached metadata snapshot]
        └── undo_stack:     BoundedStack (max_size = 50 reversible DB snapshots)
```

### Multi-Tenant Safety & Persistence Guarantees
1. **Zero Cross-User Leakage:** Every authenticated user gets a separate `UserDSAWorkspace` keyed by `user_id`. Queries, autocomplete, recommendations, next-task peeks, and undo operations never touch another user's structures.
2. **Write-Through After Commit:** `TaskService` updates the user's DSA workspace **only after** SQLite `db.commit()` succeeds, preventing rolled-back transactions from polluting memory.
3. **Lazy DB Re-Hydration:** If the server restarts (clearing RAM), the next request for a user lazily loads only that user's SQLite rows and rebuilds their `BinaryMaxHeap` (via Floyd's $O(n)$ heapify), `Trie`, and `HashMap`.

---

## 2. Implemented Algorithms & API Integration

| Data Structure / Algorithm | File | Active FastAPI Endpoint(s) | Purpose |
|---|---|---|---|
| **Binary Max-Heap & Priority Queue** *(Mandatory)* | [`priority_heap.py`](file:///c:/Users/nisha/Downloads/NIRVIX_AI/backend/app/dsa/priority_heap.py) | `GET /api/v1/tasks/prioritized`<br/>`GET /api/v1/tasks/next` | Ranks pending (`todo` / `in_progress`) tasks by urgency & deadline; retrieves next task in $O(1)$. |
| **Trie (`TrieNode` + `Trie`)** *(Mandatory)* | [`trie.py`](file:///c:/Users/nisha/Downloads/NIRVIX_AI/backend/app/dsa/trie.py) | `GET /api/v1/search/autocomplete?q=` | Case-insensitive prefix indexing for full titles, word tokens, and tags. |
| **Iterative DFS** *(Mandatory)* | [`trie.py`](file:///c:/Users/nisha/Downloads/NIRVIX_AI/backend/app/dsa/trie.py) (`_dfs_collect`) | `GET /api/v1/search/autocomplete?q=` | Traverses the matched prefix subtree using an explicit stack (no recursion-depth risk). |
| **HashMap (Separate Chaining)** *(Mandatory)* | [`hash_map.py`](file:///c:/Users/nisha/Downloads/NIRVIX_AI/backend/app/dsa/hash_map.py) | Used across `DSARegistry`, `BinaryMaxHeap`, `Trie`, `autocomplete`, and `GET /api/v1/dsa/status` | $O(1)$ average lookup for user workspaces, heap positions, Trie token cleanup, and metadata enrichment. |
| **Bounded Stack (Undo)** *(Optional)* | [`undo_stack.py`](file:///c:/Users/nisha/Downloads/NIRVIX_AI/backend/app/dsa/undo_stack.py) | `POST /api/v1/tasks/undo`<br/>`GET /api/v1/tasks/undo/history` | LIFO command snapshots that truly roll back SQLite state across `create`, `update`, `complete`, and `delete`. |
| **Top-K Min-Heap** *(Optional)* | [`top_k_heap.py`](file:///c:/Users/nisha/Downloads/NIRVIX_AI/backend/app/dsa/top_k_heap.py) | `GET /api/v1/tasks/recommendations?k=` | Retains only the top $k$ pending tasks in $O(n \log k)$ time and $O(k)$ auxiliary space. |

---

## 3. Complexity Analysis Summary

### 3.1 `BinaryMaxHeap` & `TaskPriorityQueue`
| Operation | Time Complexity | Space Complexity | Notes |
|---|---|---|---|
| `peek()` (`GET /tasks/next`) | $O(1)$ | $O(1)$ | Returns root `HeapEntry` |
| `push(entry)` / `pop()` | $O(\log n)$ | $O(1)$ aux | Updates HashMap index during swaps |
| `update(entry)` / `remove(id)` | $O(\log n)$ | $O(1)$ aux | HashMap finds index in $O(1)$ avg (no $O(n)$ scan) |
| `build_heap(entries)` | $O(n)$ | $O(n)$ | Floyd's bottom-up heapify used during DB hydration |
| `ordered_snapshot(limit=k)` | $O(n + k \log n)$ | $O(n)$ | Non-destructive clone & extract |

**Deterministic Tie-Breaking (`entry_beats(a, b)`):**
1. Higher `priority_score` wins (derived from priority level + deadline urgency + in-progress boost).
2. Equal `priority_score` → **earlier `deadline`** wins (`None` treated as $+\infty$, ranked last).
3. Equal `priority_score` and equal `deadline` → **lower `task_id`** wins (FIFO stability).

Completed and archived tasks are removed from the pending Priority Queue immediately.

### 3.2 `Trie`, `TrieNode` & Iterative DFS
Let $L$ = prefix length, $m$ = nodes visited in matching subtree, $t$ = unique matched tasks, $C$ = total characters indexed across a task's tokens.

| Operation | Time Complexity | Space Complexity |
|---|---|---|
| `insert(title, task_id)` | $O(C)$ | $O(C)$ worst-case |
| `delete(task_id)` | $O(C)$ | $O(1)$ aux (prunes unused nodes bottom-up without breaking siblings) |
| `search_prefix(prefix, limit)` | $O(L + m + t \log t)$ | $O(m + t)$ |

**Ranking Formula:** Each match combines token weight (pending priority boost) + title-prefix bonus (`+5` if full title starts with prefix) + exact token bonus (`+3`), deduplicated per `task_id` via `HashMap`.

### 3.3 `HashMap` (Separate Chaining + Dynamic Resizing)
- Bucket index: `(hash(key) & 0x7FFFFFFF) % capacity`
- Automatically doubles capacity when `size / capacity > 0.75`.
- Time: `put`, `get`, `delete`, `contains` → **$O(1)$ average**, $O(n)$ worst-case.
- Space: $O(\text{capacity} + n)$.

### 3.4 `BoundedStack` (Undo)
- Backed by `collections.deque(maxlen=max_size)` (`max_size = 50` per user).
- `push`, `pop`, `peek`: **$O(1)$**.
- `history(limit)`: $O(\text{limit})$.
- Space: $O(\text{max\_size})$.
- Restores real SQLite rows & timestamps on undo and logs `TaskEventType.UNDONE`.

### 3.5 `TopKMinHeap` (`select_top_k`)
- Maintains a fixed-size **min-heap of size $k$** where index `0` is the *weakest* member of the current top-$k$.
- Uses the exact same `entry_beats` tie-breaker as `BinaryMaxHeap`.
- Time: **$O(n \log k)$** (beats $O(n \log n)$ full sorting when $k \ll n$).
- Space: **$O(k)$**.

---

## 4. Real Benchmark Results (Measured on This Machine)

Executed directly with Python `3.13.4` via:
```powershell
cd backend
.venv\Scripts\python.exe scripts\benchmark_dsa.py
```

### 4.1 Top-K Min-Heap vs Full Sort (`k = 5`, 20 repeats)
| Tasks ($n$) | `TopKMinHeap` (ms) | Full `sorted()` (ms) | Observed Speedup |
|---:|---:|---:|---:|
| 500 | 1.409 | 2.473 | **1.76×** |
| 2,000 | 5.204 | 12.432 | **2.39×** |
| 10,000 | 24.652 | 115.295 | **4.68×** |

### 4.2 BinaryMaxHeap & HashMap Diagnostics
| Tasks ($n$) | `build_heap` (ms) | 1,000 `peek()` (ms) | 200 `update()` (ms) | 1,000 `HashMap.get` (ms) | 1,000 Linear Scans (ms) | HashMap Lookup Speedup | Load Factor | Max Chain |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 100 | 0.207 | 0.056 | 0.535 | 0.159 | 1.053 | **6.6×** | 0.5 | 1 |
| 1,000 | 2.593 | 0.056 | 0.525 | 0.210 | 9.878 | **47.0×** | 0.5 | 1 |
| 5,000 | 18.457 | 0.062 | 0.922 | 0.327 | 52.825 | **161.5×** | 0.5 | 1 |

Notice how 1,000 `peek()` calls stay essentially flat (`0.056–0.062 ms`) from `n = 100` to `n = 5,000`, confirming $O(1)$ behavior.

### 4.3 Trie + DFS vs Linear Scan (200 queries, 48-word synthetic vocabulary)
| Tasks ($n$) | `Trie + DFS` total (ms) | Linear Scan total (ms) | Trie avg (µs/query) | Linear avg (µs/query) | Trie Nodes |
|---:|---:|---:|---:|---:|---:|
| 100 | 8.374 | 9.444 | 41.87 | 47.22 | 2,244 |
| 1,000 | 85.428 | 96.202 | 427.14 | 481.01 | 18,292 |
| 5,000 | 438.263 | 479.998 | 2,191.31 | 2,399.99 | 77,650 |

> **Honest Engineering Observation:** Because the benchmark generated titles from a small **48-word vocabulary**, almost every 3-letter prefix matched a dense subtree containing hundreds of tasks. In that dense case, DFS still visits many terminal entries, yielding a modest (~9–13%) edge over linear scan while paying higher memory (`77,650` nodes for 5,000 titles). In real user task lists with diverse, selective prefixes (or if subtree DFS terminates early / caches hot prefixes), Trie advantage grows substantially.

---

## 5. Automated Test Verification

Executed via `.venv\Scripts\python.exe -m pytest --cov=app --cov-report=term-missing`:
- **Result:** **`29 passed, 1 warning in 4.36s`**
- **Total Coverage:** **`94%`** (module highlights: `hash_map.py` 93%, `priority_heap.py` 94%, `top_k_heap.py` 97%, `trie.py` 97%, `undo_stack.py` 95%, `dsa_service.py` 96%, `api/v1/search.py` 100%, `api/v1/dsa.py` 100%, `api/v1/tasks.py` 100%).

### Key Edge Cases Verified
- Empty and single-element heaps, stack, and Trie.
- Equal `priority_score` tie-breaking by earlier deadline, then `None` deadline last, then lower `task_id`.
- Duplicate `task_id` pushes updating in-place rather than duplicating.
- `TopKMinHeap` exact parity with `BinaryMaxHeap.ordered_snapshot(k)` across 250 randomized entries with ties.
- Trie deletion pruning dead nodes without breaking sibling prefixes sharing the same root path.
- Lazy DB re-hydration after wiping in-memory `dsa_registry` (simulating server restart).
- Full Undo rollback chain (`delete` → `complete` → `update` → `create`) restoring real SQLite rows and Heap/Trie sync.
- Strict cross-user isolation: User B can never see User A's autocomplete hits, prioritized/next tasks, Top-K recommendations, Undo Stack, or DSA status metrics.

---

## 6. Reproducing Tests & Benchmarks

```powershell
cd c:\Users\nisha\Downloads\NIRVIX_AI\backend

# Run full automated test suite with coverage
.venv\Scripts\python.exe -m pytest --cov=app --cov-report=term-missing

# Run reproducible DSA benchmarks
.venv\Scripts\python.exe scripts\benchmark_dsa.py
```
