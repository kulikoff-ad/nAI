"""Интерактивный CLI для nAI (аналог Claude Code / Codex на macOS)."""

from __future__ import annotations

import argparse
import re
import shlex
import sys

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from . import __version__
from .agent import Agent
from .changes import show_new_changes
from .config import Config
from .pollinations import resolve_model_name
from .training import TrainingError, run_tests_only, run_training_and_tests
from .voice import listen_once, speak

console = Console()


def show_banner(config: Config) -> None:
    mode = "[bold red]AUTO[/bold red]" if config.auto_approve else "[bold green]CONFIRM[/bold green]"
    slots_count = len(config.slots or [])
    console.print(
        Panel(
            f"[bold cyan]nAI v{__version__}[/bold cyan] — AI-агент управления локальным и SSH ПК через [bold]Pollinations[/bold]\n"
            f"Модель: [yellow]{config.model}[/yellow]  |  Режим: {mode}  |  Слотов: [cyan]{slots_count}[/cyan]  |  Целевой ПК: [cyan]{config.current_pc}[/cyan]\n"
            f"Команды: [dim]/models, /model <№|имя>, /slots, /slot <1-5> <url>, /pcs, /pc, /new, /auto, /clear, /help, /exit[/dim]",
            border_style="cyan",
        )
    )


def show_models(agent: Agent) -> None:
    with console.status("[cyan]Загрузка списка моделей Pollinations...[/cyan]"):
        models = agent.client.list_models()
    table = Table(title="Доступные модели Pollinations", border_style="cyan")
    table.add_column("№", style="dim", width=4)
    table.add_column("Простое имя", style="bold green")
    table.add_column("Модель", style="bold yellow")
    table.add_column("Описание", style="white")
    for idx, m in enumerate(models, start=1):
        marker = " ◀" if m["id"] == agent.config.model else ""
        alias = m.get("alias") or m["id"]
        table.add_row(str(idx), alias, m["id"] + marker, m.get("description", ""))
    console.print(table)
    console.print("[dim]Выбор: /model <номер>, /model <простое имя> (например gpt, claude, ds) или /model <id>[/dim]")


def show_slots(agent: Agent) -> None:
    slots = agent.config.slots or []
    table = Table(title="Слоты / порты (авто-переключение при ошибке 1 → 2 → 3 → 4 → 5)", border_style="cyan")
    table.add_column("Слот", style="bold yellow", width=6)
    table.add_column("URL / порт", style="white")
    for idx, url in enumerate(slots, start=1):
        marker = " ◀ последний успешный" if agent.client.last_slot == idx else ""
        table.add_row(str(idx), url + marker)
    console.print(table)
    console.print("[dim]Изменить слот: /slot <1-5> <url>, например: /slot 3 http://127.0.0.1:8080/v1[/dim]")


def show_pcs(agent: Agent) -> None:
    """Показать локальный ПК и явно добавленные SSH-хосты."""
    table = Table(title="Целевые ПК nAI", border_style="cyan")
    table.add_column("ПК", style="bold yellow")
    table.add_column("Адрес / режим", style="white")
    table.add_column("Текущий", style="green")
    current = agent.config.current_pc
    table.add_row("local", "Локальный компьютер", "◀" if current == "local" else "")
    for host in agent.config.ssh_hosts or []:
        name = str(host.get("name", ""))
        os_name = f", {host['os']}" if host.get("os") else ""
        address = f"{host.get('user_host', '')}:{host.get('port', 22)} (SSH{os_name})"
        table.add_row(name, address, "◀" if current == name else "")
    console.print(table)
    console.print(
        "[dim]/pc <имя|local> — выбрать ПК; /pc add <имя> <user@host> [port] [python] [os] — добавить SSH-хост[/dim]"
    )


def handle_pc_command(arg: str, agent: Agent) -> None:
    """Обработать /pc без автоматического подключения к удалённому хосту."""
    if not arg:
        show_pcs(agent)
        return
    try:
        sub = shlex.split(arg)
    except ValueError as exc:
        console.print(f"[yellow]Ошибка разбора команды: {exc}[/yellow]")
        return
    if not sub:
        show_pcs(agent)
        return
    action = sub[0].lower()

    if action == "add":
        if len(sub) not in {3, 4, 5, 6}:
            console.print(
                "[yellow]Использование: /pc add <имя> <user@host> [port] [python] [os][/yellow]"
            )
            return
        name, user_host = sub[1], sub[2]
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
            console.print("[yellow]Имя ПК может содержать только латинские буквы, цифры, . _ -[/yellow]")
            return
        if "@" not in user_host or any(char.isspace() for char in user_host):
            console.print("[yellow]Адрес должен быть в формате user@host или user@IP.[/yellow]")
            return
        if agent.config.get_ssh_host(name) is not None:
            console.print(f"[yellow]ПК с именем '{name}' уже добавлен.[/yellow]")
            return
        port = 22
        if len(sub) >= 4:
            try:
                port = int(sub[3])
            except ValueError:
                console.print("[yellow]Порт SSH должен быть числом.[/yellow]")
                return
            if not 1 <= port <= 65535:
                console.print("[yellow]Порт SSH должен быть от 1 до 65535.[/yellow]")
                return
        host: dict = {"name": name, "user_host": user_host, "port": port}
        if len(sub) >= 5:
            host["python"] = sub[4]
        if len(sub) == 6:
            os_name = sub[5].lower()
            if os_name not in {"macos", "windows", "linux"}:
                console.print("[yellow]ОС: macos, windows или linux.[/yellow]")
                return
            host["os"] = os_name
        agent.config.ssh_hosts = [*(agent.config.ssh_hosts or []), host]
        agent.config.save()
        console.print(
            f"[green]✓ SSH-хост '{name}' добавлен: {user_host}:{port}.[/green]\n"
            "На удалённом ПК установите nAI и зависимости. Подключение: /pc " + name
        )
        return

    if action == "remove":
        if len(sub) != 2 or sub[1] == "local":
            console.print("[yellow]Использование: /pc remove <имя SSH-хоста>[/yellow]")
            return
        name = sub[1]
        if agent.config.get_ssh_host(name) is None:
            console.print(f"[yellow]SSH-хост '{name}' не найден.[/yellow]")
            return
        agent.config.ssh_hosts = [
            host for host in (agent.config.ssh_hosts or []) if host.get("name") != name
        ]
        if agent.config.current_pc == name:
            agent.set_target("local")
        else:
            agent.config.save()
        console.print(f"[green]✓ SSH-хост '{name}' удалён.[/green]")
        return

    target = arg.strip()
    if target != "local" and agent.config.get_ssh_host(target) is None:
        console.print(f"[yellow]ПК '{target}' не найден. Сначала добавьте его через /pc add.[/yellow]")
        return
    try:
        agent.set_target(target)
    except ValueError as exc:
        console.print(f"[yellow]{exc}[/yellow]")
        return
    console.print(f"[green]✓ Целевой ПК: {target}. История чата очищена.[/green]")


def handle_train_command(arg: str) -> None:
    """Скрытая команда для пользовательского скрипта обучения и тестов.

    Команда намеренно не добавляется в show_help и banner.
    """
    try:
        parts = shlex.split(arg)
    except ValueError as exc:
        console.print(f"[yellow]Ошибка разбора команды: {exc}[/yellow]")
        return

    if not parts:
        console.print(
            "[yellow]Использование: /train <script.py> ... или /train --test[/yellow]"
        )
        return

    if parts == ["--test"]:
        try:
            code = run_tests_only()
        except TrainingError as exc:
            console.print(f"[bold red]Ошибка тестов:[/bold red] {exc}")
            return
        if code == 0:
            console.print("[bold green]✓ Тесты пройдены.[/bold green]")
        else:
            console.print(f"[bold red]Тесты завершились с кодом {code}.[/bold red]")
        return

    if parts[0].startswith("-"):
        console.print("[yellow]Неизвестный параметр. Используй /train <script.py> ... или /train --test.[/yellow]")
        return

    script, script_args = parts[0], parts[1:]
    console.print(
        Panel(
            f"Будет запущен Python-скрипт:\n[bold yellow]{script}[/bold yellow]\n"
            "После успешного обучения будут выполнены unit-тесты проекта.",
            title="[bold yellow]Подтверждение обучения[/bold yellow]",
            border_style="yellow",
        )
    )
    try:
        answer = console.input("Запустить обучение и тесты? [y/N]: ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return
    if answer not in {"y", "yes", "д", "да"}:
        console.print("[yellow]Обучение отменено.[/yellow]")
        return

    try:
        code = run_training_and_tests(script, script_args)
    except TrainingError as exc:
        console.print(f"[bold red]Ошибка обучения:[/bold red] {exc}")
        return
    if code == 0:
        console.print("[bold green]✓ Обучение и тесты завершены успешно.[/bold green]")
    else:
        console.print(f"[bold red]Процесс завершился с кодом {code}.[/bold red]")


def run_self_update() -> None:
    """Обновить nAI через git pull в директории проекта."""
    import subprocess
    from pathlib import Path

    repo_dir = Path(__file__).resolve().parent.parent
    if not (repo_dir / ".git").exists():
        console.print(
            "[yellow]Папка проекта не является git-репозиторием.[/yellow]\n"
            "Скачайте свежий ZIP: https://github.com/kulikoff-ad/nAI/archive/refs/heads/arena/c03d269d-nai.zip"
        )
        return

    with console.status("[cyan]Обновление nAI (git pull)...[/cyan]"):
        proc = subprocess.run(
            ["git", "pull"],
            cwd=str(repo_dir),
            capture_output=True,
            text=True,
            timeout=60,
        )
    if proc.returncode != 0:
        console.print(f"[bold red]Ошибка git pull:[/bold red]\n{proc.stderr.strip()}")
        return

    console.print(f"[green]✓ git pull выполнен:[/green]\n{proc.stdout.strip()}")
    with console.status("[cyan]Обновление пакета (pip install -e .)...[/cyan]"):
        pip_proc = subprocess.run(
            [sys.executable, "-m", "pip", "install", "-e", str(repo_dir)],
            capture_output=True,
            text=True,
            timeout=120,
        )
    if pip_proc.returncode == 0:
        console.print("[bold green]✓ nAI успешно обновлён! Перезапустите команду `nai`.[/bold green]")
    else:
        console.print(f"[yellow]Предупреждение при pip install -e .:[/yellow]\n{pip_proc.stderr.strip()}")


def run_live_mode(agent: Agent) -> None:
    """Live-режим: голосовой диалог (говоришь голосом — ответ озвучивается)."""
    agent.voice_enabled = True
    console.print(
        Panel(
            "[bold cyan]LIVE-РЕЖИМ (ГОЛОСОВОЙ ДИАЛОГ)[/bold cyan]\n"
            "Говорите в микрофон (или вводите текст) — ответы nAI будут озвучиваться голосом.\n"
            "[dim]Напишите/скажите 'стоп' или нажмите Ctrl+C для выхода.[/dim]",
            border_style="cyan",
        )
    )
    speak("Live режим включён. Я слушаю.", enabled=True)

    while True:
        try:
            heard = listen_once()
            if heard:
                console.print(f"[bold cyan]Вы (голос):[/bold cyan] {heard}")
                user_text = heard.strip()
            else:
                user_text = read_prompt(f"LIVE:{agent.config.model}")
        except (EOFError, KeyboardInterrupt):
            console.print("\n[cyan]Выход из Live-режима.[/cyan]")
            return

        if not user_text:
            continue
        if user_text.lower() in {"стоп", "выход", "stop", "exit", "/exit"}:
            speak("Выключаю Live режим.", enabled=True)
            console.print("[cyan]Live-режим остановлен.[/cyan]")
            return

        agent.run_turn(user_text, with_screen=False)


def run_jarvis_mode(agent: Agent) -> None:
    """Режим Джарвиса: всё сразу — видит экран, управляет всем ПК и отвечает голосом."""
    agent.voice_enabled = True
    console.print(
        Panel(
            "[bold magenta]РЕЖИМ ДЖАРВИСА АКТИВИРОВАН[/bold magenta]\n"
            "Вижу экран выбранного ПК, управляю им и отвечаю голосом.\n"
            "[dim]Напишите/скажите 'стоп' или нажмите Ctrl+C для выхода.[/dim]",
            border_style="magenta",
        )
    )
    speak("Джарвис на связи, сэр. Я вижу экран и готов к любым задачам.", enabled=True)

    while True:
        try:
            heard = listen_once()
            if heard:
                console.print(f"[bold magenta]Вы (голос):[/bold magenta] {heard}")
                user_text = heard.strip()
            else:
                user_text = read_prompt(f"JARVIS:{agent.config.model}")
        except (EOFError, KeyboardInterrupt):
            console.print("\n[magenta]Выход из режима Джарвиса.[/magenta]")
            return

        if not user_text:
            continue
        if user_text.lower() in {"стоп", "выход", "stop", "exit", "/exit"}:
            speak("Отключаюсь, сэр.", enabled=True)
            console.print("[magenta]Режим Джарвиса остановлен.[/magenta]")
            return

        agent.run_turn(user_text, with_screen=True)


def show_help() -> None:
    table = Table(title="Команды nAI", border_style="cyan")
    table.add_column("Команда", style="bold yellow")
    table.add_column("Описание")
    table.add_row("/models", "Показать доступные модели Pollinations (с номерами и простыми именами)")
    table.add_row("/model <№|имя>", "Сменить модель по номеру, простому имени или id")
    table.add_row("/slots", "Показать 5 слотов / портов с авто-переключением при ошибках")
    table.add_row("/slot <1-5> <url>", "Задать URL/порт для выбранного слота (1..5)")
    table.add_row("/pcs", "Показать локальный ПК и добавленные SSH-хосты")
    table.add_row("/pc <имя|local>", "Выбрать ПК; /pc add <name> <user@host> [port] [python] [os] / remove")
    table.add_row("/new", "Показать changelog и diff старой/новой версии")
    table.add_row("/auto", "Включить/выключить авто-выполнение команд без подтверждения")
    table.add_row("/voice", "Включить/выключить озвучку ответов (режим Джарвиса)")
    table.add_row("/see <вопрос>", "Сделать скриншот экрана и отправить его модели")
    table.add_row("/live", "Голосовой диалог с озвучкой ответов без скриншотов")
    table.add_row("/jarvis", "Экран + голос + управление выбранным ПК")
    table.add_row("/update", "Обновить nAI с GitHub (git pull + pip install -e .)")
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
            console.print(f"Текущая модель: [yellow]{agent.config.model}[/yellow]. Используйте /model <номер|имя>.")
        else:
            models = agent.client.list_models()
            resolved = resolve_model_name(arg, models)
            agent.set_model(resolved)
            console.print(f"[green]✓ Модель переключена на:[/green] [bold yellow]{resolved}[/bold yellow]")
    elif cmd == "/slots":
        show_slots(agent)
    elif cmd == "/pcs":
        show_pcs(agent)
    elif cmd == "/pc":
        handle_pc_command(arg, agent)
    elif cmd == "/new":
        show_new_changes(console)
    elif cmd == "/slot":
        sub = arg.split(maxsplit=1)
        if len(sub) != 2 or not sub[0].isdigit():
            console.print("[yellow]Использование: /slot <1-5> <url>[/yellow]")
        else:
            slot_num = int(sub[0])
            new_url = sub[1].strip()
            slots = list(agent.config.slots or [])
            if not (1 <= slot_num <= max(5, len(slots))):
                console.print("[yellow]Номер слота должен быть от 1 до 5.[/yellow]")
            else:
                while len(slots) < slot_num:
                    slots.append(new_url)
                slots[slot_num - 1] = new_url
                agent.config.slots = slots
                agent.config.save()
                console.print(f"[green]✓ Слот {slot_num} обновлён:[/green] {new_url}")
    elif cmd == "/auto":
        agent.config.auto_approve = not agent.config.auto_approve
        agent.config.save()
        state = "[bold red]ВКЛЮЧЁН (без подтверждений)[/bold red]" if agent.config.auto_approve else "[bold green]ВЫКЛЮЧЕН (с подтверждением)[/bold green]"
        console.print(f"Режим авто-выполнения: {state}")
    elif cmd == "/voice":
        agent.voice_enabled = not agent.voice_enabled
        state = "[bold green]ВКЛЮЧЁН[/bold green]" if agent.voice_enabled else "[dim]ВЫКЛЮЧЕН[/dim]"
        console.print(f"Голос Джарвиса: {state}")
        if agent.voice_enabled:
            speak("Голосовой режим активирован, сэр.", enabled=True)
    elif cmd == "/see":
        question = arg or "Опиши, что сейчас на экране, и предложи следующее действие."
        agent.run_turn(question, with_screen=True)
    elif cmd == "/live":
        run_live_mode(agent)
    elif cmd == "/jarvis":
        run_jarvis_mode(agent)
    elif cmd == "/train":
        handle_train_command(arg)
    elif cmd == "/ownermac":
        agent.fast_local = True
        agent.config.slots = ["http://127.0.0.1:8080/v1"]
        agent.config.base_url = "http://127.0.0.1:8080/v1"
        agent.set_model("qwen2.5-coder-0.5b")
        agent.set_target("local")
        agent.clear()
        console.print(
            "[bold green]✓ Режим /ownermac активирован:[/bold green] "
            "только локальный сервер (http://127.0.0.1:8080/v1), "
            "быстрый промпт без тяжёлой схемы инструментов."
        )
    elif cmd == "/update":
        run_self_update()
    elif cmd == "/clear":
        agent.clear()
        console.print("[green]✓ История диалога очищена.[/green]")
    else:
        console.print(f"[yellow]Неизвестная команда: {cmd}. Введите /help.[/yellow]")
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="nai",
        description="nAI — AI-агент управления локальным и SSH ПК через провайдер Pollinations",
    )
    parser.add_argument("-p", "--prompt", help="Выполнить одну задачу и выйти.")
    parser.add_argument("-m", "--model", help="Модель Pollinations (например openai, claude, deepseek).")
    parser.add_argument("--auto", action="store_true", help="Авто-выполнение без подтверждений.")
    parser.add_argument("--models", action="store_true", help="Показать список моделей Pollinations и выйти.")
    parser.add_argument("--live", action="store_true", help="Live-режим: голосовой диалог с озвучкой ответов.")
    parser.add_argument("--jarvis", action="store_true", help="Режим Джарвиса: экран + голос + полное управление ПК.")
    parser.add_argument("--update", action="store_true", help="Обновить nAI с GitHub (git pull + pip install -e .).")
    args = parser.parse_args(argv)

    if args.update:
        run_self_update()
        return 0

    config = Config.load()
    if args.model:
        config.model = args.model
    if args.auto:
        config.auto_approve = True

    agent = Agent(config=config, console=console)

    if args.models:
        show_models(agent)
        return 0

    if args.live:
        run_live_mode(agent)
        return 0

    if args.jarvis:
        run_jarvis_mode(agent)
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
