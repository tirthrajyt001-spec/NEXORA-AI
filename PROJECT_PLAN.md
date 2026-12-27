# NEXORA AI — Project Plan (Historical Reference)

> **Project Title:** Intelligent Productivity Management System Using Artificial Intelligence, Machine Learning, and Data Structures & Algorithms  
> **Project Name:** NEXORA AI (workspace folder: `NIRVIX_AI`)  
> **Submission Deadline:** December 31, 2026  
> **Budget:** ₹0 / $0 (100% free, open-source, local-first stack; zero paid APIs or subscriptions)  
> **Status:** ✅ **Implemented & Hardened** — See [README.md](README.md), [ARCHITECTURE.md](ARCHITECTURE.md), [DSA_DOCUMENTATION.md](DSA_DOCUMENTATION.md), [ML_DOCUMENTATION.md](ML_DOCUMENTATION.md), and [TEST_REPORT.md](TEST_REPORT.md) for current verified state.

---

## 1. Environment Snapshot (Dec 27, 2026)
- **OS:** Windows 11 Home Single Language (PowerShell 5.1)
- **Python:** `3.13.4` inside `backend/.venv` (SQLite `3.49.1` built in)
- **Node.js / npm:** `v24.19.0` / `11.17.0`
- **Git:** `2.47.1.windows.2`
- **Not installed:** `ollama`, `docker`, `uv`, `poetry` (not needed for this submission).

---

## 2. Final Feature Scope (Actual Outcome)

### Mandatory Features (All Shipped & Hardened)
| # | Feature | Status | Actual Implementation |
|---|---|---|---|
| M1 | User Registration, Login & Logout | ✅ Done | Argon2id (`pwdlib`), pinned HS256 JWT (60-min default expiry), SQLite `revoked_tokens` logout, per-IP rate limiting |
| M2 | Smart Task Management | ✅ Done | Full CRUD, UTC deadlines, tags, filters, sorting, pagination, strict Pydantic bounds |
| M3 | Automatic Task Classification | ✅ Done | 6 categories (`Education`, `Career`, `Work`, `Personal`, `Health`, `Finance`); `FeatureUnion` TF-IDF + `LogisticRegression` selected via `StratifiedGroupKFold` CV (`v20261227_111344`); low-confidence manual prompt |
| M4 | Heap-Based Task Prioritization | ✅ Done | Pure-Python `BinaryMaxHeap` + live `O(n)` clock-aware rescoring on read using [scoring.py](backend/app/services/scoring.py) |
| M5 | Trie-Based Search Autocomplete | ✅ Done | Pure-Python `Trie` + iterative DFS + `HashMap`, NFC & Devanagari-safe. Measured avg: **`2.19 ms/query`** at `n=5,000` (48-word synthetic vocab — NOT sub-millisecond) |
| M6 | Productivity Dashboard & Analytics | ✅ Done | Pandas + NumPy aggregations with `tz_offset_minutes` (IST supported) + Recharts UI + live ML metrics/confusion matrix |

### Optional Tier 1 Features (Shipped & Hardened)
| Feature | Status | Notes |
|---|---|---|
| Stack-Based Undo | ✅ Done | Pure-Python `BoundedStack` (volatile, max 50) rolling back SQLite with PK-reuse guard, event/feedback relinking, stale conflict rejection |
| Cosine Similarity + `TopKMinHeap` | ✅ Done | Per-user TF-IDF cosine + `normalized_urgency_score` (`quality_evaluated: false`) |

### Not Implemented / Future Roadmap (Explicitly Deferred)
| Feature | Status | Notes |
|---|---|---|
| Graph-Based Task Dependencies (`DAG`) | ❌ Not Implemented | Unused DB model stub `task_dependency.py` exists; no DAG engine, API, or UI |
| PDF Intelligence | ❌ Not Implemented | Future roadmap |
| Local AI Assistant (Ollama) | ❌ Not Implemented | Future roadmap |

---

## 3. Verification Criteria Status
- [x] Zero paid APIs or external accounts.
- [x] All 6 mandatory + 2 Tier 1 optional features implemented and tested.
- [x] Cross-user isolation verified across every endpoint (`test_security_hardening.py`).
- [x] Honest group-aware ML metrics persisted in `metrics.json` (flagged `development_estimate_optimistically_biased` until blind test supplied).
- [x] Reproducible DSA benchmarks updated with default-capacity `HashMap` resizing vs Python `dict`.
- [x] `pytest --cov=app` (`55 passed, 95% coverage`), `oxlint` (`0 errors`), `vite build` (`built in 1.39s`).
- [x] Git history audited clean (zero `.env`, `.db`, `.joblib`, or secrets).
- [ ] User-supplied hand-written `backend/app/ml/data/blind_test.csv` (pending user input).
