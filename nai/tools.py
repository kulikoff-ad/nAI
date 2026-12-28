"""Инструменты полного управления macOS для AI-агента nAI."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "run_shell",
            "description": "Выполнить shell-команду (zsh/bash) на macOS и вернуть stdout/stderr.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "Команда для выполнения."},
                    "cwd": {"type": "string", "description": "Рабочая директория (опционально)."},
                    "timeout": {"type": "integer", "description": "Таймаут в секундах (по умолчанию 60)."},
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Прочитать содержимое текстового файла.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Путь к файлу."},
                    "start_line": {"type": "integer", "description": "Начальная строка (1-based)."},
                    "end_line": {"type": "integer", "description": "Конечная строка (включительно)."},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Создать или перезаписать файл указанным текстом.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Путь к файлу."},
                    "content": {"type": "string", "description": "Содержимое файла."},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": "Заменить точный фрагмент текста в существующем файле.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Путь к файлу."},
                    "old_text": {"type": "string", "description": "Точный фрагмент для замены."},
                    "new_text": {"type": "string", "description": "Новый текст."},
                },
                "required": ["path", "old_text", "new_text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_dir",
            "description": "Показать список файлов и папок в директории.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Путь к директории (по умолчанию текущая)."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_files",
            "description": "Найти файлы по имени или тексту внутри файлов (через rg/grep/find).",
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string", "description": "Шаблон или текст для поиска."},
                    "path": {"type": "string", "description": "Корневая директория поиска."},
                    "by_name": {"type": "boolean", "description": "Искать по имени файла вместо содержимого."},
                },
                "required": ["pattern"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "applescript",
            "description": "Выполнить AppleScript (osascript) для управления macOS: окна, приложения, Finder, уведомления, громкость, Safari, Music и т.д.",
            "parameters": {
                "type": "object",
                "properties": {
                    "script": {"type": "string", "description": "Код AppleScript."},
                },
                "required": ["script"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_app",
            "description": "Открыть приложение macOS по имени (например Safari, Notes, Finder, Terminal, Visual Studio Code).",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Название приложения."},
                    "target": {"type": "string", "description": "Файл или URL для открытия в приложении (опционально)."},
                },
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "screenshot",
            "description": "Сделать скриншот экрана macOS и сохранить в файл (через screencapture).",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Путь для сохранения PNG (по умолчанию /tmp/nai_screenshot.png)."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "mouse_click",
            "description": "Кликнуть мышью по координатам экрана (x, y). Требует pyautogui и права Accessibility.",
            "parameters": {
                "type": "object",
                "properties": {
                    "x": {"type": "integer", "description": "Координата X."},
                    "y": {"type": "integer", "description": "Координата Y."},
                    "button": {"type": "string", "enum": ["left", "right", "middle"], "description": "Кнопка мыши."},
                    "clicks": {"type": "integer", "description": "Количество кликов (1 или 2)."},
                },
                "required": ["x", "y"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "mouse_move",
            "description": "Переместить курсор мыши в координаты (x, y).",
            "parameters": {
                "type": "object",
                "properties": {
                    "x": {"type": "integer"},
                    "y": {"type": "integer"},
                },
                "required": ["x", "y"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "keyboard_type",
            "description": "Набрать текст на клавиатуре. Требует pyautogui и права Accessibility.",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "Текст для ввода."},
                    "press_enter": {"type": "boolean", "description": "Нажать Enter после ввода."},
                },
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "keyboard_hotkey",
            "description": "Нажать сочетание клавиш, например ['command', 'c'] или ['command', 'space'].",
            "parameters": {
                "type": "object",
                "properties": {
                    "keys": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Список клавиш.",
                    },
                },
                "required": ["keys"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "clipboard_get",
            "description": "Получить текст из буфера обмена macOS.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "clipboard_set",
            "description": "Записать текст в буфер обмена macOS.",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "Текст для копирования."},
                },
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "screen_info",
            "description": "Получить размер экрана (ширина x высота) и текущие координаты курсора мыши.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "system_info",
            "description": "Получить информацию о системе: ОС, архитектура, пользователь, домашняя и текущая директория.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]


def _expand(path: str) -> Path:
    return Path(path).expanduser().resolve()


def _truncate(text: str, limit: int = 12000) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n... [обрезано, всего {len(text)} символов]"


def _get_pyautogui():
    try:
        import pyautogui  # type: ignore

        pyautogui.FAILSAFE = True
        return pyautogui
    except ImportError as exc:
        raise RuntimeError(
            "Модуль pyautogui не установлен. Установите зависимости: pip install -r requirements.txt"
        ) from exc


def run_shell(command: str, cwd: str | None = None, timeout: int = 60) -> str:
    workdir = str(_expand(cwd)) if cwd else os.getcwd()
    try:
        proc = subprocess.run(
            command,
            shell=True,
            cwd=workdir,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return f"Ошибка: команда превысила таймаут {timeout} с."
    parts = [f"exit_code: {proc.returncode}"]
    if proc.stdout:
        parts.append(f"stdout:\n{proc.stdout.rstrip()}")
    if proc.stderr:
        parts.append(f"stderr:\n{proc.stderr.rstrip()}")
    return _truncate("\n".join(parts))


def read_file(path: str, start_line: int | None = None, end_line: int | None = None) -> str:
    p = _expand(path)
    if not p.exists():
        return f"Ошибка: файл не найден: {p}"
    if p.is_dir():
        return f"Ошибка: это директория, а не файл: {p}"
    text = p.read_text(encoding="utf-8", errors="replace")
    if start_line is not None or end_line is not None:
        lines = text.splitlines()
        s = max((start_line or 1) - 1, 0)
        e = end_line if end_line is not None else len(lines)
        numbered = [f"{i + 1}: {line}" for i, line in enumerate(lines[s:e], start=s)]
        return _truncate("\n".join(numbered))
    return _truncate(text)


def write_file(path: str, content: str) -> str:
    p = _expand(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return f"Файл записан: {p} ({len(content)} символов)"


def edit_file(path: str, old_text: str, new_text: str) -> str:
    p = _expand(path)
    if not p.exists():
        return f"Ошибка: файл не найден: {p}"
    text = p.read_text(encoding="utf-8")
    count = text.count(old_text)
    if count == 0:
        return f"Ошибка: фрагмент old_text не найден в {p}"
    if count > 1:
        return f"Ошибка: фрагмент old_text встречается {count} раз(а); уточните контекст."
    p.write_text(text.replace(old_text, new_text, 1), encoding="utf-8")
    return f"Файл успешно изменён: {p}"


def list_dir(path: str = ".") -> str:
    p = _expand(path)
    if not p.exists():
        return f"Ошибка: путь не найден: {p}"
    if not p.is_dir():
        return f"Ошибка: это не директория: {p}"
    entries = sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))
    lines = [f"{'📁' if e.is_dir() else '📄'} {e.name}" for e in entries]
    return _truncate("\n".join(lines) if lines else "(пусто)")


def search_files(pattern: str, path: str = ".", by_name: bool = False) -> str:
    p = _expand(path)
    if by_name:
        cmd = ["find", str(p), "-iname", f"*{pattern}*", "-maxdepth", "6"]
    elif shutil.which("rg"):
        cmd = ["rg", "-n", "--max-count", "50", pattern, str(p)]
    else:
        cmd = ["grep", "-rn", pattern, str(p)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired:
        return "Ошибка: поиск превысил таймаут."
    out = proc.stdout.strip()
    return _truncate(out if out else "Ничего не найдено.")


def applescript(script: str) -> str:
    if platform.system() != "Darwin":
        return "Ошибка: инструмент applescript работает только на macOS."
    try:
        proc = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except subprocess.TimeoutExpired:
        return "Ошибка: AppleScript превысил таймаут."
    if proc.returncode != 0:
        return f"Ошибка AppleScript ({proc.returncode}): {proc.stderr.strip()}"
    return proc.stdout.strip() or "OK"


def open_app(name: str, target: str | None = None) -> str:
    sys_name = platform.system()
    if sys_name == "Darwin":
        cmd = ["open", "-a", name]
        if target:
            cmd.append(target)
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        if proc.returncode != 0:
            return f"Ошибка открытия '{name}': {proc.stderr.strip()}"
        return f"Открыто приложение: {name}" + (f" ({target})" if target else "")
    if sys_name == "Windows":
        try:
            cmd_str = f'start "" "{name}"'
            if target:
                cmd_str += f' "{target}"'
            proc = subprocess.run(cmd_str, shell=True, capture_output=True, text=True, timeout=15)
            if proc.returncode != 0:
                return f"Ошибка открытия '{name}': {proc.stderr.strip()}"
            return f"Открыто приложение: {name}" + (f" ({target})" if target else "")
        except Exception as exc:
            return f"Ошибка открытия '{name}': {exc}"
    return f"Ошибка: open_app не поддерживается на {sys_name}."


def screenshot(path: str = "/tmp/nai_screenshot.png") -> str:
    sys_name = platform.system()
    if sys_name == "Windows" and path == "/tmp/nai_screenshot.png":
        path = str(Path.home() / "nai_screenshot.png")
    p = _expand(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if sys_name == "Darwin":
        proc = subprocess.run(["screencapture", "-x", str(p)], capture_output=True, text=True, timeout=15)
        if proc.returncode != 0:
            return f"Ошибка скриншота: {proc.stderr.strip()}"
        return f"Скриншот сохранён: {p}"
    try:
        pyautogui = _get_pyautogui()
        img = pyautogui.screenshot()
        img.save(str(p))
        return f"Скриншот сохранён: {p}"
    except Exception as exc:
        return f"Ошибка скриншота: {exc}"


def mouse_click(x: int, y: int, button: str = "left", clicks: int = 1) -> str:
    pyautogui = _get_pyautogui()
    pyautogui.click(x=x, y=y, button=button, clicks=clicks)
    return f"Клик {button} x{clicks} в ({x}, {y})"


def mouse_move(x: int, y: int) -> str:
    pyautogui = _get_pyautogui()
    pyautogui.moveTo(x=x, y=y, duration=0.2)
    return f"Курсор перемещён в ({x}, {y})"


def keyboard_type(text: str, press_enter: bool = False) -> str:
    pyautogui = _get_pyautogui()
    pyautogui.write(text, interval=0.02)
    if press_enter:
        pyautogui.press("enter")
    return f"Введено {len(text)} символов" + (" + Enter" if press_enter else "")


def keyboard_hotkey(keys: list[str]) -> str:
    pyautogui = _get_pyautogui()
    pyautogui.hotkey(*keys)
    return f"Нажато сочетание: {'+'.join(keys)}"


def screenshot_base64(path: str = "/tmp/nai_live.png") -> str:
    """Сделать скриншот и вернуть его в формате base64 (для vision-моделей)."""
    import base64

    res = screenshot(path)
    if res.startswith("Ошибка"):
        return ""
    if platform.system() == "Windows" and path == "/tmp/nai_live.png":
        path = str(Path.home() / "nai_live.png")
    p = _expand(path)
    if not p.exists():
        return ""
    return base64.b64encode(p.read_bytes()).decode("ascii")


def screen_info() -> str:
    """Узнать размер экрана и текущие координаты курсора мыши."""
    try:
        pyautogui = _get_pyautogui()
        w, h = pyautogui.size()
        x, y = pyautogui.position()
        return f"Размер экрана: {w}x{h}, курсор: ({x}, {y})"
    except Exception as exc:
        return f"Ошибка получения информации об экране: {exc}"


def clipboard_get() -> str:
    if platform.system() == "Darwin" and shutil.which("pbpaste"):
        proc = subprocess.run(["pbpaste"], capture_output=True, text=True, timeout=5)
        return _truncate(proc.stdout)
    try:
        import pyperclip  # type: ignore

        return _truncate(pyperclip.paste())
    except Exception as exc:
        return f"Ошибка чтения буфера обмена: {exc}"


def clipboard_set(text: str) -> str:
    if platform.system() == "Darwin" and shutil.which("pbcopy"):
        subprocess.run(["pbcopy"], input=text, text=True, timeout=5, check=True)
        return f"Скопировано в буфер обмена ({len(text)} символов)"
    try:
        import pyperclip  # type: ignore

        pyperclip.copy(text)
        return f"Скопировано в буфер обмена ({len(text)} символов)"
    except Exception as exc:
        return f"Ошибка записи в буфер обмена: {exc}"


def system_info() -> str:
    info = [
        f"OS: {platform.system()} {platform.release()}",
        f"Version: {platform.version()}",
        f"Arch: {platform.machine()}",
        f"Python: {platform.python_version()}",
        f"User: {os.getenv('USER', 'unknown')}",
        f"Home: {Path.home()}",
        f"CWD: {os.getcwd()}",
    ]
    return "\n".join(info)


TOOL_REGISTRY: dict[str, Callable[..., str]] = {
    "run_shell": run_shell,
    "read_file": read_file,
    "write_file": write_file,
    "edit_file": edit_file,
    "list_dir": list_dir,
    "search_files": search_files,
    "applescript": applescript,
    "open_app": open_app,
    "screenshot": screenshot,
    "mouse_click": mouse_click,
    "mouse_move": mouse_move,
    "keyboard_type": keyboard_type,
    "keyboard_hotkey": keyboard_hotkey,
    "clipboard_get": clipboard_get,
    "clipboard_set": clipboard_set,
    "screen_info": screen_info,
    "system_info": system_info,
}


def execute_tool(name: str, arguments: dict[str, Any]) -> str:
    fn = TOOL_REGISTRY.get(name)
    if fn is None:
        return f"Ошибка: неизвестный инструмент '{name}'."
    try:
        return fn(**arguments)
    except TypeError as exc:
        return f"Ошибка аргументов для '{name}': {exc}"
    except Exception as exc:
        return f"Ошибка выполнения '{name}': {exc}"
