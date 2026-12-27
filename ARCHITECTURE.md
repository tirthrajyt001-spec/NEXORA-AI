# NEXORA AI — System Architecture

> **Architecture Style:** Modular Layered Monolith (Clean Separation of Concerns)  
> **Deployment Model:** Local-first zero-cost web app (**single server worker** required for in-memory DSA & rate limiter)  
> **Data Isolation:** Strict multi-tenant row-level scoping (`user_id`) + per-user locked DSA workspaces

---

## 1. High-Level System Architecture

```mermaid
flowchart TB
    subgraph Client["Frontend (React 19 + Vite 8 + Tailwind CSS v4)"]
        UI["Responsive Pages & Components<br/>(Landing, Auth, Dashboard, Tasks, Search, Analytics, About)"]
        Charts["Recharts Visualizations"]
        State["AuthContext & API Client"]
    end

    subgraph API["FastAPI Backend (Python 3.13 / 3.11, Single Worker)"]
        MW["CORS + Security Headers + Exception Handlers"]
        Routers["Versioned Routers (/api/v1/*)<br/>auth | tasks | search | analytics | ml | dsa"]
        AuthDep["JWT Auth Dependency<br/>(Pinned HS256 + RevokedToken check)"]
        RL["In-Memory Sliding-Window Rate Limiter<br/>(login + register)"]
    end

    subgraph Services["Service Layer (Business Logic)"]
        AuthSvc["AuthService"]
        TaskSvc["TaskService"]
        Scoring["scoring.py<br/>(Shared Priority Formula)"]
        DSAReg["DSARegistry (RLock)<br/>(per-user workspaces)"]
        AnalyticsSvc["AnalyticsService<br/>(Pandas + NumPy + TZ offset)"]
        MLSvc["TaskClassifier &<br/>TaskRecommender"]
    end

    subgraph Core["Pure-Python DSA & ML Core"]
        Heap["BinaryMaxHeap<br/>(live O(n) clock rescore)"]
        TopK["TopKMinHeap<br/>(O(n log k) selection)"]
        Trie["Trie + Iterative DFS<br/>(NFC + Devanagari)"]
        HM["HashMap<br/>(Separate Chaining)"]
        Stack["BoundedStack Undo<br/>(Volatile, max 50)"]
        TFIDF["TF-IDF FeatureUnion + LR / NB<br/>(scikit-learn, local joblib)"]
    end

    subgraph Data["Persistence Layer"]
        Repos["SQLAlchemy 2.0 Repositories<br/>(user_id scoped)"]
        DB[("SQLite (WAL + FK ON)<br/>nexora.db")]
        Artifacts[("ML Artifacts<br/>task_classifier.joblib + metrics.json")]
    end

    UI --> State
    Charts --> UI
    State -->|REST JSON + Bearer JWT| MW
    MW --> RL
    MW --> Routers
    Routers --> AuthDep
    AuthDep --> Services
    AuthSvc --> Repos
    TaskSvc --> Repos
    TaskSvc --> Scoring
    TaskSvc --> DSAReg
    TaskSvc --> MLSvc
    DSAReg --> Heap
    DSAReg --> TopK
    DSAReg --> Trie
    DSAReg --> HM
    DSAReg --> Stack
    AnalyticsSvc --> Repos
    AnalyticsSvc --> Scoring
    MLSvc --> TFIDF
    TFIDF --> Artifacts
    Repos --> DB
```

---

## 2. Actual Repository Structure

```text
NIRVIX_AI/
├── README.md                        # Fresh-clone setup, API table, demo script
├── PROJECT_PLAN.md                  # Initial 4-day plan (annotated as completed)
├── ARCHITECTURE.md                  # This file
├── TASKS.md                         # Honest implementation checklist
├── DSA_DOCUMENTATION.md             # Pure-Python DSA complexity & real benchmarks
├── ML_DOCUMENTATION.md              # Group-aware ML evaluation & tuning history
├── TEST_REPORT.md                   # Verified test, lint, build & E2E results
├── start_backend.bat                # Windows convenience launcher
├── start_frontend.bat               # Windows convenience launcher
├── .gitignore
├── backend/
│   ├── .env.example                 # Template only (never commit .env)
│   ├── pytest.ini
│   ├── requirements.txt             # Fully pinned dependencies
│   ├── scripts/
│   │   └── benchmark_dsa.py         # Reproducible DSA benchmarks
│   ├── app/
│   │   ├── main.py                  # FastAPI app factory, lifespan, middleware
│   │   ├── core/
│   │   │   ├── config.py            # Pydantic Settings, secret & algorithm allowlist
│   │   │   ├── security.py          # Argon2id + HS256 JWT with jti claim
│   │   │   ├── rate_limit.py        # Thread-safe sliding-window auth rate limiter
│   │   │   ├── exceptions.py        # Domain exceptions -> structured JSON errors
│   │   │   └── logging.py           # Structured logger
│   │   ├── db/
│   │   │   ├── session.py           # SQLAlchemy engine, WAL pragmas, SessionLocal
│   │   │   ├── base.py              # DeclarativeBase + utc_now()
│   │   │   └── models/
│   │   │       ├── user.py
│   │   │       ├── task.py
│   │   │       ├── task_event.py
│   │   │       ├── category_feedback.py
│   │   │       ├── revoked_token.py # Server-side logout JWT jti revocation
│   │   │       └── task_dependency.py # Unused DB stub (DAG NOT implemented)
│   │   ├── schemas/                 # Pydantic v2 DTOs (auth, task, dsa, ml, analytics)
│   │   ├── repositories/            # Pure data access (always scoped by user_id)
│   │   ├── dsa/                     # Zero-framework pure-Python DSA modules
│   │   │   ├── hash_map.py
│   │   │   ├── priority_heap.py
│   │   │   ├── top_k_heap.py
│   │   │   ├── trie.py
│   │   │   └── undo_stack.py
│   │   ├── ml/
│   │   │   ├── data/tasks_dataset.csv # 432 synthetic rows, 151 group_ids
│   │   │   ├── artifacts/           # Generated locally (git-ignored)
│   │   │   ├── preprocessing.py     # Shared NFC + Devanagari-safe preprocessor
│   │   │   ├── train.py             # Group-aware CV selection + blind test hook
│   │   │   ├── classifier.py        # Inference-only wrapper (local joblib warning)
│   │   │   └── recommender.py       # Per-user TF-IDF cosine + TopKMinHeap
│   │   ├── services/
│   │   │   ├── auth_service.py
│   │   │   ├── scoring.py           # Single shared as_utc() + compute_priority_score()
│   │   │   ├── dsa_service.py       # DSARegistry (RLock, atomic sync+undo, live rescore)
│   │   │   ├── task_service.py      # CRUD, undo rollback, PK-reuse & conflict guards
│   │   │   └── analytics_service.py # Pandas + NumPy with tz_offset_minutes
│   │   └── api/
│   │       ├── deps.py              # get_db, get_current_user (checks RevokedToken)
│   │       └── v1/                  # router, auth, tasks, search, dsa, ml, analytics
│   └── tests/
│       ├── conftest.py
│       ├── unit/                    # DSA, ML, scoring, security, correctness hardening
│       └── integration/             # Auth, tasks, DSA, ML, analytics, security hardening
└── frontend/
    ├── package.json
    ├── vite.config.js               # Dev proxy /api -> 127.0.0.1:8000
    ├── index.html
    └── src/
        ├── api/client.js            # Fetch wrapper (tz offset + logout revocation)
        ├── context/                 # AuthContext, ThemeContext, ToastContext
        ├── components/              # layout, tasks, ui, ErrorBoundary
        └── pages/                   # Landing, Login, Register, Dashboard, Tasks, Search, Analytics, About
```

---

## 3. Database Schema (SQLite + SQLAlchemy 2.0)

```mermaid
erDiagram
    USERS ||--o{ TASKS : owns
    USERS ||--o{ TASK_EVENTS : generates
    USERS ||--o{ CATEGORY_FEEDBACK : submits
    TASKS ||--o{ TASK_EVENTS : logs
    TASKS ||--o{ CATEGORY_FEEDBACK : corrects

    USERS {
        int id PK
        string email UK
        string full_name
        string password_hash "Argon2id"
        boolean is_active
        datetime created_at
        datetime updated_at
    }

    TASKS {
        int id PK
        int user_id FK "indexed, CASCADE"
        string title "indexed"
        text description
        string category
        float ml_confidence "nullable"
        boolean category_overridden
        string priority "low | medium | high | critical"
        float priority_score "persisted snapshot; recomputed live on read"
        string status "todo | in_progress | completed | archived"
        int estimated_minutes "nullable, analytics only"
        datetime deadline "nullable, UTC"
        string tags_json
        datetime completed_at "nullable, UTC"
        datetime created_at "UTC"
        datetime updated_at "UTC"
    }

    TASK_EVENTS {
        int id PK
        int user_id FK
        int task_id FK "nullable, SET NULL"
        string event_type
        string category_snapshot
        datetime occurred_at "UTC"
    }

    CATEGORY_FEEDBACK {
        int id PK
        int user_id FK
        int task_id FK "nullable, SET NULL"
        text text_snapshot
        string predicted_category
        string corrected_category
        float ml_confidence
        string model_version
        datetime created_at
    }

    REVOKED_TOKENS {
        string jti PK
        int user_id "indexed"
        datetime expires_at "indexed, UTC"
        datetime revoked_at "UTC"
    }
```

- SQLite runs with `PRAGMA foreign_keys = ON`, `PRAGMA journal_mode = WAL`, and `PRAGMA busy_timeout = 5000`.
- `task_dependencies` table stub exists in models (`backend/app/db/models/task_dependency.py`) for potential future work; **no DAG engine, API, or UI is implemented.**
- SQLite may return naive `datetime` objects; `app/services/scoring.py:as_utc()` normalizes all read datetimes back to timezone-aware UTC.

---

## 4. Shared Priority Scoring Formula (Exact Match to Code)

Implemented **once** in [`backend/app/services/scoring.py`](backend/app/services/scoring.py) and shared by `TaskService`, `DSARegistry`, and `AnalyticsService`:

```text
If status in {completed, archived}:
    score = 0.0
Else:
    score = PRIORITY_BASE_SCORE[priority]   # low=1.0, medium=2.0, high=3.0, critical=4.0
          + deadline_urgency_bonus          # overdue (<0h) = +3.0
                                            # <=24h         = +2.0
                                            # <=72h         = +1.25
                                            # <=168h (7d)   = +0.5
                                            # >168h or None = +0.0
          + status_modifier                 # in_progress   = +0.5
                                            # todo          = +0.0
Rounded to 2 decimal places.
```

> **Transparency Note:** `estimated_minutes` is stored for analytics only and is **not** weighted in `compute_priority_score`. Graph-based blocked penalties are **not implemented**. Because deadline urgency depends on the current time, `DSARegistry.refresh_heap_for_time(now)` re-scores and rebuilds the user's heap on read (`O(n)`) so overdue tasks rise immediately without requiring writes or restarts.

---

## 5. Endpoint Distinction: `BinaryMaxHeap` vs `TopKMinHeap` vs Recommender

- `GET /api/v1/tasks/prioritized` & `GET /api/v1/tasks/next` — use `BinaryMaxHeap` (`TaskPriorityQueue`) for full ordered ranking and `peek()` root access over pending tasks.
- `GET /api/v1/tasks/recommendations?k=` — uses `TopKMinHeap` (`O(n log k)` time, `O(k)` space) to extract top-`k` urgent pending tasks **without** sorting all `n` tasks.
- `GET /api/v1/ml/recommendations?k=` — uses per-user TF-IDF cosine similarity to the user's focus centroid blended with `normalized_urgency_score`, then passes the combined score into the same `TopKMinHeap`. Explicitly marked `quality_evaluated: false`.

---

## 6. Security & Multi-Tenant Isolation

| Control | Implementation |
|---|---|
| Password Hashing | `pwdlib` with **Argon2id** (memory-hard, random per-password salt). |
| JWT Signing & Validation | Pinned allowlist `ALLOWED_JWT_ALGORITHMS = {"HS256"}`. Startup fails if `JWT_SECRET_KEY` is missing, `<32` chars, or starts with `CHANGE_ME`. Default expiry: **60 minutes**. |
| Token Revocation (Logout) | `POST /api/v1/auth/logout` stores token `jti` in SQLite `revoked_tokens`; `get_current_user` rejects revoked tokens and inactive/deleted users with `401`. |
| Auth Rate Limiting | Thread-safe in-memory sliding window (`login`: `10/60s/IP`, `register`: `5/60s/IP`) returning `429` + `Retry-After`. Single-worker only. |
| Input Bounds | Pydantic v2 `extra="forbid"`, password `8..128` (register) / `1..128` (login), tags `<=15` items / `<=30` chars, title `1..200`, description `<=4000`, `q` `1..100`, `k` `1..50/25`, `limit` `1..200/50/25`, `days` `7..90`, `tz_offset_minutes` `-720..840`. |
| IDOR Prevention | Every repository method scopes by `user_id`; cross-user task IDs return `404`. Exhaustively verified in `test_security_hardening.py`. |
| Security Headers & CORS | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, explicit localhost CORS allowlist. |
| Secrets & Pickle Hygiene | `.env`, `*.db`, `*.joblib` excluded from Git and confirmed absent from Git history. `joblib.load` loads only locally generated artifacts. |

> **Known Trade-Off:** JWT is stored in `localStorage` for local SPA simplicity; migrate to `HttpOnly; SameSite=Lax; Secure` cookies before public hosting.

---

## 7. Future Technology Upgrade Path (Not Yet Implemented)

| Layer | Current | Future Upgrade Target |
|---|---|---|
| Database | SQLite (WAL) | PostgreSQL + Alembic |
| Auth Storage | `localStorage` + `revoked_tokens` | `HttpOnly` cookies + refresh rotation |
| DSA / Rate Limiter | In-process memory (1 worker) | Redis + `pg_trgm` / Meilisearch |
| ML Classifier | TF-IDF + LogisticRegression | LinearSVC / fine-tuned multilingual encoder |
| Dependencies | Unused `task_dependencies` stub | `TaskDAG` (cycle check + Kahn topo sort) |
| Document QA | Extractive PDF retrieval (`pypdf` + TF-IDF) | Dense embeddings / Ollama RAG via `DocumentAnswerProvider` |
