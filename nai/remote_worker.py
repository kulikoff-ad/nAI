"""Удалённый worker nAI, запускаемый по SSH на целевом ПК."""

from __future__ import annotations

import json
import sys
from typing import Any

from .remote import RESULT_MARKER
from .safety import is_catastrophic_command
from .tools import TOOL_REGISTRY, execute_tool, screenshot_base64


def _emit(payload: dict[str, Any]) -> None:
    sys.stdout.write(RESULT_MARKER + json.dumps(payload, ensure_ascii=False) + "\n")


def main() -> int:
    try:
        request = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        _emit({"ok": False, "error": "Некорректный JSON-запрос."})
        return 1

    if not isinstance(request, dict) or request.get("confirmed") is not True:
        _emit({"ok": False, "error": "Действие не подтверждено пользователем."})
        return 1

    name = request.get("tool")
    arguments = request.get("arguments", {})
    if not isinstance(name, str) or not isinstance(arguments, dict):
        _emit({"ok": False, "error": "Некорректные параметры инструмента."})
        return 1

    if name == "screenshot_base64":
        result = screenshot_base64(str(arguments.get("path", "/tmp/nai_live.png")))
    elif name not in TOOL_REGISTRY:
        result = f"Ошибка: неизвестный инструмент '{name}'."
    elif name == "run_shell" and is_catastrophic_command(str(arguments.get("command", ""))):
        result = "Ошибка: потенциально разрушительная команда заблокирована."
    else:
        result = execute_tool(name, arguments)

    _emit({"ok": True, "result": result})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
