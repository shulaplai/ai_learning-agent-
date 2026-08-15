#!/usr/bin/env python3
"""AI 學習嚮導 — MCP server

將學習嚮導嘅工具暴露做 MCP（Model Context Protocol），任何 MCP client
（例如 DSH 內置嘅 dsh-mcp-client）都可以連接同使用。

用法（直接執行，stdio transport）:
    .venv/bin/python mcp_server.py

DSH 連接配置（~/.dsh/profiles/web/cordis.patch.yml）:
    - id: mcp-learning-tutor
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: learning-tutor
        transport: stdio
        command: <項目路徑>/.venv/bin/python
        args: ['<項目路徑>/mcp_server.py']
        cwd: <項目路徑>
        toolCallTimeoutMs: 180000
"""
from __future__ import annotations

import asyncio

from mcp.server.mcpserver import MCPServer

from app import agent
from app import tools as app_tools

server = MCPServer(
    name="learning-tutor",
    title="AI 學習嚮導",
    description="按 AgentGuide 課程教學嘅 AI Agent 學習導師：概念問答、測驗評分、進度追蹤、項目評審（繁體中文）。",
    version="0.1.0",
)


@server.tool()
def tutor_chat(message: str) -> str:
    """同 AI 學習嚮導對話。佢會按 AgentGuide 課程用繁體中文教學，可以出測驗、睇進度、評審項目。教學對話會記錄入學習歷史。"""
    return agent.run_agent(message, persist=True)["reply"]


@server.tool()
def get_curriculum(topic: str) -> str:
    """查閱本地快取嘅 AgentGuide 課程資料。topic 係主題關鍵字，例如 ReAct、RAG、上下文工程、MCP。"""
    return app_tools.get_curriculum(topic)


@server.tool()
def get_learning_plan() -> str:
    """顯示目前學習計劃（roadmap 各階段狀態）。"""
    return app_tools.get_learning_plan()


@server.tool()
def update_plan_status(module_id: str, status: str) -> str:
    """更新學習計劃某階段狀態。status 只可以係 not_started / in_progress / completed。"""
    return app_tools.update_plan_status(module_id, status)


@server.tool()
def get_progress() -> str:
    """查看學習進度、測驗統計同弱點提示。"""
    return app_tools.get_progress()


@server.tool()
def get_skill_levels() -> str:
    """查看學生各主題嘅水平等級（0-5）。"""
    return app_tools.get_skill_levels()


@server.tool()
def generate_quiz(topic: str, difficulty: str = "") -> str:
    """按主題出測驗題。difficulty 可選：基礎 / 進階 / 挑戰；唔填就按學生水平自動決定。"""
    return app_tools.generate_quiz(topic, difficulty)


@server.tool()
def grade_answer(topic_key: str, question: str, user_answer: str, correct_answer: str = "") -> str:
    """為測驗答案評分（LLM-as-judge），會記錄成績並更新水平。"""
    return app_tools.grade_answer(topic_key, question, user_answer, correct_answer)


@server.tool()
def list_projects() -> str:
    """列出 PROJECTS_DIR 入面嘅用戶項目。"""
    return app_tools.list_projects()


@server.tool()
def review_project(project_name: str) -> str:
    """按 AgentGuide 7 大模組標準評審用戶嘅一個項目（唯讀）。"""
    return app_tools.review_project(project_name)


@server.tool()
def export_progress_report() -> str:
    """匯出 Markdown 進度報告（水平、計劃、測驗、弱點、評審）。"""
    return app_tools.export_progress_report()


@server.tool()
def recommend_next() -> str:
    """建議學習計劃嘅下一步。"""
    return app_tools.recommend_next()


if __name__ == "__main__":
    asyncio.run(server.run_stdio_async())
