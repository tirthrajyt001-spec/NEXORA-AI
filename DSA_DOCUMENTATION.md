# NEXORA AI — Data Structures & Algorithms Documentation

> **Core Principle:** Every algorithm listed below is implemented from scratch in pure Python inside [`backend/app/dsa/`](backend/app/dsa/) (zero FastAPI / SQLAlchemy imports), actively wired into live FastAPI endpoints, unit-tested, isolated per user, and benchmarked with real reproducible measurements.

---

## 1. Architecture, Concurrency & Lifecycle

All per-user DSA structures are managed by [`DSARegistry`](backend/app/services/dsa_service.py):

```text
DSARegistry (single-process, thread-safe via threading.RLock)
  └── _workspaces: HashMap[user_id -> UserDSAWorkspace]
        ├── priority_queue: TaskPriorityQueue (BinaryMaxHeap + HashMap position index)
        ├── trie:           Trie (TrieNode + iterative DFS + HashMap token tracker)
        ├── task_map:       HashMap[task_id -> cached metadata snapshot]
        └── undo_stack:     BoundedStack (max_size = 50 reversible DB snapshots)
```

### Operational Guarantees & Limitations
1. **Strict Per-User Isolation:** Every user owns an isolated `UserDSAWorkspace`. Verified across every endpoint in `backend/tests/integration/test_security_hardening.py`.
2. **Atomic Lock Around Sync & Undo:** `sync_upsert_and_push_undo` and `sync_delete_and_push_undo` hold `self._lock` continuously across mutating the Trie, Heap, HashMap, and Undo Stack. Verified with 8-thread concurrent read/write tests in `test_correctness_hardening.py`.
3. **Single-Worker Requirement:** Because `DSARegistry` lives in process RAM, run Uvicorn with a **single worker** (`--workers 1`).
4. **Volatile Undo History:** Undo history is lost on server restart. Tasks persist in SQLite, and Heap/Trie/HashMap lazily re-hydrate on the next request.
5. **Live Clock Rescoring:** Because deadline urgency changes as time passes even without writes, `refresh_heap_for_time(now)` re-scores pending entries using the shared [`compute_priority_score`](backend/app/services/scoring.py) and rebuilds the heap (`O(n)`) on read.

---

## 2. Implemented Algorithms & API Integration

| Data Structure / Algorithm | File | Active FastAPI Endpoint(s) | Purpose |
|---|---|---|---|
| **Binary Max-Heap & Priority Queue** | [priority_heap.py](backend/app/dsa/priority_heap.py) | `GET /api/v1/tasks/prioritized`<br/>`GET /api/v1/tasks/next` | Full ordered ranking & root peek of pending tasks with deterministic tie-breaking. |
| **Top-K Min-Heap** | [top_k_heap.py](backend/app/dsa/top_k_heap.py) | `GET /api/v1/tasks/recommendations?k=`<br/>`GET /api/v1/ml/recommendations?k=`<br/>`GET /api/v1/tasks/{id}/similar?k=` | Retains only top `k` items in `O(n log k)` time and `O(k)` auxiliary space without sorting all `n`. |
| **Trie (`TrieNode` + `Trie`) + Iterative DFS** | [trie.py](backend/app/dsa/trie.py) | `GET /api/v1/search/autocomplete?q=` | NFC Unicode & Devanagari-safe prefix indexing (titles, tokens, tags) using explicit-stack DFS. |
| **HashMap (Separate Chaining)** | [hash_map.py](backend/app/dsa/hash_map.py) | `DSARegistry`, `BinaryMaxHeap`, `Trie`, `autocomplete`, `GET /api/v1/dsa/status` | `O(1)` avg workspace, heap position, token tracking, and metadata enrichment. |
| **Bounded Stack (Undo)** | [undo_stack.py](backend/app/dsa/undo_stack.py) | `POST /api/v1/tasks/undo`<br/>`GET /api/v1/tasks/undo/history` | LIFO snapshots rolling back SQLite state with PK-reuse guard, feedback/event relinking, and stale-update `ConflictError`. |

> **Not Implemented:** Graph-based Task Dependencies (`TaskDAG`) is NOT implemented (only an unused DB model stub exists).

---

## 3. Verified Complexity Analysis (Matches Actual Code)

### 3.1 `BinaryMaxHeap` & `TaskPriorityQueue`
| Operation | Time Complexity | Space Complexity | Notes |
|---|---|---|---|
| `heap.peek()` (raw structure) | `O(1)` | `O(1)` | Returns root `HeapEntry` |
| `GET /api/v1/tasks/next` (live endpoint) | **`O(n)`** | `O(n)` | Calls `refresh_heap_for_time(now)` before `peek()` so overdue tasks never go stale |
| `push(entry)` / `pop()` | `O(log n)` | `O(1)` aux | Updates internal `HashMap` position map during swaps |
| `update(entry)` / `remove(id)` | `O(log n)` avg | `O(1)` aux | `HashMap` locates index in `O(1)` avg |
| `build_heap(entries)` | `O(n)` | `O(n)` | Floyd's bottom-up heapify |
| `ordered_snapshot(limit=k)` | `O(n + k log n)` | `O(n)` | Non-destructive clone & extract (called after `O(n)` refresh on endpoint) |

**Tie-Breaking (`entry_beats(a, b)`):** higher `priority_score` → earlier `deadline` (`None` last) → lower `task_id`.

### 3.2 `TopKMinHeap` (`select_top_k`)
- Fixed-size min-heap of size `k` where index `0` is the weakest member of the current top-`k`.
- Time: **`O(n log k)`** · Space: **`O(k)`**.

### 3.3 `Trie`, `TrieNode` & Iterative DFS
- Normalization: `unicodedata.normalize("NFC", text)`, strips Devanagari danda (`।`/`॥`, `\u0964`/`\u0965`), keeps Devanagari combining matras intact via Unicode/Devanagari-safe token regex.
- Let `L` = prefix length, `m` = nodes visited in subtree, `t` = unique matched tasks, `C` = characters across task tokens:
  - `insert(title, task_id)`: `O(C)` time, `O(C)` worst-case space.
  - `delete(task_id)`: `O(C)` time, prunes dead nodes bottom-up.
  - `search_prefix(prefix, limit)`: `O(L + m + t log t)` time, `O(m + t)` space.

### 3.4 `HashMap` (Separate Chaining + Dynamic Resizing)
- Default capacity `16`, load-factor threshold `0.75`, doubles capacity on resize.
- Time: `put`, `get`, `delete`, `contains` → `O(1)` average, `O(n)` worst-case.
- Space: `O(capacity + n)`.

### 3.5 `BoundedStack` (Undo)
- `collections.deque(maxlen=50)` per user.
- `push`, `pop`, `peek`: `O(1)` · `history(limit)`: `O(limit)` · Space: `O(50)`.
- Delete-undo guards against SQLite `INTEGER PRIMARY KEY` reuse by assigning a new ID on collision and re-linking stored `CategoryFeedback` and `TaskEvent` rows. Update/complete-undo compares the live row to `entry.after_state` and raises `409 Conflict` if modified externally.

---

## 4. Real Benchmark Results (Python `3.13.4`)

Reproduce via:
```powershell
cd backend
.venv\Scripts\python.exe scripts/benchmark_dsa.py
```

### 4.1 `TopKMinHeap` vs Full `sorted()` (`k = 5`, 20 repeats)
| Tasks (`n`) | `TopKMinHeap` (ms) | Full `sorted()` (ms) | Speedup |
|---:|---:|---:|---:|
| 500 | 1.835 | 2.695 | **1.47×** |
| 2,000 | 6.833 | 13.430 | **1.97×** |
| 10,000 | 25.780 | 91.536 | **3.55×** |

### 4.2 `BinaryMaxHeap` & Realistic `HashMap` (Default Capacity `16`, String Keys, Dynamic Resizing)
| Tasks (`n`) | `build_heap` (ms) | 1,000 `peek()` (ms) | 200 `update()` (ms) | `HashMap` insert (ms) | `dict` insert (ms) | 1,000 `HashMap.get` (ms) | 1,000 `dict.get` (ms) | 1,000 Linear (ms) | Resizes | Capacity | Load Factor | Max Chain |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 100 | 0.199 | 0.055 | 0.504 | 0.086 | 0.031 | 0.197 | 0.026 | 1.177 | 4 | 256 | 0.3906 | 3 |
| 1,000 | 2.192 | 0.053 | 0.553 | 0.902 | 0.067 | 0.231 | 0.030 | 12.075 | 7 | 2,048 | 0.4883 | 5 |
| 5,000 | 15.165 | 0.054 | 0.577 | 4.235 | 0.336 | 0.269 | 0.046 | 60.880 | 9 | 8,192 | 0.6104 | 6 |

**Honest Takeaways:**
- Raw `BinaryMaxHeap.peek()` stays flat (`0.053–0.055 ms` for 1,000 calls), confirming `O(1)` heap root access.
- Starting `HashMap` at default capacity `16` triggers real dynamic resizing (`4 → 7 → 9` resizes) with realistic load factors (`0.39–0.61`) and chain lengths (`3–6`).
- Pure-Python `HashMap` beats linear scan by **~226×** at `n = 5,000` (`0.269 ms` vs `60.88 ms`), while honestly trailing CPython's C-implemented `dict` (`0.046 ms`, ~5.8× faster) due to Python bytecode overhead.

### 4.3 `Trie + DFS` vs Linear Scan (200 queries, 48-word synthetic vocabulary)
| Tasks (`n`) | `Trie + DFS` total (ms) | Linear total (ms) | Trie avg (µs/query) | Linear avg (µs/query) | Trie Nodes |
|---:|---:|---:|---:|---:|---:|
| 100 | 8.935 | 8.925 | 44.67 | 44.62 | 2,244 |
| 1,000 | 86.180 | 93.750 | 430.90 | 468.75 | 18,292 |
| 5,000 | 437.963 | 454.981 | 2,189.81 | 2,274.91 | 77,650 |

> **Honest Note:** Autocomplete is **NOT sub-millisecond** at `n = 5,000` — measured average is **`2.19 ms` per query** (`2,189.81 µs`) under a dense 48-word synthetic vocabulary where almost every 3-letter prefix matches hundreds of tasks. For small/diverse user task lists (or selective prefixes), subtree DFS visits far fewer nodes.

---

## 5. Automated Verification

Executed via `.venv\Scripts\python.exe -m pytest --cov=app --cov-report=term-missing`:
- **Full Suite:** **`55 passed, 34 warnings in 20.09s`** · **`95%`** total coverage (`2547` stmts, `138` miss).
- Module coverage: `hash_map.py` `93%`, `priority_heap.py` `94%`, `top_k_heap.py` `97%`, `trie.py` `97%`, `undo_stack.py` `95%`, `dsa_service.py` `98%`, `scoring.py` `97%`.
- Key verified behaviors: truly equal-score tie-breaking (`priority_score=4.0` in unit tests; `5.0 == 5.0` in API tests), live clock rescoring without writes, Devanagari NFC & matra preservation, simultaneous SQLite PK collision on delete-undo with feedback/event relinking, stale update conflict rejection, and 8-thread concurrent `DSARegistry` access.
