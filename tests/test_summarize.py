import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from summarize import summarize_file


class SummaryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name, "chats.jsonl")

    def test_summary_skips_bad_rows_and_counts_every_valid_chat(self):
        messages = [{"role": "customer", "content": "Where is my parcel?"}]
        first = {"id": "one", "topic": "delivery", "mood": "calm", "stop_reason": "max_turns",
                 "messages": messages}
        second = dict(first, id="two", stop_reason="resolved", messages=messages + [
            {"role": "agent", "content": "Your parcel is in the lobby."},
            {"role": "customer", "content": "Found it, thanks!"},
        ])
        legacy = {"id": "three", "messages": messages}
        rows = [first, second, legacy, {"id": "empty", "messages": []}, {"id": "bad"}]
        original = b"".join(json.dumps(row).encode() + b"\n" for row in rows) + b"\n\xff\n"
        self.path.write_bytes(original)
        self.assertEqual(summarize_file(self.path), {
            "rows_read": 7, "conversations": 3, "empty_rows": 2, "malformed_rows": 2,
            "messages": 5, "average_messages": 1.67, "resolved": 1, "resolution_rate_percent": 33.33,
            "stop_reasons": {"max_turns": 1, "resolved": 1, "unknown": 1},
            "topics": {"delivery": 2, "unknown": 1}, "moods": {"calm": 2, "unknown": 1},
        })
        self.assertEqual(self.path.read_bytes(), original)

    def run_cli(self, *options):
        script = Path(__file__).resolve().parents[1] / "summarize.py"
        return subprocess.run(
            [sys.executable, str(script), str(self.path), *options], capture_output=True, text=True
        )

    def test_empty_file_has_zero_totals_in_both_output_formats(self):
        self.path.touch()
        machine = self.run_cli("--json")
        self.assertEqual(machine.returncode, 0, machine.stderr)
        self.assertEqual(json.loads(machine.stdout), summarize_file(self.path))
        self.assertEqual(json.loads(machine.stdout)["resolution_rate_percent"], 0.0)
        human = self.run_cli()
        self.assertEqual(human.returncode, 0, human.stderr)
        self.assertIn("0 from 0 input rows", human.stdout)
        self.assertIn("Messages: 0 (0.00 per conversation)", human.stdout)

    def test_missing_file_returns_an_error_without_creating_the_file(self):
        result = self.run_cli("--json")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Could not read dataset", result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertFalse(self.path.exists())


if __name__ == "__main__":
    unittest.main()
