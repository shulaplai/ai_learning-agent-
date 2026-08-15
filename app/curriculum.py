"""課程文件：建立索引、按主題檢索、讀取文件（內容以本地快取為準）。"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any, Optional

from .config import config

MAX_DOC_CHARS = 8000  # 單份文件最多傳入 context 嘅字數

_CATEGORY_LABELS = {
    "00-getting-started": "入門",
    "01-theory": "理論",
    "02-tech-stack": "技術棧",
    "03-practice": "實踐",
    "04-interview": "面試",
    "05-roadmaps": "路線圖",
    "projects": "項目藍圖",
    "resources": "資源",
}

_STOPWORDS = {"咩", "係", "咩係", "嘅", "乜", "點", "點樣", "點解", "什麼", "什麼是", "是", "的", "如何", "怎", "嗎", "呢", "吧", "啊", "同", "和", "與", "或者",
              "什么", "什么是", "怎么", "怎样", "吗", "呢", "吧", "啊"}


def _first_heading(text: str, level: str = "#") -> str:
    for line in text.splitlines():
        line = line.strip()
        if line.startswith(level) and not line.startswith(level * 2):
            return line.lstrip("#").strip()
    return ""


def _headings(text: str) -> list[str]:
    out = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("##"):
            out.append(line.lstrip("#").strip())
    return out


def build_index() -> list[dict[str, Any]]:
    """掃描 data/curriculum/ 下所有 .md，生成索引（title、headings、category）。"""
    docs: list[dict[str, Any]] = []
    if not config.curriculum_dir.exists():
        return docs
    for path in sorted(config.curriculum_dir.rglob("*.md")):
        rel = path.relative_to(config.curriculum_dir).as_posix()
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        first_seg = rel.split("/")[0]
        docs.append({
            "path": rel,
            "title": _first_heading(text) or path.stem,
            "headings": _headings(text)[:30],
            "category": first_seg,
            "category_label": _CATEGORY_LABELS.get(first_seg, first_seg),
        })
    config.index_path.parent.mkdir(parents=True, exist_ok=True)
    config.index_path.write_text(json.dumps(docs, ensure_ascii=False, indent=1), encoding="utf-8")
    return docs


def load_index() -> list[dict[str, Any]]:
    if config.index_path.exists():
        try:
            return json.loads(config.index_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    return build_index()


# 領域同義詞（簡體形式，用嚟擴展查詢）
_SYNONYMS: dict[str, list[str]] = {
    "多智能体": ["multi-agent", "multiagent"],
    "智能体": ["agent"],
    "检索": ["rag", "retrieval"],
    "评估": ["eval", "evaluation", "评测"],
    "微调": ["sft", "finetune", "finetuning"],
    "记忆": ["memory"],
    "上下文": ["context"],
    "面试": ["interview"],
    "简历": ["resume"],
    "部署": ["deploy"],
    "工具": ["tool"],
    "工作流": ["workflow"],
    "提示词": ["prompt"],
    "函数调用": ["function-calling", "tool-call"],
}


def _tokens(query: str) -> list[str]:
    """切分出查詢 token：英文/數字詞 + 中文連續片段（繁體轉簡體，加同義詞擴展）。"""
    query = unicodedata.normalize("NFKC", query).lower()
    try:
        query = _T2S.convert(query)
    except ImportError:
        pass
    parts = re.findall(r"[a-z0-9_.\-]+|[\u4e00-\u9fff]+", query)
    tokens = [p for p in parts if p not in _STOPWORDS and len(p) >= 1]
    for t in list(tokens):
        tokens.extend(_SYNONYMS.get(t, []))
    return tokens


try:
    from opencc import OpenCC

    _T2S = OpenCC("t2s")
except ImportError:  # pragma: no cover
    _T2S = None


_CATEGORY_PRIORITY = {
    "01-theory": 0,
    "02-tech-stack": 1,
    "03-practice": 2,
    "00-getting-started": 3,
    "04-interview": 4,
    "05-roadmaps": 5,
    "projects": 6,
    "resources": 7,
}


def search(query: str, top_k: int = 3, category: Optional[str] = None) -> list[dict[str, Any]]:
    """按關鍵字檢索課程文件，回傳得分最高嘅 top_k 份。

    計分：標題命中 +3、檔案路徑命中 +2、章節標題命中 +1；同分時理論/技術棧優先。
    """
    docs = load_index()
    if category:
        docs = [d for d in docs if d["category"] == category]
    tokens = _tokens(query)
    if not tokens:
        return docs[:top_k]

    scored: list[tuple[float, dict[str, Any]]] = []
    for doc in docs:
        title = doc["title"].lower()
        path = doc["path"].lower()
        headings = " ".join(doc["headings"]).lower()
        score = 0
        for t in tokens:
            if t in title:
                score += 3
            if t in path:
                score += 2
            if t in headings:
                score += 1
        if score > 0:
            prio = _CATEGORY_PRIORITY.get(doc["category"], 8)
            scored.append((score, prio, doc))
    scored.sort(key=lambda x: (-x[0], x[1], x[2]["title"]))
    return [d for _, _, d in scored[:top_k]]


def get_document(rel_path: str, max_chars: int = MAX_DOC_CHARS) -> dict[str, Any]:
    """讀取一份課程文件（防路徑穿越）。超過 max_chars 會截斷。"""
    base = config.curriculum_dir.resolve()
    target = (base / rel_path).resolve()
    if not str(target).startswith(str(base)):
        raise ValueError("路徑超出課程目錄範圍")
    if not target.is_file():
        raise FileNotFoundError(f"文件不存在: {rel_path}")
    text = target.read_text(encoding="utf-8", errors="replace")
    truncated = len(text) > max_chars
    return {
        "path": rel_path,
        "title": _first_heading(text) or target.stem,
        "content": text[:max_chars] + ("\n…（已截斷，其餘內容請參閱原文件）" if truncated else ""),
        "truncated": truncated,
    }


def build_evidence(topic: str, top_k: int = 2) -> list[dict[str, Any]]:
    """將檢索結果轉成可直接放入 context 嘅「證據」區塊。"""
    hits = search(topic, top_k=top_k)
    evidence = []
    for hit in hits:
        try:
            doc = get_document(hit["path"], max_chars=3000)
            evidence.append({"path": doc["path"], "title": doc["title"], "content": doc["content"]})
        except (FileNotFoundError, ValueError):
            continue
    return evidence
