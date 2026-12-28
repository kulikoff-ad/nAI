"""Конфигурация nAI, сохраняемая в ~/.nai/config.json."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

CONFIG_DIR = Path.home() / ".nai"
CONFIG_PATH = CONFIG_DIR / "config.json"

DEFAULT_BASE_URL = "https://text.pollinations.ai/openai"
DEFAULT_MODELS_URL = "https://text.pollinations.ai/models"
DEFAULT_MODEL = "openai"

FALLBACK_MODELS = [
    {"id": "openai", "description": "OpenAI (универсальная модель по умолчанию)"},
    {"id": "openai-large", "description": "OpenAI Large (более мощная для кода и задач)"},
    {"id": "claude", "description": "Claude (отлично подходит для кода и агентов)"},
    {"id": "deepseek", "description": "DeepSeek (сильное рассуждение и код)"},
    {"id": "gemini", "description": "Gemini (быстрая мультимодальная модель)"},
    {"id": "mistral", "description": "Mistral (быстрая открытая модель)"},
    {"id": "qwen-coder", "description": "Qwen Coder (специализирована на коде)"},
]


@dataclass
class Config:
    model: str = DEFAULT_MODEL
    base_url: str = DEFAULT_BASE_URL
    models_url: str = DEFAULT_MODELS_URL
    api_key: str | None = None
    auto_approve: bool = False
    max_steps: int = 25
    temperature: float = 0.2

    @classmethod
    def load(cls) -> "Config":
        data: dict = {}
        if CONFIG_PATH.exists():
            try:
                data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                data = {}

        cfg = cls(
            model=os.getenv("POLLINATIONS_MODEL") or data.get("model", DEFAULT_MODEL),
            base_url=os.getenv("POLLINATIONS_BASE_URL") or data.get("base_url", DEFAULT_BASE_URL),
            models_url=os.getenv("POLLINATIONS_MODELS_URL") or data.get("models_url", DEFAULT_MODELS_URL),
            api_key=os.getenv("POLLINATIONS_API_KEY") or data.get("api_key"),
            auto_approve=bool(data.get("auto_approve", False)),
            max_steps=int(data.get("max_steps", 25)),
            temperature=float(data.get("temperature", 0.2)),
        )
        return cfg

    def save(self) -> None:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(
            json.dumps(asdict(self), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
