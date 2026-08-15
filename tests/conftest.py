"""pytest 共用 fixture：每個測試用獨立臨時資料庫。"""
import pytest

from app import db
from app.config import config


@pytest.fixture(autouse=True)
def tmp_db(tmp_path, monkeypatch):
    """將 db_path 指向臨時檔案並重建 schema（每個測試獨立）。"""
    monkeypatch.setattr(config, "db_path", tmp_path / "test.db")
    db.init_db()
    yield
