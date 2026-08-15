"""DeepSeek LLM 客戶端（OpenAI 兼容接口）：串流 + function calling + JSON 模式。"""
from __future__ import annotations

import json
import re
from typing import Any, Iterator, Optional

from openai import OpenAI

from .config import config

_client: Optional[OpenAI] = None


def get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(api_key=config.deepseek_api_key, base_url=config.deepseek_base_url)
    return _client


# ===== 工具呼叫結構 =====

def _normalize_tool_calls(tool_calls: Any) -> list[dict[str, Any]]:
    """將 openai SDK 嘅 tool_calls 物件轉成純 dict（串流同非串流都適用）。"""
    out = []
    for tc in tool_calls or []:
        fn = tc.function
        out.append({
            "id": tc.id,
            "name": fn.name,
            "arguments": fn.arguments or "",
        })
    return out


# ===== 串流完成（agent loop 核心） =====

def stream_complete(
    messages: list[dict[str, str]],
    tools: Optional[list[dict[str, Any]]] = None,
    model: Optional[str] = None,
    temperature: float = 0.7,
) -> Iterator[dict[str, Any]]:
    """串流一次 LLM 呼叫。

    yield 事件:
      {"type": "token", "content": str}        — 文字增量
      {"type": "tool_calls", "tool_calls": [...]} — 串流結束時如果有工具呼叫
    """
    client = get_client()
    kwargs: dict[str, Any] = {
        "model": model or config.deepseek_model,
        "messages": messages,
        "temperature": temperature,
        "stream": True,
    }
    if tools:
        kwargs["tools"] = tools

    stream = client.chat.completions.create(**kwargs)
    content_parts: list[str] = []
    tool_deltas: dict[int, dict[str, str]] = {}
    for chunk in stream:
        if not chunk.choices:
            continue
        delta = chunk.choices[0].delta
        if delta is None:
            continue
        if delta.content:
            content_parts.append(delta.content)
            yield {"type": "token", "content": delta.content}
        if delta.tool_calls:
            for tc in delta.tool_calls:
                idx = tc.index
                entry = tool_deltas.setdefault(idx, {"id": "", "name": "", "arguments": ""})
                if tc.id:
                    entry["id"] = tc.id
                if tc.function and tc.function.name:
                    entry["name"] += tc.function.name
                if tc.function and tc.function.arguments:
                    entry["arguments"] += tc.function.arguments

    if tool_deltas:
        tool_calls = []
        for entry in tool_deltas.values():
            tool_calls.append({
                "id": entry["id"] or f"call_{len(tool_calls)}",
                "name": entry["name"],
                "arguments": entry["arguments"],
            })
        yield {"type": "tool_calls", "tool_calls": tool_calls}


# ===== 非串流完成（測試 / eval / 無需串流場景） =====

def complete(
    messages: list[dict[str, str]],
    tools: Optional[list[dict[str, Any]]] = None,
    model: Optional[str] = None,
    temperature: float = 0.7,
) -> dict[str, Any]:
    """非串流呼叫，回傳 {content, tool_calls}。"""
    client = get_client()
    kwargs: dict[str, Any] = {
        "model": model or config.deepseek_model,
        "messages": messages,
        "temperature": temperature,
    }
    if tools:
        kwargs["tools"] = tools
    resp = client.chat.completions.create(**kwargs)
    msg = resp.choices[0].message
    return {
        "content": msg.content or "",
        "tool_calls": _normalize_tool_calls(msg.tool_calls),
    }


# ===== JSON 模式（出題 / 評分 / 評審） =====

def _extract_json(text: str) -> Any:
    text = text.strip()
    # 去掉 markdown code fence
    fence = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    # 嘗試由第一個 { 或 [ 開始解析
    for start_ch in ("{", "["):
        idx = text.find(start_ch)
        if idx >= 0:
            try:
                return json.loads(text[idx:])
            except json.JSONDecodeError:
                continue
    raise ValueError("回應中冇有效 JSON")


def complete_json(
    messages: list[dict[str, str]],
    model: Optional[str] = None,
    temperature: float = 0.2,
    retries: int = 1,
) -> Any:
    """要求模型回傳 JSON 並解析；解析失敗可重試一次。"""
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            resp = complete(messages, model=model, temperature=temperature)
            return _extract_json(resp["content"])
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if attempt < retries:
                messages = messages + [{"role": "user", "content": "上次輸出唔係有效 JSON，請重新只輸出 JSON。"}]
    raise last_exc or ValueError("JSON 解析失敗")


def require_api_key() -> None:
    """無 API key 時拋出清晰錯誤。"""
    if not config.has_api_key:
        raise RuntimeError(
            "未設定 DEEPSEEK_API_KEY。請複製 .env.example 做 .env 並填入你的 DeepSeek API key。"
        )
