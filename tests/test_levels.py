"""levels.py 測試：水平更新、難度建議、弱點偵測。"""
from app import db, levels


def _seed_quiz(topic_key: str, grades: list[float]) -> None:
    for g in grades:
        db.add_quiz_attempt(topic_key, topic_key, "基礎", "q?", "ans", g, "fb")


def test_update_from_quiz_raises_level():
    old = db.get_skill_levels()["rag"]["level"]
    new = levels.update_from_quiz("rag", 90)
    assert new > old
    assert 0 <= new <= 5


def test_update_from_quiz_low_grade():
    db.set_skill_level("rag", 3.0)
    new = levels.update_from_quiz("rag", 30)
    assert new < 3.0


def test_self_assessment_sets_level():
    levels.set_self_assessment("mcp", 4.5)
    assert db.get_skill_levels()["mcp"]["level"] == 4.5


def test_recommended_difficulty():
    levels.set_self_assessment("agent-basics", 1.0)
    assert levels.recommended_difficulty("agent-basics") == "基礎"
    levels.set_self_assessment("agent-basics", 3.0)
    assert levels.recommended_difficulty("agent-basics") == "進階"
    levels.set_self_assessment("agent-basics", 4.5)
    assert levels.recommended_difficulty("agent-basics") == "挑戰"


def test_weak_points_detects_low_avg():
    _seed_quiz("security", [40, 50, 55])
    weak = {w["topic_key"]: w for w in levels.weak_points()}
    assert "security" in weak
    assert weak["security"]["reason"]


def test_weak_points_ignores_few_attempts():
    _seed_quiz("rag", [30])
    assert "rag" not in {w["topic_key"] for w in levels.weak_points()}


def test_weak_points_detects_decline():
    # 早期高分（90,90,90），近期暴跌（30,20）→ 最近平均 < 整體平均 - 15，算退步
    _seed_quiz("memory", [90, 90, 90, 30, 20])
    weak = {w["topic_key"]: w for w in levels.weak_points()}
    assert "memory" in weak
    assert "退步" in weak["memory"]["reason"]


def test_weak_points_not_decline_when_stable():
    _seed_quiz("memory", [85, 80, 40])  # 平均同最近平均一樣 → 唔算退步
    weak = {w["topic_key"]: w for w in levels.weak_points()}
    assert "memory" not in weak


def test_level_label():
    assert levels.level_label(0.1) == "未接觸"
    assert levels.level_label(1.5) == "初學"
    assert levels.level_label(3.0) == "練習中"
    assert levels.level_label(4.0) == "熟練"
    assert levels.level_label(4.8) == "精通"
