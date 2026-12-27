from pathlib import Path

from fastapi.testclient import TestClient

from app.ml.classifier import TaskClassifierService
from tests.conftest import register_and_get_headers


def test_ml_categories_predict_and_metrics(client: TestClient) -> None:
    headers, _ = register_and_get_headers(client, email="ml@example.com", full_name="ML User")

    cats = client.get("/api/v1/ml/categories")
    assert cats.status_code == 200
    assert cats.json()["model_available"] is True
    assert set(cats.json()["categories"]) == {
        "Education",
        "Career",
        "Work",
        "Personal",
        "Health",
        "Finance",
    }

    # English, Hinglish, and Hindi predictions
    for title in [
        "Apply for software engineering internship with updated resume",
        "Kal exam hai isliye notes revise karna hai",
        "बिजली का बिल और क्रेडिट कार्ड का भुगतान करना है",
    ]:
        res = client.post("/api/v1/ml/predict", headers=headers, json={"title": title, "top_k": 3})
        assert res.status_code == 200
        body = res.json()
        assert body["category"] in cats.json()["categories"]
        assert len(body["alternatives"]) == 3
        assert body["confidence"] > 0.0

    # Metrics endpoint returns real evaluation metadata with zero overlap
    metrics = client.get("/api/v1/ml/metrics", headers=headers)
    assert metrics.status_code == 200
    report = metrics.json()["report"]
    assert report["dataset"]["train_test_overlap_count"] == 0
    assert report["dataset"]["source_type"] == "synthetic_demo_curated"
    assert report["selected_model"] in ("multinomial_naive_bayes", "logistic_regression")
    assert "confusion_matrix" in report["models"][report["selected_model"]]


def test_auto_classify_and_user_feedback_correction_isolation(client: TestClient) -> None:
    ha, _ = register_and_get_headers(client, email="ml_a@example.com", full_name="ML Alice")
    hb, _ = register_and_get_headers(client, email="ml_b@example.com", full_name="ML Bob")

    created = client.post(
        "/api/v1/tasks",
        headers=ha,
        json={
            "title": "Pay apartment rent and electricity bill",
            "priority": "high",
            "auto_classify": True,
        },
    )
    assert created.status_code == 201
    task = created.json()
    assert task["category"] == "Finance"
    assert task["ml_confidence"] is not None
    assert task["category_overridden"] is False

    # Alice corrects the category via feedback endpoint
    fb = client.post(
        "/api/v1/ml/feedback",
        headers=ha,
        json={
            "task_id": task["id"],
            "corrected_category": "Personal",
            "predicted_category": task["category"],
        },
    )
    assert fb.status_code == 201
    assert fb.json()["corrected_category"] == "Personal"
    assert fb.json()["updated_task"]["category"] == "Personal"
    assert fb.json()["updated_task"]["category_overridden"] is True

    # Bob CANNOT submit feedback on Alice's task or view Alice's feedback list
    bob_fb = client.post(
        "/api/v1/ml/feedback",
        headers=hb,
        json={"task_id": task["id"], "corrected_category": "Work"},
    )
    assert bob_fb.status_code == 404
    assert client.get("/api/v1/ml/feedback", headers=hb).json()["total"] == 0
    assert client.get("/api/v1/ml/feedback", headers=ha).json()["total"] == 1


def test_similar_and_personalized_recommendations_isolated(client: TestClient) -> None:
    ha, _ = register_and_get_headers(client, email="rec_a@example.com", full_name="Rec Alice")
    hb, _ = register_and_get_headers(client, email="rec_b@example.com", full_name="Rec Bob")

    t1 = client.post(
        "/api/v1/tasks",
        headers=ha,
        json={"title": "Revise binary heap algorithms", "status": "in_progress", "priority": "high"},
    ).json()
    t2 = client.post(
        "/api/v1/tasks",
        headers=ha,
        json={"title": "Practice heap and trie DSA questions", "status": "todo", "priority": "medium"},
    ).json()
    client.post(
        "/api/v1/tasks",
        headers=ha,
        json={"title": "Buy kitchen vegetables", "status": "todo", "priority": "low"},
    )
    client.post(
        "/api/v1/tasks",
        headers=hb,
        json={"title": "Binary heap secret task for Bob", "status": "todo", "priority": "critical"},
    )

    sim = client.get(f"/api/v1/tasks/{t1['id']}/similar?k=3", headers=ha)
    assert sim.status_code == 200
    assert sim.json()["items"][0]["task"]["id"] == t2["id"]
    # Bob's task must NEVER appear in Alice's similar tasks
    assert all("Bob" not in item["task"]["title"] for item in sim.json()["items"])

    # Bob cannot query similarity for Alice's task
    assert client.get(f"/api/v1/tasks/{t1['id']}/similar", headers=hb).status_code == 404

    recs = client.get("/api/v1/ml/recommendations?k=3", headers=ha)
    assert recs.status_code == 200
    assert recs.json()["strategy"] == "tfidf_cosine_plus_heuristic_urgency_topk_heap"
    assert recs.json()["quality_evaluated"] is False
    assert recs.json()["items"][0]["task"]["id"] in (t1["id"], t2["id"])


def test_missing_model_graceful_503_and_task_fallback(
    client: TestClient,
    monkeypatch,
    tmp_path: Path,
) -> None:
    missing_svc = TaskClassifierService(
        model_path=tmp_path / "absent.joblib",
        metrics_path=tmp_path / "absent.json",
    )
    monkeypatch.setattr("app.api.v1.ml.task_classifier", missing_svc)
    monkeypatch.setattr("app.services.task_service.task_classifier", missing_svc)

    headers, _ = register_and_get_headers(client, email="fallback@example.com", full_name="FB User")

    pred = client.post("/api/v1/ml/predict", headers=headers, json={"title": "Read book"})
    assert pred.status_code == 503
    assert pred.json()["error_code"] == "ML_MODEL_UNAVAILABLE"

    metrics = client.get("/api/v1/ml/metrics", headers=headers)
    assert metrics.status_code == 503

    # Task creation with auto_classify still succeeds gracefully using user's fallback category!
    task = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": "Read book", "category": "Personal", "auto_classify": True},
    )
    assert task.status_code == 201
    assert task.json()["category"] == "Personal"
    assert task.json()["ml_confidence"] is None
