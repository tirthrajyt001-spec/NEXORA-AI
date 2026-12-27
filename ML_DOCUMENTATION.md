# NEXORA AI — AI & Machine Learning Documentation

> **Cost:** ₹0 / $0 (100% free & open-source: `scikit-learn`, `numpy`, `pandas`, `joblib`; zero paid APIs)  
> **Evaluation Status:** **`development_estimate_optimistically_biased`** — see Section 2 & 3 for why. Every number below comes directly from running `python -m app.ml.train` (`v20261227_111344`).

---

## 1. Module Overview

| Module | File | Role | Separation |
|---|---|---|---|
| **Shared Preprocessor** | [preprocessing.py](backend/app/ml/preprocessing.py) | Unicode NFC normalization, URL/punctuation/danda cleanup, Devanagari-safe token pattern | Shared by train + serve |
| **Training Pipeline** | [train.py](backend/app/ml/train.py) | Group-aware `StratifiedGroupKFold` CV selection, majority baseline, Wilson 95% CI, train-OOF threshold, optional `--blind-test` | **Training only** (CLI) |
| **Inference Wrapper** | [classifier.py](backend/app/ml/classifier.py) | Lazy thread-safe loading of local `.joblib`, `confidence_threshold`, `low_confidence`, graceful `503` if missing | **Inference only** (API) |
| **Recommendation Engine** | [recommender.py](backend/app/ml/recommender.py) | Per-user TF-IDF cosine similarity + `normalized_urgency_score` + `TopKMinHeap` | **Inference only** (API) |

> **Security Note (`joblib.load`):** Joblib uses Python pickle under the hood, which can execute arbitrary code when deserializing untrusted files. Load **only** the `backend/app/ml/artifacts/task_classifier.joblib` generated locally by `python -m app.ml.train`.

---

## 2. Dataset Provenance, Grouping & Honest Tuning History

- **File:** [tasks_dataset.csv](backend/app/ml/data/tasks_dataset.csv)
- **Source Type:** `synthetic_demo_curated` *(Hand-crafted synthetic demonstration data across English, Hinglish, and Hindi Devanagari — NOT real production user data).*
- **Size:** **`432` unique rows** (`duplicates_removed: 0`), **`151` unique semantic groups (`group_id`)**.
- **Categories (6, balanced — 72 each):** `Education`, `Career`, `Work`, `Personal`, `Health`, `Finance`.
- **Languages (3, balanced — 144 each):** `en`, `hinglish`, `hi`.
- **Near-Duplicate Audit:** Found `0` exact duplicates, but **`27` pairs with `char_wb (3,5)` cosine ≥ `0.45`** (top pair `0.744`, EN↔Hinglish Form 16 tax return) plus parallel cross-language translations. Related rows were assigned the same `group_id` via explicit translation mapping + Union-Find on same-category cosine ≥ `0.45`.
- **Split & CV:** **`StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42)`** for both the outer split (fold 0 → `363` train / `123` groups, `69` test / `28` groups) and inner 5-fold CV. Hard assertions enforce `train_test_overlap_count == 0` AND `train_test_group_overlap_count == 0`.

### Honest Tuning History (Previously Influenced by the Holdout)
1. **Run 1 (initial):** 360-row unbalanced dataset (`16` Hindi/category), `char_wb (3,5)`, random stratified split — Hindi accuracy was low (`35.7%` NB / `42.9%` LR).
2. **Run 2 (pre-hardening, leaky selection):** Expanded dataset to 432 balanced rows (`24`/cat/lang), changed `char_wb` to `(2,5)`, stratified on `category__language` (NO `group_id`), and picked the winner by **holdout** macro-F1. Reported `multinomial_naive_bayes` at **`82.76%`** holdout accuracy (CV macro-F1 `0.6458 ± 0.0222`) vs `logistic_regression` `80.46%` (CV `0.6762 ± 0.0265`).
3. **Why CV (`~0.65`) and Holdout (`~0.83`) diverged:** A 20-seed diagnostic showed high variance on the small 87-row holdout (NB CV mean `0.6570 ± 0.0202` vs holdout mean `0.7607 ± 0.0469`, range `[0.6571, 0.8499]`; LR CV mean `0.6780 ± 0.0239` vs holdout mean `0.7613 ± 0.0328`, range `[0.6899, 0.8173]`). Seed `42` happened to be a lucky draw near the top of NB's variance range, amplified by cross-language translations and shared templates spanning train/test.
4. **Run 3 (current hardened pipeline, `v20261227_111344`):** Added `group_id`, switched to `StratifiedGroupKFold`, selected strictly by **train-only CV**, added majority-class baseline, Wilson 95% CIs, train-OOF confidence threshold, and optional `--blind-test` hook (`backend/app/ml/data/blind_test.csv`, not supplied yet). Because earlier feature choices were influenced by this dataset, current results are explicitly tagged **`development_estimate_optimistically_biased`**.

---

## 3. Latest Verified Results (`v20261227_111344`)

Generated via `python -m app.ml.train` on `2026-12-27T11:13:44.478893+00:00`:

### 3.1 Model Comparison (Selected Strictly by Train-Only CV Macro-F1)
| Model | Train CV Macro-F1 (mean ± std) | Holdout Acc (69 rows) | 95% Wilson CI | Holdout Macro-F1 |
|---|---:|---:|---:|---:|
| `DummyClassifier(most_frequent)` | — | `0.0580` (4/69) | `[0.0228, 0.1398]` | `0.0183` |
| `multinomial_naive_bayes` | `0.4446 ± 0.0329` | `0.5652` (39/69) | `[0.4479, 0.6757]` | `0.5596` |
| **`logistic_regression` (Selected)** | **`0.4773 ± 0.0222`** | **`0.5942` (41/69)** | **`[0.4764, 0.7021]`** | **`0.5964`** |

*Note on Majority Baseline:* Because group-aware splitting left slightly more `Finance` rows in training and only `4` `Finance` rows in fold-0 test, `most_frequent` scored `4/69 = 5.8%` (balanced uniform chance = `1/6 = 16.7%`).  
*CV fold scores (`logistic_regression`):* `[0.5013, 0.4475, 0.4572, 0.5017, 0.4788]`.  
*Holdout Macro P / R / F1 (`logistic_regression`):* `0.5890` / `0.6684` / `0.5964` (`weighted F1: 0.5894`).

### 3.2 Per-Language Holdout Accuracy (with Sample Sizes & 95% Wilson CIs)
| Language | `n` | `logistic_regression` | `multinomial_naive_bayes` |
|---|---:|---:|---:|
| English (`en`) | 21 | `0.6190` (13/21, CI `[0.4088, 0.7925]`) | `0.6190` (13/21, CI `[0.4088, 0.7925]`) |
| Hindi (`hi`) | 26 | `0.5385` (14/26, CI `[0.3546, 0.7124]`) | `0.4615` (12/26, CI `[0.2876, 0.6454]`) |
| Hinglish (`hinglish`) | 22 | `0.6364` (14/22, CI `[0.4295, 0.8027]`) | `0.6364` (14/22, CI `[0.4295, 0.8027]`) |

### 3.3 Selected Model Per-Class Metrics (`logistic_regression`)
| Category | Precision | Recall | F1-Score | Support |
|---|---:|---:|---:|---:|
| Education | `0.6923` | `0.4737` | `0.5625` | 19 |
| Career | `0.6923` | `0.6000` | `0.6429` | 15 |
| Work | `0.6667` | `0.4615` | `0.5455` | 13 |
| Personal | `0.5385` | `0.8750` | `0.6667` | 8 |
| Health | `0.5000` | `0.6000` | `0.5455` | 10 |
| Finance | `0.4444` | `1.0000` | `0.6154` | 4 |

### 3.4 Selected Model Confusion Matrix (Rows = True, Cols = Predicted)
| True \ Pred | Education | Career | Work | Personal | Health | Finance |
|---|---:|---:|---:|---:|---:|---:|
| **Education** | 9 | 3 | 2 | 2 | 3 | 0 |
| **Career** | 2 | 9 | 1 | 0 | 2 | 1 |
| **Work** | 1 | 1 | 6 | 2 | 1 | 2 |
| **Personal** | 0 | 0 | 0 | 7 | 0 | 1 |
| **Health** | 1 | 0 | 0 | 2 | 6 | 1 |
| **Finance** | 0 | 0 | 0 | 0 | 0 | 4 |

### 3.5 Confidence Reliability & Low-Confidence UX
- Threshold chosen from **train-only out-of-fold probabilities** (`cross_val_predict` with `StratifiedGroupKFold`).
- Target `0.75` selective accuracy at `≥40%` coverage was **not reached** on the grouped dataset (`0.50` reached `0.8889` accuracy but only `2.48%` coverage = `9/363` rows).
- Fallback threshold: **`0.25`** (`72.18%` coverage, `58.78%` selective accuracy).
- When `confidence < confidence_threshold`, the API returns `low_confidence: true`:
  - `POST /api/v1/tasks` (`auto_classify: true`) does **not** overwrite the category.
  - `TaskFormModal.jsx` shows an amber prompt asking the user to pick the category manually.

---

## 4. Module 2 — Heuristic Recommendation Engine

Implemented in [recommender.py](backend/app/ml/recommender.py) (strictly user-scoped; **zero cross-user vector leakage**):
1. Per-user `TfidfVectorizer(stop_words="english")` + cosine similarity.
2. Ranked via custom `TopKMinHeap` (`O(n log k)` time, `O(k)` space).
3. Warm-start strategy (`tfidf_cosine_plus_heuristic_urgency_topk_heap`):
   ```text
   combined_score = 0.60 * normalized_urgency_score + 0.40 * cosine_similarity(task, focus_centroid)
   ```
   Where `normalized_urgency_score = min(max(priority_score, 0.0) / 7.5, 1.0)` — explicitly a **heuristic normalized score**, **NOT a probability**.
4. Cold-start fallback (`heuristic_urgency_cold_start`) when a user has no active/completed tasks.
5. **Evaluation Status:** `quality_evaluated: false` — recommendation quality has **not** been evaluated offline or via user studies.

---

## 5. Blind Test Support & Reproducibility

```powershell
cd backend
# Standard dev run
.venv\Scripts\python.exe -m app.ml.train

# Evaluate once on your hand-written blind holdout (CSV with columns: text,category,language[,group_id])
.venv\Scripts\python.exe -m app.ml.train --blind-test app/ml/data/blind_test.csv
```

> **Note:** `backend/app/ml/data/blind_test.csv` is **not** generated by the agent and has not been supplied yet. Current `metrics.json` reports `"blind_test": null`.
