#!/usr/bin/env python3
"""同步 AgentGuide 課程到 data/curriculum/ 並建立索引。

用法:
    python scripts/sync_curriculum.py          # 完整同步 docs/、projects/、resources/ 嘅 .md
    python scripts/sync_curriculum.py --check  # 只檢查狀態，唔下載
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from urllib.parse import quote

# macOS Python.org build 需要 certifi 提供根憑證
try:
    import certifi

    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
except ImportError:
    pass

REPO = "adongwanai/AgentGuide"
BRANCH = "main"
API_TREE = f"https://api.github.com/repos/{REPO}/git/trees/{BRANCH}?recursive=1"
RAW = f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/"

# 只同步呢啲頂層目錄嘅文字文件
INCLUDE_DIRS = {"docs", "projects", "resources"}
MAX_FILE_BYTES = 512 * 1024  # 單檔上限 512KB（跳過大 PDF 等）

ROOT = Path(__file__).resolve().parent.parent
CURRICULUM_DIR = ROOT / "data" / "curriculum"


def _fetch(url: str, timeout: int = 60) -> bytes:
    import urllib.request

    req = urllib.request.Request(url, headers={"User-Agent": "ai-learning-agent-sync"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def list_markdown_files() -> list[str]:
    import json

    data = json.loads(_fetch(API_TREE).decode("utf-8"))
    paths = []
    for item in data.get("tree", []):
        path: str = item.get("path", "")
        if item.get("type") != "blob":
            continue
        top = path.split("/")[0]
        if top in INCLUDE_DIRS and path.endswith(".md"):
            paths.append(path)
    return sorted(paths)


def main() -> int:
    ap = argparse.ArgumentParser(description="同步 AgentGuide 課程到本地")
    ap.add_argument("--check", action="store_true", help="只檢查狀態")
    ap.add_argument("--dirs", default=",".join(sorted(INCLUDE_DIRS)), help="要同步嘅目錄，逗號分隔")
    args = ap.parse_args()

    include = {d.strip() for d in args.dirs.split(",") if d.strip()}
    files = [p for p in list_markdown_files() if p.split("/")[0] in include]
    print(f"AgentGuide 共 {len(files)} 份 .md 文件")

    if args.check:
        existing = {p.as_posix() for p in CURRICULUM_DIR.rglob("*.md")} if CURRICULUM_DIR.exists() else set()
        missing = [f for f in files if f not in existing]
        print(f"已同步: {len(existing)} 份；缺少: {len(missing)} 份")
        if missing:
            print("缺少文件示例:", missing[:5])
        return 0

    CURRICULUM_DIR.mkdir(parents=True, exist_ok=True)
    ok = skip = 0
    for i, rel in enumerate(files, 1):
        dest = CURRICULUM_DIR / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            content = _fetch(RAW + quote(rel, safe="/"))
            if len(content) > MAX_FILE_BYTES:
                skip += 1
                continue
            dest.write_bytes(content)
            ok += 1
        except Exception as exc:  # noqa: BLE001 — 單檔失敗唔好中止成個同步
            print(f"  下載失敗 {rel}: {exc}")
        if i % 25 == 0:
            print(f"  進度 {i}/{len(files)}")
    print(f"完成：同步 {ok} 份，跳過 {skip} 份（過大）")

    # 建立索引（供 curriculum.py 使用）
    sys.path.insert(0, str(ROOT))
    from app.curriculum import build_index

    docs = build_index()
    print(f"索引建立完成：{len(docs)} 份文件")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
