"""TF-IDF + Cosine Similarity + Top-K Min-Heap recommendation engine.

Strictly user-scoped: vectors are constructed exclusively from the
authenticated user's own tasks so zero vocabulary or content leaks across users.

NOTE: The urgency term is a *heuristic normalized score* (NOT a calibrated
probability), and recommendation quality has NOT been evaluated offline or
with user studies.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.dsa.priority_heap import HeapEntry
from app.dsa.top_k_heap import select_top_k
from app.ml.preprocessing import MULTILINGUAL_TOKEN_PATTERN, build_feature_text


@dataclass(frozen=True, slots=True)
class SimilarityRecommendation:
    task_id: int
    similarity_score: float
    priority_score: float
    normalized_urgency_score: float
    combined_score: float
    reason: str


def _deadline_ts(value: datetime | None) -> float | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc).timestamp()
    return value.astimezone(timezone.utc).timestamp()


def _build_vectorizer() -> TfidfVectorizer:
    return TfidfVectorizer(
        token_pattern=MULTILINGUAL_TOKEN_PATTERN,
        ngram_range=(1, 2),
        sublinear_tf=True,
        stop_words="english",
        min_df=1,
    )


def find_similar_tasks(
    *,
    target_task: dict[str, Any],
    candidate_tasks: list[dict[str, Any]],
    k: int = 5,
) -> list[SimilarityRecommendation]:
    """
    Find top-K tasks most similar to `target_task` using TF-IDF cosine similarity
    ranked with NEXORA AI's custom TopKMinHeap (`select_top_k`).
    """
    if k <= 0 or not candidate_tasks:
        return []

    target_text = build_feature_text(
        title=target_task["title"],
        description=target_task.get("description"),
        tags=target_task.get("tags"),
    )
    if not target_text:
        return []

    filtered = [t for t in candidate_tasks if t["id"] != target_task["id"]]
    if not filtered:
        return []

    candidate_texts = [
        build_feature_text(
            title=t["title"],
            description=t.get("description"),
            tags=t.get("tags"),
        )
        for t in filtered
    ]

    corpus = [target_text] + candidate_texts
    try:
        vectorizer = _build_vectorizer()
        matrix = vectorizer.fit_transform(corpus)
    except ValueError:
        return []

    similarities = cosine_similarity(matrix[0:1], matrix[1:])[0]
    max_priority = max((float(t.get("priority_score", 0.0)) for t in filtered), default=1.0) or 1.0

    entries: list[HeapEntry] = []
    for task, sim in zip(filtered, similarities):
        sim_val = round(float(sim), 4)
        if sim_val <= 0.0:
            continue
        p_score = float(task.get("priority_score", 0.0))
        norm_urg = round(p_score / max_priority, 4)
        reason = (
            f"TF-IDF cosine similarity {sim_val:.2f} "
            f"with '{target_task['title']}'."
        )
        entries.append(
            HeapEntry(
                task_id=int(task["id"]),
                priority_score=sim_val,
                deadline_ts=_deadline_ts(task.get("deadline")),
                metadata=SimilarityRecommendation(
                    task_id=int(task["id"]),
                    similarity_score=sim_val,
                    priority_score=p_score,
                    normalized_urgency_score=norm_urg,
                    combined_score=sim_val,
                    reason=reason,
                ),
            )
        )

    top_entries = select_top_k(entries, k=k)
    return [entry.metadata for entry in top_entries]


def recommend_personalized_tasks(
    *,
    pending_tasks: list[dict[str, Any]],
    profile_tasks: list[dict[str, Any]],
    k: int = 5,
) -> tuple[str, list[SimilarityRecommendation]]:
    """
    Recommend top-K pending tasks combining TF-IDF cosine similarity against the
    user's active/completed focus centroid and a heuristic normalized urgency score.

    Combined = 0.60 * normalized_urgency_score + 0.40 * cosine_similarity.
    Recommendation quality has not been empirically evaluated.
    """
    if k <= 0 or not pending_tasks:
        return "none", []

    pending_texts = [
        build_feature_text(
            title=t["title"],
            description=t.get("description"),
            tags=t.get("tags"),
        )
        for t in pending_tasks
    ]

    profile_texts = [
        build_feature_text(
            title=t["title"],
            description=t.get("description"),
            tags=t.get("tags"),
        )
        for t in profile_tasks
    ]
    profile_texts = [txt for txt in profile_texts if txt]

    # Heuristic min-to-max scaling relative to user's pending max urgency (NOT a probability).
    max_priority = max((float(t.get("priority_score", 0.0)) for t in pending_tasks), default=1.0)
    if max_priority <= 0.0:
        max_priority = 1.0

    similarities = np.zeros(len(pending_tasks), dtype=float)
    strategy = "heuristic_urgency_cold_start"

    if profile_texts:
        try:
            vectorizer = _build_vectorizer()
            all_matrix = vectorizer.fit_transform(pending_texts + profile_texts)
            pending_matrix = all_matrix[: len(pending_tasks)]
            profile_matrix = all_matrix[len(pending_tasks) :]
            centroid = np.asarray(profile_matrix.mean(axis=0))
            similarities = cosine_similarity(pending_matrix, centroid).ravel()
            strategy = "tfidf_cosine_plus_heuristic_urgency_topk_heap"
        except ValueError:
            strategy = "heuristic_urgency_cold_start"

    entries: list[HeapEntry] = []
    for task, sim in zip(pending_tasks, similarities):
        sim_val = round(float(max(0.0, sim)), 4)
        p_score = float(task.get("priority_score", 0.0))
        norm_urg = round(p_score / max_priority, 4)

        if strategy == "tfidf_cosine_plus_heuristic_urgency_topk_heap":
            combined = round(0.60 * norm_urg + 0.40 * sim_val, 4)
            reason = (
                f"Focus similarity {sim_val:.2f} + heuristic urgency score {p_score:.2f} "
                f"(not empirically evaluated)."
            )
        else:
            combined = norm_urg
            reason = (
                f"Ranked by heuristic urgency score {p_score:.2f} "
                f"(complete or start tasks to enable focus similarity)."
            )

        entries.append(
            HeapEntry(
                task_id=int(task["id"]),
                priority_score=combined,
                deadline_ts=_deadline_ts(task.get("deadline")),
                metadata=SimilarityRecommendation(
                    task_id=int(task["id"]),
                    similarity_score=sim_val,
                    priority_score=p_score,
                    normalized_urgency_score=norm_urg,
                    combined_score=combined,
                    reason=reason,
                ),
            )
        )

    top_entries = select_top_k(entries, k=k)
    return strategy, [entry.metadata for entry in top_entries]
