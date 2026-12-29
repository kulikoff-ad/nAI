# Дообучение модели для nAI

Это необязательный pipeline для **дообучения готовой causal LM через LoRA**. Он не
обучает модель с нуля и не запускается автоматически. Для обучения нужен GPU
(например RTX 3080) или облачный GPU; старый Mac и Acer E1-531G для этого не
подходят.

## Установка

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-training.txt
```

На Windows в PowerShell активация venv выполняется так:

```powershell
.venv\Scripts\Activate.ps1
```

## Данные

В `training/data/train.jsonl` и `training/data/validation.jsonl` лежат небольшие
примеры для проверки pipeline. Это стартовый датасет, а не достаточный набор для
серьёзного дообучения. Для реального результата нужны сотни или тысячи своих
примеров.

Каждая строка JSONL может быть в одном из двух форматов:

```json
{"instruction":"Как проверить версию Python?","output":"Выполни: python3 --version"}
```

или:

```json
{"messages":[{"role":"user","content":"Привет"},{"role":"assistant","content":"Привет!"}]}
```

Дополнительно для формата `instruction/output` поддерживается поле `system`.
Не добавляй в датасет конфиденциальные данные, пароли и разрушительные команды.

## Запуск

Из корня репозитория:

```bash
python training/train.py \
  --model deepseek-ai/deepseek-coder-1.3b-instruct \
  --data training/data/train.jsonl \
  --validation-data training/data/validation.jsonl \
  --output training/output \
  --epochs 1 \
  --batch-size 1 \
  --gradient-accumulation-steps 4 \
  --max-length 1024
```

`--model` принимает Hugging Face id или локальный Transformers checkpoint.
**GGUF-файл напрямую для этого скрипта не подходит**: нужна исходная модель в
формате Transformers.

Скрипт сохраняет LoRA-адаптер и токенизатор в `--output`. Для использования в
`llama.cpp` адаптер нужно дополнительно объединить с базовой моделью и
конвертировать в GGUF; это отдельный шаг.
