"""Дообучение causal LM через LoRA на JSONL-данных.

Скрипт рассчитан на RTX 3080 или облачный GPU. Тяжёлые зависимости
импортируются только при запуске, поэтому unit-тесты данных работают без torch.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


class TokenizedDataset:
    """Минимальный torch-compatible dataset без обязательной зависимости datasets."""

    def __init__(self, examples: list[dict[str, Any]], tokenizer: Any, max_length: int) -> None:
        self.items: list[dict[str, list[int]]] = []
        for example in examples:
            text = format_messages(tokenizer, example["messages"])
            tokenizer_output = tokenizer(
                text,
                truncation=True,
                max_length=max_length,
            )
            input_ids = list(tokenizer_output["input_ids"])
            self.items.append(
                {
                    "input_ids": input_ids,
                    "attention_mask": list(tokenizer_output["attention_mask"]),
                    "labels": input_ids.copy(),
                }
            )
        if not self.items:
            raise ValueError("После токенизации не осталось примеров.")

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, index: int) -> dict[str, list[int]]:
        return self.items[index]


def load_examples(path: str | Path) -> list[dict[str, Any]]:
    """Загрузить JSONL с messages либо instruction/output."""
    source = Path(path)
    if not source.is_file():
        raise ValueError(f"Файл данных не найден: {source}")

    examples: list[dict[str, Any]] = []
    with source.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Некорректный JSON в строке {line_number}: {exc}") from exc
            if not isinstance(item, dict):
                raise ValueError(f"Строка {line_number} должна содержать JSON-объект.")

            if "messages" in item:
                messages = item["messages"]
            elif "instruction" in item and "output" in item:
                messages = []
                if item.get("system"):
                    messages.append({"role": "system", "content": str(item["system"])})
                messages.extend(
                    [
                        {"role": "user", "content": str(item["instruction"])},
                        {"role": "assistant", "content": str(item["output"])},
                    ]
                )
            else:
                raise ValueError(
                    f"Строка {line_number}: нужны messages или instruction + output."
                )

            if not isinstance(messages, list) or not messages:
                raise ValueError(f"Строка {line_number}: messages не может быть пустым.")
            normalized_messages = []
            for message in messages:
                if not isinstance(message, dict) or not message.get("role") or not message.get("content"):
                    raise ValueError(f"Строка {line_number}: некорректное сообщение.")
                normalized_messages.append(
                    {"role": str(message["role"]), "content": str(message["content"])}
                )
            examples.append({"messages": normalized_messages})

    if not examples:
        raise ValueError(f"В файле нет примеров: {source}")
    return examples


def format_messages(tokenizer: Any, messages: list[dict[str, str]]) -> str:
    """Использовать chat template модели, если он есть, иначе простой текст."""
    if getattr(tokenizer, "chat_template", None):
        try:
            return tokenizer.apply_chat_template(
                messages,
                tokenize=False,
                add_generation_prompt=False,
            )
        except (TypeError, ValueError):
            pass
    return "\n".join(f"{message['role']}: {message['content']}" for message in messages)


def resolve_target_modules(model: Any, requested: str | None) -> list[str]:
    """Автоматически найти поддерживаемые LoRA-модули или использовать список пользователя."""
    if requested:
        modules = [part.strip() for part in requested.split(",") if part.strip()]
        if not modules:
            raise ValueError("Не указаны target_modules для LoRA.")
        return modules

    candidates = (
        "q_proj",
        "k_proj",
        "v_proj",
        "o_proj",
        "query_key_value",
        "dense",
        "c_proj",
        "c_attn",
    )
    available = {name for name, _ in model.named_modules()}
    selected = [
        candidate
        for candidate in candidates
        if any(name == candidate or name.endswith(f".{candidate}") for name in available)
    ]
    if not selected:
        raise ValueError(
            "Не удалось автоматически определить LoRA-модули. Укажи --target-modules вручную."
        )
    return selected


def collate_batch(features: list[dict[str, list[int]]], pad_token_id: int) -> dict[str, Any]:
    """Паддинг батча с labels=-100 на padding-токенах."""
    if not features:
        raise ValueError("Нельзя собрать пустой батч.")
    import torch

    max_length = max(len(item["input_ids"]) for item in features)
    input_ids = []
    attention_mask = []
    labels = []
    for item in features:
        padding = max_length - len(item["input_ids"])
        input_ids.append(item["input_ids"] + [pad_token_id] * padding)
        attention_mask.append(item["attention_mask"] + [0] * padding)
        labels.append(item["labels"] + [-100] * padding)
    return {
        "input_ids": torch.tensor(input_ids, dtype=torch.long),
        "attention_mask": torch.tensor(attention_mask, dtype=torch.long),
        "labels": torch.tensor(labels, dtype=torch.long),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, help="Hugging Face id или локальный Transformers checkpoint")
    parser.add_argument("--data", default="training/data/train.jsonl", help="JSONL для обучения")
    parser.add_argument("--validation-data", default="training/data/validation.jsonl")
    parser.add_argument("--output", default="training/output", help="Каталог для LoRA-адаптера")
    parser.add_argument("--epochs", type=float, default=1.0)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--gradient-accumulation-steps", type=int, default=4)
    parser.add_argument("--learning-rate", type=float, default=2e-4)
    parser.add_argument("--max-length", type=int, default=2048)
    parser.add_argument("--lora-r", type=int, default=16)
    parser.add_argument("--lora-alpha", type=int, default=32)
    parser.add_argument("--lora-dropout", type=float, default=0.05)
    parser.add_argument("--target-modules", default=None, help="Список через запятую; по умолчанию auto")
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.epochs <= 0 or args.batch_size < 1 or args.gradient_accumulation_steps < 1:
        raise SystemExit("epochs, batch-size и gradient-accumulation-steps должны быть положительными.")
    if args.max_length < 1 or args.lora_r < 1:
        raise SystemExit("max-length и lora-r должны быть положительными.")

    try:
        import torch
        from peft import LoraConfig, get_peft_model
        from transformers import AutoModelForCausalLM, AutoTokenizer, Trainer, TrainingArguments, set_seed
    except ImportError as exc:
        raise SystemExit(
            "Для обучения установите optional-зависимости: pip install -r requirements-training.txt"
        ) from exc

    set_seed(args.seed)
    tokenizer = AutoTokenizer.from_pretrained(args.model)
    if tokenizer.pad_token is None:
        if tokenizer.eos_token is None:
            raise SystemExit("У токенизатора нет pad_token и eos_token.")
        tokenizer.pad_token = tokenizer.eos_token

    train_examples = load_examples(args.data)
    validation_path = Path(args.validation_data)
    validation_examples = load_examples(validation_path) if validation_path.is_file() else []
    if not validation_examples and len(train_examples) > 1:
        validation_count = max(1, len(train_examples) // 10)
        validation_count = min(validation_count, len(train_examples) - 1)
        validation_examples = train_examples[-validation_count:]
        train_examples = train_examples[:-validation_count]

    train_dataset = TokenizedDataset(train_examples, tokenizer, args.max_length)
    eval_dataset = (
        TokenizedDataset(validation_examples, tokenizer, args.max_length)
        if validation_examples
        else None
    )

    model = AutoModelForCausalLM.from_pretrained(
        args.model,
        torch_dtype="auto",
        device_map="auto" if torch.cuda.is_available() else None,
    )
    try:
        target_modules = resolve_target_modules(model, args.target_modules)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    lora_config = LoraConfig(
        r=args.lora_r,
        lora_alpha=args.lora_alpha,
        target_modules=target_modules,
        lora_dropout=args.lora_dropout,
        bias="none",
        task_type="CAUSAL_LM",
    )
    model = get_peft_model(model, lora_config)

    use_cuda = torch.cuda.is_available()
    use_bf16 = use_cuda and torch.cuda.is_bf16_supported()
    use_fp16 = use_cuda and not use_bf16
    training_args = TrainingArguments(
        output_dir=args.output,
        num_train_epochs=args.epochs,
        per_device_train_batch_size=args.batch_size,
        gradient_accumulation_steps=args.gradient_accumulation_steps,
        learning_rate=args.learning_rate,
        logging_steps=10,
        save_strategy="epoch",
        fp16=use_fp16,
        bf16=use_bf16,
        report_to="none",
        seed=args.seed,
        remove_unused_columns=False,
        dataloader_num_workers=0,
    )
    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train_dataset,
        eval_dataset=eval_dataset,
        data_collator=lambda features: collate_batch(features, tokenizer.pad_token_id),
    )
    trainer.train()
    trainer.save_model(args.output)
    tokenizer.save_pretrained(args.output)
    if eval_dataset is not None:
        print("Validation:", trainer.evaluate())
    print(f"LoRA-адаптер сохранён: {args.output}")


if __name__ == "__main__":
    main()
