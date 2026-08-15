"""FastAPI 應用：路由 + SSE 串流 + 靜態前端。"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import curriculum as cur
from . import db, levels, quiz, report, reviewer
from .config import config
from .schemas import (ChatRequest, PlanStatusUpdate, QuizGenerateRequest,
                      QuizSubmitRequest, ReviewRequest, SelfAssessmentRequest)

app = FastAPI(title="AI 學習導師", version="0.1.0")

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


def _sse(event: dict[str, Any]) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


# ===== 首頁與靜態檔案 =====

@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ===== 健康檢查 =====

@app.get("/api/health")
def health() -> dict[str, Any]:
    docs = cur.load_index()
    return {
        "ok": True,
        "api_key_set": config.has_api_key,
        "curriculum_files": len(docs),
        "projects_dir_set": bool(config.projects_dir),
        "model": config.deepseek_model,
    }


# ===== 對話（SSE 串流） =====

@app.post("/api/chat")
def chat(req: ChatRequest) -> StreamingResponse:
    from . import agent

    def gen():
        for event in agent.stream_agent(req.message):
            yield _sse(event)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={
        "Cache-Control": "no-cache",
        "X-Accel-Buffering": "no",
    })


# ===== 學習計劃 =====

@app.get("/api/plan")
def get_plan() -> list[dict[str, Any]]:
    return db.get_plan()


@app.post("/api/plan/{module_id}/status")
def update_plan_status(module_id: str, body: PlanStatusUpdate) -> dict[str, Any]:
    db.set_plan_status(module_id, body.status)
    return {"module_id": module_id, "status": body.status}


# ===== 進度與水平 =====

@app.get("/api/progress")
def get_progress() -> dict[str, Any]:
    return {
        "progress": db.get_progress(),
        "quiz_stats": db.quiz_stats_by_topic(),
        "weak_points": levels.weak_points(),
    }


@app.get("/api/levels")
def get_levels() -> list[dict[str, Any]]:
    out = []
    for key, rec in db.get_skill_levels().items():
        out.append({
            "topic_key": key,
            "topic": dict(db.TOPICS).get(key, key),
            "level": rec["level"],
            "label": levels.level_label(rec["level"]),
            "updated_at": rec["updated_at"],
        })
    return out


@app.get("/api/levels/history")
def get_level_history(topic_key: str = Query(...)) -> list[dict[str, Any]]:
    return db.get_level_history(topic_key)


@app.post("/api/levels/self")
def self_assessment(body: SelfAssessmentRequest) -> dict[str, Any]:
    new_level = levels.set_self_assessment(body.topic_key, body.level)
    return {"topic_key": body.topic_key, "level": new_level}


# ===== 測驗 =====

@app.post("/api/quiz/generate")
def generate_quiz(body: QuizGenerateRequest) -> dict[str, Any]:
    try:
        return quiz.generate_quiz(body.topic, body.difficulty)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/quiz/submit")
def submit_quiz(body: QuizSubmitRequest) -> dict[str, Any]:
    try:
        return quiz.grade_answer(
            topic_key=body.topic_key,
            topic=body.topic or dict(db.TOPICS).get(body.topic_key, body.topic_key),
            difficulty=body.difficulty or levels.recommended_difficulty(body.topic_key),
            question=body.question,
            user_answer=body.user_answer,
            correct_answer=body.correct_answer,
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/quiz/history")
def quiz_history(limit: int = 50) -> list[dict[str, Any]]:
    return db.get_quiz_attempts(limit)


# ===== 項目評審 =====

@app.get("/api/projects")
def list_projects() -> list[dict[str, Any]]:
    try:
        return reviewer.list_projects()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/projects/review")
def review_project(body: ReviewRequest) -> dict[str, Any]:
    try:
        return reviewer.review_project(body.project_name)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/reviews")
def get_reviews(limit: int = 20) -> list[dict[str, Any]]:
    return db.get_reviews(limit)


# ===== 進度報告 =====

@app.post("/api/reports/export")
def export_report() -> dict[str, str]:
    return report.export_progress_report()


# ===== 課程 =====

@app.get("/api/curriculum/search")
def curriculum_search(q: str = Query(..., min_length=1), top_k: int = 5) -> list[dict[str, Any]]:
    return cur.search(q, top_k=top_k)


@app.get("/api/curriculum/file")
def curriculum_file(path: str = Query(...)) -> dict[str, Any]:
    try:
        return cur.get_document(path)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=404, detail=str(exc))
