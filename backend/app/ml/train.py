"""Training pipeline for NEXORA AI multilingual task classifier.

Strictly separated from inference (`classifier.py`).

Key evaluation integrity guarantees:
1. Removes normalized duplicate texts and groups related/translated rows by
   `group_id`, using StratifiedGroupKFold for BOTH train/test splitting and
   5-fold cross-validation (zero group or exact-text leakage).
2. Selects the winning model and hyperparameters STRICTLY via cross-validation
   on the training split only. The holdout split is evaluated once afterwards.
3. Supports an optional user-authored blind test CSV (`blind_test.csv`) that is
   never used for tuning or model selection.
4. Selects the low-confidence abstention threshold on training OOF probabilities
   only. Reports majority-class baseline, 95% Wilson CI, and per-language metrics.

Usage (from backend/):
    .venv\\Scripts\\python.exe -m app.ml.train
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import StratifiedGroupKFold, cross_val_predict, cross_val_score
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import FeatureUnion, Pipeline

from app.ml.preprocessing import (
    ALLOWED_CATEGORIES,
    MULTILINGUAL_TOKEN_PATTERN,
    normalize_task_text,
)

ML_DIR = Path(__file__).resolve().parent
DEFAULT_DATASET_PATH = ML_DIR / "data" / "tasks_dataset.csv"
DEFAULT_BLIND_TEST_PATH = ML_DIR / "data" / "blind_test.csv"
ARTIFACTS_DIR = ML_DIR / "artifacts"
MODEL_FILENAME = "task_classifier.joblib"
METRICS_FILENAME = "metrics.json"


def _wilson_ci_95(correct: int, total: int) -> list[float]:
    """Return 95% Wilson score confidence interval [low, high] for a proportion."""
    if total <= 0:
        return [0.0, 0.0]
    z = 1.959963984540054
    p = correct / total
    denom = 1.0 + (z * z) / total
    center = (p + (z * z) / (2.0 * total)) / denom
    half_width = (
        z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * total)) / total)
    ) / denom
    return [round(max(0.0, center - half_width), 4), round(min(1.0, center + half_width), 4)]


def build_vectorizer() -> FeatureUnion:
    """
    Combine word n-grams (Devanagari-safe regex) and char_wb n-grams.
    Character n-grams capture Hindi inflections and Hinglish spelling variants.
    """
    return FeatureUnion(
        [
            (
                "word_tfidf",
                TfidfVectorizer(
                    token_pattern=MULTILINGUAL_TOKEN_PATTERN,
                    ngram_range=(1, 2),
                    sublinear_tf=True,
                    min_df=1,
                    max_features=8000,
                ),
            ),
            (
                "char_tfidf",
                TfidfVectorizer(
                    analyzer="char_wb",
                    ngram_range=(2, 5),
                    sublinear_tf=True,
                    min_df=2,
                    max_features=15000,
                ),
            ),
        ]
    )


def build_candidate_pipelines(random_state: int = 42) -> dict[str, Pipeline]:
    """Return candidate scikit-learn pipelines (vectorizers strictly inside Pipeline)."""
    return {
        "multinomial_naive_bayes": Pipeline(
            [
                ("features", build_vectorizer()),
                ("classifier", MultinomialNB(alpha=0.5)),
            ]
        ),
        "logistic_regression": Pipeline(
            [
                ("features", build_vectorizer()),
                (
                    "classifier",
                    LogisticRegression(
                        C=2.0,
                        max_iter=1000,
                        random_state=random_state,
                    ),
                ),
            ]
        ),
    }


def load_and_deduplicate_dataset(dataset_path: Path) -> tuple[pd.DataFrame, int]:
    """Load CSV, validate categories/group_id, normalize text, and drop duplicates."""
    df = pd.read_csv(dataset_path, encoding="utf-8")
    required_cols = {"text", "category", "language", "source"}
    missing = required_cols - set(df.columns)
    if missing:
        raise ValueError(f"Dataset is missing required columns: {sorted(missing)}")

    df = df.dropna(subset=["text", "category"]).copy()
    df["normalized_text"] = df["text"].astype(str).map(normalize_task_text)
    df = df[df["normalized_text"].str.len() > 0].copy()

    unknown_categories = sorted(set(df["category"]) - set(ALLOWED_CATEGORIES))
    if unknown_categories:
        raise ValueError(f"Unknown categories in dataset: {unknown_categories}")

    if "group_id" not in df.columns:
        df["group_id"] = [f"row_{i}" for i in range(len(df))]
    else:
        df["group_id"] = df["group_id"].astype(str).str.strip()
        if (df["group_id"] == "").any():
            raise ValueError("Dataset contains blank group_id values.")

    raw_count = len(df)
    df = df.drop_duplicates(subset=["normalized_text"], keep="first").reset_index(drop=True)
    duplicates_removed = raw_count - len(df)
    return df, duplicates_removed


def _per_language_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    languages: pd.Series,
) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for lang in sorted(languages.unique()):
        mask = (languages == lang).to_numpy()
        lang_total = int(np.sum(mask))
        lang_correct = int(np.sum(y_true[mask] == y_pred[mask]))
        lang_acc = float(lang_correct / lang_total) if lang_total else 0.0
        result[str(lang)] = {
            "samples": lang_total,
            "correct": lang_correct,
            "accuracy": round(lang_acc, 4),
            "accuracy_ci_95": _wilson_ci_95(lang_correct, lang_total),
        }
    return result


def _select_confidence_threshold_from_oof(
    pipeline: Pipeline,
    X_train: pd.Series,
    y_train: pd.Series,
    groups_train: pd.Series,
    cv: StratifiedGroupKFold,
    target_accuracy: float = 0.75,
) -> tuple[float, list[dict[str, Any]]]:
    """Select low-confidence abstention threshold strictly using train-split OOF probabilities."""
    oof_probs = cross_val_predict(
        pipeline,
        X_train,
        y_train,
        groups=groups_train,
        cv=cv,
        method="predict_proba",
    )
    # Cross-val-predict aligns classes to sorted unique labels of y_train.
    classes = np.array(sorted(y_train.unique()))
    top_idx = np.argmax(oof_probs, axis=1)
    top_conf = oof_probs[np.arange(len(oof_probs)), top_idx]
    preds = classes[top_idx]
    correct = preds == y_train.to_numpy()

    curve: list[dict[str, Any]] = []
    chosen: float | None = None
    best_fallback: tuple[float, float] = (-1.0, 0.45)

    for thr in [round(0.25 + 0.05 * i, 2) for i in range(10)]:  # 0.25 .. 0.70
        mask = top_conf >= thr
        covered = int(np.sum(mask))
        coverage = covered / len(y_train) if len(y_train) else 0.0
        sel_acc = float(np.mean(correct[mask])) if covered else 0.0
        curve.append(
            {
                "threshold": thr,
                "covered": covered,
                "coverage": round(coverage, 4),
                "selective_accuracy": round(sel_acc, 4),
            }
        )
        if chosen is None and coverage >= 0.40 and sel_acc >= target_accuracy:
            chosen = thr
        if coverage >= 0.50 and sel_acc > best_fallback[0]:
            best_fallback = (sel_acc, thr)

    return (chosen if chosen is not None else best_fallback[1]), curve


def _evaluate_blind_test(
    pipeline: Pipeline,
    blind_test_path: Path,
    labels: list[str],
) -> dict[str, Any]:
    """Evaluate the already-selected pipeline once on a user-authored blind test CSV."""
    df = pd.read_csv(blind_test_path, encoding="utf-8")
    required = {"text", "category"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Blind test CSV missing required columns: {sorted(missing)}")

    df = df.dropna(subset=["text", "category"]).copy()
    df["normalized_text"] = df["text"].astype(str).map(normalize_task_text)
    df = df[df["normalized_text"].str.len() > 0].copy()
    if "language" not in df.columns:
        df["language"] = "unknown"

    y_true = df["category"].astype(str).to_numpy()
    y_pred = np.asarray(pipeline.predict(df["normalized_text"]), dtype=str)
    total = int(len(df))
    correct = int(np.sum(y_true == y_pred))

    return {
        "path": blind_test_path.name,
        "samples": total,
        "correct": correct,
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "accuracy_ci_95": _wilson_ci_95(correct, total),
        "f1_macro": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "confusion_matrix": {
            "labels": labels,
            "matrix": confusion_matrix(y_true, y_pred, labels=labels).tolist(),
        },
        "per_language_accuracy": _per_language_metrics(y_true, y_pred, df["language"].astype(str)),
    }


def _evaluate_candidate(
    name: str,
    pipeline: Pipeline,
    X_train: pd.Series,
    y_train: pd.Series,
    groups_train: pd.Series,
    X_test: pd.Series,
    y_test: pd.Series,
    lang_test: pd.Series,
    labels: list[str],
    cv: StratifiedGroupKFold,
) -> tuple[Pipeline, dict[str, Any]]:
    """Run train-only StratifiedGroupKFold CV, fit on train, evaluate once on holdout."""
    cv_scores = cross_val_score(
        pipeline,
        X_train,
        y_train,
        groups=groups_train,
        cv=cv,
        scoring="f1_macro",
    )
    pipeline.fit(X_train, y_train)
    y_pred = np.asarray(pipeline.predict(X_test))
    y_true = y_test.to_numpy()

    total = int(len(y_true))
    correct = int(np.sum(y_true == y_pred))
    acc = float(accuracy_score(y_true, y_pred))
    macro_p = float(precision_score(y_true, y_pred, average="macro", zero_division=0))
    macro_r = float(recall_score(y_true, y_pred, average="macro", zero_division=0))
    macro_f1 = float(f1_score(y_true, y_pred, average="macro", zero_division=0))
    weighted_f1 = float(f1_score(y_true, y_pred, average="weighted", zero_division=0))

    raw_report = classification_report(
        y_true,
        y_pred,
        labels=labels,
        output_dict=True,
        zero_division=0,
    )
    per_class = {
        label: {
            "precision": round(float(raw_report[label]["precision"]), 4),
            "recall": round(float(raw_report[label]["recall"]), 4),
            "f1_score": round(float(raw_report[label]["f1-score"]), 4),
            "support": int(raw_report[label]["support"]),
        }
        for label in labels
    }

    metrics = {
        "model_name": name,
        "cv_f1_macro_mean": round(float(np.mean(cv_scores)), 4),
        "cv_f1_macro_std": round(float(np.std(cv_scores)), 4),
        "cv_fold_scores": [round(float(s), 4) for s in cv_scores],
        "holdout_accuracy": round(acc, 4),
        "holdout_accuracy_ci_95": _wilson_ci_95(correct, total),
        "holdout_correct": correct,
        "holdout_total": total,
        "holdout_precision_macro": round(macro_p, 4),
        "holdout_recall_macro": round(macro_r, 4),
        "holdout_f1_macro": round(macro_f1, 4),
        "holdout_f1_weighted": round(weighted_f1, 4),
        "per_class": per_class,
        "confusion_matrix": {
            "labels": labels,
            "matrix": confusion_matrix(y_true, y_pred, labels=labels).tolist(),
        },
        "per_language_accuracy": _per_language_metrics(y_true, y_pred, lang_test),
    }
    return pipeline, metrics


def train_and_save(
    dataset_path: Path = DEFAULT_DATASET_PATH,
    artifacts_dir: Path = ARTIFACTS_DIR,
    blind_test_path: Path | None = None,
    random_state: int = 42,
) -> dict[str, Any]:
    """Train candidate models with group-aware CV selection and persist artifacts."""
    df, duplicates_removed = load_and_deduplicate_dataset(dataset_path)
    labels = list(ALLOWED_CATEGORIES)

    X = df["normalized_text"]
    y = df["category"]
    groups = df["group_id"]
    langs = df["language"]

    # Outer group-aware stratified 80/20 split (fold 0 of 5-fold StratifiedGroupKFold).
    outer_cv = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=random_state)
    train_idx, test_idx = next(outer_cv.split(X, y, groups))

    X_train, X_test = X.iloc[train_idx].reset_index(drop=True), X.iloc[test_idx].reset_index(drop=True)
    y_train, y_test = y.iloc[train_idx].reset_index(drop=True), y.iloc[test_idx].reset_index(drop=True)
    groups_train = groups.iloc[train_idx].reset_index(drop=True)
    groups_test = groups.iloc[test_idx].reset_index(drop=True)
    lang_test = langs.iloc[test_idx].reset_index(drop=True)

    text_overlap = set(X_train).intersection(set(X_test))
    group_overlap = set(groups_train).intersection(set(groups_test))
    if text_overlap or group_overlap:
        raise RuntimeError(
            f"Data leakage detected! text_overlap={len(text_overlap)}, group_overlap={len(group_overlap)}"
        )

    # Inner 5-fold StratifiedGroupKFold CV strictly on training data.
    inner_cv = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=random_state)
    candidates = build_candidate_pipelines(random_state=random_state)

    fitted_models: dict[str, Pipeline] = {}
    evaluations: dict[str, dict[str, Any]] = {}
    for name, pipeline in candidates.items():
        fitted, result = _evaluate_candidate(
            name=name,
            pipeline=pipeline,
            X_train=X_train,
            y_train=y_train,
            groups_train=groups_train,
            X_test=X_test,
            y_test=y_test,
            lang_test=lang_test,
            labels=labels,
            cv=inner_cv,
        )
        fitted_models[name] = fitted
        evaluations[name] = result

    # Majority-class baseline for honest comparison.
    dummy = DummyClassifier(strategy="most_frequent")
    dummy.fit(X_train, y_train)
    dummy_pred = np.asarray(dummy.predict(X_test))
    dummy_correct = int(np.sum(dummy_pred == y_test.to_numpy()))
    majority_baseline = {
        "strategy": "most_frequent",
        "holdout_accuracy": round(float(accuracy_score(y_test, dummy_pred)), 4),
        "holdout_accuracy_ci_95": _wilson_ci_95(dummy_correct, len(y_test)),
        "holdout_f1_macro": round(float(f1_score(y_test, dummy_pred, average="macro", zero_division=0)), 4),
    }

    # Select winner strictly by train-only CV Macro-F1 (NO test-set peeking!).
    selected_name = max(
        evaluations.keys(),
        key=lambda k: (
            evaluations[k]["cv_f1_macro_mean"],
            -evaluations[k]["cv_f1_macro_std"],
        ),
    )

    # Select abstention confidence threshold strictly on train-split OOF probabilities.
    threshold_pipeline = build_candidate_pipelines(random_state=random_state)[selected_name]
    confidence_threshold, threshold_curve = _select_confidence_threshold_from_oof(
        pipeline=threshold_pipeline,
        X_train=X_train,
        y_train=y_train,
        groups_train=groups_train,
        cv=inner_cv,
    )

    # Optional user-authored blind test evaluation (never influences selection).
    effective_blind = blind_test_path or (
        DEFAULT_BLIND_TEST_PATH if DEFAULT_BLIND_TEST_PATH.is_file() else None
    )
    blind_result = (
        _evaluate_blind_test(fitted_models[selected_name], effective_blind, labels)
        if effective_blind is not None and effective_blind.is_file()
        else None
    )

    artifacts_dir.mkdir(parents=True, exist_ok=True)
    model_path = artifacts_dir / MODEL_FILENAME
    metrics_path = artifacts_dir / METRICS_FILENAME

    model_version = datetime.now(timezone.utc).strftime("v%Y%m%d_%H%M%S")
    artifact_bundle = {
        "pipeline": fitted_models[selected_name],
        "model_name": selected_name,
        "model_version": model_version,
        "categories": labels,
        "confidence_threshold": confidence_threshold,
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }
    joblib.dump(artifact_bundle, model_path)

    report: dict[str, Any] = {
        "model_version": model_version,
        "trained_at": artifact_bundle["trained_at"],
        "evaluation_status": (
            "blind_test_reported"
            if blind_result is not None
            else "development_estimate_optimistically_biased"
        ),
        "selected_model": selected_name,
        "selection_criterion": "train_only_cv_f1_macro_mean -> lower_cv_f1_macro_std",
        "confidence_threshold": confidence_threshold,
        "confidence_threshold_source": "train_oof_stratified_group_kfold_target_acc_0.75",
        "confidence_threshold_curve": threshold_curve,
        "majority_class_baseline": majority_baseline,
        "dataset": {
            "path": dataset_path.name,
            "source_type": "synthetic_demo_curated",
            "provenance_note": (
                "Hand-crafted synthetic demonstration dataset covering English, Hinglish, "
                "and Hindi (Devanagari), grouped by semantic task (`group_id`). Intended for "
                "academic prototyping; NOT real-world production benchmark claims."
            ),
            "unique_samples": int(len(df)),
            "unique_groups": int(df["group_id"].nunique()),
            "duplicates_removed": int(duplicates_removed),
            "train_samples": int(len(X_train)),
            "train_groups": int(groups_train.nunique()),
            "test_samples": int(len(X_test)),
            "test_groups": int(groups_test.nunique()),
            "train_test_overlap_count": int(len(text_overlap)),
            "train_test_group_overlap_count": int(len(group_overlap)),
            "split_strategy": "StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42) fold 0",
            "categories": labels,
            "class_distribution": {
                str(k): int(v) for k, v in df["category"].value_counts().sort_index().items()
            },
            "language_distribution": {
                str(k): int(v) for k, v in df["language"].value_counts().sort_index().items()
            },
        },
        "models": evaluations,
        "blind_test": blind_result,
        "model_file": model_path.name,
    }
    metrics_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Train NEXORA AI task classifier.")
    parser.add_argument(
        "--blind-test",
        type=Path,
        default=None,
        help="Optional path to user-authored blind_test.csv (never used for tuning).",
    )
    args = parser.parse_args()
    report = train_and_save(blind_test_path=args.blind_test)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
