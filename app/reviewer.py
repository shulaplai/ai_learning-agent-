"""項目評審：唯讀讀取 PROJECTS_DIR 下嘅項目，按 AgentGuide 7 大模組標準評估。"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Optional

from . import context, db, llm
from .config import config

TEXT_EXTENSIONS = {".py", ".md", ".txt", ".json", ".toml", ".yaml", ".yml", ".js", ".ts", ".jsx", ".tsx", ".html", ".css", ".cfg", ".ini", ".sql"}
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".next", ".pytest_cache", ".idea", ".vscode", "data", "logs"}
MAX_FILES = 15
MAX_FILE_CHARS = 4000


def _projects_root() -> Path:
    if not config.projects_dir:
        raise ValueError("未設定 PROJECTS_DIR（喺 .env 入面設定你放項目嘅目錄）")
    root = Path(config.projects_dir).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"PROJECTS_DIR 唔存在: {config.projects_dir}")
    return root


def list_projects() -> list[dict[str, Any]]:
    root = _projects_root()
    projects = []
    for child in sorted(root.iterdir()):
        if not child.is_dir() or child.name.startswith("."):
            continue
        readme = child / "README.md"
        projects.append({
            "name": child.name,
            "has_readme": readme.is_file(),
            "path": str(child),
        })
    return projects


def _collect_files(root: Path, name: str) -> tuple[list[str], list[dict[str, str]]]:
    """收集項目檔案：最多 MAX_FILES 個文字檔，每個最多 MAX_FILE_CHARS 字元。"""
    # 防路徑穿越：target 必須係 root 嘅直接子目錄（resolve 後邊界檢查 + 分隔符）
    if "/" in name or "\\" in name or ".." in name:
        raise ValueError("項目名唔可以包含路徑分隔符或 ..")
    target = (root / name).resolve()
    if not str(target).startswith(str(root) + os.sep):
        raise ValueError("路徑超出 PROJECTS_DIR 範圍")

    candidates: list[Path] = []
    for p in target.rglob("*"):
        if p.is_dir():
            continue
        rel_parts = p.relative_to(target).parts
        if any(part in SKIP_DIRS for part in rel_parts):
            continue
        if p.suffix.lower() not in TEXT_EXTENSIONS:
            continue
        try:
            size = p.stat().st_size
        except OSError:
            continue
        if size > 64 * 1024:  # 跳過大檔案
            continue
        candidates.append(p)

    # 排序：README 優先，然後係檔案數量/深度
    def _rank(p: Path) -> tuple[int, int]:
        rel = p.relative_to(target).as_posix().lower()
        if "readme" in rel:
            return (0, 0)
        if p.stat().st_size > 30 * 1024:
            return (2, p.stat().st_size)
        return (1, len(rel))

    candidates.sort(key=_rank)
    selected = candidates[:MAX_FILES]

    # 檔案樹（跳過 SKIP_DIRS，避免 .git / node_modules 等令 digest 爆肥）
    file_tree = []
    for p in sorted(target.rglob("*")):
        if not p.is_file():
            continue
        rel_parts = p.relative_to(target).parts
        if any(part in SKIP_DIRS for part in rel_parts):
            continue
        file_tree.append(p.relative_to(target).as_posix())
    files = []
    for p in selected:
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        files.append({
            "path": p.relative_to(target).as_posix(),
            "content": text[:MAX_FILE_CHARS] + ("\n…（截斷）" if len(text) > MAX_FILE_CHARS else ""),
        })
    return file_tree, files


def review_project(name: str) -> dict[str, Any]:
    """評審一個項目，存檔並回傳結構化報告。"""
    llm.require_api_key()
    root = _projects_root()
    file_tree, files = _collect_files(root, name)
    if not files:
        raise ValueError(f"項目「{name}」冇搵到可讀取嘅文字檔案（.py/.md/.json 等）")

    digest = context.build_review_digest(file_tree, files)
    messages = context.build_review_messages(name, digest)
    data = llm.complete_json(messages, temperature=0.3)

    strengths = data.get("strengths", []) if isinstance(data, dict) else []
    gaps = data.get("gaps", []) if isinstance(data, dict) else []
    report = {
        "project_name": name,
        "summary": data.get("summary", "") if isinstance(data, dict) else "",
        "strengths": [str(s) for s in strengths],
        "gaps": [str(g) for g in gaps],
        "questions": [str(q) for q in (data.get("questions", []) if isinstance(data, dict) else [])],
        "next_steps": [str(n) for n in (data.get("next_steps", []) if isinstance(data, dict) else [])],
        "files_reviewed": [f["path"] for f in files],
    }
    report_text = format_report(report)
    db.add_review(name, report_text, report["strengths"], report["gaps"])
    report["report_text"] = report_text
    return report


def format_report(report: dict[str, Any]) -> str:
    lines = [
        f"# 項目評審：{report['project_name']}",
        "",
        report.get("summary", ""),
        "",
        "## 做得好嘅地方",
    ]
    lines += [f"- {s}" for s in report.get("strengths", [])]
    lines += ["", "## 可以改進嘅地方（對照 AgentGuide 7 大模組）"]
    lines += [f"- {g}" for g in report.get("gaps", [])]
    lines += ["", "## 思考問題"]
    lines += [f"- {q}" for q in report.get("questions", [])]
    lines += ["", "## 建議下一步"]
    lines += [f"- {n}" for n in report.get("next_steps", [])]
    lines += ["", "## 已檢視檔案"]
    lines += [f"- {p}" for p in report.get("files_reviewed", [])]
    return "\n".join(lines)
