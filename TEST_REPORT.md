# NEXORA AI — Test & Verification Report

> **Date:** December 27, 2026  
> **Environment:** Windows 11 · Python `3.13.4` (`backend\.venv`) · Node.js `v24.19.0`  
> **Integrity Policy:** Every metric, test count, coverage percentage, and build output below comes strictly from commands actually executed on this machine.

---

## 1. Latest Verified Hardening Run

| Suite | Result | Details |
|---|---|---|
| **Backend Automated Tests (`pytest`)** | ✅ **PASS** | **`55 passed, 34 warnings in 20.09s`** · Statement Coverage: **`95%`** (`2547` stmts, `138` miss) |
| **Frontend Lint (`oxlint`)** | ✅ **PASS (warnings)** | **`0 errors, 6 warnings`** |
| **Frontend Production Build (`vite build`)** | ✅ **PASS** | **`built in 1.39s`** (`dist/index.html` `1.14 kB`, CSS `56.91 kB`, JS `844.21 kB` / gzip `241.17 kB`) |
| **ML Pipeline (`train.py`)** | ✅ **PASS** | Selected by train-only CV: **`logistic_regression`** (`v20261227_111344`) · CV Macro-F1 `0.4773 ± 0.0222` · Holdout Acc `59.42%` (CI `[47.64%, 70.21%]`) |
| **DSA Benchmarks (`benchmark_dsa.py`)** | ✅ **PASS** | `TopKMinHeap` `3.55×` vs `sorted()` at `n=10,000`; `HashMap` (cap `16`, `9` resizes) `226×` vs linear scan / `5.8×` slower than `dict` at `n=5,000`; `Trie` `2.19 ms/query` at `n=5,000` |
| **Git Secret History Audit** | ✅ **CLEAN** | `git log --all --name-only` returned zero matches for `.env`, `.db`, `.joblib`, or credentials |

### Module Coverage Highlights (`pytest --cov=app --cov-report=term-missing`)
- API Routers: `analytics.py` `100%`, `auth.py` `100%`, `dsa.py` `100%`, `router.py` `100%`, `search.py` `100%`, `tasks.py` `100%`, `ml.py` `93%`
- Core & Services: `config.py` `98%`, `rate_limit.py` `93%`, `security.py` `88%`, `auth_service.py` `97%`, `analytics_service.py` `96%`, `dsa_service.py` `98%`, `scoring.py` `97%`, `task_service.py` `95%`
- Pure DSA: `hash_map.py` `93%`, `priority_heap.py` `94%`, `top_k_heap.py` `97%`, `trie.py` `97%`, `undo_stack.py` `95%`
- ML: `preprocessing.py` `97%`, `train.py` `91%`, `classifier.py` `89%`, `recommender.py` `87%`

---

## 2. Earlier Playwright E2E Browser Suite (Pre-Hardening Baseline)

Before the hardening audit edits, all **17/17** Microsoft Edge (Playwright headless) end-to-end workflows passed with `0` console errors, `0` console warnings, `0` uncaught page errors, and zero horizontal overflow across `375×812`, `768×1024`, and `1280×800`:
- Landing health badge, Register, Logout + route guard, Login, Hinglish & English ML predictions, Task CRUD, Priority Queue tie-break, Trie autocomplete, Completion, Deletion + Undo toast, Analytics charts & Confusion Matrix, Browser & API cross-user isolation, Responsive layout & Mobile drawer.

> **Note:** Browser E2E was **not** re-run after the hardening edits. The new hardening behaviors (`low_confidence` prompt, `POST /auth/logout` revocation, `tz_offset_minutes`, live clock rescoring, rate limiting, PK-reuse undo, Devanagari Trie, and 2-user full endpoint matrix) are verified by the `55`-test automated `pytest` suite and `vite build`.

---

## 3. Known Warnings & Remaining Limitations

1. **Benign Warnings:**
   - Starlette/AnyIO `DeprecationWarning` (`BlockingPortal` alias) during `pytest`.
   - `scikit-learn 1.7.0` + `scipy 1.18.1` `OptimizeWarning: Unknown solver options: iprint` (33 warnings in `test_ml_hardening.py`).
   - `oxlint`: `0` errors, `6` warnings (`3` `react(only-export-components)` in contexts + `3` `react(set-state-in-effect)`).
   - Vite chunk size advisory (`844.21 kB` JS due to Recharts).
2. **ML Evaluation Caveats:** Synthetic 432-row dataset; no user-supplied `blind_test.csv` yet (`development_estimate_optimistically_biased`); recommender quality is **not** evaluated (`quality_evaluated: false`).
3. **Operational Limits:** Single server worker required for in-memory `DSARegistry` and auth rate limiters; undo history is lost on restart; JWT lives in `localStorage` (mitigated with 60-min expiry + SQLite `revoked_tokens`); `joblib.load` must only load locally generated artifacts.
4. **Not Implemented:** Graph-based Task Dependencies (`DAG`), PDF Intelligence, Local AI Assistant (Ollama).
5. **Startup Scripts:** `start_backend.bat` and `start_frontend.bat` exist at root (untested interactively in this session).
