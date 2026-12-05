"""运行时配置：路径、端口、LLM 开关。

原则：API 密钥只从环境变量 / .env 读取，永不写入代码、日志或响应。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # repository root (contains backend/, game/, content/)

# .env 只在本机读取；默认要求配置真实 Key。
try:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env", encoding="utf-8")
except Exception:  # pragma: no cover - 缺少 dotenv 时不影响运行
    pass

BACKEND_DIR = ROOT / "backend"
CONTENT_DIR = Path(os.environ.get("ATB_CONTENT_DIR", ROOT / "content"))
DATA_DIR = Path(os.environ.get("ATB_DATA_DIR", BACKEND_DIR / "data"))
RECORDS_DIR = DATA_DIR / "records"
PROMPTS_DIR = CONTENT_DIR / "prompts"

DB_PATH = Path(os.environ.get("ATB_DB_PATH", DATA_DIR / "after_the_bell.db"))

HOST = os.environ.get("ATB_HOST", "127.0.0.1")
PORT = int(os.environ.get("ATB_PORT", "8756"))

# llm:  正式游玩，调用 OpenAI 兼容接口（必须配置 LLM_API_KEY）
# mock: 仅自动化测试/离线开发，需显式设置 ATB_ALLOW_MOCK=1
LLM_MODE = os.environ.get("ATB_LLM_MODE", "llm").strip().lower()
ALLOW_MOCK = os.environ.get("ATB_ALLOW_MOCK", "0").strip() == "1"

LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "https://api.deepseek.com/v1").rstrip("/")
LLM_API_KEY = os.environ.get("LLM_API_KEY", "")
LLM_MODEL = os.environ.get("LLM_MODEL", "deepseek-chat")
LLM_TIMEOUT_SECONDS = float(os.environ.get("LLM_TIMEOUT_SECONDS", "30"))
LLM_MAX_RETRIES = int(os.environ.get("LLM_MAX_RETRIES", "1"))
LLM_MAX_OUTPUT_TOKENS = int(os.environ.get("LLM_MAX_OUTPUT_TOKENS", "400"))
LLM_TEMPERATURE = float(os.environ.get("LLM_TEMPERATURE", "0.85"))
LLM_DIRECTOR_TEMPERATURE = float(os.environ.get("LLM_DIRECTOR_TEMPERATURE", "0.4"))
LLM_DIRECTOR_MAX_TOKENS = int(os.environ.get("LLM_DIRECTOR_MAX_TOKENS", "220"))

VISUAL_DIRECTOR_ENABLED = os.environ.get("ATB_VISUAL_DIRECTOR", "1") == "1"
DIRECTOR_ENABLED = os.environ.get("ATB_DIRECTOR", "1").strip() == "1"
# 消融对照用：关掉后不会触发任何 Storylet（"纯 LLM 聊天"对照组）
STORYLETS_ENABLED = os.environ.get("ATB_STORYLETS", "1").strip() == "1"

DEFAULT_MEANINGFUL_TURN_BUDGET = int(os.environ.get("ATB_TURN_BUDGET", "12"))


@dataclass(frozen=True)
class Limits:
    """玩家输入与上下文的硬限制，防止 prompt 被灌爆。"""

    player_text_max_chars: int = 300
    history_turns_for_prompt: int = 8
    memories_for_prompt: int = 6
    max_committed_changes: int = 24


LIMITS = Limits()


def llm_configured() -> bool:
    return bool(LLM_API_KEY) and LLM_MODE == "llm"


_PLACEHOLDER_KEYS = {"", "sk-...", "your-api-key", "your_key_here", "changeme"}


def validate_runtime() -> None:
    """Fail fast with an actionable message instead of silently using mock."""
    if LLM_MODE == "mock":
        if not ALLOW_MOCK:
            raise RuntimeError(
                "mock 模式仅供自动化测试/离线开发；正式游玩请设置 ATB_LLM_MODE=llm "
                "并在 .env 中填写 LLM_API_KEY。"
            )
        return
    if LLM_MODE != "llm":
        raise RuntimeError(f"未知的 ATB_LLM_MODE：{LLM_MODE}（可选 llm / mock）")
    if LLM_API_KEY.strip().lower() in _PLACEHOLDER_KEYS:
        raise RuntimeError(
            "未配置 LLM_API_KEY。请把 .env.example 复制为 .env，并填写你的 DeepSeek API Key。"
        )


@dataclass
class RuntimeInfo:
    llm_mode: str = field(default_factory=lambda: LLM_MODE)
    llm_model: str = field(default_factory=lambda: LLM_MODEL)
    director_enabled: bool = field(default_factory=lambda: DIRECTOR_ENABLED)
