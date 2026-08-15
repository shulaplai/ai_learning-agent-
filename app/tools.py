"""工具註冊表：agent loop 可以呼叫嘅所有工具（名稱、描述、schema、handler）。"""
from __future__ import annotations

import json
from typing import Any, Callable

from . import curriculum as cur
from . import db, levels, quiz, report, reviewer

# ===== 工具 handlers（全部回傳字串，方便模型閱讀） =====


def _fmt_evidence(evidence: list[dict[str, Any]]) -> str:
    if not evidence:
        return "課程入面搵唔到相關文件，請如實告知用戶。"
    lines = [f"搵到 {len(evidence)} 份相關文件："]
    for doc in evidence:
        lines.append(f"\n【{doc['title']}】（{doc['path']}）\n{doc['content'][:800]}")
    return "\n".join(lines)


def get_curriculum(topic: str) -> str:
    evidence = cur.build_evidence(topic, top_k=3)
    return _fmt_evidence(evidence)


def get_learning_plan() -> str:
    lines = ["目前學習計劃："]
    for p in db.get_plan():
        mark = {"not_started": "⬜", "in_progress": "🟦", "completed": "✅"}.get(p["status"], "⬜")
        lines.append(f"{mark} {p['title']}")
    return "\n".join(lines)


def update_plan_status(module_id: str, status: str) -> str:
    try:
        db.set_plan_status(module_id, status)
        return f"已更新「{module_id}」狀態為 {status}"
    except AssertionError as exc:
        return str(exc)


def get_progress() -> str:
    stats = db.quiz_stats_by_topic()
    weak = levels.weak_points()
    lines = ["## 學習進度"]
    lines.append("\n".join(f"- {LABEL_MAP.get(p['topic_key'], p['topic_key'])}：{p['status']}"
                           for p in db.get_progress()))
    if stats:
        lines.append("\n## 測驗統計")
        for key, s in sorted(stats.items(), key=lambda x: -x[1]["count"]):
            lines.append(f"- {LABEL_MAP.get(key, key)}：{s['count']} 次，平均 {s['avg_grade']} 分")
    if weak:
        lines.append("\n## 弱點提示")
        for w in weak:
            lines.append(f"- {w['topic']}：{w['reason']}")
    return "\n".join(lines)


def get_skill_levels() -> str:
    return levels.summary_text()


def set_self_assessment(topic_key: str, level: float) -> str:
    new = levels.set_self_assessment(topic_key, float(level))
    return f"已記錄你對「{topic_key}」嘅自評：水平 {new}/5。之後會綜合測驗成績持續調整。"


def generate_quiz(topic: str, difficulty: str = "") -> str:
    diff = difficulty or None
    try:
        data = quiz.generate_quiz(topic, diff)
    except Exception as exc:  # noqa: BLE001
        return f"出題失敗：{exc}"
    lines = [f"主題：{data['topic']}（難度：{data['difficulty']}）\n"]
    for i, q in enumerate(data["questions"], 1):
        lines.append(f"{i}. {q['question']}")
        for opt in q.get("options", []):
            lines.append(f"   {opt}")
        lines.append("")
    lines.append("請揀答案（例如「1A」），答完我會幫你評分。")
    return "\n".join(lines)


def grade_answer(topic_key: str, question: str, user_answer: str, correct_answer: str = "") -> str:
    try:
        result = quiz.grade_answer(
            topic_key=topic_key,
            topic=LABEL_MAP.get(topic_key, topic_key),
            difficulty=levels.recommended_difficulty(topic_key),
            question=question,
            user_answer=user_answer,
            correct_answer=correct_answer or None,
        )
    except Exception as exc:  # noqa: BLE001
        return f"評分失敗：{exc}"
    correct = "✅ 正確" if result["correct"] else "❌ 錯誤"
    return (
        f"評分：{result['grade']} 分（{correct}）\n"
        f"正確答案：{result['correct_answer']}\n"
        f"解釋：{result['explanation']}\n"
        f"回饋：{result['feedback']}\n"
        f"你喺「{topic_key}」嘅水平更新為 {result['new_level']}/5。"
    )


PROJECT_GUIDE_MAP = {
    "7days": "00-getting-started/02-first-7-days.md",
    "paper-agent": "projects/01-paper-agent/README.md",
    "travel-agent": "projects/02-travel-agent/README.md",
    "web-agent": "projects/03-web-agent/README.md",
    "end-to-end": "projects/04-end-to-end-projects/README.md",
    "workflows": "projects/05-agent-workflows/README.md",
    "collections": "projects/06-project-collections/README.md",
}


def get_project_guide(project_key: str) -> str:
    rel = PROJECT_GUIDE_MAP.get(project_key.strip().lower())
    if not rel:
        return f"未知項目 key：{project_key}。可用：{', '.join(PROJECT_GUIDE_MAP)}"
    try:
        doc = cur.get_document(rel, max_chars=4000)
    except (FileNotFoundError, ValueError) as exc:
        return f"讀取失敗：{exc}（可能未同步課程，請執行 scripts/sync_curriculum.py）"
    return f"【{doc['title']}】（{doc['path']}）\n{doc['content']}"


def list_projects() -> str:
    try:
        projects = reviewer.list_projects()
    except ValueError as exc:
        return str(exc)
    if not projects:
        return "PROJECTS_DIR 入面未搵到任何項目。"
    lines = ["你嘅項目："]
    for p in projects:
        lines.append(f"- {p['name']}{'（有 README）' if p['has_readme'] else ''}")
    lines.append("\n想我評審邊個？話我知項目名（例如「review_project: 項目名」或直接講）。")
    return "\n".join(lines)


def review_project(project_name: str) -> str:
    try:
        report_data = reviewer.review_project(project_name)
    except (ValueError, Exception) as exc:  # noqa: BLE001
        return f"評審失敗：{exc}"
    return report_data["report_text"]


def export_progress_report() -> str:
    data = report.export_progress_report()
    return f"進度報告已儲存：{data['path']}\n\n{data['content'][:1500]}"


def recommend_next() -> str:
    plan = db.get_plan()
    for p in plan:
        if p["status"] == "not_started":
            return f"建議下一步：{p['title']}。要唔要我而家開始教你？"
    return "學習計劃已全部完成！可以考慮：實戰項目、面試準備，或者重測弱點主題。"


LABEL_MAP = dict(db.TOPICS)

# ===== 工具定義（OpenAI function calling 格式） =====

_TOOL_DEFS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_curriculum",
            "description": "查閱本地 AgentGuide 課程資料（教學內容必須以呢啲為準）",
            "parameters": {"type": "object", "properties": {"topic": {"type": "string", "description": "主題關鍵字，例如 ReAct、RAG、上下文工程、MCP"}}, "required": ["topic"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_learning_plan",
            "description": "顯示目前學習計劃（roadmap 各階段狀態）",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_plan_status",
            "description": "更新學習計劃某階段狀態（not_started / in_progress / completed）",
            "parameters": {"type": "object", "properties": {
                "module_id": {"type": "string", "description": "階段 id，例如 stage-1"},
                "status": {"type": "string", "enum": ["not_started", "in_progress", "completed"]},
            }, "required": ["module_id", "status"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_progress",
            "description": "查看學習進度、測驗統計同弱點提示",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_skill_levels",
            "description": "查看學生各主題嘅水平等級",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_self_assessment",
            "description": "記錄學生對某主題嘅自評水平（0-5）",
            "parameters": {"type": "object", "properties": {
                "topic_key": {"type": "string", "description": "主題 key，例如 agent-loop、rag、evaluation"},
                "level": {"type": "number", "description": "0-5 嘅水平"},
            }, "required": ["topic_key", "level"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "generate_quiz",
            "description": "按主題出測驗（難度可選：基礎/進階/挑戰，唔填就按學生水平自動決定）",
            "parameters": {"type": "object", "properties": {
                "topic": {"type": "string"},
                "difficulty": {"type": "string", "enum": ["基礎", "進階", "挑戰"]},
            }, "required": ["topic"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "grade_answer",
            "description": "為學生嘅測驗答案評分（LLM-as-judge），並記錄同更新水平",
            "parameters": {"type": "object", "properties": {
                "topic_key": {"type": "string", "description": "主題 key"},
                "question": {"type": "string"},
                "user_answer": {"type": "string"},
                "correct_answer": {"type": "string", "description": "可選，標準答案"},
            }, "required": ["topic_key", "question", "user_answer"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_project_guide",
            "description": "攞實戰項目指引（7days / paper-agent / travel-agent / web-agent / end-to-end / workflows / collections）",
            "parameters": {"type": "object", "properties": {"project_key": {"type": "string"}}, "required": ["project_key"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_projects",
            "description": "列出 PROJECTS_DIR 入面嘅用戶項目",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "review_project",
            "description": "評審用戶嘅一個項目（按 AgentGuide 7 大模組標準）",
            "parameters": {"type": "object", "properties": {"project_name": {"type": "string"}}, "required": ["project_name"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "export_progress_report",
            "description": "匯出 Markdown 進度報告（水平、計劃、測驗、弱點、評審）",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "recommend_next",
            "description": "建議學習計劃嘅下一步",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]

# name → handler
_HANDLERS: dict[str, Callable[..., str]] = {
    "get_curriculum": get_curriculum,
    "get_learning_plan": get_learning_plan,
    "update_plan_status": update_plan_status,
    "get_progress": get_progress,
    "get_skill_levels": get_skill_levels,
    "set_self_assessment": set_self_assessment,
    "generate_quiz": generate_quiz,
    "grade_answer": grade_answer,
    "get_project_guide": get_project_guide,
    "list_projects": list_projects,
    "review_project": review_project,
    "export_progress_report": export_progress_report,
    "recommend_next": recommend_next,
}


def tool_definitions() -> list[dict[str, Any]]:
    return _TOOL_DEFS


def execute_tool(name: str, arguments: str) -> str:
    """執行一個工具呼叫；任何錯誤都回傳可讀字串（唔會令 agent loop 崩潰）。"""
    handler = _HANDLERS.get(name)
    if handler is None:
        return f"未知工具：{name}"
    try:
        kwargs = json.loads(arguments) if arguments.strip() else {}
        if not isinstance(kwargs, dict):
            return f"工具參數格式錯誤：{arguments[:200]}"
        return str(handler(**kwargs))
    except TypeError as exc:
        return f"工具參數錯誤：{exc}"
    except Exception as exc:  # noqa: BLE001
        return f"工具執行失敗（{name}）：{exc}"
