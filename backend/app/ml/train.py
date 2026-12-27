"""Training pipeline for NEXORA AI multilingual task classifier.

Strictly separated from inference (`classifier.py`).
Compares Multinomial Naive Bayes vs Logistic Regression on an identical
stratified holdout split after duplicate leakage removal, selects the
better model using actual evaluation metrics, and persists the winning
pipeline with Joblib alongside an honest JSON evaluation report.

Usage (from backend/):
    .venv\\Scripts\\python.exe -m app.ml.train
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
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
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import FeatureUnion, Pipeline

from app.ml.preprocessing import (
    ALLOWED_CATEGORIES,
    MULTILINGUAL_TOKEN_PATTERN,
    normalize_task_text,
)

ML_DIR = Path(__file__).resolve().parent
DEFAULT_DATASET_PATH = ML_DIR / "data" / "tasks_dataset.csv"
ARTIFACTS_DIR = ML_DIR / "artifacts"
MODEL_FILENAME = "task_classifier.joblib"
METRICS_FILENAME = "metrics.json"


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
    """Return candidate scikit-learn pipelines trained and evaluated fairly."""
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
    """Load CSV, validate categories, normalize text, and drop duplicate rows."""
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

    raw_count = len(df)
    df = df.drop_duplicates(subset=["normalized_text"], keep="first").reset_index(drop=True)
    duplicates_removed = raw_count - len(df)
    return df, duplicates_removed


def _evaluate_model(
    name: str,
    pipeline: Pipeline,
    X_train: pd.Series,
    y_train: pd.Series,
    X_test: pd.Series,
    y_test: pd.Series,
    lang_test: pd.Series,
    labels: list[str],
    cv: StratifiedKFold,
) -> tuple[Pipeline, dict[str, Any]]:
    """Run 5-fold CV on training split, fit full train split, and evaluate holdout."""
    cv_scores = cross_val_score(pipeline, X_train, y_train, cv=cv, scoring="f1_macro")
    pipeline.fit(X_train, y_train)
    y_pred = pipeline.predict(X_test)

    acc = float(accuracy_score(y_test, y_pred))
    macro_p = float(precision_score(y_test, y_pred, average="macro", zero_division=0))
    macro_r = float(recall_score(y_test, y_pred, average="macro", zero_division=0))
    macro_f1 = float(f1_score(y_test, y_pred, average="macro", zero_division=0))
    weighted_f1 = float(f1_score(y_test, y_pred, average="weighted", zero_division=0))

    raw_report = classification_report(
        y_test,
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

    cm = confusion_matrix(y_test, y_pred, labels=labels).tolist()

    per_language: dict[str, dict[str, Any]] = {}
    for lang in sorted(lang_test.unique()):
        mask = (lang_test == lang).to_numpy()
        lang_total = int(np.sum(mask))
        lang_acc = float(accuracy_score(y_test.to_numpy()[mask], np.asarray(y_pred)[mask]))
        per_language[str(lang)] = {
            "samples": lang_total,
            "accuracy": round(lang_acc, 4),
        }

    metrics = {
        "model_name": name,
        "cv_f1_macro_mean": round(float(np.mean(cv_scores)), 4),
        "cv_f1_macro_std": round(float(np.std(cv_scores)), 4),
        "cv_fold_scores": [round(float(s), 4) for s in cv_scores],
        "holdout_accuracy": round(acc, 4),
        "holdout_precision_macro": round(macro_p, 4),
        "holdout_recall_macro": round(macro_r, 4),
        "holdout_f1_macro": round(macro_f1, 4),
        "holdout_f1_weighted": round(weighted_f1, 4),
        "per_class": per_class,
        "confusion_matrix": {"labels": labels, "matrix": cm},
        "per_language_accuracy": per_language,
    }
    return pipeline, metrics


def train_and_save(
    dataset_path: Path = DEFAULT_DATASET_PATH,
    artifacts_dir: Path = ARTIFACTS_DIR,
    test_size: float = 0.2,
    random_state: int = 42,
) -> dict[str, Any]:
    """Train candidate models, verify zero leakage, select winner, and save artifacts."""
    df, duplicates_removed = load_and_deduplicate_dataset(dataset_path)
    labels = list(ALLOWED_CATEGORIES)

    X = df["normalized_text"]
    y = df["category"]
    langs = df["language"]
    stratify_key = df["category"].astype(str) + "__" + df["language"].astype(str)

    X_train, X_test, y_train, y_test, _lang_train, lang_test = train_test_split(
        X,
        y,
        langs,
        test_size=test_size,
        stratify=stratify_key,
        random_state=random_state,
    )

    # Hard assertion ensuring zero duplicate text leaks between train and test.
    overlap = set(X_train).intersection(set(X_test))
    if overlap:
        raise RuntimeError(f"Data leakage detected! {len(overlap)} overlapping rows found.")

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=random_state)
    candidates = build_candidate_pipelines(random_state=random_state)

    fitted_models: dict[str, Pipeline] = {}
    evaluations: dict[str, dict[str, Any]] = {}
    for name, pipeline in candidates.items():
        fitted, result = _evaluate_model(
            name=name,
            pipeline=pipeline,
            X_train=X_train,
            y_train=y_train,
            X_test=X_test,
            y_test=y_test,
            lang_test=lang_test,
            labels=labels,
            cv=cv,
        )
        fitted_models[name] = fitted
        evaluations[name] = result

    # Select winner strictly from real evaluation (holdout Macro-F1 -> CV mean -> accuracy).
    selected_name = max(
        evaluations.keys(),
        key=lambda k: (
            evaluations[k]["holdout_f1_macro"],
            evaluations[k]["cv_f1_macro_mean"],
            evaluations[k]["holdout_accuracy"],
        ),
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
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }
    joblib.dump(artifact_bundle, model_path)

    report: dict[str, Any] = {
        "model_version": model_version,
        "trained_at": artifact_bundle["trained_at"],
        "selected_model": selected_name,
        "selection_criterion": "holdout_f1_macro -> cv_f1_macro_mean -> holdout_accuracy",
        "dataset": {
            "path": dataset_path.name,
            "source_type": "synthetic_demo_curated",
            "provenance_note": (
                "Hand-crafted synthetic demonstration dataset covering English, Hinglish, "
                "and Hindi (Devanagari). Intended for academic prototyping and NOT real-world "
                "production benchmark claims."
            ),
            "unique_samples": int(len(df)),
            "duplicates_removed": int(duplicates_removed),
            "train_samples": int(len(X_train)),
            "test_samples": int(len(X_test)),
            "test_size_ratio": test_size,
            "train_test_overlap_count": int(len(overlap)),
            "categories": labels,
            "class_distribution": {
                str(k): int(v) for k, v in df["category"].value_counts().sort_index().items()
            },
            "language_distribution": {
                str(k): int(v) for k, v in df["language"].value_counts().sort_index().items()
            },
        },
        "models": evaluations,
        "model_file": model_path.name,
    }
    metrics_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def main() -> int:
    report = train_and_save()
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
