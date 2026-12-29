"""Changelog и diff для команды /new."""

from __future__ import annotations

import subprocess
from pathlib import Path

from rich.console import Console
from rich.panel import Panel

CHANGELOG = (
    "Управление по умолчанию остаётся на локальном ПК; SSH-подключение только к явно добавленным хостам.",
    "Системный промпт теперь указывает целевой ПК, ОС контроллера и правила безопасного управления.",
    "Добавлены /pcs и /pc для просмотра, добавления и переключения между локальным и SSH ПК.",
    "Добавлена /new: список изменений и diff предыдущей версии.",
)

_CHANGED_PATHS = (
    ".gitignore",
    "README.md",
    "pyproject.toml",
    "nai/__init__.py",
    "nai/agent.py",
    "nai/cli.py",
    "nai/config.py",
    "nai/changes.py",
    "nai/remote.py",
    "nai/remote_worker.py",
    "nai/training.py",
    "training/train.py",
    "training/README.md",
    "training/data/train.jsonl",
    "training/data/validation.jsonl",
    "requirements-training.txt",
    "tests/test_basic.py",
)


def get_change_diff() -> str:
    """Вернуть diff предыдущей версии без выполнения изменяющих Git-команд."""
    repo_dir = Path(__file__).resolve().parent.parent
    if not (repo_dir / ".git").exists():
        return ""
    try:
        parent = subprocess.run(
            ["git", "rev-parse", "--verify", "HEAD~1"],
            cwd=repo_dir,
            capture_output=True,
            text=True,
            timeout=10,
        )
        base = "HEAD~1" if parent.returncode == 0 else "HEAD"
        proc = subprocess.run(
            ["git", "diff", "--unified=3", base, "--", *_CHANGED_PATHS],
            cwd=repo_dir,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    if proc.returncode != 0:
        return ""
    return proc.stdout


def show_new_changes(console: Console) -> None:
    """Показать, что добавлено, и старую/новую разницу без перезапуска чата."""
    console.print(
        Panel(
            "[bold cyan]Новые изменения nAI[/bold cyan]\n"
            "Это changelog, а не новый диалог: история текущего чата сохраняется.",
            border_style="cyan",
        )
    )
    for index, entry in enumerate(CHANGELOG, start=1):
        console.print(f"[green]{index}.[/green] {entry}")

    diff = get_change_diff()
    if not diff:
        console.print(
            "[dim]Git diff недоступен (нет репозитория, предыдущего коммита или изменений).[/dim]"
        )
        return
    if len(diff) > 16000:
        diff = diff[:16000] + "\n... [diff обрезан]"
    console.print("\n[bold]Diff старой → новой версии:[/bold]")
    console.print(diff, markup=False)
