"""Клиент для провайдера Pollinations (OpenAI-совместимый API)."""

from __future__ import annotations

from typing import Any

import requests

from .config import Config, FALLBACK_MODELS


class PollinationsError(RuntimeError):
    """Ошибка при обращении к Pollinations API."""


class PollinationsClient:
    def __init__(self, config: Config, timeout: int = 120) -> None:
        self.config = config
        self.timeout = timeout
        self.session = requests.Session()

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        return headers

    def _chat_url(self) -> str:
        base = self.config.base_url.rstrip("/")
        if base.endswith("/chat/completions"):
            return base
        return f"{base}/chat/completions"

    def list_models(self) -> list[dict[str, str]]:
        """Получить список доступных моделей Pollinations."""
        try:
            resp = self.session.get(
                self.config.models_url,
                headers=self._headers(),
                timeout=15,
            )
            resp.raise_for_status()
            payload = resp.json()
        except Exception:
            return list(FALLBACK_MODELS)

        items = payload.get("data", payload) if isinstance(payload, dict) else payload
        if not isinstance(items, list):
            return list(FALLBACK_MODELS)

        models: list[dict[str, str]] = []
        for item in items:
            if isinstance(item, str):
                models.append({"id": item, "description": ""})
            elif isinstance(item, dict):
                model_id = item.get("name") or item.get("id")
                if not model_id:
                    continue
                desc = item.get("description") or item.get("type") or ""
                models.append({"id": str(model_id), "description": str(desc)})

        return models if models else list(FALLBACK_MODELS)

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        model: str | None = None,
    ) -> dict[str, Any]:
        """Отправить запрос в чат (с поддержкой tool calling)."""
        body: dict[str, Any] = {
            "model": model or self.config.model,
            "messages": messages,
            "temperature": self.config.temperature,
        }
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"

        try:
            resp = self.session.post(
                self._chat_url(),
                headers=self._headers(),
                json=body,
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise PollinationsError(f"Сетевая ошибка Pollinations: {exc}") from exc

        if resp.status_code >= 400:
            detail = resp.text.strip()[:500]
            raise PollinationsError(
                f"Pollinations вернул HTTP {resp.status_code}: {detail}"
            )

        try:
            data = resp.json()
        except ValueError as exc:
            raise PollinationsError(
                f"Некорректный JSON-ответ от Pollinations: {resp.text[:300]}"
            ) from exc

        choices = data.get("choices")
        if not choices or not isinstance(choices, list):
            raise PollinationsError(f"В ответе нет поля 'choices': {data}")

        message = choices[0].get("message")
        if not isinstance(message, dict):
            raise PollinationsError(f"Некорректный формат message: {choices[0]}")

        return message
