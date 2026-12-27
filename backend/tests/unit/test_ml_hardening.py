"""Hardening tests for P0 ML evaluation, leakage prevention, and confidence gating."""

from pathlib import Path

import pandas as pd

from app.ml.classifier import PredictionResult, TaskClassifierService
from app.ml.recommender import recommend_personalized_tasks
from app.ml.train import load_and_deduplicate_dataset, train_and_save


def test_dataset_has_group_id_and_train_selects_by_cv_with_zero_group_leakage(
    tmp_path: Path,
) -> None:
    df, _ = load_and_deduplicate_dataset(
        Path(__file__).resolve().parents[2] / "app" / "ml" / "data" / "tasks_dataset.csv"
    )
    assert "group_id" in df.columns
    assert df["group_id"].isna().sum() == 0

    report = train_and_save(artifacts_dir=tmp_path)
    assert report["dataset"]["train_test_group_overlap_count"] == 0
    assert report["dataset"]["train_test_overlap_count"] == 0
    assert report["evaluation_status"] == "development_estimate_optimistically_biased"
    assert "cv_f1_macro_mean" in report["selection_criterion"]
    assert "holdout_f1_macro" not in report["selection_criterion"]

    # Majority baseline & 95% Wilson CI must exist
    assert "majority_class_baseline" in report
    assert "holdout_accuracy" in report["majority_class_baseline"]
    sel = report["models"][report["selected_model"]]
    assert "holdout_accuracy_ci_95" in sel
    low, high = sel["holdout_accuracy_ci_95"]
    assert 0.0 <= low <= sel["holdout_accuracy"] <= high <= 1.0

    # Winner must match highest train-only CV Macro-F1
    best_cv = max(
        report["models"].keys(),
        key=lambda k: (
            report["models"][k]["cv_f1_macro_mean"],
            -report["models"][k]["cv_f1_macro_std"],
        ),
    )
    assert report["selected_model"] == best_cv

    # Train-only OOF confidence threshold must be stored
    assert 0.0 < report["confidence_threshold"] < 1.0
    assert "confidence_threshold_source" in report
    assert "train_oof" in report["confidence_threshold_source"]


def test_optional_blind_test_file_evaluated_separately(tmp_path: Path) -> None:
    blind_csv = tmp_path / "blind_test.csv"
    pd.DataFrame(
        [
            {"text": "Complete compiler assignment tomorrow", "category": "Education", "language": "en"},
            {"text": "Pay broadband bill online", "category": "Finance", "language": "en"},
            {"text": "Book dentist appointment", "category": "Health", "language": "en"},
        ]
    ).to_csv(blind_csv, index=False, encoding="utf-8")

    report = train_and_save(artifacts_dir=tmp_path, blind_test_path=blind_csv)
    assert report["blind_test"] is not None
    assert report["blind_test"]["samples"] == 3
    assert "accuracy" in report["blind_test"]
    assert "accuracy_ci_95" in report["blind_test"]
    assert "per_language_accuracy" in report["blind_test"]


def test_prediction_flags_low_confidence(tmp_path: Path) -> None:
    train_and_save(artifacts_dir=tmp_path)
    svc = TaskClassifierService(
        model_path=tmp_path / "task_classifier.joblib",
        metrics_path=tmp_path / "metrics.json",
    )
    ambiguous = svc.predict(title="xyzzy blarg qq")
    assert isinstance(ambiguous, PredictionResult)
    assert hasattr(ambiguous, "low_confidence")
    assert hasattr(ambiguous, "confidence_threshold")
    assert ambiguous.low_confidence is True


def test_recommender_exposes_unevaluated_flag_and_heuristic_reason() -> None:
    strategy, recs = recommend_personalized_tasks(
        pending_tasks=[
            {
                "id": 1,
                "title": "Study SQL joins",
                "description": None,
                "tags": [],
                "priority_score": 4.0,
                "deadline": None,
            }
        ],
        profile_tasks=[],
        k=1,
    )
    assert strategy == "heuristic_urgency_cold_start"
    assert len(recs) == 1
    assert "P(" not in recs[0].reason
    assert hasattr(recs[0], "normalized_urgency_score")
