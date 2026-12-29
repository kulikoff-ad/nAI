"""Базовые юнит-тесты для nAI."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from nai.agent import build_fast_local_prompt, build_system_prompt
from nai.config import Config
from nai.remote import _host_command
from nai.safety import is_catastrophic_command
from nai.training import TrainingError, run_training_and_tests
from nai.tools import TOOL_REGISTRY, TOOL_SCHEMAS, edit_file, read_file, write_file
from training.train import load_examples, resolve_target_modules


class TestConfigAndSafety(unittest.TestCase):
    def test_default_config(self) -> None:
        cfg = Config()
        self.assertEqual(cfg.model, "openai")
        self.assertIn("pollinations", cfg.base_url)

    def test_catastrophic_command_detection(self) -> None:
        self.assertTrue(is_catastrophic_command("rm -rf /"))
        self.assertTrue(is_catastrophic_command("diskutil eraseDisk JHFS+ Test disk2"))
        self.assertFalse(is_catastrophic_command("ls -la"))
        self.assertFalse(is_catastrophic_command("rm -rf ./tmp_build"))


class TestTargetsAndChanges(unittest.TestCase):
    def test_system_prompt_contains_target_and_ssh_rules(self) -> None:
        prompt = build_system_prompt("work", "windows")
        self.assertIn("удалённый ПК 'work'", prompt)
        self.assertIn("PowerShell", prompt)
        self.assertIn("Не подключайся автоматически", prompt)
        self.assertIn("PowerShell", build_fast_local_prompt("work", "windows"))

    def test_ssh_host_is_explicit_and_local_is_default(self) -> None:
        cfg = Config()
        self.assertEqual(cfg.current_pc, "local")
        self.assertEqual(cfg.ssh_hosts, [])
        cfg = Config(
            ssh_hosts=[{"name": "work", "user_host": "user@example.test", "port": 22}],
            current_pc="work",
        )
        self.assertEqual(cfg.get_ssh_host("work")["user_host"], "user@example.test")
        self.assertEqual(cfg.current_pc, "work")

    def test_ssh_command_uses_batch_mode_and_worker(self) -> None:
        command = _host_command(
            {"name": "work", "user_host": "user@example.test", "port": 2222, "python": "py -3"}
        )
        self.assertEqual(command[0], "ssh")
        self.assertIn("2222", command)
        self.assertIn("BatchMode=yes", command)
        self.assertIn("nai.remote_worker", command[-1])
        self.assertIn("py -3", command[-1])


class TestHiddenTraining(unittest.TestCase):
    def test_missing_training_script_is_rejected(self) -> None:
        with self.assertRaises(TrainingError):
            run_training_and_tests("/definitely/missing/train.py")

    @patch("nai.training.subprocess.run")
    def test_successful_training_runs_tests(self, run_mock: MagicMock) -> None:
        run_mock.side_effect = [MagicMock(returncode=0), MagicMock(returncode=0)]
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "train.py"
            script.write_text("print('train')", encoding="utf-8")
            code = run_training_and_tests(str(script), ["--epochs", "1"])
        self.assertEqual(code, 0)
        self.assertEqual(run_mock.call_count, 2)
        training_command = run_mock.call_args_list[0].args[0]
        self.assertEqual(training_command[0], sys.executable)
        self.assertIn(str(script.resolve()), training_command)
        self.assertIn("--epochs", training_command)

    @patch("nai.training.subprocess.run")
    def test_failed_training_skips_tests(self, run_mock: MagicMock) -> None:
        run_mock.return_value = MagicMock(returncode=1)
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "train.py"
            script.write_text("raise SystemExit(1)", encoding="utf-8")
            code = run_training_and_tests(str(script))
        self.assertEqual(code, 1)
        self.assertEqual(run_mock.call_count, 1)


class TestTrainingData(unittest.TestCase):
    def test_bundled_training_data_is_valid(self) -> None:
        root = Path(__file__).resolve().parent.parent
        train = load_examples(root / "training" / "data" / "train.jsonl")
        validation = load_examples(root / "training" / "data" / "validation.jsonl")
        self.assertGreaterEqual(len(train), 5)
        self.assertGreaterEqual(len(validation), 1)
        for example in train + validation:
            self.assertIn("messages", example)
            self.assertEqual(example["messages"][-1]["role"], "assistant")

    def test_lora_target_modules_can_be_detected(self) -> None:
        class FakeModel:
            def named_modules(self):
                return [("model", object()), ("model.q_proj", object()), ("model.query_key_value", object())]

        self.assertEqual(
            resolve_target_modules(FakeModel(), None),
            ["q_proj", "query_key_value"],
        )
        self.assertEqual(
            resolve_target_modules(FakeModel(), "q_proj, v_proj"),
            ["q_proj", "v_proj"],
        )

    def test_instruction_output_format_is_supported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.jsonl"
            path.write_text(
                '{"instruction":"Привет","output":"Привет!"}\n',
                encoding="utf-8",
            )
            examples = load_examples(path)
        self.assertEqual(examples[0]["messages"][0]["role"], "user")
        self.assertEqual(examples[0]["messages"][1]["content"], "Привет!")


class TestTools(unittest.TestCase):
    def test_schemas_match_registry(self) -> None:
        schema_names = {s["function"]["name"] for s in TOOL_SCHEMAS}
        self.assertEqual(schema_names, set(TOOL_REGISTRY.keys()))

    def test_file_write_read_edit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "hello.txt"
            write_msg = write_file(str(p), "привет мир\nвторая строка")
            self.assertIn("Файл записан", write_msg)
            content = read_file(str(p))
            self.assertIn("привет мир", content)
            edit_msg = edit_file(str(p), "мир", "macOS")
            self.assertIn("успешно изменён", edit_msg)
            self.assertIn("привет macOS", read_file(str(p)))


if __name__ == "__main__":
    unittest.main()
