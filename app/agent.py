"""教學 Agent Loop：observe → think → act → observe，串流輸出，步數上限。"""
from __future__ import annotations

import json
from typing import Any, Iterator

from . import context, curriculum as cur, db, llm, tools
from .config import config

MAX_STEPS = 6


def _tool_summary(name: str, result: str) -> str:
    """工具結果摘要（避免 trace 太大）。"""
    one_line = " ".join(result.split())
    return one_line[:200] + ("…" if len(one_line) > 200 else "")


def stream_agent(user_message: str, persist: bool = True) -> Iterator[dict[str, Any]]:
    """執行 agent loop，串流 yield 事件：

    {"type": "status", "message": ...}
    {"type": "tool", "name": ..., "summary": ...}
    {"type": "token", "content": ...}
    {"type": "done", "content": ..., "trace": [...]}
    {"type": "error", "message": ...}

    persist=False 時唔會寫入對話歷史（用於 eval / 測試）。
    """
    try:
        llm.require_api_key()
    except RuntimeError as exc:
        yield {"type": "error", "message": str(exc)}
        return

    # 預先檢索相關課程證據（輔助），模型仲可以用 get_curriculum 深挖
    evidence = cur.build_evidence(user_message, top_k=2)
    history = db.get_recent_messages()
    messages = context.build_messages(user_message, history, evidence)
    tool_defs = tools.tool_definitions()

    trace: list[dict[str, Any]] = []
    content_parts: list[str] = []
    yield {"type": "status", "message": "正在理解你嘅問題…"}

    try:
        for step in range(1, config.agent_max_steps + 1):
            tool_calls: list[dict[str, Any]] = []
            for event in llm.stream_complete(messages, tools=tool_defs):
                if event["type"] == "token":
                    content_parts.append(event["content"])
                    yield {"type": "token", "content": event["content"]}
                elif event["type"] == "tool_calls":
                    tool_calls = event["tool_calls"]

            if not tool_calls:
                break  # 冇工具呼叫 = 最終答案（已經串流完）

            # 執行工具
            results: list[dict[str, Any]] = []
            for tc in tool_calls:
                try:
                    args = json.loads(tc["arguments"] or "{}")
                    if not isinstance(args, dict):
                        args = {}
                except json.JSONDecodeError:
                    args = {}
                result = tools.execute_tool(tc["name"], tc["arguments"])
                results.append({"tool_call_id": tc["id"], "result": result})
                summary = _tool_summary(tc["name"], result)
                trace.append({"step": step, "tool": tc["name"], "summary": summary})
                yield {"type": "tool", "name": tc["name"], "summary": summary}

            messages.append(context.assistant_tool_message(tool_calls))
            for r in results:
                messages.append(context.tool_result_message(r["tool_call_id"], r["result"]))

            if step == config.agent_max_steps:
                # 步數上限：要求模型直接總結
                messages.append({"role": "user", "content": "（已達步數上限，請直接根據現有資料總結回答，唔好再呼叫工具。）"})

        reply = "".join(content_parts).strip()
        if not reply:
            reply = "抱歉，我暫時未能整理到完整答案，可以再問一次或者換個講法？"
        if persist:
            db.append_message("user", user_message)
            db.append_message("assistant", reply)
        yield {"type": "done", "content": reply, "trace": trace}
    except RuntimeError as exc:
        # API key 缺失
        yield {"type": "error", "message": str(exc)}
    except Exception as exc:  # noqa: BLE001 — 網絡錯誤等，回傳可讀錯誤
        yield {"type": "error", "message": f"呼叫 AI 服務時出錯：{exc}"}


def run_agent(user_message: str, persist: bool = True) -> dict[str, Any]:
    """非串流版本：收齊 stream_agent 嘅事件，回傳 {reply, trace, tools_used, error}。"""
    reply_parts: list[str] = []
    trace: list[dict[str, Any]] = []
    tools_used: list[str] = []
    error: str | None = None
    for event in stream_agent(user_message, persist=persist):
        t = event["type"]
        if t == "token":
            reply_parts.append(event["content"])
        elif t == "tool":
            tools_used.append(event["name"])
        elif t == "done":
            reply_parts = [event["content"]]
            trace = event["trace"]
        elif t == "error":
            error = event["message"]
    return {
        "reply": "".join(reply_parts).strip() or (error or ""),
        "trace": trace,
        "tools_used": tools_used,
        "error": error,
    }
