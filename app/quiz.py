"""測驗模組：出題（難度自適應）同 LLM-as-judge 評分，全部記錄入庫。"""
from __future__ import annotations

import json
from typing import Any, Optional

from . import context, db, levels, llm

DIFFICULTIES = ("基礎", "進階", "挑戰")


def generate_quiz(topic: str, difficulty: Optional[str] = None, count: int = 4) -> dict[str, Any]:
    """生成測驗題目。難度冇指定時按該主題水平自動決定。"""
    llm.require_api_key()
    difficulty = difficulty or levels.recommended_difficulty(topic)
    if difficulty not in DIFFICULTIES:
        raise ValueError(f"無效難度: {difficulty}，可用: {', '.join(DIFFICULTIES)}")

    messages = context.build_quiz_generation_messages(topic, difficulty, count)
    data = llm.complete_json(messages, temperature=0.8)

    questions = data.get("questions", []) if isinstance(data, dict) else []
    if not isinstance(questions, list) or not questions:
        raise ValueError("出題失敗：模型冇回傳有效題目")

    return {
        "topic": topic,
        "difficulty": difficulty,
        "questions": questions,
    }


def grade_answer(
    topic_key: str,
    topic: str,
    difficulty: str,
    question: str,
    user_answer: str,
    correct_answer: Optional[str] = None,
) -> dict[str, Any]:
    """評分一條答案，記錄入 quiz_attempts 並更新水平。"""
    llm.require_api_key()
    messages = context.build_quiz_grading_messages(topic, question, user_answer, correct_answer)
    data = llm.complete_json(messages, model=llm.config.deepseek_judge_model, temperature=0.2)

    grade = float(data.get("grade", 0))
    grade = max(0.0, min(100.0, grade))
    result = {
        "grade": round(grade, 1),
        "correct": bool(data.get("correct", grade >= 60)),
        "correct_answer": data.get("correct_answer", correct_answer or ""),
        "explanation": data.get("explanation", ""),
        "feedback": data.get("feedback", ""),
    }

    db.add_quiz_attempt(topic_key, topic, difficulty, question, user_answer, grade, result["feedback"])
    new_level = levels.update_from_quiz(topic_key, grade)
    result["new_level"] = new_level
    result["topic_key"] = topic_key
    return result


def quiz_history(limit: int = 50) -> list[dict[str, Any]]:
    return db.get_quiz_attempts(limit)
