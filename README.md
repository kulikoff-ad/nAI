# nAI — AI-агент управления macOS через Pollinations

**nAI** — консольное Python-приложение в стиле **Claude Code / Codex**, которое позволяет ИИ-агенту управлять вашим Mac: выполнять команды в терминале, работать с файлами, запускать AppleScript, открывать приложения, делать скриншоты, управлять мышью/клавиатурой и буфером обмена.

Работает через провайдер **Pollinations** (OpenAI-совместимый API) с выбором модели.

## Возможности

- **Выбор модели Pollinations**: просмотр доступных моделей (`/models`) и переключение на лету (`/model <имя>`).
- **Терминал и файлы**: `run_shell`, `read_file`, `write_file`, `edit_file`, `list_dir`, `search_files`.
- **Управление macOS**: `applescript` (`osascript`), `open_app`, `screenshot` (`screencapture`), буфер обмена (`pbpaste` / `pbcopy`).
- **GUI-управление**: `mouse_click`, `mouse_move`, `keyboard_type`, `keyboard_hotkey` (через `pyautogui`).
- **Безопасность**: подтверждение опасных действий перед выполнением + блокировка разрушительных команд (режим `/auto` для автономной работы).

## Установка на macOS

```bash
git clone <url-репозитория>
cd nAI
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

### Разрешения macOS

Чтобы агент мог управлять экраном, мышью, клавиатурой и приложениями, выдайте терминалу права в **Системные настройки → Конфиденциальность и безопасность**:
- **Универсальный доступ (Accessibility)** — для кликов мышью и ввода с клавиатуры.
- **Запись экрана (Screen Recording)** — для инструмента `screenshot`.
- **Автоматизация (Automation)** — для команд `applescript` к другим приложениям.

## Использование

Интерактивный режим:
```bash
nai
```

Разовая команда:
```bash
nai -p "найди 10 самых больших файлов в ~/Downloads"
nai -m openai-large -p "создай скрипт бэкапа папки Documents"
```

Показать список моделей Pollinations:
```bash
nai --models
```

### Команды внутри чата

| Команда | Описание |
| --- | --- |
| `/models` | Показать список моделей Pollinations |
| `/model <имя>` | Переключить модель (сохраняется в `~/.nai/config.json`) |
| `/auto` | Включить/выключить авто-подтверждение действий |
| `/clear` | Очистить историю диалога |
| `/help` | Справка |
| `/exit` | Выход |

## Настройка API-ключа (опционально)

По умолчанию используется бесплатный endpoint `https://text.pollinations.ai/openai`.
Если у вас есть API-ключ Pollinations, задайте переменные окружения:

```bash
export POLLINATIONS_API_KEY="ваш_ключ"
export POLLINATIONS_BASE_URL="https://gen.pollinations.ai/v1"
export POLLINATIONS_MODEL="openai"
```
