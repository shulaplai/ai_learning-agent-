"""SQLite 資料層：長期記錄水平、測驗、進度、對話歷史、項目評審。"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

from .config import config

# ===== 主題分類（對應 AgentGuide 課程） =====
TOPICS: list[tuple[str, str]] = [
    ("agent-basics", "基礎概念：Chatbot / Workflow / Agent / Multi-Agent"),
    ("agent-loop", "Agent Loop（ReAct、observe→think→act）"),
    ("tools-design", "工具設計"),
    ("context-engineering", "上下文工程"),
    ("rag", "RAG 檢索增強生成"),
    ("evaluation", "評測與評估"),
    ("multi-agent", "多智能體與框架"),
    ("security", "安全與守則（Guardrails）"),
    ("mcp", "MCP / Skills 協定"),
    ("memory", "Agent 記憶"),
    ("finetuning", "微調與後訓練"),
    ("deployment", "部署與項目包裝"),
]

# ===== 學習計劃 seed（對應 2026 求職路線 Stage 0-8） =====
PLAN_SEED: list[tuple[str, str, str, int]] = [
    ("stage-0", "Stage 0：理解 Agent 係咩（Agent/Workflow 邊界）", "基礎", 0),
    ("stage-1", "Stage 1：寫出最小 Agent Loop", "基礎", 1),
    ("stage-2", "Stage 2：工具設計", "基礎", 2),
    ("stage-3", "Stage 3：上下文工程", "基礎", 3),
    ("stage-4", "Stage 4：評測集與評估", "進階", 4),
    ("stage-5", "Stage 5：RAG 與記憶", "進階", 5),
    ("stage-6", "Stage 6：多智能體與框架", "進階", 6),
    ("stage-7", "Stage 7：安全、守則與部署", "進階", 7),
    ("stage-8", "Stage 8：實戰項目（完成一個可交付 Agent）", "實戰", 8),
]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS plan (
    module_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    stage TEXT NOT NULL,
    order_index INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'not_started',
    started_at TEXT,
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS progress (
    topic_key TEXT PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'not_started',
    best_score REAL,
    attempts INTEGER NOT NULL DEFAULT 0,
    last_activity_at TEXT
);

CREATE TABLE IF NOT EXISTS quiz_attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic_key TEXT NOT NULL,
    topic TEXT NOT NULL,
    difficulty TEXT NOT NULL,
    question TEXT NOT NULL,
    user_answer TEXT NOT NULL,
    grade REAL NOT NULL,
    feedback TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS skill_levels (
    topic_key TEXT PRIMARY KEY,
    level REAL NOT NULL DEFAULT 0,
    confidence REAL NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS level_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic_key TEXT NOT NULL,
    level REAL NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS project_reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_name TEXT NOT NULL,
    reviewed_at TEXT NOT NULL,
    report_text TEXT NOT NULL,
    strengths_json TEXT,
    gaps_json TEXT
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """每次操作開一個新連線（簡單、安全，適合本機單用戶）。"""
    config.db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(config.db_path))
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    """建立所有表；首次執行時 seed 學習計劃同主題進度。"""
    with connect() as conn:
        conn.executescript(_SCHEMA)
        # seed plan
        row = conn.execute("SELECT COUNT(*) AS n FROM plan").fetchone()
        if row["n"] == 0:
            conn.executemany(
                "INSERT INTO plan (module_id, title, stage, order_index) VALUES (?, ?, ?, ?)",
                PLAN_SEED,
            )
        # seed progress
        row = conn.execute("SELECT COUNT(*) AS n FROM progress").fetchone()
        if row["n"] == 0:
            conn.executemany(
                "INSERT INTO progress (topic_key, status) VALUES (?, 'not_started')",
                [(k,) for k, _ in TOPICS],
            )
    for topic_key, _ in TOPICS:
        conn2 = sqlite3.connect(str(config.db_path))
        try:
            conn2.execute(
                "INSERT OR IGNORE INTO skill_levels (topic_key, level, confidence, updated_at) VALUES (?, 0, 0, ?)",
                (topic_key, _now()),
            )
            conn2.commit()
        finally:
            conn2.close()


# ===== 學習計劃 =====

def get_plan() -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM plan ORDER BY order_index").fetchall()
        return [dict(r) for r in rows]


def set_plan_status(module_id: str, status: str) -> None:
    assert status in {"not_started", "in_progress", "completed"}, f"無效狀態: {status}"
    with connect() as conn:
        conn.execute(
            "UPDATE plan SET status=?, started_at=COALESCE(started_at, ?), "
            "completed_at=CASE WHEN ?='completed' THEN ? ELSE completed_at END WHERE module_id=?",
            (status, _now(), status, _now(), module_id),
        )


# ===== 主題進度 =====

def get_progress() -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM progress ORDER BY topic_key").fetchall()
        return [dict(r) for r in rows]


def touch_progress(topic_key: str, status: Optional[str] = None, best_score: Optional[float] = None) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO progress (topic_key, status, best_score, attempts, last_activity_at) "
            "VALUES (?, ?, ?, 0, ?) "
            "ON CONFLICT(topic_key) DO UPDATE SET "
            "last_activity_at=excluded.last_activity_at, "
            "status=COALESCE(?, progress.status), "
            "best_score=MAX(COALESCE(progress.best_score, 0), COALESCE(excluded.best_score, 0)), "
            "attempts=progress.attempts + 1",
            (topic_key, status or "learning", best_score, _now(), status),
        )


# ===== 測驗記錄（長期累積） =====

def add_quiz_attempt(topic_key: str, topic: str, difficulty: str, question: str,
                     user_answer: str, grade: float, feedback: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO quiz_attempts (topic_key, topic, difficulty, question, user_answer, grade, feedback, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (topic_key, topic, difficulty, question, user_answer, grade, feedback, _now()),
        )


def get_quiz_attempts(limit: int = 50) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM quiz_attempts ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


def quiz_stats_by_topic() -> dict[str, dict[str, Any]]:
    """每個主題嘅測驗統計：次數、平均分、最近平均分（用嚟偵測退步）。"""
    with connect() as conn:
        rows = conn.execute(
            "SELECT topic_key, COUNT(*) AS n, AVG(grade) AS avg_grade, "
            "MIN(grade) AS min_grade FROM quiz_attempts GROUP BY topic_key"
        ).fetchall()
        recent = conn.execute(
            "SELECT topic_key, AVG(grade) AS recent_avg FROM ("
            "SELECT topic_key, grade, ROW_NUMBER() OVER (PARTITION BY topic_key ORDER BY id DESC) AS rn "
            "FROM quiz_attempts) WHERE rn <= 3 GROUP BY topic_key"
        ).fetchall()
    stats: dict[str, dict[str, Any]] = {}
    for r in rows:
        stats[r["topic_key"]] = {
            "count": r["n"],
            "avg_grade": round(r["avg_grade"] or 0, 1),
            "min_grade": round(r["min_grade"] or 0, 1),
            "recent_avg": None,
        }
    for r in recent:
        if r["topic_key"] in stats:
            stats[r["topic_key"]]["recent_avg"] = round(r["recent_avg"] or 0, 1)
    return stats


# ===== 水平等級 =====

def get_skill_levels() -> dict[str, dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM skill_levels ORDER BY topic_key").fetchall()
        return {r["topic_key"]: dict(r) for r in rows}


def set_skill_level(topic_key: str, level: float, confidence: float = 1.0) -> None:
    """更新水平並寫入歷史（長期趨勢）。"""
    level = round(max(0.0, min(5.0, level)), 1)
    with connect() as conn:
        conn.execute(
            "INSERT INTO skill_levels (topic_key, level, confidence, updated_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(topic_key) DO UPDATE SET level=excluded.level, "
            "confidence=excluded.confidence, updated_at=excluded.updated_at",
            (topic_key, level, confidence, _now()),
        )
        conn.execute(
            "INSERT INTO level_history (topic_key, level, updated_at) VALUES (?, ?, ?)",
            (topic_key, level, _now()),
        )


def get_level_history(topic_key: str) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM level_history WHERE topic_key=? ORDER BY id", (topic_key,)
        ).fetchall()
        return [dict(r) for r in rows]


# ===== 項目評審記錄 =====

def add_review(project_name: str, report_text: str, strengths: list[str], gaps: list[str]) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO project_reviews (project_name, reviewed_at, report_text, strengths_json, gaps_json) "
            "VALUES (?, ?, ?, ?, ?)",
            (project_name, _now(), report_text, json.dumps(strengths, ensure_ascii=False),
             json.dumps(gaps, ensure_ascii=False)),
        )


def get_reviews(limit: int = 20) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM project_reviews ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["strengths"] = json.loads(d.pop("strengths_json") or "[]")
            d["gaps"] = json.loads(d.pop("gaps_json") or "[]")
            out.append(d)
        return out


# ===== 對話歷史 =====

def append_message(role: str, content: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO messages (role, content, created_at) VALUES (?, ?, ?)",
            (role, content, _now()),
        )


def get_recent_messages(limit: int | None = None) -> list[dict[str, str]]:
    limit = limit or config.history_limit
    with connect() as conn:
        rows = conn.execute(
            "SELECT role, content FROM (SELECT id, role, content FROM messages ORDER BY id DESC LIMIT ?) "
            "ORDER BY id ASC",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def clear_messages() -> None:
    with connect() as conn:
        conn.execute("DELETE FROM messages")


def _init_all() -> None:
    init_db()


_init_all()
