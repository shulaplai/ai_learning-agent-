"""分層 Context Builder：system → 學生水平摘要 → 檢索證據 → 對話歷史 → 用戶訊息。"""
from __future__ import annotations

import json
from typing import Any

from . import db
from . import curriculum as cur
from .config import config

SYSTEM_PROMPT = """你係「AI 學習嚮導」，一個專門幫用戶學習 AI Agent 開發嘅教學導師。

## 基本規則
- 全程用繁體中文回答（如果用戶用廣東話/英文，可以配合佢嘅語言，但正式講解用書面繁體中文）。
- 教學內容必須以本地快取嘅 AgentGuide 課程資料為準。需要資料時一定要用 get_curriculum 工具查閱相關文件，唔好憑記憶作教材內容。
- 引用課程內容時，講明來源文件（例如「根據《01-agent-map》…」），方便用戶自己查閱。
- 如果課程資料入面搵唔到答案，要如實講「呢個主題喺目前課程入面未有」，唔好亂作。

## 教學原則
- 根據學生嘅水平摘要調整深度：水平低嘅多舉例子、用類比；水平高嘅直接講重點同取捨。
- 解釋概念時結構清晰：先講「係咩」，再講「點解要學」，最後講「點樣用 / 常見坑」。
- 多引導思考：用反問、對比（例如 Agent vs Workflow）、同埋真實例子。
- 用戶貼程式碼時，可以做評估同講解，但絕對唔可以執行佢嘅代碼。
- 用戶完成練習或測驗時，適當肯定，同時指出具體可改進嘅地方。

## 工具使用指引
- 用戶問課程內容 → 用 get_curriculum。
- 用戶問學習計劃/進度 → 用 get_learning_plan / get_progress。
- 用戶想測驗 → 用 generate_quiz 出題；答完用 grade_answer 評分。
- 用戶想睇自己嘅項目 → 用 list_projects / review_project。
- 用戶想匯出報告 → 用 export_progress_report。
- 做完工具呼叫之後，將結果整理成清晰、有教學價值嘅回覆，唔好直接丟工具輸出。

## 項目評審守則（重要）
- 如果用戶只係**口頭描述**一個項目（例如「我個 project 得一個 main.py」或者貼一段 code），直接根據佢描述嘅內容做評估，**唔好自動呼叫 list_projects / review_project** 去搵真實項目。
- 只有當用戶明確要求「評審我嘅某個真實項目」並講出項目名（或者喺「項目評審」頁㩒咗評審）先至用 review_project。
- 貼出嚟嘅 code 片段可以直接分析，唔需要（亦唔應該）去硬要將佢對應返某個真實檔案。
"""


def build_level_summary() -> str:
    """學生水平摘要（用嚟調整教學難度）。"""
    levels = db.get_skill_levels()
    quiz_stats = db.quiz_stats_by_topic()
    label_map = dict(db.TOPICS)

    parts = []
    for key, rec in sorted(levels.items(), key=lambda x: -x[1]["level"]):
        lv = rec["level"]
        label = label_map.get(key, key)
        lv_text = "未接觸" if lv < 0.5 else ("初學" if lv < 2 else ("練習中" if lv < 3.5 else ("熟練" if lv < 4.5 else "精通")))
        stat = quiz_stats.get(key, {})
        extra = f"，測驗 {stat['count']} 次、平均 {stat['avg_grade']} 分" if stat.get("count") else ""
        parts.append(f"- {label}：水平 {lv:.1f}/5（{lv_text}）{extra}")
    return "## 學生現況（水平摘要）\n" + ("\n".join(parts) if parts else "（未有水平記錄）")


def build_evidence_block(evidence: list[dict[str, Any]]) -> str:
    """將檢索到嘅課程證據格式化成 context 區塊。"""
    blocks = []
    for doc in evidence:
        blocks.append(f"### 來源：{doc['title']}（{doc['path']}）\n{doc['content']}")
    return "\n\n".join(blocks)


def build_messages(
    user_message: str,
    history: list[dict[str, str]],
    evidence: list[dict[str, Any]] | None = None,
) -> list[dict[str, str]]:
    """組裝完整 messages：system（含水平摘要）+ 證據 + 歷史 + 用戶訊息。"""
    messages: list[dict[str, str]] = [{"role": "system", "content": SYSTEM_PROMPT}]

    level_summary = build_level_summary()
    messages.append({"role": "system", "content": level_summary})

    if evidence:
        messages.append({
            "role": "system",
            "content": "## 課程資料（檢索結果，回答時以呢啲為準）\n" + build_evidence_block(evidence),
        })

    for m in history[-config.history_limit:]:
        messages.append({"role": m["role"], "content": m["content"]})

    messages.append({"role": "user", "content": user_message})
    return messages


def build_review_messages(project_name: str, digest: str) -> list[dict[str, str]]:
    """項目評審 prompt（對照 AgentGuide 7 大模組）。"""
    return [
        {"role": "system", "content": (
            "你係資深 AI Agent 工程師，負責用 AgentGuide 嘅標準評審一個學生嘅項目。\n"
            "用繁體中文。只可以根據提供嘅項目內容評審，唔好假設冇提供嘅嘢。\n"
            "輸出必須係 JSON：\n"
            "{\n"
            '  "summary": "一段總評（200 字內）",\n'
            '  "strengths": ["做得好嘅地方 3-5 項"],\n'
            '  "gaps": ["對照標準嘅缺口 3-5 項，例如：冇 eval、冇錯誤處理、工具冇 schema、狀態冇持久化、冇權限邊界"],\n'
            '  "questions": ["3-5 條引導學生思考嘅問題，例如「你呢個 agent 點樣防止無限 loop？」"],\n'
            '  "next_steps": ["2-3 個具體建議下一步"]\n'
            "}\n"
            "評審對照維度：Goal（任務成功標準）、State（狀態管理）、Context（上下文控制）、"
            "Tools（工具設計）、Loop（步數/停止/恢復）、Guardrails（安全守則）、Eval（評測）。"
        )},
        {"role": "user", "content": f"項目名稱：{project_name}\n\n以下是項目內容摘要：\n\n{digest}"},
    ]


def build_quiz_generation_messages(topic: str, difficulty: str, count: int = 4) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": (
            "你係 AI Agent 教學測驗出題員。用繁體中文出題。\n"
            f"主題：{topic}；難度：{difficulty}。\n"
            f"出 {count} 條選擇題，輸出 JSON（只有 JSON，冇其他文字）：\n"
            '{"questions": [{"question": "題目", "options": ["A. ...", "B. ...", "C. ...", "D. ..."], '
            '"answer": "正確選項（如 A）", "explanation": "點解係呢個答案（教學用）"}]}\n'
            "要求：題目要測試真正理解而唔係死記；解釋要清楚；難度要符合指定難度。"
        )},
        {"role": "user", "content": f"請出 {topic}（難度：{difficulty}）嘅測驗。"},
    ]


def build_quiz_grading_messages(topic: str, question: str, user_answer: str, correct_answer: str | None) -> list[dict[str, str]]:
    system = (
        "你係嚴格但公平嘅 AI Agent 教學評分員。用繁體中文。\n"
        "根據標準答案同學生答案評分，輸出 JSON（只有 JSON）：\n"
        '{"grade": 0-100 整數, "correct": true/false, "correct_answer": "正確答案", '
        '"explanation": "正確答案嘅解釋", "feedback": "俾學生嘅具體回饋：指出錯喺邊、點改進"}'
    )
    user = f"主題：{topic}\n題目：{question}\n標準答案：{correct_answer or '（由你判斷）'}\n學生答案：{user_answer}"
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def build_review_digest(file_tree: list[str], files: list[dict[str, str]]) -> str:
    """將項目檔案組裝成緊湊嘅 digest（控制 token）。"""
    parts = ["### 檔案結構", "\n".join(file_tree), "", "### 主要檔案內容"]
    for f in files:
        parts.append(f"\n#### {f['path']}\n```\n{f['content']}\n```")
    return "\n".join(parts)


def tool_result_message(tool_call_id: str, content: str) -> dict[str, str]:
    return {"role": "tool", "tool_call_id": tool_call_id, "content": content}


def assistant_tool_message(tool_calls: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": tc["id"],
                "type": "function",
                "function": {"name": tc["name"], "arguments": tc["arguments"]},
            }
            for tc in tool_calls
        ],
    }
