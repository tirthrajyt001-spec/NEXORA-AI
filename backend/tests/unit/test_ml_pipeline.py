from pathlib import Path

import pandas as pd
import pytest

from app.ml.classifier import ModelUnavailableError, TaskClassifierService
from app.ml.preprocessing import ALLOWED_CATEGORIES, build_feature_text, normalize_task_text
from app.ml.recommender import find_similar_tasks, recommend_personalized_tasks
from app.ml.train import load_and_deduplicate_dataset


def test_unicode_safe_preprocessing_preserves_devanagari_and_strips_noise() -> None:
    english = normalize_task_text("  Revise OS!! Check https://example.com/notes  ")
    assert english == "revise os check"

    hindi = normalize_task_text("परीक्षा के लिए पढ़ाई।")
    assert "परीक्षा" in hindi
    assert "पढ़ाई" in hindi
    assert "।" not in hindi

    feat = build_feature_text("Exam Prep", description="Notes", tags=["DSA"])
    assert feat.count("exam prep") == 2
    assert "notes" in feat and "dsa" in feat


def test_deduplication_prevents_leakage(tmp_path: Path) -> None:
    csv_path = tmp_path / "dup.csv"
    df = pd.DataFrame(
        [
            {"text": "Pay electricity bill", "category": "Finance", "language": "en", "source": "synthetic_demo"},
            {"text": "  pay electricity bill!! ", "category": "Finance", "language": "en", "source": "synthetic_demo"},
            {"text": "Prepare resume PDF", "category": "Career", "language": "en", "source": "synthetic_demo"},
        ]
    )
    df.to_csv(csv_path, index=False, encoding="utf-8")

    cleaned, removed = load_and_deduplicate_dataset(csv_path)
    assert removed == 1
    assert len(cleaned) == 2


def test_missing_model_artifact_raises_graceful_error(tmp_path: Path) -> None:
    svc = TaskClassifierService(
        model_path=tmp_path / "nonexistent.joblib",
        metrics_path=tmp_path / "missing_metrics.json",
    )
    assert svc.is_available() is False
    with pytest.raises(ModelUnavailableError):
        svc.predict(title="Revise math exam")
    with pytest.raises(ModelUnavailableError):
        svc.load_metrics()


def test_real_trained_model_predicts_multilingual_tasks() -> None:
    svc = TaskClassifierService()
    assert svc.is_available() is True

    samples = [
        ("Submit DBMS assignment before midterm exam", "Education"),
        ("Update ATS resume and apply for internship", "Career"),
        ("Kal bijli bill aur credit card payment karna hai", "Finance"),
        ("सुबह योग और दवा समय पर लेनी है", "Health"),
    ]
    for text, expected in samples:
        pred = svc.predict(title=text, top_k=3)
        assert pred.category in ALLOWED_CATEGORIES
        assert 0.0 <= pred.confidence <= 1.0
        assert len(pred.alternatives) == 3
        assert pred.category == expected


def test_cosine_similarity_and_personalized_recommendations() -> None:
    target = {
        "id": 1,
        "title": "Revise DSA heaps and trees",
        "description": "Practice binary heap operations",
        "tags": ["dsa", "exam"],
        "priority_score": 4.0,
        "deadline": None,
    }
    candidates = [
        target,
        {
            "id": 2,
            "title": "Solve DSA graph and tree problems",
            "description": "Binary tree traversal revision",
            "tags": ["dsa"],
            "priority_score": 3.0,
            "deadline": None,
        },
        {
            "id": 3,
            "title": "Buy groceries and fresh milk",
            "description": "Supermarket shopping list",
            "tags": ["home"],
            "priority_score": 5.0,
            "deadline": None,
        },
    ]

    similar = find_similar_tasks(target_task=target, candidate_tasks=candidates, k=2)
    assert len(similar) == 1  # unrelated grocery task has 0 similarity and is excluded
    assert similar[0].task_id == 2
    assert similar[0].similarity_score > 0.0

    # Cold-start (no profile tasks) falls back honestly to heuristic urgency ranking
    cold_strategy, cold_recs = recommend_personalized_tasks(
        pending_tasks=candidates,
        profile_tasks=[],
        k=2,
    )
    assert cold_strategy == "heuristic_urgency_cold_start"
    assert cold_recs[0].task_id == 3  # highest urgency score

    # With active/completed DSA profile task -> task 2 gets strictly higher cosine similarity
    warm_strategy, warm_recs = recommend_personalized_tasks(
        pending_tasks=candidates[1:],
        profile_tasks=[target],
        k=2,
    )
    assert warm_strategy == "tfidf_cosine_plus_heuristic_urgency_topk_heap"
    sim_by_id = {r.task_id: r.similarity_score for r in warm_recs}
    assert sim_by_id[2] > sim_by_id[3]
    assert sim_by_id[3] == 0.0

    # When urgency scores are equal, similarity breaks the tie and puts task 2 first
    equal_priority = [{**c, "priority_score": 4.0} for c in candidates[1:]]
    _, equal_recs = recommend_personalized_tasks(
        pending_tasks=equal_priority,
        profile_tasks=[target],
        k=2,
    )
    assert equal_recs[0].task_id == 2
