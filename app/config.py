"""環境設定：讀取 .env 檔案（唔需要 python-dotenv 依賴）。"""
from __future__ import annotations

import os
from pathlib import Path

# 項目根目錄（app/ 嘅上一層）
BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BASE_DIR / ".env"
DATA_DIR = BASE_DIR / "data"


def _load_dotenv(path: Path) -> None:
    """將 .env 入面嘅 KEY=VALUE 載入 os.environ（唔覆蓋已存在嘅值）。"""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv(ENV_FILE)


def _ensure_ssl_certs() -> None:
    """macOS Python.org build 冇系統 CA bundle，用 certifi 提供根憑證。"""
    try:
        import certifi

        os.environ.setdefault("SSL_CERT_FILE", certifi.where())
    except ImportError:
        pass


_ensure_ssl_certs()


def _get(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


class Config:
    """集中管理所有可設定嘅項目。"""

    # DeepSeek
    deepseek_api_key: str = _get("DEEPSEEK_API_KEY")
    deepseek_base_url: str = _get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    deepseek_model: str = _get("DEEPSEEK_MODEL", "deepseek-chat")
    deepseek_judge_model: str = _get("DEEPSEEK_JUDGE_MODEL", "deepseek-chat")

    # 項目評審
    projects_dir: str = _get("PROJECTS_DIR")

    # Agent loop
    agent_max_steps: int = int(_get("AGENT_MAX_STEPS", "6"))
    history_limit: int = int(_get("HISTORY_LIMIT", "20"))

    # 檔案路徑
    db_path: Path = DATA_DIR / "agent.db"
    curriculum_dir: Path = DATA_DIR / "curriculum"
    index_path: Path = DATA_DIR / "curriculum_index.json"
    reports_dir: Path = DATA_DIR / "reports"

    @property
    def has_api_key(self) -> bool:
        return bool(self.deepseek_api_key) and not self.deepseek_api_key.startswith("sk-xxx")


config = Config()
