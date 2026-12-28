"""Контроль безопасности при выполнении команд и действий на macOS."""

from __future__ import annotations

import re

from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax

DANGEROUS_PATTERNS = [
    r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f?\s+/(?:\s|$|\*)",
    r"\bmkfs\b",
    r"\bdd\s+if=.*of=/dev/",
    r":\(\)\s*\{\s*:\|:\s*&\s*\}\s*;:",
    r"\bdiskutil\s+erase(Disk|Volume)\b",
]

SAFE_READ_TOOLS = {
    "read_file",
    "list_dir",
    "search_files",
    "clipboard_get",
    "system_info",
}


def is_catastrophic_command(command: str) -> bool:
    for pattern in DANGEROUS_PATTERNS:
        if re.search(pattern, command):
            return True
    return False


def confirm_action(
    console: Console,
    tool_name: str,
    arguments: dict,
    auto_approve: bool = False,
) -> bool:
    """Спросить подтверждение у пользователя перед выполнением действия."""
    if tool_name == "run_shell":
        cmd = str(arguments.get("command", ""))
        if is_catastrophic_command(cmd):
            console.print(
                Panel(
                    f"[bold red]Заблокирована потенциально разрушительная команда:[/bold red]\n{cmd}",
                    border_style="red",
                )
            )
            return False

    if tool_name in SAFE_READ_TOOLS:
        return True

    if auto_approve:
        return True

    if tool_name == "run_shell":
        body = Syntax(str(arguments.get("command", "")), "bash", theme="monokai", word_wrap=True)
    elif tool_name == "applescript":
        body = Syntax(str(arguments.get("script", "")), "applescript", theme="monokai", word_wrap=True)
    else:
        body = repr(arguments)

    console.print(
        Panel(
            body,
            title=f"[bold yellow]Подтвердить действие: {tool_name}[/bold yellow]",
            border_style="yellow",
        )
    )
    try:
        answer = console.input("[yellow]Выполнить? [y/N]: [/yellow]").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False
    return answer in {"y", "yes", "д", "да"}
