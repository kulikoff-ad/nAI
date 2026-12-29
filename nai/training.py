"""Скрытый runner для пользовательского скрипта обучения и последующих тестов.

Команда не обучает модель сама по себе: пользователь явно указывает
свой Python-скрипт. Это оставляет датасет, базовую модель и параметры
обучения под контролем пользователя.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Sequence


class TrainingError(RuntimeError):
    """Ошибка запуска пользовательского скрипта обучения."""


def _repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def run_tests_only() -> int:
    """Запустить unit-тесты проекта и вернуть код завершения."""
    tests_dir = _repo_root() / "tests"
    if not tests_dir.is_dir():
        print("Тесты не найдены: папка tests отсутствует.")
        return 0
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
            cwd=_repo_root(),
        )
    except OSError as exc:
        raise TrainingError(f"Не удалось запустить тесты: {exc}") from exc
    return proc.returncode


def run_training_and_tests(script: str, args: Sequence[str] = ()) -> int:
    """Запустить пользовательский Python-скрипт, а при успехе — тесты.

    Скрипт передаётся через argv без shell=True, поэтому символы в его
    аргументах не интерпретируются локальным shell.
    """
    script_path = Path(script).expanduser()
    if not script_path.is_file():
        raise TrainingError(f"Файл скрипта не найден: {script_path}")
    if script_path.suffix.lower() != ".py":
        raise TrainingError("Для обучения нужен Python-скрипт с расширением .py.")

    script_path = script_path.resolve()
    command = [sys.executable, str(script_path), *args]
    print(f"Запуск обучения: {script_path}")
    try:
        training = subprocess.run(command)
    except OSError as exc:
        raise TrainingError(f"Не удалось запустить скрипт обучения: {exc}") from exc

    if training.returncode != 0:
        print(f"Обучение завершилось с ошибкой (код {training.returncode}); тесты не запущены.")
        return training.returncode

    print("Обучение завершено. Запуск тестов...")
    return run_tests_only()
