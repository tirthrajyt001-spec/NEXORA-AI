# NEXORA-AI

🚀 AI-Powered Application

🌐 **Live Demo:**

[Visit NEXORA-AI](https://nexora-ai-txeg.onrender.com)# NEXORA AI — Intelligent Productivity Management System

> **B.Tech CSE Academic Submission & Placement Portfolio Project**  
> **Budget:** ₹0 / $0 (100% free, local, open-source stack — zero paid APIs or subscriptions)  
> **Tech Stack:** React 19 · Vite 8 · Tailwind CSS v4 · Recharts · FastAPI · SQLite (WAL) · SQLAlchemy 2.0 · Scikit-learn · Pandas · NumPy · Argon2id · PyJWT · Pytest

---

## Key Features (Implemented & Verified)

1. **Authentication & Security** — Argon2id password hashing (`pwdlib`), HS256 JWT with pinned algorithm allowlist, server-side logout token revocation (`revoked_tokens` table), 60-minute default expiry, per-IP sliding-window rate limiting on login/register, strict Pydantic input bounds, and full per-user data isolation.
2. **Smart Task Management** — Full CRUD (`todo`, `in_progress`, `completed`, `archived`), UTC-normalized deadlines, tags, priority levels, filters, sorting, and pagination.
3. **Automatic Multilingual Task Classification (ML)** — `FeatureUnion` (`word` + `char_wb (2,5)` TF-IDF) + `LogisticRegression` / `MultinomialNB` trained across English, Hinglish, and Hindi (Devanagari) for **6 categories**: `Education`, `Career`, `Work`, `Personal`, `Health`, `Finance`. Selected strictly by group-aware cross-validation (`StratifiedGroupKFold`). Low-confidence predictions prompt manual category selection in the UI.
4. **Custom Pure-Python DSA Engine** — Zero-framework implementations in `backend/app/dsa/` actively wired into FastAPI:
   - `BinaryMaxHeap` + `TaskPriorityQueue` (live `O(n)` clock-aware rescoring on read + deterministic tie-breaking)
   - `TopKMinHeap` (`O(n log k)` time, `O(k)` space recommendation selector)
   - `Trie` + `TrieNode` + iterative DFS (NFC Unicode & Devanagari-safe prefix autocomplete)
   - `HashMap` (separate chaining with dynamic resizing)
   - `BoundedStack` (LIFO undo stack with real SQLite rollback, PK-reuse guard, event/feedback relinking, and stale-snapshot conflict checks)
5. **Heuristic Similarity & Focus Recommendations** — Per-user TF-IDF + cosine similarity combined with `normalized_urgency_score` (explicitly NOT a probability and NOT offline-evaluated).
6. **Productivity Analytics & Transparency Dashboard** — Pandas + NumPy aggregations with client timezone offset support (e.g. `+330` for IST), Recharts visualizations, and live ML evaluation metrics/confusion matrix.
7. **Document Intelligence (Extractive PDF Search)** — Secure PDF upload, `pypdf` text extraction, page-scoped overlapping chunking, per-user TF-IDF cosine similarity + `TopKMinHeap` retrieval with exact page citations, document deletion, and a modular `DocumentAnswerProvider` interface (`ExtractivePassageProvider` active; `OllamaProviderStub` disabled). Clearly distinguished from generative AI QA. See [DOCUMENT_INTELLIGENCE.md](DOCUMENT_INTELLIGENCE.md).

### Not Implemented (Future Work)
- **Graph-based Task Dependencies (DAG):** DB table stub (`backend/app/db/models/task_dependency.py`) exists; graph engine, API, and UI are **not implemented**.
- **Local AI Assistant (Ollama Generative QA):** Modular stub exists (`doc_providers.py`); not enabled in this build.

---

## Architecture Overview

```mermaid
flowchart TB
    UI["React 19 + Vite + Tailwind + Recharts"] -->|"/api/v1/* + Bearer JWT"| API["FastAPI (Single Worker)"]
    API --> Auth["JWT + RevokedToken + Rate Limiter"]
    Auth --> Svc["Services: Auth | Task | Analytics | DSARegistry"]
    Svc --> Scoring["Shared Heuristic Scoring (scoring.py)"]
    Svc --> DSA["Pure-Python DSA (per-user RLock)"]
    Svc --> ML["TF-IDF Classifier + Cosine Recommender"]
    Svc --> DB[("SQLite (WAL, FK ON)")]
    ML --> Artifacts[("task_classifier.joblib + metrics.json")]
```

Detailed architecture and exact database schema: [ARCHITECTURE.md](ARCHITECTURE.md).

---

## Fresh-Clone Setup (Windows PowerShell)

### Prerequisites
- Python **3.13** (or 3.11+)
- Node.js **20+** and `npm`

### 1. Backend Setup
```powershell
cd backend
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt

# Copy env template and generate a strong 48-byte random secret
Copy-Item .env.example .env
.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
# Paste the generated value into JWT_SECRET_KEY in backend/.env

# Train the ML classifier & generate metrics.json (optional if artifacts exist)
.venv\Scripts\python.exe -m app.ml.train

# Start FastAPI backend (MUST run with a single worker for in-memory DSA & rate limiter)
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

> To evaluate on your own hand-written blind holdout set (never committed or tuned on):
> ```powershell
> .venv\Scripts\python.exe -m app.ml.train --blind-test app/ml/data/blind_test.csv
> ```

### 2. Local Docker / Hugging Face Spaces Single-App Deployment

NEXORA AI includes a multi-stage [Dockerfile](Dockerfile) that builds the React frontend, trains the ML classifier cleanly during image build, and serves **both** the SPA and `/api/v1/*` from one FastAPI container on port `7860` (non-root UID `1000`, `--workers 1`).

See [DEPLOYMENT.md](DEPLOYMENT.md) for step-by-step free Hugging Face Docker Spaces deployment, GitHub Actions CI (`.github/workflows/ci.yml`), required secrets (`JWT_SECRET_KEY`), and **ephemeral database/PDF persistence limitations**.

### 3. Windows One-Click Startup Scripts

```powershell
# Terminal 1 (Backend on port 8000; auto-trains ML model if missing)
.\start_backend.bat

# Terminal 2 (Frontend on port 5173)
.\start_frontend.bat
```

### 4. Manual Local Frontend Setup
```powershell
cd frontend
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```

Open `http://127.0.0.1:5173`. Swagger API docs are at `http://127.0.0.1:8000/docs`.  
Convenience scripts on Windows: `start_backend.bat` and `start_frontend.bat`.

### 5. Run Verification Checks
```powershell
# Backend tests + coverage
cd backend
.venv\Scripts\python.exe -m pytest --cov=app --cov-report=term-missing

# Reproducible DSA benchmarks
.venv\Scripts\python.exe scripts/benchmark_dsa.py

# Frontend lint & production build
cd ../frontend
npm run lint
npm run build
```

---

## REST API Surface (`/api/v1`)

| Group | Method | Endpoint | Auth | Purpose |
|---|---|---|---|---|
| System | `GET` | `/api/v1/health` | Public | Liveness & DB connectivity check |
| Auth | `POST` | `/api/v1/auth/register` | Public | Register user (rate-limited: 5/min/IP) |
| Auth | `POST` | `/api/v1/auth/login` | Public | Issue HS256 JWT with `jti` (rate-limited: 10/min/IP) |
| Auth | `POST` | `/api/v1/auth/logout` | Required | Revoke current JWT `jti` in SQLite `revoked_tokens` |
| Auth | `GET` | `/api/v1/auth/me` | Required | Return authenticated user profile |
| Tasks | `GET` | `/api/v1/tasks` | Required | List user tasks (filter, sort, paginate) |
| Tasks | `POST` | `/api/v1/tasks` | Required | Create task (optional `auto_classify=true`; respects confidence threshold) |
| Tasks | `GET` | `/api/v1/tasks/{task_id}` | Required | Get single task (`404` if not owned) |
| Tasks | `PATCH` | `/api/v1/tasks/{task_id}` | Required | Update task fields + sync DSA |
| Tasks | `POST` | `/api/v1/tasks/{task_id}/complete` | Required | Mark task completed + log event |
| Tasks | `DELETE` | `/api/v1/tasks/{task_id}` | Required | Delete task + save undo snapshot |
| DSA | `GET` | `/api/v1/tasks/prioritized` | Required | BinaryMaxHeap ranked pending tasks (live clock rescore) |
| DSA | `GET` | `/api/v1/tasks/next` | Required | Highest-priority pending task (`BinaryMaxHeap.peek`) |
| DSA | `GET` | `/api/v1/tasks/recommendations` | Required | Top-K pending tasks via `TopKMinHeap` |
| DSA | `POST` | `/api/v1/tasks/undo` | Required | Pop `BoundedStack` & roll back SQLite state |
| DSA | `GET` | `/api/v1/tasks/undo/history` | Required | Inspect undo stack without popping |
| DSA | `GET` | `/api/v1/search/autocomplete` | Required | Trie + iterative DFS + HashMap prefix autocomplete |
| DSA | `GET` | `/api/v1/dsa/status` | Required | Per-user live DSA sizes & HashMap diagnostics |
| ML | `GET` | `/api/v1/ml/categories` | Public | List 6 canonical categories & model availability |
| ML | `POST` | `/api/v1/ml/predict` | Required | Predict category, confidence, threshold & `low_confidence` |
| ML | `GET` | `/api/v1/ml/metrics` | Required | Raw persisted `metrics.json` evaluation report |
| ML | `POST` | `/api/v1/ml/feedback` | Required | Override category & record `CategoryFeedback` |
| ML | `GET` | `/api/v1/ml/feedback` | Required | List user's own category corrections |
| ML | `GET` | `/api/v1/ml/recommendations` | Required | Cosine similarity + `normalized_urgency_score` via `TopKMinHeap` |
| ML | `GET` | `/api/v1/tasks/{task_id}/similar` | Required | Similar tasks for the user via TF-IDF cosine similarity |
| Analytics | `GET` | `/api/v1/analytics/overview` | Required | Pandas/NumPy KPIs & trends (`days`, `tz_offset_minutes`) |
| Documents | `GET` | `/api/v1/documents/providers` | Public | List active extractive provider & Ollama stub status |
| Documents | `POST` | `/api/v1/documents/upload` | Required | Validate, extract (`pypdf`), chunk & store PDF (`201`) |
| Documents | `GET` | `/api/v1/documents` | Required | List current user's uploaded PDFs |
| Documents | `GET` | `/api/v1/documents/{document_id}` | Required | Get single document metadata (`404` if not owned) |
| Documents | `GET` | `/api/v1/documents/{document_id}/chunks` | Required | Inspect page-referenced extracted chunks |
| Documents | `POST` | `/api/v1/documents/search` | Required | Extractive Top-K TF-IDF cosine retrieval with page refs |
| Documents | `DELETE` | `/api/v1/documents/{document_id}` | Required | Delete document, chunks & stored PDF (`204`) |

---

## Real Verified Results (Latest Run)

- **Pytest Suite:** **`63 passed, 34 warnings in 26.35s`**, **`95%`** statement coverage (`3027` stmts, `161` miss).
- **Frontend:** `oxlint` **`0 errors, 7 warnings`** · `vite build` **`built in 4.83s`** (`dist/assets/index-DcXFeG40.js` `861.08 kB`, gzip `244.98 kB`).
- **Single-App Smoke Test (FastAPI serving `frontend/dist` on port `17860`):** `HEALTH ok`, `SPA_ROOT 200`, `SPA_DEEP_ROUTE /documents 200`, `API_JSON_404 404`, `REGISTER 201`, `TASK 1 (Education)`, `TRIE_COUNT 1`, `PDF_SEARCH_PAGE 2 (generative_ai_used=false)`, `PDF_DELETE 204`, `LOGOUT_REVOKED 401`.
- **ML Classifier (`v20261227_111344`, `evaluation_status: development_estimate_optimistically_biased`):**
  - Dataset: `432` unique synthetic rows, `151` semantic groups (`StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42)`, zero text & zero group overlap).
  - Selected strictly by train-only CV: **`logistic_regression`** — CV Macro-F1 **`0.4773 ± 0.0222`**, Holdout Accuracy **`0.5942`** (41/69, 95% Wilson CI `[0.4764, 0.7021]`), Holdout Macro-F1 **`0.5964`**.
  - `multinomial_naive_bayes`: CV Macro-F1 `0.4446 ± 0.0329`, Holdout Accuracy `0.5652` (39/69, CI `[0.4479, 0.6757]`), Holdout Macro-F1 `0.5596`.
  - Majority-class baseline (`most_frequent`): Holdout Accuracy `0.058` (4/69).
  - Full methodology, tuning history & confusion matrix: [ML_DOCUMENTATION.md](ML_DOCUMENTATION.md).
- **DSA Benchmarks (Python `3.13.4`):**
  - `TopKMinHeap` (`k=5`, `n=10,000`): `25.78 ms` vs full `sorted()` `91.536 ms` (**3.55× speedup**).
  - `HashMap` (default cap `16`, realistic string keys, `n=5,000`, `resize_count=9`, `load_factor=0.6104`): 1,000 lookups `0.269 ms` vs linear scan `60.88 ms` (**226×**) vs CPython `dict` `0.046 ms`.
  - `Trie + DFS` (`n=5,000`, 48-word synthetic vocab): `2,189.81 µs/query` (`2.19 ms`) vs linear scan `2,274.91 µs/query` (`2.27 ms`).
  - Full tables: [DSA_DOCUMENTATION.md](DSA_DOCUMENTATION.md).

---

## Known Limitations

- **Single Server Worker Required:** `DSARegistry` (Heap, Trie, HashMap, Undo Stack) and auth rate limiters live in process memory (`threading.RLock`). Multi-worker Gunicorn/Uvicorn deployments require Redis/external storage.
- **Ephemeral Free-Tier Storage:** On free Hugging Face Docker Spaces (or Render free tier), SQLite (`nexora.db`) and uploaded PDFs (`/app/backend/data/documents/`) reset on container restart/rebuild. Use external PostgreSQL + object storage for permanent data.
- **Volatile Undo History:** Undo snapshots are lost on server restart (tasks themselves persist safely in SQLite; Heap/Trie/HashMap lazily re-hydrate on next request).
- **JWT in `localStorage`:** Simple for a local Vite SPA demo, but vulnerable to XSS if untrusted scripts ever run. `HttpOnly; SameSite=Lax; Secure` cookies are recommended for production. Server-side revocation (`revoked_tokens`) + 60-minute expiry mitigate replay after logout.
- **Trusted Pickle Warning (`joblib.load`):** `task_classifier.joblib` uses Python pickle serialization under the hood. Load **only** artifacts generated locally by `python -m app.ml.train` — never load untrusted `.joblib` files.
- **Synthetic & Contaminated Dev Holdout:** The 432-row dataset is hand-crafted synthetic data and influenced earlier feature choices. Treat metrics as **optimistically biased development estimates** until evaluated on an untouched hand-written `backend/app/ml/data/blind_test.csv`.
- **Recommender Quality Unevaluated:** `combined_score` uses a heuristic blend (`0.60 × normalized_urgency_score + 0.40 × cosine_similarity`) with no offline or user-study evaluation.

---

## 5-Minute Viva / Demo Script

1. **Register & Isolate** — Register User A, show `POST /api/v1/auth/register` (`201`) and `/docs` Swagger schema.
2. **ML Auto-Classification (Multilingual)** — Open Create Task, test `"Kal bijli bill aur credit card pay karna hai"` (Hinglish) and an ambiguous phrase like `"xyzzy blarg qq"` to show `low_confidence` manual selection prompt.
3. **Heap Prioritization & Live Tie-Break** — Add two `high`-priority tasks both due within 24 hours; switch to Priority Queue view and verify the earlier deadline wins.
4. **Trie Autocomplete (English + Hindi)** — Type a prefix in Search (e.g., `"dat"` or Devanagari `"परी"`), show keyboard navigation and live `/dsa/status` counts.
5. **Stack Undo** — Delete a task, click Undo, confirm it returns in SQLite and Trie (explain PK-reuse guard & stale-snapshot check).
6. **Analytics & Honest ML Metrics** — Open Analytics, toggle `7d/14d/30d`, walk through the confusion matrix, `StratifiedGroupKFold` CV selection, and why `59.4%` honest grouped accuracy beats `82.8%` leaky accuracy as an engineering story.
7. **Logout Revocation & Isolation** — Log out (token revoked in SQLite), register User B, and show zero cross-user leakage across tasks, search, undo, and analytics.

---

## Documentation Index

- [ARCHITECTURE.md](ARCHITECTURE.md) — System design, DB schema, exact scoring formula, security & upgrade path
- [DSA_DOCUMENTATION.md](DSA_DOCUMENTATION.md) — Pure-Python DSA designs, verified Big-O complexity, real benchmarks
- [ML_DOCUMENTATION.md](ML_DOCUMENTATION.md) — Dataset grouping, honest tuning history, CV selection, blind test hook
- [DEPLOYMENT.md](DEPLOYMENT.md) — Free Hugging Face Docker Spaces & GitHub Actions deployment guide
- [DOCUMENT_INTELLIGENCE.md](DOCUMENT_INTELLIGENCE.md) — Extractive PDF search, PyPDF pipeline, provider seam & limitations
- [TEST_REPORT.md](TEST_REPORT.md) — Fresh verification results, warnings, Playwright E2E history
- [PROJECT_PLAN.md](PROJECT_PLAN.md) & [TASKS.md](TASKS.md) — Original plan and honest implementation checklist
