"""Основной цикл агента nAI (tool-calling / ReAct)."""

from __future__ import annotations

import json
import platform
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel

from .config import Config
from .pollinations import PollinationsClient, PollinationsError
from .remote import SSHError, run_remote_tool
from .safety import confirm_action
from .tools import TOOL_SCHEMAS, execute_tool, screenshot_base64
from .voice import speak


def _target_description(target_pc: str) -> str:
    if target_pc == "local":
        return "локальный компьютер (текущий ПК)"
    return f"удалённый ПК '{target_pc}' через SSH"


def _normalize_os(value: str) -> str:
    lower = value.strip().lower()
    if lower in {"darwin", "macos", "mac"}:
        return "Darwin"
    if lower in {"windows", "win"}:
        return "Windows"
    if lower == "linux":
        return "Linux"
    return value.strip() or "unknown"


def _target_os(target_pc: str, target_os: str | None = None) -> str:
    if target_os:
        return _normalize_os(target_os)
    if target_pc == "local":
        return _normalize_os(platform.system())
    return "unknown"


def build_system_prompt(target_pc: str = "local", target_os: str | None = None) -> str:
    controller_os = _normalize_os(platform.system())
    sys_name = _target_os(target_pc, target_os)
    if sys_name == "Darwin":
        os_rules = (
            "- ОС целевого ПК: macOS. Используй zsh/bash, `open -a`, AppleScript (`osascript`), "
            "`screencapture` и `pbpaste`/`pbcopy`."
        )
    elif sys_name == "Windows":
        os_rules = (
            "- ОС целевого ПК: Windows. Используй PowerShell/cmd, `start`, `pyautogui` для скриншотов "
            "и буфер обмена Windows. Не используй AppleScript (`osascript`)."
        )
    elif sys_name == "unknown":
        os_rules = (
            "- ОС целевого ПК неизвестна. Сначала вызови system_info и используй команды, "
            "соответствующие полученной ОС."
        )
    else:
        os_rules = f"- ОС целевого ПК: {sys_name}. Используй стандартные shell-команды."

    return (
        "Ты — nAI, опытный ИИ-ассистент, senior-программист и автономный агент "
        "для управления компьютером (аналог Claude Code / Codex / Джарвис).\n"
        f"Система контроллера: {controller_os} {platform.release()} ({platform.machine()}).\n"
        f"Целевой ПК: {_target_description(target_pc)}.\n"
        f"Текущая директория контроллера: {Path.cwd()}.\n\n"
        "Правила работы:\n"
        f"{os_rules}\n"
        "- Управляй только выбранным целевым ПК. Не переходи на другие ПК без явной команды пользователя и подтверждения.\n"
        "- SSH-подключение выполняется только после /pc add и выбора хоста через /pc. Не подключайся автоматически.\n"
        "- Всегда отвечай на русском языке (если не попросят другой).\n"
        "- Давай прямой и полезный ответ без лишней воды и нотаций.\n"
        "- Когда пишешь код: выдавай готовые к запуску решения без пропусков и «// тут ваш код», "
        "указывай язык в блоке ```...``` и кратко объясняй, как запустить.\n"
        "- Используй доступные инструменты для реального выполнения задач: shell-команды, "
        "чтение/запись/правка файлов, поиск, открытие приложений, скриншоты, "
        "информация об экране, управление мышью/клавиатурой и буфером обмена.\n"
        "- Перед изменением файлов читай их, чтобы не сломать существующий код.\n"
        "- Выполняй действия пошагово, проверяй результат и сообщай пользователю итог кратко и по делу."
    )


def build_fast_local_prompt(target_pc: str = "local", target_os: str | None = None) -> str:
    sys_name = _target_os(target_pc, target_os)
    os_hint = "macOS (zsh, open -a)" if sys_name == "Darwin" else (
        "Windows (PowerShell/cmd, start)" if sys_name == "Windows" else sys_name
    )
    return (
        f"Ты — nAI, прямой и полезный ИИ-агент управления {_target_description(target_pc)}. "
        f"ОС целевого ПК: {os_hint}. Отвечай кратко на русском, без лишней воды.\n"
        "Управляй только выбранным целевым ПК; не подключайся к другим ПК автоматически.\n"
        "Если пользователь просит написать код, объяснить или создать программу — "
        "пиши готовый код обычным текстом (НЕ отвечай OPEN: Terminal).\n"
        "Отвечай ОДНОЙ строкой команды ТОЛЬКО если пользователь прямо просит выполнить действие:\n"
        "WRITE: <путь к файлу> | <текст>\n"
        "READ: <путь к файлу>\n"
        "CMD: <команда терминала>\n"
        "COPY: <текст>\n"
        "WEB: <url>\n"
        "SHOT\n"
        "OPEN: <название приложения> (только если прямо просят открыть приложение)\n"
        "Иначе отвечай обычным текстом."
    )


def _parse_local_ai_action(text: str) -> tuple[str, dict[str, Any]] | None:
    """Распознать команду управления, которую вернула локальная модель."""
    first_line = text.strip().splitlines()[0].strip() if text.strip() else ""
    upper = first_line.upper()
    if upper.startswith("OPEN:"):
        app = first_line[5:].strip().strip("\"'")
        if app:
            return ("open_app", {"name": app})
    if upper.startswith("CMD:"):
        cmd = first_line[4:].strip().strip("`")
        if cmd:
            return ("run_shell", {"command": cmd})
    if upper == "SHOT":
        return ("screenshot", {})
    if upper.startswith("READ:"):
        path = first_line[5:].strip().strip("\"'")
        if path:
            return ("read_file", {"path": path})
    if upper.startswith("WRITE:") and "|" in first_line:
        payload = first_line[6:].strip()
        path, content = payload.split("|", 1)
        if path.strip():
            return ("write_file", {"path": path.strip().strip("\"'"), "content": content.strip()})
    if upper.startswith("COPY:"):
        txt = first_line[5:].strip()
        if txt:
            return ("clipboard_set", {"text": txt})
    if upper.startswith("WEB:"):
        url = first_line[4:].strip().strip("\"'")
        if url:
            cmd = f'open "{url}"' if platform.system() == "Darwin" else f'start "" "{url}"'
            return ("run_shell", {"command": cmd})
    return None


class Agent:
    def __init__(self, config: Config, console: Console) -> None:
        self.config = config
        self.console = console
        self.client = PollinationsClient(config)
        self.voice_enabled = False
        self.fast_local = False
        self.messages: list[dict[str, Any]] = [
            {"role": "system", "content": self._prompt()}
        ]

    def _target_os(self) -> str | None:
        if self.config.current_pc == "local":
            return None
        host = self.config.get_ssh_host(self.config.current_pc)
        return str(host.get("os")) if host and host.get("os") else None

    def _prompt(self) -> str:
        target = self.config.current_pc
        target_os = self._target_os()
        if self.fast_local:
            return build_fast_local_prompt(target, target_os)
        return build_system_prompt(target, target_os)

    def clear(self) -> None:
        self.messages = [{"role": "system", "content": self._prompt()}]

    def set_model(self, model: str) -> None:
        self.config.model = model
        self.config.save()

    def set_target(self, target: str) -> None:
        """Выбрать локальный ПК или явно добавленный SSH-хост."""
        if target != "local" and self.config.get_ssh_host(target) is None:
            raise ValueError(f"SSH-хост '{target}' не добавлен.")
        self.config.current_pc = target
        self.config.save()
        self.clear()

    def _execute_tool(self, name: str, args: dict[str, Any]) -> str:
        if self.config.current_pc == "local":
            return execute_tool(name, args)
        host = self.config.get_ssh_host(self.config.current_pc)
        if host is None:
            return f"Ошибка: целевой ПК '{self.config.current_pc}' не настроен."
        try:
            return run_remote_tool(host, name, args)
        except SSHError as exc:
            return f"Ошибка SSH: {exc}"

    def _screenshot_base64(self) -> str:
        if self.config.current_pc == "local":
            return screenshot_base64()
        host = self.config.get_ssh_host(self.config.current_pc)
        if host is None:
            return ""
        try:
            result = run_remote_tool(
                host,
                "screenshot_base64",
                {"path": "/tmp/nai_live.png"},
                timeout=30,
            )
        except SSHError as exc:
            self.console.print(f"[yellow]Удалённый скриншот недоступен: {exc}[/yellow]")
            return ""
        return "" if not result or result.startswith("Ошибка") else result

    def run_turn(self, user_input: str, with_screen: bool = False) -> None:
        if with_screen:
            img_b64 = self._screenshot_base64()
            if img_b64:
                self.messages.append(
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": user_input},
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:image/png;base64,{img_b64}"},
                            },
                        ],
                    }
                )
            else:
                self.console.print("[yellow]Не удалось сделать скриншот — отправляю только текст.[/yellow]")
                self.messages.append({"role": "user", "content": user_input})
        else:
            self.messages.append({"role": "user", "content": user_input})

        tools_to_send = None if self.fast_local else TOOL_SCHEMAS
        for step in range(1, self.config.max_steps + 1):
            target_label = "локальный ПК" if self.config.current_pc == "local" else self.config.current_pc
            with self.console.status(
                f"[cyan]nAI ({self.config.model}) на {target_label} думает... шаг {step}/{self.config.max_steps}[/cyan]"
            ):
                try:
                    assistant_msg = self.client.chat(
                        messages=self.messages,
                        tools=tools_to_send,
                        model=self.config.model,
                    )
                except PollinationsError as exc:
                    self.console.print(f"[bold red]Ошибка API:[/bold red] {exc}")
                    return

            self.messages.append(assistant_msg)
            content = assistant_msg.get("content")
            tool_calls = assistant_msg.get("tool_calls") or []

            if content and not tool_calls:
                if self.fast_local:
                    ai_action = _parse_local_ai_action(str(content))
                    if ai_action is not None:
                        name, args = ai_action
                        if confirm_action(self.console, name, args, auto_approve=self.config.auto_approve):
                            result = self._execute_tool(name, args)
                            self.console.print(Panel(result, title=f"[bold green]✓ {name}[/bold green]", border_style="green"))
                            speak(result, enabled=self.voice_enabled)
                        else:
                            self.console.print(f"[yellow]⊘ Пропущено:[/yellow] {name}")
                        return
                self.console.print(Markdown(str(content)))
                speak(str(content), enabled=self.voice_enabled)
                return

            if content and tool_calls:
                self.console.print(Markdown(str(content)))
                speak(str(content), enabled=self.voice_enabled)

            if not tool_calls:
                return

            for call in tool_calls:
                call_id = call.get("id", f"call_{step}")
                fn = call.get("function") or {}
                name = fn.get("name", "")
                raw_args = fn.get("arguments", "{}")

                try:
                    args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                except json.JSONDecodeError:
                    args = {}

                if not confirm_action(
                    self.console,
                    name,
                    args,
                    auto_approve=self.config.auto_approve,
                ):
                    result = "Действие отклонено пользователем."
                    self.console.print(f"[yellow]⊘ Пропущено:[/yellow] {name}")
                else:
                    with self.console.status(f"[green]Выполняется {name} на {target_label}...[/green]"):
                        result = self._execute_tool(name, args)
                    preview = result if len(result) <= 600 else result[:600] + "\n..."
                    self.console.print(
                        Panel(
                            preview,
                            title=f"[bold green]✓ {name}[/bold green]",
                            border_style="green",
                        )
                    )

                self.messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call_id,
                        "name": name,
                        "content": result,
                    }
                )

        self.console.print(
            f"[yellow]Достигнут лимит шагов ({self.config.max_steps}). Остановлено.[/yellow]"
        )
