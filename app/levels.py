"""水平等級估算：綜合測驗成績、項目完成度、用戶自評，並寫入長期歷史。"""
from __future__ import annotations

from typing import Any

from . import db

LABEL_MAP = dict(db.TOPICS)

# 測驗成績 → 水平（0-100 分 → 0-5 級）
_QUIZ_TO_LEVEL = 20.0  # 100 分 = 5 級


def _clamp(level: float) -> float:
    return round(max(0.0, min(5.0, level)), 1)


def update_from_quiz(topic_key: str, grade: float) -> float:
    """測驗後更新水平：新水平 = 0.5 * 舊水平 + 0.5 * 成績貢獻。

    成績高（>=85）時額外加 0.3 鼓勵；成績低（<50）時額外減 0.2 反映未掌握。
    """
    current = db.get_skill_levels().get(topic_key, {}).get("level", 0.0)
    contribution = grade / _QUIZ_TO_LEVEL
    if grade >= 85:
        contribution += 0.3
    elif grade < 50:
        contribution -= 0.2
    new_level = _clamp(0.5 * current + 0.5 * contribution)
    db.set_skill_level(topic_key, new_level)
    db.touch_progress(topic_key, best_score=grade)
    return new_level


def update_from_project(topic_key: str, weight: float = 0.5) -> float:
    """完成一個相關實戰項目里程碑後小幅提升水平。"""
    current = db.get_skill_levels().get(topic_key, {}).get("level", 0.0)
    new_level = _clamp(current + weight)
    db.set_skill_level(topic_key, new_level, confidence=min(1.0, current + 0.2))
    return new_level


def set_self_assessment(topic_key: str, level: float) -> float:
    """用戶自評：直接設定水平（信心 1.0）。"""
    level = _clamp(level)
    db.set_skill_level(topic_key, level, confidence=1.0)
    return level


def level_label(level: float) -> str:
    if level < 0.5:
        return "未接觸"
    if level < 2:
        return "初學"
    if level < 3.5:
        return "練習中"
    if level < 4.5:
        return "熟練"
    return "精通"


def recommended_difficulty(topic_key: str) -> str:
    """按該主題目前水平建議出題難度。"""
    level = db.get_skill_levels().get(topic_key, {}).get("level", 0.0)
    if level < 2:
        return "基礎"
    if level < 4:
        return "進階"
    return "挑戰"


def weak_points() -> list[dict[str, Any]]:
    """偵測弱點：測驗 ≥2 次但平均 <60 分；或者最近平均明顯退步（>15 分）。"""
    stats = db.quiz_stats_by_topic()
    out: list[dict[str, Any]] = []
    for key, s in stats.items():
        if s["count"] < 2:
            continue
        reason = None
        if s["avg_grade"] < 60:
            reason = f"平均 {s['avg_grade']} 分（偏低）"
        elif s["recent_avg"] is not None and s["recent_avg"] < s["avg_grade"] - 15:
            reason = f"最近平均 {s['recent_avg']} 分，比整體 {s['avg_grade']} 分退步"
        if reason:
            out.append({
                "topic_key": key,
                "topic": LABEL_MAP.get(key, key),
                "avg_grade": s["avg_grade"],
                "recent_avg": s["recent_avg"],
                "count": s["count"],
                "reason": reason,
            })
    return sorted(out, key=lambda x: x["avg_grade"])


def summary_text() -> str:
    """供工具回傳用嘅簡短水平摘要文字。"""
    levels = db.get_skill_levels()
    lines = []
    for key, rec in sorted(levels.items(), key=lambda x: -x[1]["level"]):
        if rec["level"] > 0:
            lines.append(f"- {LABEL_MAP.get(key, key)}：{rec['level']}/5（{level_label(rec['level'])}）")
    return "\n".join(lines) if lines else "（未有水平記錄，由測驗或自評開始建立）"
