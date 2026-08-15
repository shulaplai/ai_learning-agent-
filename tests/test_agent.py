"""agent.py 測試：用 mock LLM 驗證工具循環、步數上限、錯誤處理（唔需要網絡）。"""
import pytest

from app import agent, db
from app import llm


@pytest.fixture(autouse=True)
def no_api_key_check(monkeypatch):
    monkeypatch.setattr(llm, "require_api_key", lambda: None)


def test_agent_runs_tool_then_answers(monkeypatch):
    # 第一步：呼叫 get_curriculum 工具；之後：直接畀最終答案
    state = {"calls": 0}

    def gen(messages, tools=None, model=None, temperature=0.7):
        state["calls"] += 1
        if state["calls"] == 1:
            return iter([{"type": "tool_calls", "tool_calls": [
                {"id": "c1", "name": "get_curriculum", "arguments": '{"topic": "ReAct"}'}]}])
        return iter([{"type": "token", "content": "ReAct 係 observe → think → act 循環。"}])

    monkeypatch.setattr(llm, "stream_complete", gen)
    result = agent.run_agent("咩係 ReAct？")
    assert "ReAct" in result["reply"]
    assert "get_curriculum" in result["tools_used"]
    assert len(result["trace"]) == 1
    # 對話已入庫
    recent = db.get_recent_messages()
    assert recent[0]["role"] == "user"
    assert recent[-1]["role"] == "assistant"


def _stateful(tool_events: list[dict], final_events: list[dict]):
    """第一次呼叫回傳工具事件，之後回傳最終事件。"""
    state = {"calls": 0}

    def gen(messages, tools=None, model=None, temperature=0.7):
        state["calls"] += 1
        return iter(tool_events if state["calls"] == 1 else final_events)

    return gen


def test_agent_handles_tool_error(monkeypatch):
    monkeypatch.setattr(llm, "stream_complete", _stateful(
        [{"type": "tool_calls", "tool_calls": [
            {"id": "c1", "name": "unknown_tool", "arguments": "{}"}]}],
        [{"type": "token", "content": "我搵唔到呢個工具。"}],
    ))
    result = agent.run_agent("test")
    assert result["error"] is None
    assert "搵唔到" in result["reply"]
    assert result["trace"][0]["tool"] == "unknown_tool"


def test_agent_network_error(monkeypatch):
    def boom(messages, tools=None, model=None, temperature=0.7):
        raise ConnectionError("network down")

    monkeypatch.setattr(llm, "stream_complete", boom)
    result = agent.run_agent("hello")
    assert result["error"]
    assert "network down" in result["error"]


def test_agent_max_steps_respected(monkeypatch):
    # 永遠回傳工具呼叫 → 應該喺步數上限後停止，並有最終訊息
    calls = {"n": 0}

    def always_tool(messages, tools=None, model=None, temperature=0.7):
        calls["n"] += 1
        return iter([{"type": "tool_calls", "tool_calls": [
            {"id": f"c{calls['n']}", "name": "get_learning_plan", "arguments": "{}"}]}])

    monkeypatch.setattr(llm, "stream_complete", always_tool)
    result = agent.run_agent("loop test")
    # 步數上限觸發後，模型會收到「直接總結」嘅 user 訊息，但 mock 依然回工具呼叫 → reply 空
    assert calls["n"] >= 1
    assert result["reply"] != ""  # 兜底訊息


def test_agent_bad_json_arguments(monkeypatch):
    monkeypatch.setattr(llm, "stream_complete", _stateful(
        [{"type": "tool_calls", "tool_calls": [
            {"id": "c1", "name": "get_curriculum", "arguments": "not-json{"}]}],
        [{"type": "token", "content": "完成。"}],
    ))
    result = agent.run_agent("test")
    assert result["error"] is None
    assert "完成" in result["reply"]
