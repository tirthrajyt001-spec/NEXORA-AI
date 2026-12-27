# NEXORA AI — Implementation Tasks Checklist

Legend: `[x]` Done · `[ ]` Pending · `[!]` Not Implemented / Deferred

---

## Completed Milestones

### Foundation, Auth & Security
- [x] Git repo, `.gitignore`, `backend/.env.example`, pinned `backend/requirements.txt`
- [x] SQLAlchemy 2.0 + SQLite (`WAL`, `foreign_keys=ON`, `busy_timeout`) + models (`User`, `Task`, `TaskEvent`, `CategoryFeedback`, `RevokedToken`, unused `TaskDependency` stub)
- [x] Argon2id hashing + pinned HS256 JWT with `jti` + 60-minute default expiry
- [x] Server-side logout (`POST /api/v1/auth/logout` -> `revoked_tokens`)
- [x] Thread-safe in-memory sliding-window rate limiter on `/auth/login` and `/auth/register`
- [x] Strict Pydantic v2 input bounds & `extra="forbid"` across all endpoints
- [x] Security headers, CORS allowlist, and Git history secret audit (clean)

### Core Tasks & Pure-Python DSA Engine
- [x] Full Task CRUD + event logging + UTC deadline normalization
- [x] Single shared priority scorer ([scoring.py](backend/app/services/scoring.py)) used by Tasks, DSA, and Analytics
- [x] `BinaryMaxHeap` + `TaskPriorityQueue` with live `O(n)` clock rescoring on read
- [x] `TopKMinHeap` (`O(n log k)` time, `O(k)` space)
- [x] `Trie` + `TrieNode` + iterative DFS with Unicode NFC & Devanagari matra preservation
- [x] Separate-chaining `HashMap` with dynamic resizing
- [x] `BoundedStack` undo with SQLite rollback, PK-reuse guard, event/feedback relinking, stale-snapshot `409 Conflict`
- [x] `DSARegistry` atomic lock around sync + undo; concurrency test (8 threads)
- [x] Realistic `backend/scripts/benchmark_dsa.py` (default cap `16`, string keys, resizing, vs `dict` & linear scan)

### AI / ML Engine (Hardened)
- [x] Balanced 432-row synthetic dataset (`en`/`hinglish`/`hi`, 6 categories) with `group_id` (`151` groups)
- [x] `StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42)` outer split & inner CV (zero text & group overlap)
- [x] Train-only CV model selection (`logistic_regression`, `v20261227_111344`), majority-class baseline, Wilson 95% CIs, per-language sample sizes
- [x] Train-OOF `confidence_threshold` + `low_confidence` flag + manual UI selection prompt
- [x] Optional `--blind-test` hook (`backend/app/ml/data/blind_test.csv`, not supplied yet)
- [x] Recommender renamed from `P(urgency)` to `normalized_urgency_score` (`quality_evaluated: false`)

### Frontend & Analytics
- [x] React 19 + Vite 8 + Tailwind v4 + Lucide + Recharts (8 pages, dark/light mode, responsive)
- [x] Analytics API passes client `tz_offset_minutes` (IST `+330` verified)
- [x] `oxlint` (`0 errors, 6 warnings`) and `vite build` (`built in 1.39s`)
- [x] Windows startup scripts: `start_backend.bat`, `start_frontend.bat`

### Testing & Documentation
- [x] Document Intelligence (`pypdf` + chunking + TF-IDF cosine + `TopKMinHeap` + provider seam + `/documents` UI)
- [x] Full `pytest --cov=app --cov-report=term-missing`: **`62 passed, 34 warnings in 21.35s`, `95%` coverage**
- [x] Exhaustive two-user isolation matrix across all endpoints (`test_security_hardening.py`)
- [x] Root [README.md](README.md) with fresh-clone setup, API table, real results, limitations, and demo script
- [x] All docs synced with real code/metrics and relative links only (zero `file:///` links)

---

## Pending / Not Implemented
- [ ] Optional user-supplied hand-written `backend/app/ml/data/blind_test.csv` for unbiased final evaluation
- [!] **Graph-based Task Dependencies (`DAG`):** NOT implemented (only unused DB stub exists)
- [!] **Local AI Assistant (Ollama):** NOT implemented (stub only in `doc_providers.py`)
- [!] **Optional `backend/scripts/seed_demo.py`:** NOT created
