"""SSH-транспорт для явно выбранных удалённых ПК.

На удалённом ПК должен быть установлен nAI и его зависимости. Контроллер
отправляет только JSON-запрос инструмента через ssh; пароли не хранятся.
"""

from __future__ import annotations

import json
import shlex
import subprocess
from typing import Any

RESULT_MARKER = "__NAI_RESULT__"


class SSHError(RuntimeError):
    """Ошибка SSH-подключения или удалённого выполнения инструмента."""


def _host_command(host: dict[str, Any]) -> list[str]:
    target = str(host.get("user_host", "")).strip()
    if not target or any(char.isspace() for char in target):
        raise SSHError("SSH-хост должен быть в формате user@host или user@IP.")
    try:
        port = int(host.get("port", 22))
    except (TypeError, ValueError) as exc:
        raise SSHError("SSH-порт должен быть числом.") from exc
    if not 1 <= port <= 65535:
        raise SSHError("SSH-порт должен быть от 1 до 65535.")

    python = shlex.split(str(host.get("python", "python3")))
    if not python:
        raise SSHError("Не указан Python для удалённого агента.")
    remote_command = shlex.join([*python, "-m", "nai.remote_worker"])
    return [
        "ssh",
        "-p",
        str(port),
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=10",
        # Первый ключ хоста доверяется при явном подключении пользователя.
        "-o",
        "StrictHostKeyChecking=accept-new",
        "--",
        target,
        remote_command,
    ]


def run_remote_tool(
    host: dict[str, Any],
    tool_name: str,
    arguments: dict[str, Any],
    timeout: int = 60,
) -> str:
    """Выполнить инструмент на удалённом ПК через SSH.

    Вызывать можно только после выбора хоста через /pc и подтверждения
    действия. Удалённый worker дополнительно проверяет блоклист разрушительных
    команд.
    """
    payload = {
        "tool": tool_name,
        "arguments": arguments,
        "confirmed": True,
    }
    try:
        proc = subprocess.run(
            _host_command(host),
            input=json.dumps(payload, ensure_ascii=False),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except FileNotFoundError as exc:
        raise SSHError("SSH-клиент не найден. Установите OpenSSH client.") from exc
    except subprocess.TimeoutExpired as exc:
        raise SSHError(f"SSH-команда превысила таймаут {timeout} с.") from exc
    except OSError as exc:
        raise SSHError(f"SSH-команда не выполнилась: {exc}") from exc

    if proc.returncode != 0:
        detail = proc.stderr.strip() or proc.stdout.strip() or "неизвестная ошибка"
        raise SSHError(f"SSH {host.get('name', 'host')}: {detail[:500]}")

    for line in reversed(proc.stdout.splitlines()):
        if not line.startswith(RESULT_MARKER):
            continue
        try:
            response = json.loads(line[len(RESULT_MARKER) :])
        except json.JSONDecodeError as exc:
            raise SSHError("Удалённый агент вернул некорректный JSON.") from exc
        if not response.get("ok"):
            raise SSHError(str(response.get("error", "Удалённый агент отклонил действие.")))
        return str(response.get("result", ""))

    detail = proc.stderr.strip() or proc.stdout.strip() or "ответ отсутствует"
    raise SSHError(f"Удалённый агент не ответил: {detail[:500]}")
