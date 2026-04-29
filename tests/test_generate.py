import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import generate
from support_chat.config import read_settings
from support_chat.dialogue import simulate


class GenerateTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.config = self.root / "config.yaml"
        self.config.write_text(
            "model: gpt-5.4-mini\nnum_conversations: 3\nmax_turns: 6\n"
            "topics: [password reset, missing delivery]\nmoods: [calm, anxious]\n"
            "output_path: data/chats.jsonl\n", encoding="utf-8",
        )
        self.settings = read_settings(self.config)
        self.path = self.settings.dataset_path(True)

    def run_offline(self, settings, seed=None):
        with redirect_stdout(io.StringIO()):
            return generate.run(settings, True, seed=seed)

    def test_dry_run_writes_schema_and_resume_is_byte_preserving(self):
        with patch.dict(os.environ, clear=True), patch("generate.LiveBot") as live:
            self.assertEqual(self.run_offline(self.settings), 0)
            original = self.path.read_bytes()
            self.assertEqual(self.run_offline(self.settings), 0)
            self.assertEqual(self.path.read_bytes(), original)
            self.assertEqual(self.run_offline(replace(self.settings, num_conversations=4)), 0)
            live.assert_not_called()
        self.assertTrue(self.path.read_bytes().startswith(original))
        self.assertFalse(self.settings.output_path.exists())
        rows = [json.loads(line) for line in self.path.read_bytes().splitlines()]
        self.assertEqual([row["id"] for row in rows], [f"conv-{i:06d}" for i in range(1, 5)])
        for row in rows:
            self.assertIn(row["topic"], self.settings.topics)
            self.assertIn(row["mood"], self.settings.moods)
            self.assertEqual(row["model"], "dry-run")
            self.assertEqual(datetime.fromisoformat(row["timestamp"]).utcoffset(), timedelta(0))
            self.assertEqual(row["stop_reason"], "resolved")
            self.assertLess(len(row["messages"]), self.settings.max_turns)

    def test_failed_slot_does_not_block_later_slots_and_is_filled_on_resume(self):
        def fail_second(*args):
            if call.call_count == 2:
                raise ValueError("unusable reply")
            return simulate(*args)

        with patch("generate.simulate", side_effect=fail_second) as call, redirect_stderr(io.StringIO()):
            self.assertEqual(self.run_offline(self.settings), 1)
        before = self.path.read_bytes()
        self.assertEqual([json.loads(line)["id"] for line in before.splitlines()],
                         ["conv-000001", "conv-000003"])
        self.assertEqual(self.run_offline(self.settings), 0)
        after = self.path.read_bytes()
        self.assertTrue(after.startswith(before))
        self.assertEqual(json.loads(after.splitlines()[-1])["id"], "conv-000002")

    def test_seed_repeats_choices_in_fresh_and_gapped_datasets(self):
        def choices(path):
            records = [json.loads(line) for line in path.read_bytes().splitlines()]
            return {row["id"]: (row["topic"], row["mood"]) for row in records}

        command = ["generate.py", "--config", str(self.config), "--dry-run", "--seed", "0"]
        with patch("sys.argv", command), redirect_stdout(io.StringIO()):
            self.assertEqual(generate.main(), 0)
        expected = choices(self.path)
        fresh = replace(self.settings, output_path=self.root / "other.jsonl")
        self.assertEqual(self.run_offline(fresh, seed=0), 0)
        self.assertEqual(choices(fresh.dataset_path(True)), expected)

        first, _, third = self.path.read_bytes().splitlines(keepends=True)
        self.path.write_bytes(first + third)
        self.assertEqual(self.run_offline(self.settings, seed=0), 0)
        self.assertTrue(self.path.read_bytes().startswith(first + third))
        self.assertEqual(choices(self.path), expected)

    def test_invalid_yaml_settings_identify_the_field(self):
        original = self.config.read_text(encoding="utf-8")
        for before, after, field in [
            ("max_turns: 6", "max_turns: true", "max_turns"),
            ("num_conversations: 3", "num_conversations: 0", "num_conversations"),
            ("moods: [calm, anxious]", "moods: []", "moods"),
        ]:
            with self.subTest(field=field):
                self.config.write_text(original.replace(before, after), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, field):
                    read_settings(self.config)

    def test_live_generation_requires_key_before_api_calls(self):
        with patch.dict(os.environ, clear=True), patch("generate.LiveBot") as live:
            with self.assertRaisesRegex(ValueError, "OPENAI_API_KEY"):
                generate.run(self.settings, False)
            live.assert_not_called()


if __name__ == "__main__":
    unittest.main()
