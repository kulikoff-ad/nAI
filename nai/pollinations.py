"""Клиент для провайдера Pollinations (OpenAI-совместимый API)."""

from __future__ import annotations

from typing import Any

import requests

from .config import Config, FALLBACK_MODELS, MODEL_ALIASES


class PollinationsError(RuntimeError):
    """Ошибка при обращении к Pollinations API."""


def resolve_model_name(name: str, models: list[dict[str, str]] | None = None) -> str:
    """Преобразовать номер (1, 2, ...) или простое имя (gpt, claude, ds...) в id модели."""
    raw = name.strip()
    if raw.isdigit() and models:
        idx = int(raw) - 1
        if 0 <= idx < len(models):
            return models[idx]["id"]
    lower = raw.lower()
    if lower in MODEL_ALIASES:
        return MODEL_ALIASES[lower]
    if models:
        for m in models:
            if m["id"].lower() == lower or m.get("alias", "").lower() == lower:
                return m["id"]
    return raw


def _build_chat_url(base_url: str) -> str:
    base = base_url.rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    return f"{base}/chat/completions"


class PollinationsClient:
    def __init__(self, config: Config, timeout: int = 120) -> None:
        self.config = config
        self.timeout = timeout
        self.session = requests.Session()
        self.last_slot: int | None = None
        self.last_slot_url: str | None = None

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        return headers

    def _chat_url(self) -> str:
        return _build_chat_url(self.config.base_url)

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

        reverse_aliases: dict[str, str] = {}
        for alias, target in MODEL_ALIASES.items():
            reverse_aliases.setdefault(target, alias)

        models: list[dict[str, str]] = []
        for item in items:
            if isinstance(item, str):
                models.append({
                    "id": item,
                    "alias": reverse_aliases.get(item, item),
                    "description": "",
                })
            elif isinstance(item, dict):
                model_id = item.get("name") or item.get("id")
                if not model_id:
                    continue
                mid = str(model_id)
                desc = item.get("description") or item.get("type") or ""
                models.append({
                    "id": mid,
                    "alias": reverse_aliases.get(mid, mid),
                    "description": str(desc),
                })

        return models if models else list(FALLBACK_MODELS)

    def test_slots(self, timeout: int = 5) -> list[dict[str, str]]:
        """Быстро проверить все 5 слотов/портов."""
        results: list[dict[str, str]] = []
        for idx, slot_url in enumerate(self.config.slots or [self.config.base_url], start=1):
            base = slot_url.rstrip("/")
            models_url = f"{base}/models" if not base.endswith("/models") else base
            try:
                resp = self.session.get(models_url, headers=self._headers(), timeout=(timeout, timeout))
                status = f"OK (HTTP {resp.status_code})" if resp.status_code < 400 else f"HTTP {resp.status_code}"
                ok = resp.status_code < 400
            except Exception as exc:
                status = f"Ошибка: {type(exc).__name__}"
                ok = False
            results.append({"slot": str(idx), "url": slot_url, "ok": "yes" if ok else "no", "status": status})
        return results

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        model: str | None = None,
    ) -> dict[str, Any]:
        """Отправить запрос в чат с автоматическим переключением по 5 слотам при ошибках."""
        body: dict[str, Any] = {
            "model": model or self.config.model,
            "messages": messages,
            "temperature": self.config.temperature,
        }
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"

        slots = list(self.config.slots or [self.config.base_url])
        errors: list[str] = []

        for idx, slot_url in enumerate(slots, start=1):
            url = _build_chat_url(slot_url)
            try:
                resp = self.session.post(
                    url,
                    headers=self._headers(),
                    json=body,
                    timeout=(10, self.timeout),
                )
            except requests.RequestException as exc:
                errors.append(f"Слот {idx} ({slot_url}): сетевая ошибка: {exc}")
                continue

            if resp.status_code >= 400:
                detail = resp.text.strip()[:300]
                errors.append(f"Слот {idx} ({slot_url}): HTTP {resp.status_code}: {detail}")
                continue

            try:
                data = resp.json()
            except ValueError as exc:
                errors.append(f"Слот {idx} ({slot_url}): некорректный JSON: {exc}")
                continue

            choices = data.get("choices")
            if not choices or not isinstance(choices, list):
                errors.append(f"Слот {idx} ({slot_url}): в ответе нет поля 'choices'")
                continue

            message = choices[0].get("message")
            if not isinstance(message, dict):
                errors.append(f"Слот {idx} ({slot_url}): некорректный формат message")
                continue

            self.last_slot = idx
            self.last_slot_url = slot_url
            return message

        raise PollinationsError(
            "Все слоты завершились ошибкой:\n" + "\n".join(errors)
        )
