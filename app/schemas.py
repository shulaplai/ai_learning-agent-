"""Pydantic 請求模型。"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class PlanStatusUpdate(BaseModel):
    status: Literal["not_started", "in_progress", "completed"]


class QuizGenerateRequest(BaseModel):
    topic: str = Field(min_length=1)
    difficulty: Optional[Literal["基礎", "進階", "挑戰"]] = None


class QuizSubmitRequest(BaseModel):
    topic_key: str
    topic: str = ""
    difficulty: Optional[str] = None
    question: str
    user_answer: str
    correct_answer: Optional[str] = None


class ReviewRequest(BaseModel):
    project_name: str = Field(min_length=1)


class SelfAssessmentRequest(BaseModel):
    topic_key: str
    level: float = Field(ge=0, le=5)
