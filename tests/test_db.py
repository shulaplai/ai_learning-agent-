"""db.py 測試：schema、CRUD、水平歷史、弱點統計。"""
from app import db, levels


def test_plan_seeded():
    plan = db.get_plan()
    assert len(plan) == 9  # Stage 0-8
    assert all(p["status"] == "not_started" for p in plan)


def test_set_plan_status():
    db.set_plan_status("stage-0", "in_progress")
    db.set_plan_status("stage-0", "completed")
    plan = {p["module_id"]: p for p in db.get_plan()}
    assert plan["stage-0"]["status"] == "completed"
    assert plan["stage-0"]["completed_at"]


def test_quiz_attempts_and_stats():
    for grade in (50, 70, 90):
        db.add_quiz_attempt("rag", "RAG", "基礎", "q?", "ans", grade, "fb")
    stats = db.quiz_stats_by_topic()
    assert stats["rag"]["count"] == 3
    assert stats["rag"]["avg_grade"] == 70.0
    history = db.get_quiz_attempts()
    assert len(history) == 3
    assert history[0]["grade"] == 90.0  # 最新喺前


def test_skill_level_history():
    db.set_skill_level("agent-loop", 2.0)
    db.set_skill_level("agent-loop", 3.0)
    hist = db.get_level_history("agent-loop")
    assert [h["level"] for h in hist] == [2.0, 3.0]
    levels_now = db.get_skill_levels()
    assert levels_now["agent-loop"]["level"] == 3.0


def test_messages_roundtrip_and_limit():
    for i in range(30):
        db.append_message("user" if i % 2 == 0 else "assistant", f"msg {i}")
    recent = db.get_recent_messages(limit=10)
    assert len(recent) == 10
    assert recent[-1]["content"] == "msg 29"


def test_progress_touch():
    db.touch_progress("rag", status="learning", best_score=80)
    db.touch_progress("rag", best_score=60)
    prog = {p["topic_key"]: p for p in db.get_progress()}
    assert prog["rag"]["attempts"] == 2
    assert prog["rag"]["best_score"] == 80.0  # 保留最高分


def test_reviews_roundtrip():
    db.add_review("my-agent", "# 評審", ["好"], ["冇 eval"])
    rows = db.get_reviews()
    assert rows[0]["project_name"] == "my-agent"
    assert rows[0]["strengths"] == ["好"]
    assert rows[0]["gaps"] == ["冇 eval"]
