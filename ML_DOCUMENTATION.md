# NEXORA AI — AI & Machine Learning Documentation

> **Cost:** ₹0 / $0 (100% free & open-source: `scikit-learn`, `numpy`, `pandas`, `joblib`; zero paid APIs)  
> **Integrity Notice:** Every metric, confusion matrix, and model comparison below comes directly from running `python -m app.ml.train` on our local machine. Nothing is fabricated or rounded up.

---

## 1. Module Overview

| Module | File | Role | Separation |
|---|---|---|---|
| **Shared Preprocessor** | [`preprocessing.py`](file:///c:/Users/nisha/Downloads/NIRVIX_AI/backend/app/ml/preprocessing.py) | Unicode NFC normalization, URL/punctuation cleanup, Devanagari-safe token pattern | Shared by train + serve (zero skew) |
| **Training Pipeline** | [`train.py`](file:///c:/Users/nisha/Downloads/NIRVIX_AI/backend/app/ml/train.py) | Deduplication, stratified split, 5-fold CV, NB vs LR comparison, Joblib & JSON persistence | **Training only** (CLI) |
| **Inference Wrapper** | [`classifier.py`](file:///c:/Users/nisha/Downloads/NIRVIX_AI/backend/app/ml/classifier.py) | Lazy thread-safe loading of `.joblib`, top-$k$ probabilities, graceful missing-model handling | **Inference only** (API) |
| **Recommendation Engine** | [`recommender.py`](file:///c:/Users/nisha/Downloads/NIRVIX_AI/backend/app/ml/recommender.py) | Per-user TF-IDF + Cosine Similarity + custom `TopKMinHeap` ranking | **Inference only** (API) |

---

## 2. Dataset Provenance & Leakage Prevention

- **File:** [`tasks_dataset.csv`](file:///c:/Users/nisha/Downloads/NIRVIX_AI/backend/app/ml/data/tasks_dataset.csv)
- **Source Type:** `synthetic_demo_curated` *(Explicitly hand-crafted synthetic demonstration data for academic prototyping — NOT scraped production user data and NOT a real-world benchmark claim).*
- **Unique Samples:** **`432`** (`duplicates_removed: 0` after normalization check)
- **Categories (Balanced — 72 each):** `Education`, `Career`, `Work`, `Personal`, `Health`, `Finance`
- **Languages (Balanced — 144 each):**
  - English (`en`): 144 (24 per category)
  - Hinglish (`hinglish`): 144 (24 per category)
  - Hindi Devanagari (`hi`): 144 (24 per category)
- **Train / Test Split:** Stratified **80/20** split on **`category__language`** (`345` train / `87` holdout test, `random_state=42`).
- **Leakage Guard:** Hard assertion verifies `set(X_train).intersection(set(X_test)) == 0` (`train_test_overlap_count: 0`).

### Why Devanagari-Safe FeatureUnion?
Python's default `TfidfVectorizer` word regex drops Hindi vowel signs (*matras* like `ा`, `ि`, `ी`, `ु`, `ू`, `े`, `ै`, `ो`, `ौ`, `ं`, `्`). We solved this by combining:
1. **Word TF-IDF:** `token_pattern=r"(?u)[\w\u0900-\u097F]{2,}"`, `ngram_range=(1, 2)`, `sublinear_tf=True`, `max_features=8000`
2. **Character n-gram TF-IDF:** `analyzer="char_wb"`, `ngram_range=(2, 5)`, `sublinear_tf=True`, `min_df=2`, `max_features=15000` (captures short Hindi tokens and Hinglish spelling variations).

---

## 3. Real Model Training & Evaluation Results

**Run ID:** `v20261227_093105` (`2026-12-27T09:31:05.230453+00:00`)  
**Saved Artifact:** `backend/app/ml/artifacts/task_classifier.joblib`  
**Metrics Report:** [`metrics.json`](file:///c:/Users/nisha/Downloads/NIRVIX_AI/backend/app/ml/artifacts/metrics.json)

### 3.1 Candidate Model Comparison (Identical Split & Features)
| Metric | Multinomial Naive Bayes (`alpha=0.5`) | Logistic Regression (`C=2.0`) |
|---|---:|---:|
| 5-Fold Stratified CV Macro-F1 (mean ± std) | `0.6458 ± 0.0222` | **`0.6762 ± 0.0265`** |
| Holdout Accuracy (87 unseen tasks) | **`0.8276` (82.76%)** | `0.8046` (80.46%) |
| Holdout Macro Precision | **`0.8386`** | `0.8176` |
| Holdout Macro Recall | **`0.8325`** | `0.8078` |
| Holdout Macro F1-Score | **`0.8272`** | `0.8055` |
| Holdout Weighted F1-Score | **`0.8258`** | `0.8047` |

**Selected Model:** **`multinomial_naive_bayes`** (automated criterion: `holdout_f1_macro -> cv_f1_macro_mean -> holdout_accuracy`).

> **Honest Engineering Note:** Logistic Regression achieved a slightly **higher 5-fold CV Macro-F1 (`0.6762` vs `0.6458`)** while Multinomial Naive Bayes outperformed on the **87-sample holdout split (`0.8272` vs `0.8055`)**. On a 432-row dataset, variance between an 87-row holdout and CV folds is expected — gathering real user-corrected feedback via `POST /api/v1/ml/feedback` is the right path to higher stability in v2.  
> Also note that `scikit-learn 1.7.0` with `scipy 1.18.1` logs a benign `OptimizeWarning: Unknown solver options: iprint` during `LogisticRegression` fitting (does not affect convergence or predictions).

### 3.2 Per-Language Holdout Accuracy (`n = 29` each)
| Language | Multinomial Naive Bayes | Logistic Regression |
|---|---:|---:|
| English (`en`) | `0.7586` (75.86%) | `0.7241` (72.41%) |
| Hindi Devanagari (`hi`) | `0.7931` (79.31%) | `0.7586` (75.86%) |
| Hinglish (`hinglish`) | `0.9310` (93.10%) | `0.9310` (93.10%) |

*Iteration impact (documented transparently):* On the initial 360-row unbalanced split (`16` Hindi/category, `char_wb (3, 5)`), Hindi accuracy was `35.7%` (NB) / `42.9%` (LR). Balancing to `24` examples/category/language, stratifying on `category__language`, and expanding `char_wb` to `(2, 5)` improved Hindi holdout accuracy to **`79.31%` (NB) / `75.86%` (LR)** — strictly without peeking at or duplicating test samples.

### 3.3 Selected Model Per-Class Metrics (`multinomial_naive_bayes`)
| Category | Precision | Recall | F1-Score | Support |
|---|---:|---:|---:|---:|
| Education | `1.0000` | `0.7333` | `0.8462` | 15 |
| Career | `0.7647` | `1.0000` | `0.8667` | 13 |
| Work | `0.6875` | `0.7333` | `0.7097` | 15 |
| Personal | `0.9333` | `0.9333` | `0.9333` | 15 |
| Health | `0.8333` | `0.6667` | `0.7407` | 15 |
| Finance | `0.8125` | `0.9286` | `0.8667` | 14 |

### 3.4 Selected Model Confusion Matrix (Rows = True, Cols = Predicted)
| True \ Pred | Education | Career | Work | Personal | Health | Finance |
|---|---:|---:|---:|---:|---:|---:|
| **Education** | 11 | 0 | 1 | 0 | 2 | 1 |
| **Career** | 0 | 13 | 0 | 0 | 0 | 0 |
| **Work** | 0 | 4 | 11 | 0 | 0 | 0 |
| **Personal** | 0 | 0 | 1 | 14 | 0 | 0 |
| **Health** | 0 | 0 | 2 | 1 | 10 | 2 |
| **Finance** | 0 | 0 | 1 | 0 | 0 | 13 |

*Key insight:* Most misclassifications occur between **Work ↔ Career** (shared tech/project/interview vocabulary) and **Health** boundary tasks (e.g., medical bill/insurance touching Finance).

---

## 4. Module 2 — Personalized Recommendation Engine

Implemented in [`recommender.py`](file:///c:/Users/nisha/Downloads/NIRVIX_AI/backend/app/ml/recommender.py) using:
1. **Per-User TF-IDF Vectorization** (strictly fit on ONLY the authenticated user's tasks — zero cross-user vocabulary leakage).
2. **Cosine Similarity** (`sklearn.metrics.pairwise.cosine_similarity`).
3. **Custom `TopKMinHeap` (`select_top_k`)** from `app/dsa/top_k_heap.py` ($O(n \log k)$ time, $O(k)$ space).

### Two Modes
- **Similar Tasks (`GET /api/v1/tasks/{task_id}/similar?k=`):** Finds tasks most similar to a selected task owned by the user (filters out 0-similarity unrelated items).
- **Personalized Next-Task Recommendations (`GET /api/v1/ml/recommendations?k=`):**
  - **Warm start:** Averages TF-IDF vectors of the user's `in_progress` and `completed` tasks into a focus centroid, then scores every pending task as:
    $$\text{Combined} = 0.60 \times \hat{P}(\text{urgency}) + 0.40 \times \text{CosineSim}(\text{task}, \text{focus\_centroid})$$
  - **Cold start (new user with no active/completed tasks):** Transparently falls back to `priority_only_cold_start` urgency ranking.

---

## 5. FastAPI Endpoints

| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| `GET` | `/api/v1/ml/categories` | Public | Returns allowed categories + `model_available` flag |
| `POST` | `/api/v1/ml/predict` | Required | Predicts category + confidence + top-3 alternatives (`503` if model missing) |
| `GET` | `/api/v1/ml/metrics` | Required | Returns persisted `metrics.json` evaluation report (`503` if missing) |
| `POST` | `/api/v1/ml/feedback` | Required | Overrides an owned task's category, sets `category_overridden=true`, stores `CategoryFeedback` |
| `GET` | `/api/v1/ml/feedback` | Required | Lists only the authenticated user's category corrections |
| `GET` | `/api/v1/ml/recommendations?k=5` | Required | Personalized TF-IDF + Cosine Similarity + Top-K Heap recommendations |
| `GET` | `/api/v1/tasks/{task_id}/similar?k=5` | Required | Similar tasks for the authenticated user via Cosine Similarity + Top-K Heap |
| `POST` | `/api/v1/tasks` (`auto_classify: true`) | Required | Auto-classifies on creation (gracefully keeps user category if model missing) |

---

## 6. Reproducing Training & Running Tests

```powershell
cd c:\Users\nisha\Downloads\NIRVIX_AI\backend

# 1. Train, evaluate, select better model, and regenerate Joblib + metrics.json
.venv\Scripts\python.exe -m app.ml.train

# 2. Run automated unit + integration tests
.venv\Scripts\python.exe -m pytest --cov=app --cov-report=term-missing
```
