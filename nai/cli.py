"""Интерактивный CLI для nAI (аналог Claude Code / Codex на macOS)."""

from __future__ import annotations

import argparse
import sys

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from . import __version__
from .agent import Agent
from .config import Config

console = Console()


def show_banner(config: Config) -> None:
    mode = "[bold red]AUTO[/bold red]" if config.auto_approve else "[bold green]CONFIRM[/bold green]"
    console.print(
        Panel(
            f"[bold cyan]nAI v{__version__}[/bold cyan] — AI-агент управления macOS через [bold]Pollinations[/bold]\n"
            f"Модель: [yellow]{config.model}[/yellow]  |  Режим: {mode}  |  API: {config.base_url}\n"
            f"Команды: [dim]/models, /model <имя>, /auto, /clear, /help, /exit[/dim]",
            border_style="cyan",
        )
    )


def show_models(agent: Agent) -> None:
    with console.status("[cyan]Загрузка списка моделей Pollinations...[/cyan]"):
        models = agent.client.list_models()
    table = Table(title="Доступные модели Pollinations", border_style="cyan")
    table.add_column("№", style="dim", width=4)
    table.add_column("Модель", style="bold yellow")
    table.add_column("Описание", style="white")
    for idx, m in enumerate(models, start=1):
        marker = " ◀" if m["id"] == agent.config.model else ""
        table.add_row(str(idx), m["id"] + marker, m.get("description", ""))
    console.print(table)
    console.print("[dim]Чтобы выбрать модель: /model <название>[/dim]")


def show_help() -> None:
    table = Table(title="Команды nAI", border_style="cyan")
    table.add_column("Команда", style="bold yellow")
    table.add_column("Описание")
    table.add_row("/models", "Показать доступные модели Pollinations")
    table.add_row("/model <имя>", "Сменить модель и сохранить в ~/.nai/config.json")
    table.add_row("/auto", "Включить/выключить авто-выполнение команд без подтверждения")
    table.add_row("/clear", "Очистить историю диалога")
    table.add_row("/help", "Показать эту справку")
    table.add_row("/exit", "Выйти из приложения")
    console.print(table)


def read_prompt(model: str) -> str:
    try:
        from prompt_toolkit import prompt as pt_prompt  # type: ignore

        return pt_prompt(f"nAI ({model})> ").strip()
    except ImportError:
        return input(f"nAI ({model})> ").strip()


def handle_command(line: str, agent: Agent) -> bool:
    """Обработать slash-команду. Возвращает True, если нужно выйти."""
    parts = line.split(maxsplit=1)
    cmd = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""

    if cmd in {"/exit", "/quit", "/q"}:
        console.print("[dim]До встречи![/dim]")
        return True
    if cmd == "/help":
        show_help()
    elif cmd == "/models":
        show_models(agent)
    elif cmd == "/model":
        if not arg:
            console.print(f"Текущая модель: [yellow]{agent.config.model}[/yellow]. Используйте /model <имя>.")
        else:
            agent.set_model(arg)
            console.print(f"[green]✓ Модель переключена на:[/green] [bold yellow]{arg}[/bold yellow]")
    elif cmd == "/auto":
        agent.config.auto_approve = not agent.config.auto_approve
        agent.config.save()
        state = "[bold red]ВКЛЮЧЁН (без подтверждений)[/bold red]" if agent.config.auto_approve else "[bold green]ВЫКЛЮЧЕН (с подтверждением)[/bold green]"
        console.print(f"Режим авто-выполнения: {state}")
    elif cmd == "/clear":
        agent.clear()
        console.print("[green]✓ История диалога очищена.[/green]")
    else:
        console.print(f"[yellow]Неизвестная команда: {cmd}. Введите /help.[/yellow]")
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="nai",
        description="nAI — AI-агент управления macOS через провайдер Pollinations",
    )
    parser.add_argument("-p", "--prompt", help="Выполнить одну задачу и выйти.")
    parser.add_argument("-m", "--model", help="Модель Pollinations (например openai, claude, deepseek).")
    parser.add_argument("--auto", action="store_true", help="Авто-выполнение без подтверждений.")
    parser.add_argument("--models", action="store_true", help="Показать список моделей Pollinations и выйти.")
    args = parser.parse_args(argv)

    config = Config.load()
    if args.model:
        config.model = args.model
    if args.auto:
        config.auto_approve = True

    agent = Agent(config=config, console=console)

    if args.models:
        show_models(agent)
        return 0

    if args.prompt:
        agent.run_turn(args.prompt)
        return 0

    show_banner(config)
    while True:
        try:
            line = read_prompt(config.model)
        except (EOFError, KeyboardInterrupt):
            console.print("\n[dim]Выход.[/dim]")
            return 0

        if not line:
            continue
        if line.startswith("/"):
            if handle_command(line, agent):
                return 0
            continue

        agent.run_turn(line)


if __name__ == "__main__":
    sys.exit(main())
