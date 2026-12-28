"""Базовые юнит-тесты для nAI."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from nai.config import Config
from nai.safety import is_catastrophic_command
from nai.tools import TOOL_REGISTRY, TOOL_SCHEMAS, edit_file, read_file, write_file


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
