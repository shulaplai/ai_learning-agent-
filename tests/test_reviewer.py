"""reviewer.py 測試：路徑防護、檔案收集上限、唯讀。"""
import pytest

from app import reviewer
from app.config import config


@pytest.fixture(autouse=True)
def tmp_projects(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "projects_dir", str(tmp_path / "projects"))
    root = tmp_path / "projects"
    root.mkdir()
    return root


def _make_project(root, name: str, files: dict[str, str]) -> None:
    p = root / name
    p.mkdir()
    for rel, content in files.items():
        f = p / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(content, encoding="utf-8")


def test_list_projects(tmp_projects):
    _make_project(tmp_projects, "proj-a", {"README.md": "# A"})
    _make_project(tmp_projects, "proj-b", {"main.py": "x = 1"})
    names = [p["name"] for p in reviewer.list_projects()]
    assert names == ["proj-a", "proj-b"]
    assert reviewer.list_projects()[0]["has_readme"] is True


def test_list_projects_no_dir_set(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "projects_dir", "")
    with pytest.raises(ValueError):
        reviewer.list_projects()


def test_path_traversal_blocked(tmp_projects):
    _make_project(tmp_projects, "ok", {"README.md": "# ok"})
    with pytest.raises(ValueError):
        reviewer._collect_files(tmp_projects, "../outside")


def test_path_traversal_prefix_bypass_blocked(tmp_projects):
    """startswith 冇分隔符時，../ 可以繞到 PROJECTS_DIR 外面嘅兄弟目錄 — 必須擋。"""
    # 喺 PROJECTS_DIR 外面（父目錄）開一個 name 前綴相同嘅目錄
    parent = tmp_projects.parent
    (parent / "proj-evil").mkdir()
    with pytest.raises(ValueError):
        reviewer._collect_files(tmp_projects, "../proj-evil")
    with pytest.raises(ValueError):
        reviewer._collect_files(tmp_projects, "../outside/x")


def test_project_name_with_separators_rejected(tmp_projects):
    _make_project(tmp_projects, "ok", {"README.md": "# ok"})
    for bad in ("a/b", "a\\b", "..", "../.."):
        with pytest.raises(ValueError):
            reviewer._collect_files(tmp_projects, bad)


def test_collect_files_skips_binary_and_huge(tmp_projects):
    big = "x" * (100 * 1024)  # 100KB 文字檔都要被過濾？大過 64KB 跳過
    _make_project(tmp_projects, "p", {
        "README.md": "# P",
        "main.py": "print(1)",
        "data.bin": "not-text",
        "big.py": big,
        ".git/config": "[core]",
        "node_modules/x.js": "y",
    })
    tree, files = reviewer._collect_files(tmp_projects, "p")
    names = [f["path"] for f in files]
    assert "README.md" in names
    # file_tree 都應該 skip 咗 .git / node_modules
    assert not any(".git" in t for t in tree)
    assert not any("node_modules" in t for t in tree)
    assert "main.py" in names
    assert "big.py" not in names      # 過大跳過
    assert "data.bin" not in names    # 非文字副檔名
    assert not any(".git" in n for n in names)   # 跳過隱藏目錄
    assert not any("node_modules" in n for n in names)
    assert "README.md" in tree


def test_collect_files_caps_count(tmp_projects):
    files = {f"mod{i}.py": f"# {i}" for i in range(30)}
    files["README.md"] = "# P"
    _make_project(tmp_projects, "big", files)
    tree, selected = reviewer._collect_files(tmp_projects, "big")
    assert len(selected) <= reviewer.MAX_FILES
    assert any(f["path"] == "README.md" for f in selected)


def test_format_report_structure():
    report = {
        "project_name": "x", "summary": "總評", "strengths": ["a"], "gaps": ["b"],
        "questions": ["q"], "next_steps": ["n"], "files_reviewed": ["main.py"],
    }
    text = reviewer.format_report(report)
    for token in ("項目評審", "總評", "做得好", "可以改進", "思考問題", "建議下一步"):
        assert token in text
