"""Конфигурация nAI, сохраняемая в ~/.nai/config.json."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

CONFIG_DIR = Path.home() / ".nai"
CONFIG_PATH = CONFIG_DIR / "config.json"

DEFAULT_BASE_URL = "https://text.pollinations.ai/openai"
DEFAULT_MODELS_URL = "https://text.pollinations.ai/models"
DEFAULT_MODEL = "openai"

DEFAULT_SLOTS = [
    "https://text.pollinations.ai/openai",
    "https://gen.pollinations.ai/v1",
    "http://127.0.0.1:8001/v1",
    "http://127.0.0.1:8002/v1",
    "http://127.0.0.1:8003/v1",
]

MODEL_ALIASES: dict[str, str] = {
    "gpt": "openai",
    "gpt-large": "openai-large",
    "gpt4": "openai-large",
    "claude": "claude",
    "deepseek": "deepseek",
    "ds": "deepseek",
    "gemini": "gemini",
    "mistral": "mistral",
    "qwen": "qwen-coder",
    "coder": "qwen-coder",
}

FALLBACK_MODELS = [
    {"id": "openai", "alias": "gpt", "description": "OpenAI (универсальная модель по умолчанию)"},
    {"id": "openai-large", "alias": "gpt4", "description": "OpenAI Large (более мощная для кода и задач)"},
    {"id": "claude", "alias": "claude", "description": "Claude (отлично подходит для кода и агентов)"},
    {"id": "deepseek", "alias": "ds", "description": "DeepSeek (сильное рассуждение и код)"},
    {"id": "gemini", "alias": "gemini", "description": "Gemini (быстрая мультимодальная модель)"},
    {"id": "mistral", "alias": "mistral", "description": "Mistral (быстрая открытая модель)"},
    {"id": "qwen-coder", "alias": "coder", "description": "Qwen Coder (специализирована на коде)"},
]


@dataclass
class Config:
    model: str = DEFAULT_MODEL
    base_url: str = DEFAULT_BASE_URL
    models_url: str = DEFAULT_MODELS_URL
    slots: list[str] | None = None
    api_key: str | None = None
    auto_approve: bool = False
    max_steps: int = 25
    temperature: float = 0.2
    # SSH-хосты добавляются явно пользователем. Пароли не сохраняются.
    ssh_hosts: list[dict[str, Any]] | None = None
    current_pc: str = "local"

    def __post_init__(self) -> None:
        if not self.slots or len(self.slots) == 0:
            self.slots = list(DEFAULT_SLOTS)
        if self.ssh_hosts is None:
            self.ssh_hosts = []
        self.ssh_hosts = [
            dict(host)
            for host in self.ssh_hosts
            if isinstance(host, dict) and host.get("name")
        ]
        if self.current_pc != "local" and not any(
            host.get("name") == self.current_pc for host in self.ssh_hosts
        ):
            self.current_pc = "local"

    def get_ssh_host(self, name: str) -> dict[str, Any] | None:
        """Найти явно добавленный SSH-хост по его короткому имени."""
        return next(
            (host for host in (self.ssh_hosts or []) if host.get("name") == name),
            None,
        )

    @classmethod
    def load(cls) -> "Config":
        data: dict = {}
        if CONFIG_PATH.exists():
            try:
                data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                data = {}

        raw_slots = data.get("slots")
        slots = list(raw_slots) if isinstance(raw_slots, list) and raw_slots else list(DEFAULT_SLOTS)
        raw_ssh_hosts = data.get("ssh_hosts", [])
        ssh_hosts = (
            [dict(host) for host in raw_ssh_hosts if isinstance(host, dict) and host.get("name")]
            if isinstance(raw_ssh_hosts, list)
            else []
        )

        cfg = cls(
            model=os.getenv("POLLINATIONS_MODEL") or data.get("model", DEFAULT_MODEL),
            base_url=os.getenv("POLLINATIONS_BASE_URL") or data.get("base_url", DEFAULT_BASE_URL),
            models_url=os.getenv("POLLINATIONS_MODELS_URL") or data.get("models_url", DEFAULT_MODELS_URL),
            slots=slots,
            api_key=os.getenv("POLLINATIONS_API_KEY") or data.get("api_key"),
            auto_approve=bool(data.get("auto_approve", False)),
            max_steps=int(data.get("max_steps", 25)),
            temperature=float(data.get("temperature", 0.2)),
            ssh_hosts=ssh_hosts,
            current_pc=str(data.get("current_pc", "local")),
        )
        return cfg

    def save(self) -> None:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(
            json.dumps(asdict(self), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
