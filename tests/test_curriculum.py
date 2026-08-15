"""curriculum.py 測試：索引、繁體搜尋、同義詞、路徑防護。"""
import pytest

from app import curriculum as cur
from app.config import config


@pytest.fixture(autouse=True)
def tmp_index(tmp_path, monkeypatch):
    """用臨時課程目錄：放幾份測試文件。"""
    cur_dir = tmp_path / "curriculum"
    docs = {
        "docs/01-theory/04-react-framework.md": "# 手撕 ReAct 框架\n\n## 基本模式\nReAct 係 observe → think → act 循環。\n",
        "docs/02-tech-stack/20-rag-full-pipeline.md": "# RAG 全链路实战\n\n## 检索\nRAG = 检索 + 生成。\n",
        "docs/02-tech-stack/06-multi-agent-frameworks.md": "# Multi-Agent 框架详解\n\n## 协作\n多智能体协作。\n",
        "docs/04-interview/20-resume-guide.md": "# 简历写作指南\n\n## 面试\n点样写简历。\n",
        "projects/01-paper-agent/README.md": "# Paper Agent 项目蓝图\n\n## 目标\n论文研读。\n",
    }
    for rel, content in docs.items():
        p = cur_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    monkeypatch.setattr(config, "curriculum_dir", cur_dir)
    monkeypatch.setattr(config, "index_path", tmp_path / "index.json")
    return cur_dir


def test_build_and_load_index(tmp_index):
    docs = cur.build_index()
    assert len(docs) == 5
    assert any(d["path"] == "docs/01-theory/04-react-framework.md" for d in docs)
    # load_index 讀取已建立嘅索引
    assert len(cur.load_index()) == 5


def test_search_english_term():
    hits = cur.search("ReAct")
    assert hits[0]["path"] == "docs/01-theory/04-react-framework.md"


def test_search_traditional_to_simplified():
    hits = cur.search("面試")
    assert any("resume-guide" in h["path"] for h in hits)


def test_search_synonym_expansion():
    hits = cur.search("多智能體")
    assert any("multi-agent" in h["path"] for h in hits)


def test_search_category_filter():
    hits = cur.search("agent", category="projects")
    assert all(h["category"] == "projects" for h in hits)


def test_get_document_caps():
    doc = cur.get_document("docs/01-theory/04-react-framework.md", max_chars=10)
    assert doc["truncated"] is True
    assert len(doc["content"]) <= 10 + 30


def test_get_document_path_traversal_blocked():
    with pytest.raises(ValueError):
        cur.get_document("../secret.md")


def test_get_document_missing():
    with pytest.raises(FileNotFoundError):
        cur.get_document("docs/不存在.md")


def test_build_evidence(tmp_index):
    ev = cur.build_evidence("ReAct", top_k=1)
    assert ev and ev[0]["path"] == "docs/01-theory/04-react-framework.md"
