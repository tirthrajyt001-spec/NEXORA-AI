# NEXORA AI — Project Plan

> **Project Title:** Intelligent Productivity Management System Using Artificial Intelligence, Machine Learning, and Data Structures & Algorithms  
> **Project Name:** NEXORA AI  
> **Current Date:** December 27, 2026  
> **Submission Deadline:** December 31, 2026  
> **Budget:** ₹0 / $0 (100% free, open-source, local-first stack; zero paid APIs or subscriptions)  
> **Purpose:** B.Tech CSE Academic Submission + Internship / Placement Portfolio Project  
> **Status:** 🟡 Planning Phase — Awaiting Approval (No application code written yet)

---

## 1. Environment & Workspace Inspection Report

Inspection performed on **2026-12-27** on `c:\Users\nisha\Downloads\NIRVIX_AI`.

### 1.1 Workspace Status
- **Directory:** `c:\Users\nisha\Downloads\NIRVIX_AI`
- **Contents:** Empty (no existing code, `.git`, or config files).
- **Naming Note:** The workspace folder is currently named `NIRVIX_AI`, while the requested project name is **NEXORA AI**. Before implementation starts, you can either keep this root folder or rename it to `NEXORA_AI`.

### 1.2 Hardware Snapshot
| Component | Detected Specification | Impact on NEXORA AI |
|---|---|---|
| OS | Windows 11 Home Single Language | Use PowerShell commands and `backend\.venv\Scripts\activate` |
| CPU | AMD Ryzen 7 7435HS (8 cores / 16 threads) | Fast ML training, Vite builds, and pytest runs |
| RAM | 15.8 GB total (~8.0 GB free) | Plenty for full stack; viable for small quantized local LLMs (3B–4B) in v2 |
| Free Disk (`C:`) | 226.1 GB | More than enough for virtual environments, datasets, and models |

### 1.3 Installed Toolchain
| Tool | Required / Planned | Detected | Status & Action |
|---|---|---|---|
| Python | 3.11 (requested) | **Python 3.13.4** (`py --list` shows 3.13 only) | ⚠️ **Gap:** Python 3.11 is not installed. See decision note below. |
| pip | Package installer | `pip 25.1.1` | ✅ Ready |
| SQLite | Embedded DB | `sqlite3` module `3.49.1` built into Python | ✅ Ready (standalone CLI not required) |
| Node.js | Vite + React runtime | `v24.19.0` | ✅ Ready |
| npm | JS package manager | `11.17.0` | ✅ Ready |
| Git | Version control | `2.47.1.windows.2` | ✅ Ready |
| VS Code | Editor | Installed (`code.cmd`) | ✅ Ready |
| `winget` | Package manager | Installed | ✅ Can install Python 3.11 or Ollama if ever needed |
| `ollama` CLI | Optional v2 Local AI | Not installed | ℹ️ Only needed for post-deadline Tier 3 roadmap |
| `uv` / `poetry` / `docker` | Optional tooling | Not installed | ℹ️ Standard `venv` + `pip` is sufficient and portable |

### 1.4 Python Environment Decision (Python 3.11 vs. 3.13.4)
- **Option A (Recommended for speed):** Use the already-installed **Python 3.13.4** inside a dedicated virtual environment (`backend/.venv`). Your machine already shows working wheels for `fastapi 0.141.1`, `uvicorn 0.46.0`, `SQLAlchemy 2.0.41`, `scikit-learn 1.7.0`, `numpy 2.3.0`, `pandas 3.0.3`, `pydantic 2.10.6`, and `joblib 1.5.1` on 3.13. We will install only clean project-level dependencies inside `.venv`.
- **Option B (Strict rubric compliance):** If your college strictly mandates Python 3.11, install Python 3.11.x via `winget install Python.Python.3.11` and create `backend/.venv` with `py -3.11 -m venv .venv`.
- **Note on Auth & Testing Packages:** `pytest`, `httpx` (in venv), `pwdlib[argon2]` (modern replacement for deprecated `passlib`), `PyJWT` (actively maintained vs. `python-jose`), and `email-validator` will be declared in `backend/requirements.txt` and installed into `.venv` after approval.

---

## 2. Project Vision & Objectives

**NEXORA AI** is an intelligent, privacy-first, zero-cost productivity platform that combines:
1. **Production-style Full-Stack Engineering** (React + Vite + Tailwind + FastAPI + SQLite + SQLAlchemy + JWT auth).
2. **Genuine Classical Machine Learning** (TF-IDF + Multinomial Naive Bayes task auto-classification with reproducible training, stratified evaluation, and honest persisted metrics).
3. **Custom Data Structures & Algorithms** (from-scratch `BinaryMaxHeap`, `PrefixTrie`, `BoundedStack`, and optional `TaskDAG` with documented Big-O analysis, per-user isolation, and real benchmarks).
4. **Actionable Analytics** (Pandas & NumPy aggregations rendered with responsive Recharts visualizations).

### Core Engineering Principles
- **Zero Fake Data / Zero Fake Metrics:** Every accuracy, precision, recall, F1 score, confusion matrix, and benchmark number displayed in the app or docs will be generated directly by executing real scripts and `pytest` runs.
- **Strict Per-User Isolation:** Every database query and every in-memory DSA structure (Heap, Trie, Undo Stack, DAG) is strictly scoped by authenticated `user_id`.
- **Modular & Upgradeable:** Layered backend (API → Service → Repository → Model) and modular frontend (`features/*`) allow swapping SQLite → PostgreSQL, local DSA → Redis, or TF-IDF+NB → Transformers without rewriting business logic.
- **Zero Paid Services:** Everything runs locally with MIT/BSD/Apache open-source packages.

---

## 3. Feature Scope & Prioritization Matrix

Because the deadline is **December 31, 2026 (~4 days)**, scope is divided into **Mandatory Core**, **Tier 1/2 Optional**, and **Post-Deadline v2** so the submission is polished, complete, and thoroughly tested rather than half-finished.

### 3.1 Mandatory Features (Must Ship 100% Complete & Tested)
| # | Feature | Technical Implementation | Acceptance Criteria |
|---|---|---|---|
| M1 | User Registration & Login | `pwdlib[argon2]` password hashing, HS256 JWT tokens, Pydantic v2 validation, protected FastAPI dependencies | Register/login/logout/me work; invalid credentials fail generically; User A cannot read/edit/delete User B's tasks |
| M2 | Smart Task Management | Full CRUD, status (`todo`, `in_progress`, `completed`, `archived`), due dates, estimated minutes, importance (1–5), tags, category, filter/sort | Create/edit/complete/delete persist in SQLite across restarts; responsive cards/table on mobile & desktop |
| M3 | Automatic Task Classification | Custom text cleaner + `TfidfVectorizer` + `MultinomialNB` trained on a curated, labeled multi-class dataset (`Study`, `Coding`, `Work`, `Personal`, `Health`, `Finance`, `Admin`) | Returns predicted category, confidence score, and top-3 probabilities; auto-fills category with user override; real metrics saved via training script |
| M4 | Heap-Based Task Prioritization | Custom from-scratch `BinaryMaxHeap` (not just raw `heapq`) with composite urgency scoring (deadline, importance, effort, status, overdue boost, optional blocked penalty) | `GET /api/tasks/prioritized` serves top-$k$ tasks from heap; supports `push`, `pop`, `peek`, `update_key`, `heapify`; unit tests verify heap invariants |
| M5 | Trie-Based Search Autocomplete | Custom from-scratch `PrefixTrie` per user, indexed on task titles/tags, prefix normalization, frequency/recency-ranked top-$k$ suggestions | Sub-millisecond prefix autocomplete UI with keyboard navigation; stays synced on create/update/delete; benchmark script compares Trie vs linear scan |
| M6 | Productivity Dashboard & Analytics | Pandas + NumPy server-side aggregations + Recharts interactive charts | Shows KPI cards, completion trend, category breakdown, priority distribution, overdue count, completion rate, and honest ML model evaluation panel |

### 3.2 Optional Features (Time-Boxed Additions)
| Tier | Feature | Approach | Target Window |
|---|---|---|---|
| **Tier 1 (Recommended)** | Stack-Based Undo | Custom `BoundedStack` per user storing reversible command snapshots (`create`, `update`, `delete`, `status_change`) | Day 3 (after M1–M6 pass tests) |
| **Tier 1 (Recommended)** | Cosine Similarity Recommendations | Reuse trained TF-IDF vectorizer + cosine similarity over a user's tasks to surface related tasks & focus batches | Day 3 (after M1–M6 pass tests) |
| **Tier 2 (Bonus)** | Graph-Based Task Dependencies | Custom `TaskDAG` (adjacency list, cycle detection, Kahn's topological sort, blocked-task gating feeding priority score) | Day 4 morning (only if Day 3 is green) |
| **Tier 3 (v2 Roadmap)** | PDF Intelligence | Local PDF text extraction (`pypdf`) + sentence/date heuristic parsing + TF-IDF classification to convert syllabi/docs into tasks | Post-Dec 31 |
| **Tier 3 (v2 Roadmap)** | Local AI Assistant | Deterministic RAG assistant over user tasks/PDFs, optionally wired to local `Ollama` (`qwen2.5:3b` / `llama3.2:3b`) | Post-Dec 31 |

> **Why defer Tier 3?** PDF parsing edge cases and installing/tuning Ollama would consume 1–2 full days and risk destabilizing mandatory features before Dec 31. Deferring them to a cleanly architected v2 plugin interface demonstrates mature engineering prioritization during viva/placement interviews.

---

## 4. Realistic Four-Day Implementation Plan (Dec 27 – Dec 31, 2026)

> **Working Assumption:** Feature freeze on **Dec 30 evening** so **Dec 31** is strictly for final checks, viva prep, demo rehearsal, and clean submission.

### Day 1 — Saturday, Dec 27, 2026 (Foundation, Security & Auth)
- **Goal:** Working vertical slice with database, secure auth, isolated tests, and responsive frontend shell.
- **Morning/Afternoon (remaining day, ~4–5 hrs):**
  1. Finalize folder name & Python version (`3.13.4` in `backend/.venv`), initialize Git repository, `.gitignore`, and `.env.example`.
  2. Set up FastAPI app factory, Pydantic Settings config, structured logging, CORS allowlist, and SQLAlchemy 2.0 + SQLite engine (with `PRAGMA foreign_keys=ON` and `WAL` mode).
  3. Define database models (`User`, `Task`, `TaskCategory`, `TaskEvent`, `TaskDependency` schema stub for easy v2/Tier 2 upgrade).
  4. Build Auth module (`pwdlib[argon2]`, `PyJWT`, register/login/logout/me, `get_current_user` dependency).
  5. Write and pass initial Pytest suite for auth & cross-user guards.
  6. Scaffold Vite + React + Tailwind CSS frontend with responsive layout shell (sidebar/bottom drawer), theme tokens, Axios/Fetch API client, AuthContext, Login & Register pages.
- **End-of-Day Milestone:** User can register, log in, refresh session, and land on a protected responsive shell.

### Day 2 — Sunday, Dec 28, 2026 (Core Tasks, Custom DSA & ML Pipeline)
- **Goal:** Genuine core engines implemented, unit-tested, and wired end-to-end.
- **Session A — Smart Task CRUD + UI (~3 hrs):**
  1. Repository + Service layer for Tasks with strict `user_id` scoping and pagination/filtering.
  2. Build responsive Task Manager UI (create/edit modal, status pills, filter bar, mobile card layout).
- **Session B — Custom DSA Engines (~3 hrs):**
  1. Implement `BinaryMaxHeap` (`dsa/priority_heap.py`) + composite urgency scorer (`services/priority_service.py`).
  2. Implement `PrefixTrie` (`dsa/trie.py`) + per-user index registry (`services/search_service.py`) synced with task mutations and lazily hydrated from SQLite on server restart.
  3. Write comprehensive unit tests covering edge cases, empty/single-item states, duplicates, deletions, ties, and isolation.
- **Session C — TF-IDF + Naive Bayes ML Pipeline (~3 hrs):**
  1. Curate a clean, balanced, documented task dataset (`backend/ml/data/tasks_dataset.csv`) with ~350–500 realistic task examples across 6–7 categories (explicitly labeled as synthetic/curated educational seed data in docs — no misrepresented claims).
  2. Build reproducible training script (`backend/ml/train.py`): text normalization, stratified 80/20 train/test split, 5-fold stratified CV, `TfidfVectorizer` + `MultinomialNB` pipeline, save model via `joblib`, write **actual** metrics/classification report/confusion matrix to `backend/ml/artifacts/metrics.json`.
  3. Build `MLClassifierService` with lazy singleton load, graceful fallback if artifact missing, prediction + top-3 probabilities endpoint (`/api/ml/predict`), metrics endpoint (`/api/ml/metrics`), and integrate real-time auto-categorization suggestions into the Task form.
- **End-of-Day Milestone:** Full task lifecycle, live ML auto-classification, Heap priority queue view, and Trie autocomplete search all work in the browser and pass unit tests.

### Day 3 — Monday, Dec 29, 2026 (Analytics Dashboard, Tier 1 Optional & Responsive Polish)
- **Goal:** Complete all mandatory requirements (M1–M6) + high-value Tier 1 optional features.
- **Session A — Productivity Dashboard & Analytics (~3 hrs):**
  1. Build Pandas + NumPy analytics service computing completion rate, 7/14/30-day trend, category distribution, priority buckets, overdue count, average effort, and streak.
  2. Build Recharts dashboard (KPI cards, area/bar trend chart, category donut chart, priority distribution bar chart, ML Model Transparency card displaying actual `metrics.json` numbers).
  3. Add optional demo data generator CLI (`scripts/seed_demo.py`) clearly separated from real user accounts.
- **Session B — Tier 1 Optional Features (~2.5 hrs, only after M1–M6 are green):**
  1. Custom `BoundedStack` per user (`dsa/undo_stack.py`) + `/api/tasks/undo` endpoint + toast "Undo" button in UI.
  2. TF-IDF Cosine Similarity recommender (`ml/recommender.py`) + `/api/tasks/{id}/similar` endpoint + "Similar Tasks" panel in task detail view.
- **Session C — UI/UX Polish & Integration Tests (~2.5 hrs):**
  1. Responsive audit at `375px` (mobile), `768px` (tablet), `1280px+` (desktop).
  2. Loading skeletons, empty states, error boundaries, form validation, keyboard shortcut support for search.
  3. End-to-end API integration tests (including strict cross-user isolation tests for tasks, heap, trie, undo, similarity, and analytics).
- **End-of-Day Milestone:** All 6 mandatory features + 2 optional features polished and passing `pytest`.

### Day 4 — Tuesday, Dec 30 & Wednesday, Dec 31, 2026 (Tier 2 Bonus, Verification & Submission)
- **Goal:** Zero broken flows, verified benchmarks, interview-ready documentation.
- **Dec 30 Morning (Optional Tier 2, ~2.5 hrs — skip if any Day 3 bug remains):**
  1. Custom `TaskDAG` (`dsa/dependency_graph.py`) with cycle detection (DFS 3-color + Kahn's topological sort).
  2. API endpoints for add/remove dependency, execution order, and blocked-task penalty integration into `BinaryMaxHeap` score.
  3. Minimal, clean UI selector & blocked badge on Task cards.
- **Dec 30 Afternoon (QA, Benchmarks & Documentation, ~3 hrs):**
  1. Run full `pytest --cov` test suite and record exact pass/fail counts & coverage.
  2. Run `backend/scripts/benchmark_dsa.py` (Trie vs linear scan across 100 / 1,000 / 5,000 tasks; Heap push/pop vs repeated full sort) and save raw JSON/Markdown output — **no hand-made numbers**.
  3. Run `npm run build` to verify zero TypeScript/Vite/Tailwind production build errors.
  4. Write crisp `README.md` (setup, architecture diagram, Big-O table, real ML & benchmark outputs, security checklist, API table, demo flow, interview Q&A talking points).
  5. **Feature freeze** at end of Dec 30.
- **Dec 31 (Submission Buffer, ~1.5 hrs):**
  1. Clean smoke test from scratch (fresh DB, run training script, start backend + frontend, walk through live demo).
  2. Final Git commit & submission packaging.

---

## 5. Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Python 3.11 vs 3.13 incompatibility | Low | Medium | Confirm preference before Day 1; pin compatible versions in `backend/requirements.txt`; isolate in `.venv`. |
| Scope creep from optional features (PDF, local LLM) | High | High | Hard gate: Tier 1 starts only after M1–M6 pass; Tier 3 explicitly moved to v2 roadmap. |
| Cross-user data leakage in in-memory DSA (Trie/Heap/Stack) | Medium | Critical | Namespace every DSA structure by `user_id` inside thread-safe manager (`dict[int, Structure]`) + automated isolation tests. |
| Stale Trie/Heap after server restart or DB edit | Medium | Medium | Hydrate per-user structures lazily from SQLite on first access and update/invalidate on every write service call. |
| Small ML dataset overfitting / weak accuracy | Medium | Medium | Stratified CV, report honest macro-F1 + confusion matrix (not inflated accuracy), allow user override, document dataset limitations clearly. |
| Windows PowerShell / CORS / SQLite locking quirks | Low | Low | Enable SQLite `WAL` mode + `busy_timeout`; configure explicit Vite origin (`http://localhost:5173`) in CORS. |

---

## 6. Success Criteria & Verification Checklist

Before declaring NEXORA AI complete on Dec 31:
- [ ] Clean install works locally with zero paid APIs or external accounts.
- [ ] All 6 mandatory features work end-to-end with real SQLite persistence.
- [ ] Cross-user isolation tests pass for every API endpoint and DSA index.
- [ ] Real `train.py` evaluation metrics saved and surfaced honestly in UI + README.
- [ ] Real `benchmark_dsa.py` timings saved and reproducible.
- [ ] `pytest` suite passes and `npm run build` succeeds cleanly.
- [ ] Mobile (`375px`), tablet (`768px`), and desktop (`1280px+`) layouts verified.
- [ ] Git history contains clean, logical commits with zero committed secrets (`.env`, `.db`, large temp files ignored).

---

## 7. Decisions Needed From You Before Coding Starts

Please confirm the following so implementation can begin smoothly:
1. **Python version:** Use already-installed **Python 3.13.4** inside `backend/.venv` (recommended), or install Python 3.11.x first?
2. **Workspace folder name:** Keep `NIRVIX_AI` or rename to `NEXORA_AI`?
3. **Optional features scope:** Approve **Mandatory + Tier 1 (Undo Stack + Cosine Similarity) + conditional Tier 2 (Task DAG)** while deferring PDF Intelligence & Local AI Assistant to v2?
4. **Submission time on Dec 31:** Morning or end-of-day cutoff (helps tighten Dec 30 freeze time)?
