# NEXORA AI — Implementation Tasks Checklist

> **Rule:** Do NOT start checking off implementation tasks until `PROJECT_PLAN.md`, `ARCHITECTURE.md`, and `TASKS.md` are approved.  
> **Gate:** Tier 1 optional tasks start **only** after all Mandatory (M1–M6) tasks pass verification.  
> **Integrity Rule:** Never fabricate accuracy metrics, test results, or benchmark timings. Record only outputs produced by real executions.

Legend: `[ ]` Pending · `[~]` In Progress · `[x]` Done · `[!]` Blocked / Deferred

---

## Pre-Implementation Decisions (User Sign-Off)
- [x] Confirm Python interpreter: **Python 3.13.4** (`backend\.venv` created and verified)
- [x] Workspace folder kept as `NIRVIX_AI` (project branded `NEXORA AI`)
- [x] Confirm optional feature scope: Mandatory (M1–M6) + Tier 1 (Undo, Similarity) + conditional Tier 2 (DAG); defer Tier 3 (PDF, Local AI) to v2
- [~] Dec 31 submission cutoff time (treat Dec 30 evening as feature freeze)
- [x] Approve plan to begin Day 1 coding

---

## Day 1 — Saturday, Dec 27, 2026 (Foundation, Security & Auth)

### 1.1 Repo & Environment Setup
- [x] Initialize Git repository (`git init`) and create comprehensive `.gitignore`
- [x] Create `backend/` directory skeleton per `ARCHITECTURE.md` *(frontend skeleton pending)*
- [x] Create `backend/.venv` and install pinned `backend/requirements.txt` (`fastapi`, `uvicorn[standard]`, `SQLAlchemy`, `pydantic`, `pydantic-settings`, `email-validator`, `pwdlib[argon2]`, `PyJWT`, `pytest`, `pytest-cov`, `httpx`, `python-dotenv`) — *ML/analytics packages (`scikit-learn`, `pandas`, `numpy`, `joblib`) will be added in Day 2/3*
- [x] Create `backend/.env.example` and local `backend/.env` with generated random `JWT_SECRET_KEY` (git-ignored)
- [x] Verify FastAPI `/api/v1/health` responds cleanly on `http://127.0.0.1:8000`

### 1.2 Backend Core & Database Layer
- [x] Implement `app/core/config.py` (Pydantic Settings, env validation, relative SQLite path resolution)
- [x] Implement `app/core/logging.py` and `app/core/exceptions.py` (structured JSON errors)
- [x] Implement `app/db/session.py` (SQLAlchemy 2.0 + SQLite `WAL`, `foreign_keys=ON`, `busy_timeout`)
- [x] Implement `app/db/base.py` and models: `User`, `Task`, `TaskEvent`, `TaskDependency` (with indexes & constraints)
- [x] Auto-create schema cleanly via FastAPI lifespan startup hook *(verified tables: `task_dependencies`, `task_events`, `tasks`, `users`; `journal_mode=wal`)*

### 1.3 Secure Authentication (M1)
- [x] Implement `app/core/security.py` (Argon2id hash/verify via `pwdlib`, HS256 JWT via `PyJWT`)
- [x] Implement `app/repositories/user_repo.py` and `app/services/auth_service.py`
- [x] Implement `app/api/deps.py` (`get_db`, `get_current_user` with Swagger Bearer support)
- [x] Implement `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `GET /api/v1/auth/me`
- [x] Add security headers middleware (`nosniff`, `DENY`, `no-referrer`) & explicit CORS allowlist
- [x] Write & run `tests/integration/test_auth_api.py` and `tests/unit/test_security_and_scoring.py` — **13/13 total tests passed, 92% coverage (2.17s)**

### 1.4 Frontend Scaffold & Auth UI
- [x] Scaffold Vite 8 + React 19 app in `frontend/` and install `tailwindcss`, `@tailwindcss/vite`, `react-router-dom`, `lucide-react`, `recharts` (0 npm vulnerabilities)
- [x] Configure Vite `/api` proxy to `http://127.0.0.1:8000`
- [x] Create design system tokens in `index.css` (blue/purple SaaS palette, dark & light mode, responsive breakpoints, inline SVG favicon)
- [x] Build `api/client.js`, `AuthContext.jsx`, `ThemeContext.jsx`, `ToastContext.jsx`, `ErrorBoundary.jsx`
- [x] Build responsive `AppShell` (collapsible desktop sidebar + mobile drawer + Undo button + `/` search shortcut)
- [x] Build `LandingPage`, `LoginPage`, and `RegisterPage` with accessible validation and live backend status badges

---

## Day 2 — Sunday, Dec 28, 2026 (Tasks CRUD, DSA Core & ML Pipeline)

### 2.1 Smart Task Management (M2)
- [x] Implement `app/schemas/task.py` (strict Pydantic v2 DTOs, enums, `extra="forbid"`, tag cleaning, UTC normalization)
- [x] Implement `app/repositories/task_repo.py` and `app/repositories/event_repo.py` (every method requires `user_id`)
- [x] Implement `app/services/task_service.py` (CRUD, completion/reopen transitions, event logging, UTC timestamps, deterministic `priority_score`)
- [x] Implement `/api/v1/tasks` endpoints (`GET`, `POST`, `GET /{id}`, `PATCH /{id}`, `POST /{id}/complete`, `DELETE /{id}`)
- [x] Write & run `tests/integration/test_tasks_api.py` and `tests/integration/test_isolation.py` *(both automated pytest and live HTTP isolation checks against port 8000 passed)*

### 2.2 Custom Heap Prioritization & Top-K Recommendations (M4 + Optional Top-K)
- [x] Implement pure Python `BinaryMaxHeap` & `TaskPriorityQueue` in `app/dsa/priority_heap.py` (`push`, `pop`, `peek`, `update`, `remove`, `ordered_snapshot`, `build_heap`, deterministic tie-breaking by deadline then `task_id`)
- [x] Implement pure Python `TopKMinHeap` in `app/dsa/top_k_heap.py` ($O(n \log k)$ time, $O(k)$ space)
- [x] Implement separate-chaining `HashMap` in `app/dsa/hash_map.py` (used across `DSARegistry`, `BinaryMaxHeap`, `Trie`, and autocomplete metadata enrichment)
- [x] Implement `app/services/dsa_service.py` (thread-safe per-user `UserDSAWorkspace`, lazy DB hydration, write-through sync)
- [x] Implement `GET /api/v1/tasks/prioritized`, `GET /api/v1/tasks/next`, `GET /api/v1/tasks/recommendations`, and `GET /api/v1/dsa/status`
- [x] Write & run `tests/unit/test_priority_heap.py`, `tests/unit/test_top_k_heap.py`, and `tests/unit/test_hash_map.py`

### 2.3 Custom Trie Search Autocomplete & DFS (M5)
- [x] Implement pure Python `TrieNode` and `Trie` with explicit iterative DFS traversal in `app/dsa/trie.py` (normalized multi-token insert, sibling-safe delete pruning, ranked prefix search)
- [x] Integrate per-user Trie into `app/services/dsa_service.py` with $O(1)$ average HashMap metadata lookup
- [x] Implement `GET /api/v1/search/autocomplete`
- [x] Write & run `tests/unit/test_trie.py` and `tests/integration/test_dsa_api.py`

### 2.4 TF-IDF + Naive Bayes / Logistic Regression ML Pipeline (M3)
- [x] Create curated, balanced **synthetic demonstration** dataset `backend/app/ml/data/tasks_dataset.csv` (**432 unique rows**: 72 per category × 6 categories; 144 `en` + 144 `hinglish` + 144 `hi` Devanagari)
- [x] Implement shared Unicode-safe `app/ml/preprocessing.py` (preserves Devanagari matras, strips danda `।`/`॥`, zero train/serve skew)
- [x] Implement `app/ml/train.py` (duplicate leakage guard `overlap=0`, stratified `category__language` 80/20 split, 5-fold CV, compares `MultinomialNB` vs `LogisticRegression` on FeatureUnion word+char TF-IDF, persists `task_classifier.joblib` & honest `metrics.json`)
- [x] Run `train.py` (`v20261227_093105`) — **Selected: `multinomial_naive_bayes`** (Holdout Accuracy `82.76%`, Macro-F1 `0.8272`, CV Macro-F1 `0.6458 ± 0.0222`; `logistic_regression` CV Macro-F1 `0.6762 ± 0.0265`, Holdout Accuracy `80.46%`)
- [x] Implement inference-only `app/ml/classifier.py` (lazy load, top-3 probs, graceful `ModelUnavailableError` if artifact missing)
- [x] Implement `GET /api/v1/ml/categories`, `POST /api/v1/ml/predict`, `GET /api/v1/ml/metrics`, `POST/GET /api/v1/ml/feedback` (user category correction + `CategoryFeedback` table)
- [x] Integrate optional `auto_classify=true` into `POST /api/v1/tasks` (graceful fallback if model missing)
- [x] Write & run `tests/unit/test_ml_pipeline.py` and `tests/integration/test_ml_api.py`

### 2.5 Frontend Core Feature Screens
- [x] Build `TasksPage` (List + **Heap Priority Queue** toggle, status/priority/category/sort filters, edit/complete/delete, Undo Stack history modal)
- [x] Build `TaskFormModal` with live ML "Suggest Category" button showing confidence & top alternatives + auto-classify toggle + feedback capture
- [x] Build `SearchPage` (debounced Trie+DFS autocomplete, keyboard arrow/Enter navigation, Task Inspector, live DSA status strip)
- [x] Build `AboutPage` (live backend/ML status, stack, DSA Big-O table, security & v2 roadmap)

---

## Day 3 — Monday, Dec 29, 2026 (Analytics Dashboard, Tier 1 Optional & Polish)

### 3.1 Productivity Dashboard & Analytics (M6)
- [x] Implement `app/services/analytics_service.py` using Pandas + NumPy (KPI counts, completion rate, 7/14/30-day trend, category/priority/status breakdown, overdue tasks, upcoming deadlines, streak)
- [x] Implement `GET /api/v1/analytics/overview`
- [x] Write & run `tests/integration/test_analytics_api.py` (including zero-task new-user edge case & cross-user isolation)
- [x] Build `DashboardPage` & `AnalyticsPage` with Recharts:
  - [x] KPI summary cards (Total, Pending, Completed, Overdue)
  - [x] Recommended Next Task (`BinaryMaxHeap.peek()`) + Upcoming Deadlines
  - [x] Completion vs creation trend chart (AreaChart)
  - [x] Category distribution chart (Pie/Donut + BarChart)
  - [x] Priority bucket chart (Stacked BarChart)
  - [x] ML Model Transparency panel displaying real numbers & confusion matrix from `metrics.json`

### 3.2 Mandatory Feature Gate Check (M1–M6)
- [x] Verify all M1–M6 backend tests pass (`pytest`: **39/39 passed, 92% coverage**)
- [x] Verify all major UI workflows end-to-end via Vite proxy & headless Edge Playwright (`Landing`, `Register`, `Dashboard`, `Tasks + ML Suggest`, `Heap Queue`, `Trie Search`, `Analytics + Confusion Matrix`, `About`, `Dark Mode + 375px Mobile Drawer`, `TopBar Stack Undo`) — **zero page errors**

### 3.3 Tier 1 Optional Features *(Backend + UI Complete)*
- [x] Implement pure Python `BoundedStack` (`app/dsa/undo_stack.py`) + `tests/unit/test_undo_stack.py`
- [x] Integrate Stack Undo with real SQLite rollback in `TaskService` + `POST /api/v1/tasks/undo` + `GET /api/v1/tasks/undo/history` + UI Toast/TopBar Undo & History modal
- [x] Implement TF-IDF Cosine Similarity + `TopKMinHeap` recommender (`app/ml/recommender.py`, strictly user-scoped) + `GET /api/v1/tasks/{id}/similar` + `GET /api/v1/ml/recommendations`
- [x] Add "Similar Tasks" modal in `TasksPage`, inspector panel in `SearchPage`, and Top-K Personalized Picks in `DashboardPage`

### 3.4 Responsive UI/UX Polish & Security Tests
- [x] Verify mobile (`375px` drawer) and desktop (`1280px` collapsible sidebar) viewports
- [x] Add loading skeletons, clean empty states, toast notifications, and React `ErrorBoundary`
- [x] Cross-user isolation verified across Tasks, DSA (Heap/Trie/HashMap/Undo), ML feedback, Recommendations, and Analytics

---

## Day 4 — Tuesday, Dec 30 & Wednesday, Dec 31, 2026 (Tier 2 Bonus, Benchmarks & Submission)

### 4.1 Tier 2 Optional Feature *(Conditional — Dec 30 morning)*
- [ ] Implement pure Python `TaskDAG` (`app/dsa/dependency_graph.py`) with DFS cycle detection & Kahn's topological sort + unit tests
- [ ] Implement `/api/v1/dependencies` endpoints + blocked-task penalty in `PriorityService`
- [ ] Add minimal prerequisite selector & "Blocked" badge in Task UI

### 4.2 Real Benchmarks & Full Verification (Dec 30 afternoon)
- [x] Write & run `backend/scripts/benchmark_dsa.py` (Trie+DFS vs linear scan; Top-K Heap vs full sort; BinaryMaxHeap & HashMap diagnostics) and document real outputs in `DSA_DOCUMENTATION.md`
- [ ] Write `backend/scripts/seed_demo.py` (optional demo user with realistic sample tasks)
- [x] Run full `pytest --cov=app --cov-report=term-missing` — **39/39 passed, 92% coverage (6.12s)**
- [x] Run `cd frontend && npm run build` — **0 errors, built in 746ms** *(0 lint errors in `oxlint`)*
- [x] Complete 17-point Playwright (Edge) integration suite, inspect server logs, and publish `TEST_REPORT.md`
- [x] Create Windows startup scripts: `start_backend.bat` and `start_frontend.bat`

### 4.3 Documentation, Freeze & Submission (Dec 30 evening → Dec 31)
- [ ] Write `README.md` with setup instructions, architecture summary, Big-O table, real ML & benchmark outputs, security checklist, API table, and viva talking points
- [ ] **Feature Freeze** (Dec 30 evening — bug fixes only thereafter)
- [ ] Clean end-to-end smoke test from scratch (fresh DB + re-run `train.py` + live UI walkthrough)
- [ ] Verify `.env`, `*.db`, and temp files are NOT tracked in Git
- [ ] Final Git commit & submission on **Dec 31, 2026**

---

## Deferred to Post-Deadline Roadmap (v2)
- [!] **PDF Intelligence** (`app/plugins/pdf_intel/`): local `pypdf` extraction + task/deadline parser + TF-IDF classification
- [!] **Local AI Assistant** (`app/plugins/assistant/`): RAG over user tasks/PDFs backed by optional local Ollama (`qwen2.5:3b` / `llama3.2:3b`)
- [!] **Database Upgrade**: SQLite → PostgreSQL + Alembic migrations
- [!] **Containerization & CI**: Docker Compose + GitHub Actions workflow
