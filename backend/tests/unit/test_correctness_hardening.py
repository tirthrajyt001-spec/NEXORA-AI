"""Failing-first tests for P0 Correctness hardening (Items 9, 10, 11, 12, 13)."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import unicodedata

import pytest

from app.core.exceptions import ConflictError
from app.db.models.category_feedback import CategoryFeedback
from app.db.models.task import Task, TaskPriority, TaskStatus
from app.db.models.task_event import TaskEvent
from app.dsa.trie import Trie, extract_index_tokens, normalize_text
from app.repositories.user_repo import UserRepository
from app.schemas.task import TaskCreate, TaskUpdate
from app.services.analytics_service import AnalyticsService
from app.services.dsa_service import DSARegistry
from app.services.task_service import TaskService


# ---------------------------------------------------------------------------
# Item 13: Trie NFC normalization & Hindi Devanagari tokenization
# ---------------------------------------------------------------------------
def test_trie_preserves_devanagari_matras_and_applies_nfc() -> None:
    # Decomposed form (NFD) vs composed (NFC) must normalize identically
    hindi_nfc = "परीक्षा के लिए पढ़ाई।"
    hindi_nfd = unicodedata.normalize("NFD", hindi_nfc)
    assert normalize_text(hindi_nfd) == normalize_text(hindi_nfc)
    assert "।" not in normalize_text(hindi_nfc)

    tokens = [tok for tok, _ in extract_index_tokens("बिजली का बिल जमा करें।")]
    assert "बिजली" in tokens
    assert "बिल" in tokens
    assert "जमा" in tokens

    trie = Trie()
    trie.insert("परीक्षा के लिए डेटा स्ट्रक्चर", task_id=1, weight=3)
    trie.insert("बिजली का बिल भरना है", task_id=2, weight=3, extra_tokens=["वित्त"])

    hits_exam = trie.search_prefix("परी")
    assert [h.task_id for h in hits_exam] == [1]

    hits_bill = trie.search_prefix("बिज")
    assert [h.task_id for h in hits_bill] == [2]

    hits_tag = trie.search_prefix("वित")
    assert [h.task_id for h in hits_tag] == [2]


# ---------------------------------------------------------------------------
# Item 9: Time-dependent priority scores must NOT go stale on read
# ---------------------------------------------------------------------------
def test_heap_scores_refresh_with_injected_clock_without_writes(test_db_session) -> None:
    user = UserRepository(test_db_session).create(
        email="clock@example.com",
        full_name="Clock User",
        password_hash="hashed",
    )
    t0 = datetime(2026, 12, 27, 10, 0, 0, tzinfo=timezone.utc)
    svc = TaskService(test_db_session, clock=lambda: t0)

    # At t0:
    #   Task A: medium (2.0) + due in 2h (+2.0) = 4.0
    #   Task B: high (3.0) + due in 48h (+1.25) = 4.25  -> Task B is #1
    task_a = svc.create_task(
        user_id=user.id,
        payload=TaskCreate(
            title="Soon Medium Task",
            priority=TaskPriority.MEDIUM,
            deadline=t0 + timedelta(hours=2),
        ),
    )
    task_b = svc.create_task(
        user_id=user.id,
        payload=TaskCreate(
            title="Later High Task",
            priority=TaskPriority.HIGH,
            deadline=t0 + timedelta(hours=48),
        ),
    )

    assert svc.get_next_task(user_id=user.id).task.id == task_b.id

    # Advance clock by 3 hours with NO writes or restarts!
    # Task A is now overdue (2.0 + 3.0 = 5.0) while Task B is still due in 45h (3.0 + 1.25 = 4.25)
    t_later = t0 + timedelta(hours=3)
    svc_later = TaskService(test_db_session, clock=lambda: t_later)
    next_res = svc_later.get_next_task(user_id=user.id)
    assert next_res.task is not None
    assert next_res.task.id == task_a.id
    assert next_res.task.priority_score == 5.0
    assert next_res.task.is_overdue is True

    ranked = svc_later.get_prioritized_tasks(user_id=user.id, limit=10)
    assert [item.id for item in ranked.items] == [task_a.id, task_b.id]


# ---------------------------------------------------------------------------
# Item 10: Timezone-aware IST streak & daily trend boundary
# ---------------------------------------------------------------------------
def test_analytics_respects_ist_timezone_offset_for_streak_and_trend(test_db_session) -> None:
    user = UserRepository(test_db_session).create(
        email="ist@example.com",
        full_name="IST User",
        password_hash="hashed",
    )
    # 2026-12-27 20:00 UTC == 2026-12-28 01:30 IST (+330 min)
    ev = TaskEvent(
        user_id=user.id,
        task_id=None,
        event_type="completed",
        category_snapshot="Education",
        occurred_at=datetime(2026, 12, 27, 20, 0, 0, tzinfo=timezone.utc),
    )
    test_db_session.add(ev)
    test_db_session.add(
        Task(
            user_id=user.id,
            title="IST Task",
            category="Education",
            priority="medium",
            priority_score=0.0,
            status=TaskStatus.COMPLETED.value,
            tags_json="[]",
            completed_at=datetime(2026, 12, 27, 20, 0, 0, tzinfo=timezone.utc),
        )
    )
    test_db_session.commit()

    # Now = 2026-12-28 00:10 UTC == 2026-12-28 05:40 IST
    now_utc = datetime(2026, 12, 28, 0, 10, 0, tzinfo=timezone.utc)
    analytics = AnalyticsService(test_db_session, clock=lambda: now_utc)
    ov_ist = analytics.get_overview(user_id=user.id, days=7, tz_offset_minutes=330)
    assert ov_ist.summary.streak_days == 1
    assert ov_ist.daily_trend[-1].date == "2026-12-28"
    assert ov_ist.daily_trend[-1].completed == 1


# ---------------------------------------------------------------------------
# Item 11: Undo of delete (PK reuse, relink events/feedback, stale update)
# ---------------------------------------------------------------------------
def test_undo_delete_relinks_feedback_and_handles_pk_reuse(test_db_session) -> None:
    user = UserRepository(test_db_session).create(
        email="undo_edge@example.com",
        full_name="Undo Edge",
        password_hash="hashed",
    )
    svc = TaskService(test_db_session)
    t1 = svc.create_task(user_id=user.id, payload=TaskCreate(title="First Task"))
    old_id = t1.id
    fb = CategoryFeedback(
        user_id=user.id,
        task_id=old_id,
        text_snapshot="first task",
        predicted_category="Work",
        corrected_category="Education",
    )
    test_db_session.add(fb)
    test_db_session.commit()
    fb_id = fb.id

    ev_ids = [
        ev.id
        for ev in test_db_session.query(TaskEvent).filter(TaskEvent.task_id == old_id).all()
    ]
    assert ev_ids

    svc.delete_task(user_id=user.id, task_id=old_id)

    # Simulate another row directly reusing old_id BEFORE delete-undo runs
    # (bypasses undo stack so top of stack is still the delete of Task 1).
    test_db_session.add(
        Task(
            id=old_id,
            user_id=user.id,
            title="Reused PK Row",
            category="Work",
            priority="low",
            priority_score=1.0,
            status=TaskStatus.TODO.value,
            tags_json="[]",
        )
    )
    test_db_session.commit()

    res = svc.undo_last_action(user_id=user.id)
    assert res.restored_task is not None
    assert res.restored_task.title == "First Task"
    assert res.restored_task.id != old_id
    # Occupant row at old_id must stay untouched
    occupant = test_db_session.get(Task, old_id)
    assert occupant is not None and occupant.title == "Reused PK Row"
    # Feedback & events must be re-linked to the new restored task_id
    reloaded_fb = test_db_session.get(CategoryFeedback, fb_id)
    assert reloaded_fb is not None
    assert reloaded_fb.task_id == res.restored_task.id
    for ev_id in ev_ids:
        reloaded_ev = test_db_session.get(TaskEvent, ev_id)
        assert reloaded_ev is not None
        assert reloaded_ev.task_id == res.restored_task.id


def test_undo_update_rejects_stale_snapshot_if_task_changed_externally(test_db_session) -> None:
    user = UserRepository(test_db_session).create(
        email="stale_undo@example.com",
        full_name="Stale Undo",
        password_hash="hashed",
    )
    svc = TaskService(test_db_session)
    t1 = svc.create_task(user_id=user.id, payload=TaskCreate(title="Initial"))
    svc.update_task(user_id=user.id, task_id=t1.id, payload=TaskUpdate(title="Second"))

    # Simulate external DB modification bypassing the undo stack
    row = test_db_session.get(Task, t1.id)
    row.title = "External Override"
    test_db_session.commit()

    with pytest.raises(ConflictError):
        svc.undo_last_action(user_id=user.id)


# ---------------------------------------------------------------------------
# Item 12: Multi-threaded concurrency safety of DSARegistry
# ---------------------------------------------------------------------------
def test_dsa_registry_concurrent_writes_and_reads(test_db_session) -> None:
    registry = DSARegistry()
    # Pre-hydrate empty workspaces for 2 users
    registry.status_snapshot(user_id=1, db=test_db_session)
    registry.status_snapshot(user_id=2, db=test_db_session)

    def worker(i: int) -> None:
        uid = 1 if i % 2 == 0 else 2
        task = Task(
            id=i + 1,
            user_id=uid,
            title=f"Concurrent Task {i}",
            category="Work",
            priority="medium",
            priority_score=2.0 + (i % 4),
            status=TaskStatus.TODO.value,
            tags_json="[]",
        )
        registry.sync_upsert(user_id=uid, task=task, db=test_db_session)
        _ = registry.autocomplete(user_id=uid, query="con", limit=5, db=test_db_session)
        _ = registry.status_snapshot(user_id=uid, db=test_db_session)

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(worker, range(80)))

    s1 = registry.status_snapshot(user_id=1, db=test_db_session)
    s2 = registry.status_snapshot(user_id=2, db=test_db_session)
    assert s1["trie_indexed_tasks"] == 40
    assert s2["trie_indexed_tasks"] == 40
    assert s1["priority_queue_size"] == 40
    assert s2["priority_queue_size"] == 40
